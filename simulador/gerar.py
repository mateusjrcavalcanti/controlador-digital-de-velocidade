"""Gera a bancada virtual: firmware g2.c original e modelo do motor em um único HTML."""
import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'simulador'
OUTPUT = SOURCE / 'bancada-virtual-g2.html'
SESSION = ROOT / 'docs/results/20261223T154811_1bce0577/session.json'


def disc_asymmetry(samples, settled=1.):
    """Diferença relativa entre os dois intervalos de pulso de uma volta, em regime."""
    start = samples[0]['t'] + settled
    periods = {row['raw_sensor']: row['period'] for row in samples if row['t'] > start}
    even, odd = ([p for count, p in periods.items() if count % 2 == parity] for parity in (0, 1))
    even, odd = sum(even) / len(even), sum(odd) / len(odd)
    return abs(even - odd) / (even + odd)


def session_data(path):
    session = json.loads(Path(path).read_text(encoding='utf-8'))
    results, parameters = session['results'], session['parameters']
    if parameters['PPR'] != 2:
        raise ValueError('A bancada virtual representa um disco com 2 pulsos por volta.')
    curve, physical, controller = results['5'], results['11']['physical'], results['14']
    step = results['20']
    first = step['baseline_alignment']['start_k']
    rows = [row for row in step['samples'] if row['k'] >= first]

    def index(condition):
        return next(i for i, row in enumerate(rows) if condition(row['k']))

    def pack(samples):
        start = samples[0]['t']
        return [[round(row['t'] - start, 6), round(row['r'], 3), row['y'], row['u']] for row in samples]

    return {
        'curves': {direction: sorted([p['duty'], p['rpm']] for p in curve['points'] if p['direction'] == direction)
                   for direction in ('up', 'down')},
        'start': curve['start_duty'], 'sustain': curve['sustain_duty'],
        'tau': physical['tau'], 'scale': physical['static_scale'], 'off': physical['static_offset'],
        'asym': disc_asymmetry(results['19']['samples']),
        'num': controller['num'], 'ref': parameters['reference'], 'ref2': parameters['test_reference'],
        'req': parameters['requirements'],
        'r19': pack(results['19']['samples']), 'r20': pack(rows),
        'iSp': index(lambda k: k >= step['setpoint_alignment']['start_k']),
        'iD0': index(lambda k: k >= step['disturbance']['first_affected_k']),
        'iD1': index(lambda k: k > step['disturbance']['last_affected_k']),
        'm19': results['19']['metrics'], 'mSp': step['setpoint_metrics'],
        'mD': step['disturbance']['recovery_metrics'],
    }


def header(data):
    lines = [f'#define P_{name} {data[key]!r}' for name, key in
             (('TAU', 'tau'), ('SCALE', 'scale'), ('OFF', 'off'), ('START', 'start'), ('SUST', 'sustain'))]
    for name, direction in (('UP', 'up'), ('DN', 'down')):
        points = data['curves'][direction]
        lines.append(f'#define {name}_N {len(points)}')
        for suffix, column in (('D', 0), ('R', 1)):
            values = ','.join(repr(float(point[column])) for point in points)
            lines.append(f'static const double {name}_{suffix}[]={{{values}}};')
    return '\n'.join(lines) + '\n'


def compile_firmware(data):
    with TemporaryDirectory() as temporary:
        temporary = Path(temporary)
        (temporary / 'params.h').write_text(header(data), encoding='utf-8')
        target = temporary / 'bancada.wasm'
        subprocess.run([sys.executable, '-m', 'ziglang', 'cc', '--target=wasm32-wasi', '-mexec-model=reactor',
                        '-Os', '-s', '-std=gnu11', '-Ifirmware/include', f'-I{temporary}',
                        'firmware/src/g2.c', 'simulador/bancada.c', '-o', str(target)], cwd=ROOT, check=True)
        return target.read_bytes()


def build(session=SESSION, output=OUTPUT):
    data = session_data(session)
    page = (SOURCE / 'interface.html').read_text(encoding='utf-8')
    for marker, content in (('/*NUCLEO*/', (SOURCE / 'nucleo.js').read_text(encoding='utf-8')),
                            ('/*DADOS*/', json.dumps(data, separators=(',', ':'))),
                            ('/*WASM*/', base64.b64encode(compile_firmware(data)).decode())):
        if page.count(marker) != 1:
            raise ValueError(f'Marcador ausente ou repetido na interface: {marker}')
        page = page.replace(marker, content)
    Path(output).write_text(page, encoding='utf-8', newline='\n')
    return Path(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', default=SESSION, help='session.json com os ensaios da bancada')
    parser.add_argument('--output', default=OUTPUT)
    arguments = parser.parse_args()
    print(build(arguments.session, arguments.output))
