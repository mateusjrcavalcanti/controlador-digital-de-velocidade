"""Numerical design uses duty in [0, 1], RPM and seconds throughout."""
import math
import numpy as np
import control as ct


def calibrate(counts, revolutions=5):
    values = np.asarray(counts, dtype=float) / revolutions
    if revolutions <= 0 or len(values) < 2 or not np.all(np.isfinite(values)) or min(values) <= 0:
        raise ValueError('São necessárias pelo menos duas contagens positivas.')
    if np.ptp(values) > max(1 / revolutions, .02 * np.mean(values)):
        raise ValueError('Contagens inconsistentes; repita a calibração.')
    return {'PPR': float(np.median(values)), 'counts': list(counts), 'revolutions': revolutions, 'spread': float(np.ptp(values))}


def rpm(ppr, period, age=0, timeout=1):
    if ppr <= 0 or period <= 0:
        raise ValueError('PPR e período devem ser positivos.')
    return 0. if age >= timeout else 60 / (ppr * period)


def identify(samples, Ts):
    u = np.array([s['u'] for s in samples])
    y = np.array([s['y'] for s in samples])
    t = np.array([s['t'] for s in samples])
    if len(y) < 40 or not np.all(np.isfinite([u, y, t])) or not np.allclose(np.diff(t), Ts, rtol=.02, atol=1e-6):
        raise ValueError('Aquisição insuficiente, não finita ou com lacunas em Ts.')
    # Reserve a second excitation cycle, not only a constant-speed tail.
    transitions = np.flatnonzero(np.abs(np.diff(u)) > .005) + 1
    validation_dynamic = len(transitions) >= 3
    split = int(transitions[1]) if validation_dynamic else int(len(y) * .7)
    if split < 20 or len(y)-split < 20:
        raise ValueError('Sequência curta para separar identificação e validação.')
    X = np.column_stack((y[:split-1], u[:split-1], np.ones(split-1)))
    if np.linalg.matrix_rank(X) < 3 or np.ptp(u[:split]) < .01:
        raise ValueError('Entrada sem excitação suficiente para identificação.')
    a, b, c = np.linalg.lstsq(X, y[1:split], rcond=None)[0]
    if not 0 < a < 1 or b <= 0:
        raise ValueError('Modelo de primeira ordem inadequado. Revise o ensaio / ordem do modelo.')
    predicted = [float(y[split-1])]
    for k in range(split-1, len(y)-1):
        predicted.append(float(a * predicted[-1] + b * u[k] + c))
    error = y[split:] - predicted[1:]
    fit = 100 * (1 - np.linalg.norm(error) / max(np.linalg.norm(y[split:] - np.mean(y[split:])), 1e-9))
    rmse = float(np.sqrt(np.mean(error**2)))
    return {'a': float(a), 'b': float(b), 'offset': float(c), 'Ts': Ts,
            'Gp': f'{b:.7g} / (z - {a:.7g})', 'tau': float(-Ts / np.log(a)),
            'gain': float(b / (1-a)), 'validation_start': split,
            'predicted': predicted[1:], 'residuals': error.tolist(), 'fit_percent': float(fit),
            'rmse': rmse, 'validation_dynamic': bool(validation_dynamic),
            'training_samples': split, 'validation_samples': len(y)-split,
            'input_range': [float(min(u[:split])), float(max(u[:split]))],
            'validation_excursion': float(np.ptp(y[split:])),
            'criterion': 'Segunda sequência de degraus reservada; FIT ≥ 70% e RMSE < 10% da excursão de validação.',
            'accepted': bool(validation_dynamic and fit >= 70 and
                             rmse < .1 * max(np.ptp(y[split:]), 1)),
            'warning': '' if validation_dynamic else 'Trecho reservado sem nova sequência de degraus; repita a identificação com validação dinâmica.'}


