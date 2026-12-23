"""First-order motor with measured static branches and a pulse-period sensor.

This is an approximation, not an independently validated physical plant. The
linear local model remains available for controller pole calculations.
"""
import math
import numpy as np


def simulate_samples(model, controller, reference, duration, limits, sensor=None,
                     characterization=None, phase=0., cancel=None, reference_changes=()):
    Ts = model['Ts']
    measured = speed = output = old_error = 0.
    rows = []
    count = 0
    startup=controller.get('startup',{}) if sensor else {}
    starting=bool(startup)
    last_edge = period = None
    position = float(phase)
    if not 0 <= position < 1:
        raise ValueError('Fase inicial do sensor deve estar em [0,1).')
    if sensor and (not math.isfinite(sensor['PPR']) or sensor['PPR'] <= 0):
        raise ValueError('PPR deve ser positivo para simular a medição.')
    curves = {}
    if characterization:
        for direction in ('up', 'down'):
            points = sorted((p['duty'], p['rpm']) for p in characterization['points']
                            if p['direction'] == direction)
            if len(points) < 2:
                raise ValueError('Caracterização incompleta para simular zona morta.')
            curves[direction] = tuple(zip(*points))
    # Substeps resolve pulse crossing independently of the control sampling rate.
    substeps = max(20, math.ceil(Ts / .001)) if sensor else 1
    dt = Ts / substeps
    physical=model.get('physical',{})
    tau = physical.get('tau',-Ts / math.log(model['a']))
    decay = math.exp(-dt / tau)
    for k in range(max(2, math.ceil(duration / Ts))):
        if cancel is not None and cancel.is_set(): raise InterruptedError('Simulação interrompida.')
        now = k * Ts
        if sensor:
            measured = (60 / (sensor['PPR'] * period)
                        if period and last_edge is not None
                        and now-last_edge < sensor.get('timeout', 1.) else 0.)
        else:
            measured = speed
        if starting and count>=2 and period:
            starting=False;output=startup['duty'];old_error=reference-measured
        if starting and now>startup['timeout']:
            raise ValueError('Sem pulsos suficientes durante a partida simulada.')
        active_reference=reference
        for at,value in reference_changes:
            if now>=at:active_reference=value
        error = active_reference-measured
        raw = output + controller['num'][0]*error + controller['num'][1]*old_error
        if starting:raw=startup['duty']
        applied = min(limits[1], max(limits[0], raw))
        rows.append({'k': k, 't': now, 'r': active_reference, 'y': measured,
                     'u': applied, 'sat': raw != applied, 'raw_sensor': count,
                     'period': period or 0., 'true_y': speed, 'startup':starting,
                     'u_controller':applied,'disturbance':0.})
        if not starting:output, old_error = applied, error
        if curves:
            up=float(np.interp(applied,*curves['up']))
            down=float(np.interp(applied,*curves['down']))
        else:
            up=down=max(0.,(model['b']*applied+model.get('offset',0.))/(1-model['a']))
        up=max(0.,up*physical.get('static_scale',1.)+physical.get('static_offset',0.)) if up>0 else 0.
        down=max(0.,down*physical.get('static_scale',1.)+physical.get('static_offset',0.)) if down>0 else 0.
        for j in range(substeps):
            moving=speed>10.
            if curves and ((not moving and applied<characterization['start_duty'])
                           or (moving and applied<characterization['sustain_duty'])):
                equilibrium=0.
            else:equilibrium=down if moving else up
            next_speed = max(0., equilibrium + (speed-equilibrium)*decay)
            if sensor:
                advance = (speed+next_speed)*.5*dt*sensor['PPR']/60.
                total = position+advance
                crossings = int(math.floor(total))
                for crossing in range(1, crossings+1):
                    fraction = (crossing-position)/advance
                    edge = round((now+j*dt+fraction*dt)*1e6)/1e6
                    elapsed = None if last_edge is None else edge-last_edge
                    if elapsed is not None and elapsed < 50e-6:
                        continue
                    # A first edge after timeout cannot measure the stopped interval.
                    period = elapsed if elapsed is not None and elapsed < sensor.get('timeout', 1.) else None
                    last_edge = edge
                    count += 1
                position = total-crossings
            speed = next_speed
    return rows
