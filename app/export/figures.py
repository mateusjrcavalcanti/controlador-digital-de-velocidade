from pathlib import Path
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from app.core.workflow import TITLES


def figure_title(ctx, name):
    stage = name.split('_')[0]
    title = TITLES[int(stage)-1] if stage.isdigit() and 0 < int(stage) <= len(TITLES) else f'Etapa {name}'
    return title if ctx.mode == 'real' else f'{title} ({ctx.mode})'


def export_figures(ctx, directory):
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    for name, result in ctx.results.items():
        rows = result.get('samples') if isinstance(result, dict) else None
        if not rows:
            if not isinstance(result, dict): continue
            if not any(key in result for key in ('points', 'poles', 'residuals')): continue
            fig = Figure(figsize=(8, 5)); FigureCanvasAgg(fig); ax = fig.subplots()
            if 'points' in result:
                for direction, label in [('up', 'Subida'), ('down', 'Descida')]:
                    points = [p for p in result['points'] if p['direction'] == direction]
                    ax.plot([p['duty']*100 for p in points], [p['rpm'] for p in points], 'o-', label=label)
                ax.set_xlabel('PWM [%]'); ax.set_ylabel('RPM'); ax.legend()
            elif 'residuals' in result:
                ax.plot(result['residuals']); ax.axhline(0, color='gray', linestyle='--')
                ax.set_xlabel('Amostra de validação'); ax.set_ylabel('Resíduo [RPM]')
            else:
                import numpy as np
                theta = np.linspace(0, 2*np.pi, 300)
                ax.plot(np.cos(theta), np.sin(theta), '--', label='Círculo unitário')
                if result['poles']: ax.scatter(*zip(*result['poles']), marker='x', label='Polos de malha fechada')
                if result.get('zeros'): ax.scatter(*zip(*result['zeros']), facecolors='none', edgecolors='red', label='Zeros de D(z)')
                ax.set_aspect('equal'); ax.set_xlabel('Real'); ax.set_ylabel('Imaginário'); ax.legend()
            ax.grid(alpha=.3); fig.suptitle(figure_title(ctx, name))
            fig.tight_layout(); fig.savefig(directory/f'{name}.png', dpi=150)
            continue
        fig = Figure(figsize=(10, 6)); FigureCanvasAgg(fig)
        ax, duty = fig.subplots(2, 1, sharex=True)
        t0 = rows[0]['t']; t = [s['t']-t0 for s in rows]
        ax.plot(t, [s['y'] for s in rows], label='y[k]')
        # Em malha aberta não há referência; r[k] fica em zero na telemetria.
        if any(s.get('r') for s in rows): ax.plot(t, [s['r'] for s in rows], '--', label='r[k]')
        if 'predicted' in rows[0]: ax.plot(t, [s['predicted'] for s in rows], label='Modelo')
        ax.set_ylabel('RPM'); ax.legend(); ax.grid()
        duty.plot(t, [s['u']*100 for s in rows], label='u[k]')
        if any(abs(s.get('disturbance', 0)) > 1e-5 for s in rows):
            duty.plot(t, [s.get('u_controller', s['u'])*100 for s in rows], '--', label='Saída do PI')
            affected = [s['t']-t0 for s in rows if abs(s.get('disturbance', 0)) > 1e-5]
            for axis in (ax, duty):
                axis.axvspan(affected[0], affected[-1], color='orange', alpha=.18,
                             label='Perturbação no PWM' if axis is ax else None)
            ax.legend()
        sat = [s for s in rows if s.get('sat')]
        if sat: duty.scatter([s['t']-t0 for s in sat], [s['u']*100 for s in sat], color='red', label='Saturação', s=8)
        duty.set_ylabel('PWM [%]'); duty.set_xlabel('t [s]'); duty.legend(); duty.grid()
        fig.suptitle(figure_title(ctx, name)); fig.tight_layout()
        fig.savefig(directory / f'{name}.png', dpi=150)
