import json
import math
import threading
import time
import numpy as np
from app.control.analysis import calibrate, identify, design_with_constraints, simulate_cases, metrics
from app.control.measurement import command_matches, align_closed_loop
from app.control.performance import evaluate_requirements, assess_real, assessment_severity
from app.core.workflow import TITLES


class ExperimentService:
    def __init__(self, ctx, device, store, callback=None):
        self.ctx, self.device, self.store = ctx, device, store
        self.callback = callback
        self.cancel = threading.Event()
        self.calibration_counts = []
        self.calibration_active = False
        self.calibration_started_at = 0.
        self.calibration_start_k = -1
        self._controller_configuration = None

    def require_connected(self):
        if not self.device.info or self.device.closed.is_set():
            raise ConnectionError('Reconecte o STM32 na etapa 2 antes de continuar.')

    def on_invalidate(self, affected):
        if affected.intersection((3,5,7,14,17)):
            self._controller_configuration=None
        if 3 in affected: self.calibration_active=False

    def performance_inputs(self, inputs):
        return {key:float(inputs.get(key,value)) for key,value in self.recommendations(13).items()}

    def validate_inputs(self, number, inputs):
        if number==3 and 'known_ppr' in inputs:
            value=inputs['known_ppr']
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<value<=100000:
                raise ValueError('PPR informado deve ser positivo e no máximo 100000.')
            self.require_connected()
        elif number==5:
            limit=float(inputs.get('duty_max',0))
            if not math.isfinite(limit) or not 0<limit<=1:
                raise ValueError('Informe o duty máximo conferido, maior que zero e no máximo 1.')
            self.require_connected()
        elif number==7:
            Ts=float(inputs.get('Ts',self.recommendations(7)['Ts']))
            if not math.isfinite(Ts) or not .001<=Ts<=1: raise ValueError('Ts deve estar entre 1 ms e 1 s.')
        elif number==13:
            adopted=self.performance_inputs(inputs)
            if (not all(math.isfinite(value) for value in adopted.values())
                    or not 0<=adopted['overshoot']<100 or adopted['Tacom']<=4*self.ctx.parameters['Ts']
                    or adopted['steady_error']<0):
                raise ValueError('Requisitos inválidos: Tacom deve superar 4 Ts; sobressinal em [0,100) e erro permanente não negativo.')
        elif number in (9,19,20):
            self.require_motion()
            if number in (19,20) and not self.ctx.results.get('17',{}).get('meets_requirements',False):
                raise ValueError('Revise os requisitos na etapa 13; a simulação ainda não atende ao desempenho adotado.')
            if number in (19,20) and not self.ctx.results.get('17',{}).get('sensor_model'):
                raise ValueError('Refaça a identificação e a simulação com medição por pulsos antes do ensaio real.')
            if number==20:
                target=float(inputs.get('setpoint',self.recommendations(20)['setpoint']))
                low,high=self.ctx.results['6']['rpm_range']
                if not math.isfinite(target) or not low<=target<=high:
                    raise ValueError('Setpoint fora da faixa operacional medida.')
            if number==20 and inputs.get('disturbance_mode')=='programmed' and not self.device.info.get('actuator_disturbance'):
                raise ValueError('Atualize o firmware para 1.3.0 para a perturbação programada.')
        elif number==18:
            self.require_connected()
            if number==18 and not self.ctx.results.get('17',{}).get('meets_requirements',False):
                raise ValueError('Revise os requisitos na etapa 13 antes de enviar o controlador.')
            if not self.ctx.results.get('17',{}).get('sensor_model'):
                raise ValueError('Refaça a simulação com medição por pulsos antes de configurar a placa.')

    def adoption_matches(self, number, inputs):
        if number==7 and 'Ts' in self.ctx.parameters:
            return round(float(inputs.get('Ts',0)),8)==round(self.ctx.parameters['Ts'],8)
        if number==13 and 'requirements' in self.ctx.parameters:
            values=self.performance_inputs(inputs)
            return all(round(value,5)==round(self.ctx.parameters['requirements'].get(key,float('inf')),5)
                       for key,value in values.items())
        return False

    def configuration_signature(self):
        p=self.ctx.parameters; controller=self.ctx.results.get('14',{})
        return (p.get('PPR'),p.get('Ts'),tuple(p.get('duty_limits',())),
                tuple(controller.get('num',())),tuple(controller.get('den',())),
                controller.get('startup',{}).get('duty'))

    def controller_configured(self):
        return (bool(self.device.info) and not self.device.closed.is_set()
                and self._controller_configuration is not None
                and self._controller_configuration==self.configuration_signature())

    def configure_controller(self):
        self.validate_inputs(18,{})
        p=self.ctx.parameters; d=self.device
        self._controller_configuration=None
        if self.ctx.results['14'].get('startup') and not d.info.get('startup_bumpless'):
            raise ValueError('Atualize o firmware para 1.3.1 para executar a partida inicializada.')
        commands=(('STOP',()),('SET_PPR',[p['PPR']]),('SET_SAMPLING',[p['Ts']]),
                  ('SET_LIMITS',p['duty_limits']),('CONFIG_CONTROLLER',[1,1,*self.ctx.results['14']['num'],-1]),
                  ('RESET_CONTROLLER',()))
        startup=self.ctx.results['14'].get('startup')
        if startup:commands+= (('SET_STARTUP',[startup['duty'],startup['timeout']]),)
        for command,args in commands:
            if self.cancel.is_set(): raise InterruptedError('Configuração interrompida.')
            d.request(command,args)
        self._controller_configuration=self.configuration_signature()
        return {'acknowledged':True,'Ts':p['Ts'],'coefficients':list(self.ctx.results['14']['num'])}

    def stop(self):
        self.cancel.set()
        self.calibration_active = False
        self.device.emergency_stop()

    def stop_output(self):
        try:
            self.device.request('STOP')
        except Exception:
            self.device.emergency_stop()

    def acquire(self, duration, label, start_condition=None):
        path = self.store.path(self.ctx) / 'logs' / 'telemetry.jsonl'
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as f:
            pulse_count = None
            last_pulse_t = None
            saw_pulse = False
            start_duty = self.ctx.results.get('5', {}).get('start_duty')
            def on_row(row):
                nonlocal pulse_count, last_pulse_t, saw_pulse
                f.write(json.dumps({'stage': label, **row})+'\n'); f.flush()
                if self.callback: self.callback(row)
                # Characterization deliberately visits the dead zone. Identification
                # instead uses duties already observed to rotate the motor.
                if label == 'open_loop' and start_duty is not None and row['u'] >= start_duty:
                    count = row['raw_sensor']
                    if pulse_count is None:
                        pulse_count, last_pulse_t = count, row['t']
                    elif count != pulse_count:
                        pulse_count, last_pulse_t, saw_pulse = count, row['t'], True
                    if row['t'] - last_pulse_t >= (1. if saw_pulse else 2.):
                        raise ValueError('Sem novos pulsos do sensor com PWM aplicado na faixa de rotação medida. '
                                         'Ensaio interrompido; confira motor, alimentação e sinal do sensor antes de repetir.')
            def start(row):
                if start_condition(row): return True
                f.write(json.dumps({'stage': label, 'pre_command': True, **row})+'\n'); f.flush()
                return False
            return self.device.collect(duration, self.cancel, on_row, start_condition=start) if start_condition else self.device.collect(duration, self.cancel, on_row)

    def acquire_command(self, command, value, duration, label, *, keep_prefix=False, notice=None, arguments=None):
        response = self.device.request(command, arguments if arguments is not None else [value])
        if notice and self.callback: self.callback({'notice': notice})
        start_k = response.get('start_k')
        alignment = {'method': 'firmware_start_k' if start_k is not None else 'reference_and_applied_pwm',
                     'estimated': start_k is None, 'discarded_prefix_samples': 0,
                     'prefix_retained':keep_prefix}
        prefix = []
        first_received = None
        def start(row):
            nonlocal first_received
            if first_received is None: first_received = row['t']
            matches = row['k'] >= start_k if start_k is not None else command_matches(row, command, value)
            if not matches:
                alignment['discarded_prefix_samples'] += 1
                if keep_prefix: prefix.append(row)
                return False
            alignment.update(start_k=row['k'], start_t=row['t'],
                             discarded_prefix_seconds=row['t']-first_received)
            return True
        rows = self.acquire(duration, label, start)
        return prefix+rows, alignment

    def require_motion(self):
        if self.cancel.is_set():
            raise InterruptedError('Operação interrompida. Inicie o ensaio novamente para repetir.')
        if self.ctx.official:
            raise ValueError('Execução FINAL é imutável. Inicie uma nova execução.')
        self.require_connected()
        p=self.ctx.parameters; limits=p.get('duty_limits',())
        if (not math.isfinite(p.get('PPR',0)) or p.get('PPR',0)<=0
                or len(limits)!=2 or not all(math.isfinite(v) for v in limits)
                or not 0<=limits[0]<limits[1]<=1):
            raise ValueError('Conclua a calibração e defina os limites de duty antes do ensaio.')

    def prepare_motion(self):
        self.require_motion()
        self.device.arm(self.cancel)

    def open_loop(self, duty, duration, label):
        self.prepare_motion()
        self.device.clear_samples()
        try:
            return self.acquire_command('START_OPEN_LOOP', duty, duration, label)[0]
        finally:
            self.stop_output()

    def begin_calibration(self, new_attempt=False):
        self.calibration_active=False
        if new_attempt:
            self.calibration_counts=[]
            self.ctx.parameters.pop('PPR',None)
            self.ctx.parameters.pop('calibration',None)
        if len(self.calibration_counts)>=3:
            raise ValueError('As três repetições já foram concluídas. Reinicie para um novo teste.')
        try:
            for command in ('STOP','RESET_COUNTER','START_SENSOR_CAL'):
                if self.cancel.is_set(): raise InterruptedError('Calibração interrompida.')
                self.device.request(command)
            if self.cancel.is_set(): raise InterruptedError('Calibração interrompida.')
            sample=self.device.latest_sample
            self.calibration_start_k=sample['k'] if sample else -1
            self.calibration_started_at=time.monotonic()
            self.calibration_active=True
        except Exception:
            self.calibration_active=False
            raise
        return list(self.calibration_counts)

    def calibration_round(self):
        if self.cancel.is_set(): raise InterruptedError('Calibração interrompida.')
        if not self.calibration_active:
            raise ValueError('A contagem não está ativa. Reinicie a calibração.')
        self.calibration_active=False
        response=self.device.request('STOP_SENSOR_CAL')
        count=response.get('count')
        if isinstance(count,bool) or not isinstance(count,int) or count<0:
            raise ValueError('Contagem inválida recebida do STM32. Reinicie a calibração.')
        self.calibration_counts.append(count)
        self.ctx.event(f'Calibração: repetição {len(self.calibration_counts)}/3, {count} pulsos em 5 voltas')
        if count==0:
            raise ValueError('Nenhum pulso detectado. Verifique o sensor e as conexões e reinicie o teste.')
        if len(self.calibration_counts)>=2:
            calibrate(self.calibration_counts,5)
        if len(self.calibration_counts)<3:
            self.begin_calibration()
        return list(self.calibration_counts)

    def adopt_calibration(self, identifier):
        record=self.store.calibrations.load(identifier,self.ctx)
        self.calibration_active=False
        for command,args in (('STOP',()),('SET_PPR',[record['result']['PPR']])):
            if self.cancel.is_set(): raise InterruptedError('Adoção da calibração interrompida.')
            self.device.request(command,args)
        if self.cancel.is_set(): raise InterruptedError('Adoção da calibração interrompida.')
        result=dict(record['result'])
        result.update(origin='reused',calibration_id=record['id'],source_run_id=record['source_run_id'],calibrated_at=record['calibrated_at'])
        self.calibration_counts=[]
        self.ctx.parameters['PPR']=result['PPR']
        self.ctx.parameters['calibration']={key:result[key] for key in ('origin','calibration_id','source_run_id','calibrated_at')}
        self.ctx.event(f"PPR {result['PPR']:g} adotado da calibração {record['id']} para o mesmo conjunto motor/sensor")
        return result

    def adopt_known_ppr(self, value):
        from datetime import datetime,timezone
        self.validate_inputs(3,{'known_ppr':value})
        if self.ctx.official: raise ValueError('Execução FINAL é imutável.')
        self.calibration_active=False
        for command,args in (('STOP',()),('SET_PPR',[value])):
            if self.cancel.is_set(): raise InterruptedError('Adoção do PPR interrompida.')
            self.device.request(command,args)
        if self.cancel.is_set(): raise InterruptedError('Adoção do PPR interrompida.')
        self.calibration_counts=[]
        provenance={'origin':'user_supplied','adopted_at':datetime.now(timezone.utc).isoformat(),
                    'source_run_id':self.ctx.run_id}
        result={'PPR':float(value),'counts':[],'revolutions':None,'spread':None,**provenance}
        self.ctx.parameters.update(PPR=float(value),calibration=provenance)
        self.ctx.event(f'PPR {value:g} informado pelo usuário e confirmado pelo STM32; sem nova aferição de voltas')
        return result

    def recommendations(self, number):
        r, p = self.ctx.results, self.ctx.parameters
        if number == 7:
            tau = r['6']['tau_preliminary']
            return {'Ts': max(.002, min(.05, tau/15))}
        if number == 13:
            model = r['11']
            return {'overshoot': 5., 'Tacom': max(12*model['Ts'], 4*model['tau']), 'steady_error': 2.}
        if number==20:
            return {'setpoint':r['6']['rpm_range'][1]}
        return {}

    def execute(self, number, inputs):
        if self.cancel.is_set():
            raise InterruptedError('Operação interrompida.')
        r, p, d = self.ctx.results, self.ctx.parameters, self.device
        if number == 1:
            return {'title': TITLES[0], 'sensor_divider_V': 5*7.5/(4.7+7.5), 'logic': 'Dupla inversão preserva o PWM; GND comum obrigatório.'}
        if number == 2:
            self.calibration_active=False; self._controller_configuration=None
            try:
                info = d.connect(inputs.get('port'))
            except ConnectionError:
                from app.hardware.dfu import detect_dfu
                if detect_dfu():
                    raise ConnectionError('STM32 detectado em modo DFU. Selecione Atualizar firmware por USB para instalar o binário validado.') from None
                raise
            if p.get('PPR') and self.ctx.steps.get('3')=='done':
                d.request('STOP'); d.request('SET_PPR',[p['PPR']])
            p['firmware'] = info
            p['port'] = d.connected_port
            return info
        if number == 3:
            if 'known_ppr' in inputs:return self.adopt_known_ppr(inputs['known_ppr'])
            if inputs.get('calibration_id'):
                return self.adopt_calibration(inputs['calibration_id'])
            if self.calibration_active or len(self.calibration_counts)!=3:
                raise ValueError('Conclua as três repetições antes de aceitar o PPR.')
            result = calibrate(self.calibration_counts, 5)
            d.request('SET_PPR', [result['PPR']])
            record=self.store.calibrations.save(self.ctx,result)
            result.update(origin='measured',calibration_id=record['id'],source_run_id=record['source_run_id'],calibrated_at=record['calibrated_at'])
            p['PPR']=result['PPR']; p['calibration']={key:result[key] for key in ('origin','calibration_id','source_run_id','calibrated_at')}
            return result
        if number == 4:
            return {'PPR':p['PPR'],'formula':'RPM = 60 / (PPR · Δt)',
                    'explanation':'A conferência ao vivo está integrada à calibração. Esta etapa explica a medição, sem aquisição ou novo giro obrigatório.'}
        if number == 5:
            limit = float(inputs.get('duty_max', 0))
            if not math.isfinite(limit) or not 0 < limit <= 1:
                raise ValueError('Defina o limite de duty verificado, maior que zero e no máximo 1.')
            p['duty_limits'] = [0., limit]; p['Ts_preliminary'] = .02
            self._controller_configuration=None
            d.request('STOP'); d.request('SET_PPR',[p['PPR']])
            d.request('SET_LIMITS', p['duty_limits']); d.request('SET_SAMPLING', [.02])
            rows, points = [], []
            self.prepare_motion(); d.clear_samples()
            try:
                for direction, levels in [('up', np.linspace(0, limit, 9)), ('down', np.linspace(limit, 0, 9))]:
                    for duty in levels:
                        if self.cancel.is_set(): raise InterruptedError('Caracterização interrompida.')
                        part, _ = self.acquire_command('START_OPEN_LOOP', float(duty), 2., 'characterization')
                        stabilized = False
                        for attempt in range(5):
                            ys = np.asarray([s['y'] for s in part[-40:]])
                            scale = max(10., abs(float(np.mean(ys))))
                            stabilized = bool(abs(np.mean(ys[:20])-np.mean(ys[20:])) < .02*scale)
                            if stabilized or attempt == 4: break
                            part.extend(self.acquire(2., 'characterization'))
                        if not stabilized:
                            raise ValueError('Rotação não estabilizou em 10 s; revise a duração do ensaio e a bancada.')
                        rows.extend(part)
                        points.append({'direction': direction, 'duty': float(duty), 'rpm': float(np.mean([s['y'] for s in part[-20:]])), 'stabilized': stabilized})
            finally:
                self.stop_output()
            moving_up = [s for s in points if s['direction']=='up' and s['rpm'] > 10]
            moving_down = [s for s in points if s['direction']=='down' and s['rpm'] > 10]
            if not moving_up: raise ValueError('Motor não partiu na faixa de duty definida; verifique a bancada.')
            return {'samples': rows, 'points': points, 'start_duty': moving_up[0]['duty'],
                    'sustain_duty': min((s['duty'] for s in moving_down), default=0.), 'rpm_max': max(s['rpm'] for s in points),'duty_limits':list(p['duty_limits'])}
        if number == 6:
            char = r['5']; maximum = char['rpm_max']
            # Estimate 63% rise time from first moving characterization plateau.
            moving = next(pt for pt in char['points'] if pt['rpm'] > 10 and pt['direction']=='up')
            segment = [s for s in char['samples'] if abs(s['u']-moving['duty']) < 1e-8]
            segment = segment[:max(2, int(2/p['Ts_preliminary']))]
            crossing = next((s for s in segment if s['y'] >= .632*moving['rpm']), segment[-1])
            tau = max(.02, crossing['t']-segment[0]['t'])
            return {'rpm_range': [maximum*.25, maximum*.8], 'tau_preliminary': tau,
                    'justification': 'Faixa central da rotação observada reserva margem para atuação; verificar linearidade pelos pontos medidos.',
                    'dead_zone': [0, char['start_duty']], 'points': char['points']}
        if number == 7:
            Ts = float(inputs.get('Ts', self.recommendations(7)['Ts']))
            if not .001 <= Ts <= 1: raise ValueError('Ts deve estar entre 1 ms e 1 s; confirme a capacidade do firmware.')
            p['Ts'] = Ts; self._controller_configuration=None
            return {'Ts_adopted': Ts, 'candidates': [Ts/2, Ts, Ts*2],
                    'justification': 'Recomendação tau/15, com limites de 2–50 ms. Captura temporal permite medida independente da janela Ts; validar resolução e jitter reais.'}
        if number == 8:
            low = max(p['duty_limits'][1]*.35, r['5']['start_duty'])
            high = min(p['duty_limits'][1], max(p['duty_limits'][1]*.7, low+p['duty_limits'][1]*.2))
            if high-low < .01: raise ValueError('Faixa insuficiente acima do duty de partida para identificar a planta.')
            p['open_loop_plan'] = {'initial': low, 'final': high, 'duration': max(4., 12*r['6']['tau_preliminary']),
                                   'sequence': [low, high, low, high], 'validation': 'Segundo ciclo reservado para validação dinâmica'}
            return p['open_loop_plan']
        if number == 9:
            plan = p['open_loop_plan']; self.require_motion(); rows = []
            self._controller_configuration=None
            d.request('STOP'); d.request('SET_PPR',[p['PPR']]); d.request('SET_SAMPLING',[p['Ts']]); d.request('SET_LIMITS',p['duty_limits'])
            self.prepare_motion(); d.clear_samples()
            try:
                alignments = []
                sequence = plan.get('sequence', [plan['initial'], plan['final'], plan['initial'], plan['final']])
                for index, level in enumerate(sequence):
                    part, alignment = self.acquire_command('START_OPEN_LOOP', level, plan['duration'], 'open_loop', keep_prefix=index>0)
                    rows.extend(part); alignments.append(alignment)
            finally: self.stop_output()
            return {'samples': rows, 'segments': alignments}
        if number == 10:
            rows = r['9']['samples']; ys = np.array([s['y'] for s in rows])
            return {'samples': rows, 'initial': float(np.mean(ys[:10])), 'final': float(np.mean(ys[-10:])),
                    'noise_std_tail': float(np.std(ys[-20:])), 'count': len(rows)}
        if number == 11:
            model=identify(r['9']['samples'],p['Ts'])
            if d.info.get('clock')=='tim2_us':
                from app.control.physical import fit_physical_dynamics
                self.ctx.metadata['analysis_revision']=3
                model['physical']=fit_physical_dynamics(r['9']['samples'],p['Ts'],p['PPR'],r['5'],model['validation_start'])
                model['accepted']=model['accepted'] and model['physical']['accepted']
            return model
        if number == 12:
            model = r['11']
            if not model['accepted']: raise ValueError(model.get('warning') or 'Modelo reprovado na validação dinâmica; repita a etapa 9 ou revise a modelagem.')
            rows = r['9']['samples'][model['validation_start']:]
            return {'accepted': True, 'rmse': model['rmse'], 'fit_percent': model['fit_percent'],
                    'samples': [dict(s, predicted=y) for s,y in zip(rows, model['predicted'])],
                    'validation_dynamic': model['validation_dynamic'], 'physical':model.get('physical'), 'criterion': model['criterion']}
        if number == 13:
            adopted = {key: float(inputs.get(key, value)) for key, value in self.recommendations(13).items()}
            if not 0 <= adopted['overshoot'] < 100 or adopted['Tacom'] <= 4*p['Ts'] or adopted['steady_error'] < 0:
                raise ValueError('Requisitos de desempenho inválidos.')
            p['requirements'] = adopted
            return {'adopted': adopted, 'justification': 'Resposta conservadora em relação à constante de tempo medida; valores propostos pelo aplicativo, sujeitos à simulação.'}
        if number == 14:
            return design_with_constraints(r['11'], p['requirements'], r['6']['rpm_range'][1]*.6,
                                           p['duty_limits'], {'PPR':p['PPR'], 'timeout':1.}, r['5'], cancel=self.cancel, test_reference=r['6']['rpm_range'][1])
        if number == 15:
            controller = r['14']
            return {'poles': controller['poles'], 'zeros': controller['zeros'], 'stable': controller['stable'],
                    'warning': 'Estabilidade linear não garante desempenho com saturação. A etapa 17 verifica limites.'}
        if number == 16:
            c = r['14']
            return {'equation': c['equation'], 'num': c['num'], 'den': c['den'], 'states': ['u[k-1]', 'e[k-1]'],
                    'limits': p['duty_limits'], 'saturation': 'u saturado armazenado no estado; mesma regra no firmware.'}
        if number == 17:
            target = r['6']['rpm_range'][1]*.6; p['reference'] = target
            cases = simulate_cases(r['11'], r['14'], target, max(6., 3*p['requirements']['Tacom']),
                                   p['duty_limits'], {'PPR':p['PPR'], 'timeout':1.}, r['5'], cancel=self.cancel)
            assessments = [evaluate_requirements(case['metrics'], p['requirements']) for case in cases]
            worst = max(range(len(cases)), key=lambda i: assessment_severity(assessments[i]))
            result = cases[worst]
            result.update(evaluate_requirements(result['metrics'], p['requirements']))
            result['meets_requirements'] = all(a['meets_requirements'] for a in assessments) and r['14'].get('tuning',{}).get('qualified',True)
            result['setpoint_phase_assessments']=r['14'].get('tuning',{}).get('phase_assessments',[])
            result['phase_assessments'] = [{'phase': case['sensor_model']['initial_phase'], **assessment} for case, assessment in zip(cases, assessments)]
            if not result['meets_requirements']:
                result['warning'] = 'Nenhum atendimento comprovado em todas as fases do sensor. Revise requisitos, modelo ou sintonia antes de enviar à placa.'
            return result
        if number == 18:
            return self.configure_controller()
        if number == 19:
            self.require_motion()
            if not self.controller_configured(): self.configure_controller()
            self.prepare_motion(); d.clear_samples()
            try:
                rows, alignment = self.acquire_command('START_CLOSED_LOOP', p['reference'],
                                                       max(6., 3*p['requirements']['Tacom']), 'closed_loop')
            finally: self.stop_output()
            measured = metrics(rows, p['reference'])
            return {'samples': rows, 'alignment':alignment, 'metrics': measured,
                    **evaluate_requirements(measured, p['requirements'])}
        if number == 20:
            self.require_motion()
            target=float(inputs.get('setpoint',self.recommendations(20)['setpoint']))
            mode=inputs.get('disturbance_mode','programmed' if d.info.get('actuator_disturbance') else 'manual')
            if mode not in ('programmed','manual'): raise ValueError('Tipo de perturbação inválido.')
            p['test_reference']=target
            if not self.controller_configured():self.configure_controller()
            self.prepare_motion();d.clear_samples()
            try:
                rows,baseline_alignment=self.acquire_command('START_CLOSED_LOOP',p['reference'],max(2.,p['requirements']['Tacom']),'setpoint_baseline')
                part,change_alignment=self.acquire_command('SET_SETPOINT',target,max(2.,3*p['requirements']['Tacom']),'setpoint_change',keep_prefix=True)
                rows.extend(part)
                transition=[row for row in part if row['k']>=change_alignment['start_k']]
                setpoint_measured=metrics(transition,target)
                if mode=='programmed':
                    if self.callback:self.callback({'progress':'Perturbação real programada: redução de 5 pontos percentuais no PWM por 1 segundo.'})
                    recovery,disturbance_alignment=self.acquire_command('SET_DISTURBANCE',-.05,max(6.,3*p['requirements']['Tacom']),
                            'programmed_disturbance',keep_prefix=True,arguments=[-.05,1.])
                    rows.extend(recovery)
                    affected=[row for row in recovery if abs(row.get('disturbance',0))>1e-5]
                    if not affected:raise ValueError('A placa não registrou a perturbação programada na telemetria.')
                    end_k=affected[-1]['k']
                    after=[row for row in recovery if row['k']>end_k]
                    # Release is a disturbance response at constant reference.
                    # A step-normalized overshoot is undefined when the initial
                    # error is almost zero; report deviation from reference instead.
                    recovery_measured={}
                    if after:
                        response_metrics=metrics(after,target)
                        recovery_measured={key:response_metrics[key] for key in ('Tacom','steady_error','saturation_percent')}
                        peak_deviation=max(abs(row['y']-target) for row in after)
                        recovery_measured.update(peak_deviation_RPM=peak_deviation,
                                                 peak_deviation_percent=100*peak_deviation/max(abs(target),1.))
                    recovered=(recovery_measured.get('Tacom') is not None and after[-1]['t']-after[0]['t']-recovery_measured['Tacom']>=.5)
                    disturbance={'type':'programmed_actuator_bias','requested_delta':-.05,'duration':1.,
                                 'alignment':disturbance_alignment,'first_affected_k':affected[0]['k'],
                                 'last_affected_k':end_k,'confirmation':'firmware_ack_and_applied_pwm_telemetry',
                                 'recovery_metrics':recovery_measured,'recovered':recovered}
                else:
                    if self.callback:self.callback({'notice':'Aplique a perturbação prevista para a bancada e confirme durante a aquisição.'})
                    rows.extend(self.acquire(max(8.,3*p['requirements']['Tacom']),'disturbance'))
                    if not getattr(self,'disturbance_marked',False):raise ValueError('Perturbação não confirmada durante a aquisição; repita esta etapa.')
                    disturbance={'type':'external_manual','confirmation':'operator_marker','recovered':None}
            finally:self.stop_output()
            return {'samples':rows,'setpoint':target,'disturbance_mode':mode,'disturbance_confirmed':True,
                    'disturbance':disturbance,'setpoint_metrics':setpoint_measured,
                    'setpoint_assessment':evaluate_requirements(setpoint_measured,p['requirements']),
                    'baseline_alignment':baseline_alignment,'setpoint_alignment':change_alignment}
        if number == 21:
            real = r['19']; simulated = r['17']
            if real.get('alignment'):
                rows, alignment = real['samples'], real['alignment']
            else:
                rows, alignment = align_closed_loop(real['samples'], p['reference'])
            times = np.asarray([s['t']-rows[0]['t'] for s in rows])
            sim_times = np.asarray([s['t'] for s in simulated['samples']])
            overlap = (times >= sim_times[0]) & (times <= sim_times[-1])
            expected = np.interp(times[overlap], sim_times, [s['y'] for s in simulated['samples']])
            comparison_rows = [s for s, included in zip(rows, overlap) if included]
            if not comparison_rows: raise ValueError('Não há intervalo temporal comum para comparação.')
            assessment = assess_real(self.ctx)
            return {'real': assessment['metrics'], 'simulated': simulated['metrics'],
                    'meets_requirements':assessment['meets_requirements'], 'checks':assessment['checks'],
                    'alignment': alignment, 'overlap_seconds':float(times[overlap][-1]-times[overlap][0]),
                    'rmse': float(np.sqrt(np.mean((np.asarray([s['y'] for s in comparison_rows])-expected)**2))),
                    'discussion': 'Comparação alinhada ao início da atuação, somente no intervalo temporal comum. Etapa concluída não significa requisitos atendidos.',
                    'samples': [dict(s, predicted=float(y)) for s,y in zip(comparison_rows, expected)]}
        if number == 22:
            from app.export.figures import export_figures
            self.store.path(self.ctx).mkdir(parents=True,exist_ok=True)
            export_figures(self.ctx, self.store.path(self.ctx) / 'figures')
            from app.export.markdown import export_markdown
            export_markdown(self.ctx,self.store.path(self.ctx)/'experiment.md')
            return {'directory': str(self.store.path(self.ctx).resolve()), 'mode': self.ctx.mode}
        raise ValueError('Etapa inválida.')

    def mark_disturbance(self):
        self.device.request('MARK_DISTURBANCE')
        self.ctx.event('Perturbação física confirmada durante aquisição')
        self.disturbance_marked = True
