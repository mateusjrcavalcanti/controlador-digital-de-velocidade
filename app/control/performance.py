"""Keep completion, numerical predictions and measured acceptance separate."""
import math
from app.control.analysis import metrics
from app.control.measurement import align_closed_loop


def evaluate_requirements(measured, requirements):
    checks = {}
    for key in ('overshoot', 'Tacom', 'steady_error'):
        value = measured.get(key)
        magnitude = abs(value) if value is not None else None
        limit = requirements.get(key)
        passed = (magnitude is not None and limit is not None
                  and math.isfinite(magnitude) and magnitude <= limit)
        checks[key] = {'observed': value, 'limit': limit, 'passed': bool(passed)}
    return {'meets_requirements': all(v['passed'] for v in checks.values()), 'checks': checks}


def assessment_severity(assessment):
    return max(abs(check['observed'])/max(check['limit'], 1e-6)
               if check['observed'] is not None else 1e12
               for check in assessment['checks'].values())


def assess_real(context):
    result = context.results.get('19', {})
    reference = context.parameters.get('reference')
    if not result.get('samples') or reference is None or not context.parameters.get('requirements'):
        return {'meets_requirements': False, 'warning': 'Validação experimental de desempenho ausente.'}
    try:
        if result.get('alignment'):
            rows, alignment = result['samples'], result['alignment']
        else:
            rows, alignment = align_closed_loop(result['samples'], reference)
    except ValueError as exc:
        return {'meets_requirements': False, 'warning': str(exc)}
    measured = metrics(rows, reference)
    return {'metrics': measured, 'alignment': result.get('alignment', alignment),
            **evaluate_requirements(measured, context.parameters['requirements'])}


def final_issues(context):
    issues = []
    if context.mode != 'real' or any(context.steps.get(str(i)) != 'done' for i in range(1, 23)):
        issues.append('Conclua as 22 etapas da execução real.')
    model = context.results.get('11', {})
    if not model.get('accepted') or not model.get('validation_dynamic'):
        issues.append('Valide o modelo em uma sequência de degraus independente.')
    simulation = context.results.get('17', {})
    if not simulation.get('meets_requirements') or not simulation.get('sensor_model'):
        issues.append('A simulação com sensor deve atender aos requisitos.')
    real = assess_real(context)
    if context.results.get('19',{}).get('alignment',{}).get('method') != 'firmware_start_k':
        issues.append('Confirme o início da atuação com firmware 1.2.0 e repita o ensaio real.')
    if not real['meets_requirements']:
        issues.append('O ensaio real não comprova atendimento aos requisitos adotados.')
    test=context.results.get('20',{})
    if not test.get('setpoint_assessment',{}).get('meets_requirements'):
        issues.append('A mudança real de referência precisa atender aos requisitos.')
    if not test.get('disturbance_confirmed') or test.get('disturbance',{}).get('recovered') is not True:
        issues.append('Confirme a perturbação e a recuperação real da velocidade.')
    return issues
