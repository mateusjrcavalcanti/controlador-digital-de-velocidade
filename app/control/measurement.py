"""Align telemetry to the command application; preserve input rows unchanged."""
import math


def command_matches(row, command, value):
    if command == 'START_OPEN_LOOP':
        return math.isclose(row['u'], value, rel_tol=1e-5, abs_tol=1e-6)
    if command in ('START_CLOSED_LOOP', 'SET_SETPOINT'):
        return math.isclose(row['r'], value, rel_tol=1e-5, abs_tol=1e-4) and row['u'] > 0
    raise ValueError('Comando sem alinhamento de aquisição.')


def align_closed_loop(samples, reference):
    """Legacy firmware lacks start_k: estimate onset from reference and applied PWM."""
    index = next((i for i, row in enumerate(samples)
                  if command_matches(row, 'START_CLOSED_LOOP', reference)), None)
    if index is None:
        raise ValueError('Não há evidência de atuação na referência solicitada.')
    rows = samples[index:]
    return rows, {'method': 'reference_and_applied_pwm',
                  'discarded_prefix_samples': index,
                  'discarded_prefix_seconds': rows[0]['t'] - samples[0]['t'],
                  'start_k': rows[0]['k'], 'start_t': rows[0]['t'],
                  'estimated': True}
