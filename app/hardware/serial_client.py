import json
import queue
import threading
import time
import serial
from serial.tools import list_ports
from app.hardware.protocol import encode, parse_data


FAULT_REASONS = {
    'heartbeat_timeout': 'o STM32 ficou mais de 1 s sem receber comandos válidos pela serial',
    'sensor_timeout': 'o STM32 deixou de receber pulsos de rotação em malha fechada',
    'startup_timeout': 'a partida terminou sem pulsos suficientes do sensor',
    'nonfinite_output': 'o controlador calculou uma saída numérica inválida',
    'invalid_command': 'o STM32 recebeu um comando inválido para o estado atual',
}


def fault_message(response):
    reason = FAULT_REASONS.get(response.get('fault_reason'))
    if reason:
        return f'Firmware em FAULT; atuador desabilitado ({reason}).'
    return 'Firmware em FAULT; atuador desabilitado.'


class SerialDevice:
    def __init__(self):
        self.port = None
        self.info = {}
        self.pending = {}
        self.samples = queue.Queue(maxsize=20000)
        self.lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.request_id = 0
        self.closed = threading.Event()
        self.inhibited = threading.Event(); self.inhibited.set()
        self.error = None
        self.collecting = threading.Event()
        self.idle_discarded = 0
        self.latest_sample = None
        self.latest_sample_at = 0.

    @property
    def connected_port(self):
        port=self.port
        return port.port if port and port.is_open and not self.closed.is_set() else None

    def connect(self, port=None):
        if self.port:
            self.close()
        candidates = [port] if port else [p.device for p in list_ports.comports() if p.vid in (0x0483, 0x1209)]
        for candidate in candidates:
            try:
                self.closed.clear(); self.error = None
                self.latest_sample=None; self.latest_sample_at=0.
                self.port = serial.Serial(candidate, 115200, timeout=.1, write_timeout=.3)
                self.reader = threading.Thread(target=self._read, daemon=True); self.reader.start()
                info = self.request('GET_INFO')
                if info.get('firmware') != 'Controle Digital G2' or info.get('protocol') not in (1,2):
                    raise ValueError('Firmware/protocolo incompatível.')
                self.info = info
                self.heartbeat = threading.Thread(target=self._heartbeat, daemon=True); self.heartbeat.start()
                return info
            except Exception:
                self.close()
        if candidates:
            raise ConnectionError('Placa encontrada, mas o firmware não respondeu ao protocolo G2. Atualize o firmware por USB na etapa 2.')
        raise ConnectionError('STM32 não encontrado. Verifique USB/DFU ou selecione a porta CDC da placa.')

    def _read(self):
        buffer = bytearray()
        try:
            while not self.closed.is_set():
                # Process queued data immediately and block only for the first byte
                # when the port is empty, so acknowledgments don't wait for 4 KiB.
                buffer.extend(self.port.read(min(4096, self.port.in_waiting or 1)))
                if len(buffer) > 65536:
                    raise ValueError('Quadro serial excedeu o limite.')
                while b'\n' in buffer:
                    line, _, buffer = buffer.partition(b'\n')
                    text = line.decode('ascii').strip()
                    if text.startswith('DATA,'):
                        row = parse_data(text)
                        self.latest_sample=row
                        self.latest_sample_at=time.monotonic()
                        try:
                            self.samples.put_nowait(row)
                        except queue.Full:
                            if self.collecting.is_set():
                                raise RuntimeError('Aquisição excedeu a capacidade do buffer; dados incompletos.') from None
                            # Between stages retain a bounded recent window, without
                            # disconnecting while the experimenter reads the theory.
                            try: self.samples.get_nowait()
                            except queue.Empty: pass
                            self.samples.put_nowait(row)
                            self.idle_discarded += 1
                    elif text:
                        response = json.loads(text)
                        reply = self.pending.get(response.get('id'))
                        if reply:
                            reply.put_nowait(response)
        except Exception as exc:
            self.error = str(exc)
            self.closed.set()

    def _heartbeat(self):
        next_poll = time.monotonic() + .3
        while not self.closed.wait(max(0., next_poll - time.monotonic())):
            next_poll = time.monotonic() + .3
            try:
                status = self.request('GET_STATUS')
                if status.get('mode') == 4:
                    raise ConnectionError(fault_message(status))
            except Exception as exc:
                self.error = str(exc); self.closed.set()

    def request(self, command, args=(), timeout=2):
        if not self.port or self.closed.is_set():
            raise ConnectionError(self.error or 'Dispositivo desconectado.')
        with self.lock:
            self.request_id += 1
            request_id = self.request_id
            reply = queue.Queue(maxsize=1)
            self.pending[request_id] = reply
            try:
                with self.write_lock:
                    if command in ('START_OPEN_LOOP', 'START_CLOSED_LOOP', 'SET_SETPOINT') and self.inhibited.is_set():
                        raise InterruptedError('Atuação bloqueada após STOP; inicie um novo ensaio.')
                    self.port.write(encode(request_id, command, args))
                response = reply.get(timeout=timeout)
                if not response.get('ok'):
                    if response.get('fault_reason') in FAULT_REASONS:
                        raise ValueError(f'{command}: {fault_message(response)}')
                    raise ValueError(response.get('error', 'Comando rejeitado'))
                return response
            except queue.Empty:
                raise TimeoutError(f'Sem confirmação de {command}') from None
            finally:
                self.pending.pop(request_id, None)

    def arm(self, cancel):
        with self.write_lock:
            if cancel.is_set():
                raise InterruptedError('Início do ensaio cancelado.')
            self.inhibited.clear()

    def emergency_stop(self):
        # Bypass the request lock so STOP never waits behind a lost acknowledgment.
        with self.write_lock:
            self.inhibited.set()
            if self.port and self.port.is_open:
                self.port.write(encode(0, 'STOP'))

    def clear_samples(self):
        while True:
            try:
                self.samples.get_nowait()
            except queue.Empty:
                break

    def collect(self, duration, cancel, callback=None, start_condition=None):
        self.collecting.set()
        try:
            return self._collect(duration, cancel, callback, start_condition)
        finally:
            self.collecting.clear()

    def _collect(self, duration, cancel, callback=None, start_condition=None):
        rows = []; deadline = time.monotonic()+duration+3
        first = None
        while time.monotonic() < deadline:
            if cancel.is_set():
                raise InterruptedError('Experimento interrompido.')
            if self.closed.is_set():
                raise ConnectionError(self.error or 'Conexão perdida.')
            try:
                row = self.samples.get(timeout=.2)
            except queue.Empty:
                continue
            if first is None:
                if start_condition is not None and not start_condition(row):
                    continue
                first = row['t']
            rows.append(row)
            if callback:
                callback(row)
            if row['t'] - first >= duration:
                return rows
        raise TimeoutError('Telemetria insuficiente; aquisição incompleta preservada no log ao vivo.')

    def close(self):
        try:
            self.emergency_stop()
        except Exception:
            pass
        self.closed.set()
        for name in ('reader', 'heartbeat'):
            thread = getattr(self, name, None)
            if thread and thread is not threading.current_thread():
                thread.join(timeout=2.5)
        if self.port:
            self.port.close()
        self.port = None