def design(model, requirements):
    a, b, Ts = model['a'], model['b'], model['Ts']
    overshoot, settling = requirements['overshoot'], requirements['Tacom']
    if not 0 <= overshoot < 100 or settling <= 4 * Ts:
        raise ValueError('Requisitos inválidos: Tacom deve superar 4 Ts; sobressinal em [0,100).')
    # Double real discrete pole: no nominal overshoot. Solve characteristic polynomial.
    # (z-a)(z-1) + b(q0*z+q1) = (z-p)^2.
    p = math.exp(-6 * Ts / settling)
    q0, q1 = (a + 1 - 2*p) / b, (p*p - a) / b
    plant = ct.tf([b], [1, -a], Ts)
    controller = ct.tf([q0, q1], [1, -1], Ts)
    poles = ct.poles(ct.feedback(plant * controller))
    if max(abs(poles)) >= 1:
        raise ValueError('Projeto instável.')
    return {'num': [q0, q1], 'den': [1., -1.], 'Ts': Ts,
            'poles': [[float(p.real), float(p.imag)] for p in poles],
            'zeros': [[float(z.real), float(z.imag)] for z in ct.zeros(controller)],
            'D': str(controller), 'method': 'PI discreto por alocação de dois polos reais',
            'equation': f'u[k] = u[k-1] + ({q0:.9g}) e[k] + ({q1:.9g}) e[k-1]',
            'stable': True}


