"""Closed-loop step response of the identified Gp(z) with D(z), using python-control only."""
import argparse
import math
from pathlib import Path

import control as ct
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from app.core.persistence import RunStore

SESSION = Path(__file__).resolve().parents[2] / 'docs/results/20261223T154811_1bce0577/session.json'


def step_metrics(t, y):
    """Metrics of a unit step response: overshoot [%], peak time and 2% settling time [s]."""
    outside = np.flatnonzero(np.abs(y - 1) > .02)
    return {'overshoot': float(max(0, y.max() - 1) * 100), 'Tp': float(t[y.argmax()]),
            'Tacom': float(t[outside[-1] + 1]) if len(outside) else 0.}


def responses(model, num, duration=1.):
    """Return the unit step of output and actuation for the loop with plant b/(z - a)."""
    Ts = model['Ts']
    plant = ct.tf([model['b']], [1, -model['a']], Ts)
    controller = ct.tf(num, [1, -1], Ts)
    t = np.arange(0, duration, Ts)
    _, y = ct.step_response(ct.feedback(controller * plant), T=t)
    _, u = ct.step_response(ct.feedback(controller, plant), T=t)
    return t, np.squeeze(y), np.squeeze(u)


def compare_step(ctx, output):
    """Overlay the measured setpoint change (stage 20) on the linear response."""
    result = ctx.results['20']
    first, stop = result['setpoint_alignment']['start_k'], result['disturbance']['first_affected_k']
    before = [s for s in result['samples'] if s['k'] < first][-100:]
    rows = [s for s in result['samples'] if first <= s['k'] < stop]
    start, end = ctx.parameters['reference'], ctx.parameters['test_reference']
    model, step = ctx.results['11'], end - start
    real_t = np.array([s['t'] - rows[0]['t'] for s in rows])
    real_y = np.array([s['y'] for s in rows])
    t, y, u = responses(model, ctx.results['14']['num'], len(rows) * model['Ts'])
    t, y, u = t[:len(rows)], y[:len(rows)], u[:len(rows)]
    linear_y = start + step * y
    u0 = np.mean([s['u'] for s in before])

    fig = Figure(figsize=(10, 6)); FigureCanvasAgg(fig)
    speed, duty = fig.subplots(2, 1, sharex=True)
    speed.plot(real_t, real_y, label='Bancada: y[k]')
    speed.step(t, linear_y, where='post', label='Simulação linear')
    speed.plot(real_t, [s['r'] for s in rows], '--', label='r[k]')
    speed.set_ylabel('RPM'); speed.legend(loc='lower right'); speed.grid()
    duty.plot(real_t, [s['u'] * 100 for s in rows], label='Bancada: u[k]')
    duty.step(t, (u0 + step * u) * 100, where='post', label='Simulação linear')
    duty.set_ylabel('PWM [%]'); duty.set_xlabel('Tempo desde o degrau [s]')
    duty.legend(loc='lower right'); duty.grid()
    for panel in (speed, duty):
        panel.set_xlim(0, 1.)
    fig.suptitle('Mudança de referência: bancada × simulação linear'); fig.tight_layout()
    fig.savefig(output, dpi=150)
    return {'rmse_rpm': float(np.sqrt(np.mean((real_y - linear_y) ** 2))),
            'duration_s': float(real_t[-1])}


def export(session, output):
    ctx = RunStore().load(session)
    model, num = ctx.results['11'], ctx.results['14']['num']
    start, end = ctx.parameters['reference'], ctx.parameters['test_reference']
    limit = ctx.parameters['requirements']['overshoot']
    step = end - start
    t, y, u = responses(model, num)

    fig = Figure(figsize=(10, 6)); FigureCanvasAgg(fig)
    speed, duty = fig.subplots(2, 1, sharex=True)
    speed.step(t, start + step * y, where='post', label='y[k]')
    speed.step(t, np.full_like(t, end), '--', where='post', label='r[k]')
    speed.axhline(end + step * limit / 100, color='red', linestyle=':', label=f'Limite de sobressinal ({limit:g}%)')
    speed.set_ylabel('RPM'); speed.legend(loc='lower right'); speed.grid()
    duty.step(t, step * u * 100, where='post', label='Variação de u[k]')
    duty.set_ylabel('Variação do PWM [p.p.]'); duty.set_xlabel('t [s]'); duty.legend(); duty.grid()
    fig.suptitle('Simulação linear: Gp(z) identificado com D(z)'); fig.tight_layout()
    fig.savefig(output, dpi=150)
    comparison = compare_step(ctx, Path(output).with_name('linear_real.png'))

    # Same controller with the faster time constant fitted from the pulse intervals.
    a = math.exp(-model['Ts'] / model['physical']['tau'])
    faster = {'Ts': model['Ts'], 'a': a, 'b': model['gain'] * (1 - a)}
    return {'comparacao': comparison, 'linear': step_metrics(t, y), 'linear_tau_fisico': step_metrics(*responses(faster, num)[:2])}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', default=SESSION, type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = export(args.session, args.output or args.session.parent / 'figures/linear.png')
    for name, values in result.items():
        print(name, ' '.join(f'{key}={value:.4f}' for key, value in values.items()))
