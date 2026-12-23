"""USB firmware maintenance; motor remains disabled throughout the update."""
import argparse
import json
import os
import struct
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIRMWARE = ROOT/'firmware/build/board/g2_h723.bin'


def dfu_environment():
    if not getattr(sys, 'frozen', False):
        return None
    env = os.environ.copy()
    if 'LD_LIBRARY_PATH_ORIG' in env:
        env['LD_LIBRARY_PATH'] = env['LD_LIBRARY_PATH_ORIG']
    else:
        env.pop('LD_LIBRARY_PATH', None)
    return env


def detect_dfu():
    try:
        result = subprocess.run(['dfu-util', '-l'], capture_output=True, text=True, timeout=5,
                                env=dfu_environment())
        return '0483:df11' in (result.stdout + result.stderr).lower()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def validate_binary(path):
    path = Path(path).resolve()
    if not path.is_file() or path.suffix.lower() != '.bin':
        raise ValueError('Compile o firmware com make firmware antes de atualizar a placa.')
    data = path.read_bytes()
    if not 256 <= len(data) <= 1024*1024:
        raise ValueError('Tamanho de firmware inválido para STM32H723VGT6.')
    stack, reset = struct.unpack_from('<II', data)
    if not 0x20000000 < stack <= 0x20020000 or stack % 8 or not reset & 1 or not 0x08000000 <= (reset & ~1) < 0x08000000+len(data):
        raise ValueError('Tabela de vetores inválida para este firmware STM32H723.')
    return path


def run_dfu(args):
    result = subprocess.run(['dfu-util', '-d', '0483:df11', '-a', '0', *args],
                            capture_output=True, text=True, timeout=120, env=dfu_environment())
    output = result.stdout + result.stderr
    # STM32 ROM may disconnect during the final GETSTATUS after :leave.
    # Accept only this narrow case after a completed download; callers must
    # still verify the application through CDC before reporting success.
    leave_disconnect = ('-D' in args and '0x08000000:leave' in args
                        and 'File downloaded successfully' in output
                        and 'Error during download get_status' in output)
    if result.returncode and not leave_disconnect:
        raise RuntimeError(output)
    return output


def modern_firmware_response(received):
    for line in received.splitlines():
        try:
            reply = json.loads(line)
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(reply,dict) and reply.get('firmware')=='Controle Digital G2' and reply.get('protocol') in (1,2):
            return True
    return False


def enter_dfu(port=None):
    if detect_dfu(): return
    ports = [port] if port else [p.device for p in list_ports.comports() if (p.vid,p.pid)==(0x0483,0x5740)]
    if len(ports) != 1:
        raise ConnectionError('Selecione a porta da placa; deve haver um único dispositivo ST CDC.')
    with serial.Serial(ports[0],115200,timeout=.1,write_timeout=.5,exclusive=True) as connection:
        # STOP is safe in both protocol generations. Never send a motion command.
        connection.write(b'STOP\n1 STOP\n2 GET_INFO\n'); connection.flush()
        received = bytearray(); deadline=time.monotonic()+1.5
        while time.monotonic()<deadline: received.extend(connection.read(4096))
        modern = modern_firmware_response(received)
        if modern:
            connection.write(b'3 BOOT\n')
        else:
            connection.reset_input_buffer(); connection.write(b'PING\n'); connection.flush()
            received = bytearray(); deadline=time.monotonic()+1
            while time.monotonic()<deadline: received.extend(connection.read(4096))
            if b'PONG G2-H723' not in received:
                raise ConnectionError('Firmware desconhecido. Entre em DFU com BOOT0 + RESET e tente novamente.')
            connection.write(b'STOP\nBOOT\n')
        connection.flush()
        # Keep DTR asserted until the board resets. Do not close on the BOOT command.
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            try: connection.read(4096)
            except serial.SerialException: break
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        if detect_dfu(): return
        time.sleep(.2)
    raise ConnectionError('A placa não entrou em DFU; use BOOT0 + RESET e tente novamente.')


def update_firmware(path=DEFAULT_FIRMWARE, port=None, *, data_dir=None):
    path = validate_binary(path)
    enter_dfu(port)
    if getattr(sys, 'frozen', False):
        from app.core.persistence import default_data_dir
        state = (Path(data_dir) if data_dir is not None else default_data_dir()) / 'firmware'
        log = state / 'last_update.json'
    else:
        state = ROOT / 'firmware'
        log = state / 'build/last_update.json'
    directory = state / 'backups'
    directory.mkdir(parents=True, exist_ok=True)
    name=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid.uuid4().hex[:8]
    backup=directory/(name+'.bin')
    # Preserve the actual old flash contents before overwriting anything.
    run_dfu(['-s','0x08000000:1048576','-U',str(backup)])
    if not backup.is_file() or backup.stat().st_size != 1048576:
        raise RuntimeError('Backup da flash incompleto; gravação cancelada.')
    run_dfu(['-s','0x08000000:leave','-D',str(path)])
    from app.hardware.serial_client import SerialDevice
    deadline=time.monotonic()+20; last_error=None
    while time.monotonic()<deadline:
        device=SerialDevice()
        try:
            info=device.connect()
            status=device.request('GET_STATUS')
            if status.get('mode') != 0: raise RuntimeError('A placa não iniciou em IDLE.')
            result={'firmware':info,'status':status,'backup':str(backup), 'binary':str(path)}
            from app.core.persistence import write_json
            write_json(log, result)
            return result
        except (ConnectionError,TimeoutError) as exc:
            last_error=exc; time.sleep(.3)
        finally: device.close()
    raise ConnectionError(f'Gravação terminou, mas CDC não foi validado: {last_error}. Backup: {backup}')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware',default=str(DEFAULT_FIRMWARE))
    parser.add_argument('--port')
    args=parser.parse_args()
    print(json.dumps(update_firmware(args.firmware,args.port),ensure_ascii=False,indent=2))