def metrics(samples, target=None):
    if not samples:
        raise ValueError('Sem amostras para calcular métricas.')
    y = np.asarray([s['y'] for s in samples])
    t = np.asarray([s['t'] for s in samples]); t = t - t[0]
    target = float(samples[-1]['r'] if target is None else target)
    amplitude = abs(target - y[0])
    direction = 1 if target >= y[0] else -1
    excursion = direction * (y - target)
    peak = int(np.argmax(direction * y))
    outside = np.where(abs(y-target) > .02 * max(abs(target), 1))[0]
    settling = 0. if not len(outside) else (float(t[outside[-1]+1]) if outside[-1]+1 < len(t) else None)
    return {'overshoot': float(max(0, np.max(excursion)) / max(amplitude, 1) * 100),
            'Tp': float(t[peak]), 'Tacom': settling,
            'steady_error': float(target - np.mean(y[-max(1, len(y)//10):])),
            'saturation_percent': float(100 * np.mean([bool(s.get('sat')) for s in samples]))}


def simulate(model, controller, reference, duration, limits=(0., .8), *,
             sensor=None, characterization=None, phase=0., cancel=None, reference_changes=()):
    from app.control.simulation import simulate_samples
    rows = simulate_samples(model, controller, reference, duration, limits,
                            sensor, characterization, phase, cancel=cancel, reference_changes=reference_changes)
    result = {'samples': rows, 'metrics': metrics(rows)}
    if sensor:
        result.update(sensor_model={'method': 'pulse_period', **sensor, 'initial_phase': phase,
                                    'timer_resolution_us': 1, 'integration_substeps': max(20, math.ceil(model['Ts']/.001))},
                      plant_model='Curva estática medida e dinâmica de primeira ordem' if characterization else 'Modelo linear local com velocidade não negativa',
                      assumptions='Simulação aproximada: zona morta pelas curvas medidas, medição por período com retenção e timeout. Não substitui validação na bancada.')
    return result


VERIFICATION_PHASES = tuple(i/20 for i in range(20))
DESIGN_REVISION = 4


def simulate_cases(model, controller, reference, duration, limits, sensor, characterization, phases=None, cancel=None):
    phases = phases if phases is not None else controller.get('tuning', {}).get('verification_phases', (0., .5, .9))
    return [simulate(model, controller, reference, duration, limits, sensor=sensor,
                     characterization=characterization, phase=phase, cancel=cancel) for phase in phases]


def design_with_constraints(model, requirements, reference, limits, sensor, characterization, *, cancel=None, test_reference=None):
    from app.control.performance import evaluate_requirements, assessment_severity
    nominal = design(model, requirements)
    kp, ki = -nominal['num'][1], sum(nominal['num'])
    feedforwards=[]
    for direction in ('up','down'):
        points=sorted((p['rpm'],p['duty']) for p in characterization['points'] if p['direction']==direction)
        speeds,duties=zip(*points)
        feedforwards.append(float(np.interp((reference-model.get('physical',{}).get('static_offset',0.))/model.get('physical',{}).get('static_scale',1.),speeds,duties)))
    startup={'duty':max(characterization['start_duty'],min(feedforwards)), 'timeout':.5,
             'method':'PWM inicial pela curva medida até duas bordas; estados PI inicializados sem salto'}
    nominal['startup']=startup
    candidates = {}
    duration = max(6., 3*requirements['Tacom'])
    def check_cancel():
        if cancel is not None and cancel.is_set(): raise InterruptedError('Sintonia interrompida.')
    def evaluate(ps, ins, phases):
        check_cancel()
        q0, q1 = ps*kp+ins*ki, -ps*kp
        poles = np.roots([1., -model['a']-1+model['b']*q0, model['a']+model['b']*q1])
        if max(abs(poles)) >= 1: return None
        candidate = {'num':[q0,q1], 'den':[1.,-1.], 'Ts':model['Ts'], 'startup':startup}
        results=[]
        for phase in phases:
            check_cancel()
            result=simulate(model,candidate,reference,duration,limits,sensor=sensor,
                            characterization=characterization,phase=phase,cancel=cancel)
            assessment=evaluate_requirements(result['metrics'],requirements)
            if test_reference is not None:
                at=max(2.,3*requirements['Tacom'])
                warm=simulate(model,candidate,reference,at+max(2.,3*requirements['Tacom']),limits,
                              sensor=sensor,characterization=characterization,phase=phase,cancel=cancel,
                              reference_changes=((at,test_reference),))
                warm_assessment=evaluate_requirements(metrics([row for row in warm['samples'] if row['t']>=at],test_reference),requirements)
                assessment={'meets_requirements':assessment['meets_requirements'] and warm_assessment['meets_requirements'],
                            'checks':{**{'cold_'+k:v for k,v in assessment['checks'].items()},
                                      **{'setpoint_'+k:v for k,v in warm_assessment['checks'].items()}},
                            'cold':assessment,'setpoint':warm_assessment}
            results.append(assessment)
        score=max(assessment_severity(result) for result in results)
        return {'p_scale':ps,'i_scale':ins,'num':[q0,q1], 'poles':poles,
                'qualified':all(result['meets_requirements'] for result in results),
                'score':score,'assessments':results}
    def screen(ps,ins):
        key=(round(ps,6),round(ins,6))
        if min(key)<=0 or key in candidates:return
        result=evaluate(*key,(0.,.5,.9))
        if result is not None:candidates[key]=result
    for ps in (.15,.25,.4,.5,.6,.8,1.,1.2):
        for ins in (.1,.2,.3,.4,.5,.6,.8,1.):screen(ps,ins)
    if not candidates: raise ValueError('Nenhum candidato estável para o controlador.')
    rank=lambda item:(not item['qualified'],item['score'])
    seeds=sorted(candidates.values(),key=rank)[:3]
    for seed in seeds:
        for dp in (-.04,-.02,0.,.02,.04):
            for di in (-.04,-.02,0.,.02,.04):screen(seed['p_scale']+dp,seed['i_scale']+di)
    verified=[]
    for candidate in sorted(candidates.values(),key=rank)[:20]:
        result=evaluate(candidate['p_scale'],candidate['i_scale'],VERIFICATION_PHASES)
        verified.append(result)
        if result['qualified'] and result['score']<=.9:break
    selected=min(verified,key=rank)
    q0,q1=selected['num']
    controller=ct.tf(selected['num'],[1.,-1.],model['Ts'])
    nominal.update(num=selected['num'],D=str(controller),
                   poles=[[float(p.real),float(p.imag)] for p in selected['poles']],
                   zeros=[[float(z.real),float(z.imag)] for z in ct.zeros(controller)],
                   equation=f'u[k] = u[k-1] + ({q0:.9g}) e[k] + ({q1:.9g}) e[k-1]',
                   method='PI nominal por alocação de polos, com busca independente de Kp e Ki',
                   design_revision=DESIGN_REVISION,
                   tuning={'method':'Busca determinística de Kp/Ki, refinamento local e verificação de 20 fases',
                           'p_scale':selected['p_scale'],'i_scale':selected['i_scale'],'test_reference':test_reference,
                           'qualified':selected['qualified'],'worst_normalized_metric':selected['score'],
                           'verification_phases':list(VERIFICATION_PHASES),
                           'phase_assessments':selected['assessments'],
                           'candidates_evaluated':len(candidates),'candidates_verified':len(verified),
                           'trials':[{'p_scale':c['p_scale'],'i_scale':c['i_scale'],'qualified':c['qualified'],
                                      'score':c['score']} for c in candidates.values()]})
    return nominal
