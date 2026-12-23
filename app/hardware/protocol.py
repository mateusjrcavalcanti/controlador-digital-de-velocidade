import math

COMMANDS = {'GET_INFO', 'GET_STATUS', 'RESET_COUNTER', 'START_SENSOR_CAL', 'STOP_SENSOR_CAL',
            'SET_SAMPLING', 'SET_PPR', 'SET_LIMITS', 'START_OPEN_LOOP', 'STOP', 'CONFIG_CONTROLLER',
            'RESET_CONTROLLER', 'SET_STARTUP', 'SET_DISTURBANCE', 'START_CLOSED_LOOP', 'SET_SETPOINT', 'MARK_DISTURBANCE'}


def encode(request_id, command, args=()):
    if command not in COMMANDS or any(not math.isfinite(float(x)) for x in args):
        raise ValueError('Comando ou argumentos inválidos.')
    return (f'{request_id} {command}' + ''.join(f' {float(x):.12g}' for x in args) + '\n').encode('ascii')


def parse_data(line):
    fields = line.strip().split(',')
    if len(fields) not in (9,12) or fields[0] != 'DATA':
        raise ValueError('Telemetria inválida.')
    values = list(map(float, fields[1:]))
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Telemetria não finita.')
    k, t, r, y, u, sat, raw, period = values[:8]
    if k < 0 or int(k) != k or sat not in (0, 1) or not 0 <= u <= 1:
        raise ValueError('Telemetria fora dos limites.')
    row=dict(k=int(k), t=t, r=r, y=y, u=u, sat=bool(sat), raw_sensor=int(raw), period=period)
    if len(values)==11:
        command,bias,startup=values[8:]
        if not 0<=command<=1 or not -1<=bias<=1 or startup not in (0,1):raise ValueError('Telemetria de atuação inválida.')
        row.update(u_controller=command,disturbance=bias,startup=bool(startup))
    return row
