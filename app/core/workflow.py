from dataclasses import dataclass

TITLES = [
    'Apresentação e interface elétrica', 'Firmware e conexão com o STM32',
    'Calibração do sensor / PPR', 'Como a RPM é medida',
    'Caracterização estática do motor', 'Análise da caracterização',
    'Definição do período de amostragem', 'Preparação do ensaio de identificação',
    'Ensaio em malha aberta', 'Dados experimentais', 'Identificação da planta',
    'Validação do modelo', 'Requisitos de desempenho', 'Projeto do controlador digital',
    'Análise do controlador', 'Equação a diferenças', 'Simulação em malha fechada',
    'Configuração do controlador no STM32', 'Experimento em malha fechada',
    'Mudança de setpoint e perturbação', 'Comparação real × simulado', 'Exportação']


# These are data dependencies, separate from the previous-screen prerequisite.
DATA_DEPENDENCIES = {
    1: (), 2: (), 3: (), 4: (3,), 5: (3,), 6: (5,), 7: (6,), 8: (5,6),
    9: (3,5,7,8), 10: (9,), 11: (7,9), 12: (9,11), 13: (7,11,12),
    14: (3,5,6,7,11,12,13), 15: (14,), 16: (5,14), 17: (5,6,11,13,14),
    18: (3,5,7,14,17), 19: (3,5,7,14,17), 20: (3,5,6,7,14,17),
    21: (17,19,20), 22: tuple(range(1,22)),
}
PARAMETER_OUTPUTS = {
    2: ('firmware','port'), 3: ('PPR','calibration'),
    5: ('duty_limits','Ts_preliminary'), 7: ('Ts',), 8: ('open_loop_plan',),
    13: ('requirements',), 17: ('reference',), 20: ('test_reference',),
}
# Local controls handle connection and calibration; pure calculations are rerun
# automatically when their input data changes, never by an unchanged-data button.
REPEAT_MODES = {2:'connection',3:'calibration',5:'edit',7:'edit',
                9:'capture',13:'edit',18:'configure',19:'capture',20:'edit',22:'export'}
REPEAT_LABELS = {5:'Refazer caracterização',7:'Revisar Ts',
                 9:'Repetir ensaio em malha aberta',13:'Revisar requisitos',
                 18:'Reenviar configuração',19:'Repetir ensaio em malha fechada',
                 20:'Repetir teste de referência e perturbação',22:'Gerar arquivos novamente'}
REPEAT_EFFECTS = {
    5:'Uma nova caracterização exige refazer a análise, a identificação e os ensaios dependentes.',
    7:'Alterar Ts exige novo ensaio de identificação, modelo, controlador e validação. O plano do degrau é preservado.',
    9:'Uma nova resposta ao degrau exige refazer o modelo, o controlador e a validação experimental.',
    13:'Alterar requisitos exige novo controlador, simulação e ensaios. A planta identificada é preservada.',
    18:'Reenvia os parâmetros à placa e atualiza a exportação. Os ensaios registrados são preservados.',
    19:'Atualiza a comparação e a exportação. O teste de referência e perturbação é preservado.',
    20:'Atualiza a comparação e a exportação. O ensaio anterior em malha fechada é preservado.',
    22:'Regenera os arquivos a partir dos dados salvos, inclusive em uma execução FINAL.',
}
RECOVERY_STEPS = {6:5,10:9,11:9,12:9,14:13,15:13,16:13,17:13,18:13,21:19}


@dataclass
class ExperimentStep:
    id: int
    title: str
    dependencies: tuple
    requires_hardware: bool = False
    requires_user_input: bool = False
    requires_physical_action: bool = False
    safe_to_repeat: bool = True
    result_title: str | None = 'RESULTADO DA ETAPA'
    data_dependencies: tuple = ()
    repeat_mode: str | None = None

    @property
    def auto_execute(self):
        return not self.requires_user_input


STEPS = [ExperimentStep(i,title,(i-1,) if i>1 else (),
                       i in (2,3,5,9,18,19,20), i in (3,5,7,13,20),
                       i in (3,5,20), i not in (3,5,9,19,20),
                       result_title={1:None,2:None,4:None,7:'PERÍODO ADOTADO',8:'PLANO DO ENSAIO',
                                     13:'REQUISITOS ADOTADOS',18:'CONFIGURAÇÃO ENVIADA',22:'ARQUIVOS EXPORTADOS'}.get(i,'RESULTADO DA ETAPA'),
                       data_dependencies=DATA_DEPENDENCIES[i],repeat_mode=REPEAT_MODES.get(i))
         for i,title in enumerate(TITLES,1)]


@dataclass(frozen=True)
class RepeatAction:
    label: str
    action: str
    description: str
    target: int | None = None


class Workflow:
    def __init__(self,context,service,store):
        self.ctx,self.service,self.store=context,service,store
        if not context.official and context.steps.get('9')=='done':
            old_model = context.results.get('11', {})
            old_simulation = context.results.get('17', {})
            obsolete=(context.metadata.get('analysis_revision',0)<2
                      or context.steps.get('11')=='done' and not old_model.get('validation_dynamic')
                      or context.steps.get('17')=='done' and not old_simulation.get('sensor_model'))
            if obsolete:
                self.invalidate(8)
                context.metadata['analysis_revision']=2
                context.event('Análise atualizada: refazer identificação com validação dinâmica e simulação do sensor; calibração e caracterização preservadas')
                store.save(context)

        if not context.official and context.steps.get('14')=='done' and context.results.get('14',{}).get('design_revision',1)<4:
            self.invalidate(14)
            context.event('Sintonia atualizada: recalcular controlador e validações com Kp/Ki independentes e 20 fases; identificação e requisitos preservados')
            store.save(context)

    def validate_dependencies(self,number):
        for dependency in STEPS[number-1].dependencies:
            if self.ctx.steps.get(str(dependency))!='done':
                raise ValueError(f'Conclua a etapa {dependency} antes de continuar.')

    @staticmethod
    def affected_steps(number):
        affected={number}
        while True:
            expanded=affected|{step.id for step in STEPS if affected.intersection(step.data_dependencies)}
            if expanded==affected: return affected
            affected=expanded

    def archive_result(self,number,parameters=None):
        from copy import deepcopy
        from datetime import datetime,timezone
        import uuid
        key=str(number)
        if key not in self.ctx.results: return
        revisions=self.ctx.metadata.setdefault('result_revisions',{})
        revision=revisions.setdefault(key,uuid.uuid4().hex)
        archived=self.ctx.metadata.setdefault('archived_result_revisions',[])
        if revision in archived: return
        snapshot=deepcopy(self.ctx.results[key])
        snapshot['parameters_snapshot']=deepcopy(self.ctx.parameters if parameters is None else parameters)
        snapshot['archived_at']=datetime.now(timezone.utc).isoformat()
        self.ctx.results[f'{number}_previous_{revision}']=snapshot
        archived.append(revision)

    def invalidate(self,number,parameters_snapshot=None):
        if self.ctx.official:
            raise ValueError('Execução FINAL é imutável. Inicie uma nova execução para repetir ensaios.')
        affected=self.affected_steps(number)
        for item in sorted(affected): self.archive_result(item,parameters_snapshot)
        for item in affected:
            if str(item) in self.ctx.steps: self.ctx.steps[str(item)]='stale'
            for parameter in PARAMETER_OUTPUTS.get(item,()): self.ctx.parameters.pop(parameter,None)
        hook=getattr(self.service,'on_invalidate',None)
        if hook: hook(affected)
        self.store.save(self.ctx)
        return affected

    def repeat_action(self,number,*,connected=False,configured=False):
        status=self.ctx.steps.get(str(number))
        mode=STEPS[number-1].repeat_mode
        if self.ctx.official:
            if number==22 and status=='done':
                return RepeatAction(REPEAT_LABELS[22],'export',REPEAT_EFFECTS[22])
            return None
        if number==21 and status=='done' and self.ctx.results.get('21',{}).get('meets_requirements') is False:
            return RepeatAction('Revisar modelo e sintonia','navigate','Os dados foram registrados, mas o desempenho real não atende aos requisitos.',13)
        if number in (17,18) and self.ctx.steps.get('17')=='done' and not self.ctx.results.get('17',{}).get('meets_requirements',False):
            return RepeatAction('Revisar requisitos','navigate','A simulação não atende aos requisitos adotados.',13)
        if status=='failed' and number in RECOVERY_STEPS and mode not in ('configure',):
            target=RECOVERY_STEPS[number]
            return RepeatAction('Rever '+('requisitos' if target==13 else 'dados da etapa '+str(target)),
                                'navigate','Corrija os dados de origem antes de recalcular esta etapa.',target)
        if mode in (None,'connection','calibration'): return None
        try: self.validate_dependencies(number)
        except ValueError: return None
        if mode in ('capture','configure') or number==20:
            if not connected:
                return RepeatAction('Reconectar STM32','navigate','Reconecte a placa para preparar esta operação.',2)
        if status not in ('done','failed'): return None
        if mode=='edit' and status!='done': return None  # The local primary action already retries it.
        if mode=='configure':
            if not self.ctx.results.get('17',{}).get('meets_requirements',False):
                return RepeatAction('Revisar requisitos','navigate','A configuração exige uma simulação que atenda aos requisitos.',13)
            if configured and status=='done': return None
        if mode in ('edit','capture','configure','export'):
            return RepeatAction(REPEAT_LABELS[number],mode,REPEAT_EFFECTS[number])
        return None

    def execute(self,number,inputs=None,repeat=False):
        import uuid
        self.validate_dependencies(number)
        key=str(number); inputs=inputs or {}
        from copy import deepcopy
        old_connection=deepcopy(self.ctx.results.get('2',{})) if number==2 else {}
        old_parameters=deepcopy(self.ctx.parameters) if number==2 else None
        if self.ctx.steps.get(key)=='done' and not repeat:
            return self.ctx.results.get(key,{})
        if self.ctx.official:
            if number==22 and repeat:
                result=self.service.execute(22,inputs)
                self.store.save(self.ctx)
                return result
            raise ValueError('Execução FINAL é imutável. Inicie uma nova execução.')
        if repeat and STEPS[number-1].repeat_mode is None:
            raise ValueError('Esta etapa é recalculada automaticamente quando seus dados de origem mudam.')
        validate=getattr(self.service,'validate_inputs',None)
        if validate: validate(number,inputs)
        matches=getattr(self.service,'adoption_matches',None)
        if repeat and self.ctx.steps.get(key)=='done' and matches and matches(number,inputs):
            return self.ctx.results[key]
        if repeat or key in self.ctx.results or self.ctx.steps.get(key) in ('stale','failed'):
            self.invalidate(number)
        self.ctx.steps[key]='running'; self.ctx.event(f'Início da etapa {number}'); self.store.save(self.ctx)
        try:
            result=self.service.execute(number,inputs)
            if number==2 and old_connection.get('version') and any(old_connection.get(field)!=result.get(field) for field in ('firmware','version','protocol')):
                self.invalidate(3,parameters_snapshot=old_parameters)
                self.ctx.event('Firmware alterado: calibração e resultados dependentes precisam ser revalidados')
            self.ctx.results[key]=result
            self.ctx.metadata.setdefault('result_revisions',{})[key]=uuid.uuid4().hex
            self.ctx.steps[key]='done'; self.ctx.event(f'Etapa {number} concluída')
        except Exception as exc:
            if STEPS[number-1].requires_hardware:
                try: self.service.stop()
                except Exception: pass
            self.ctx.steps[key]='failed'; self.ctx.event(f'Etapa {number}: {exc}')
            raise
        finally: self.store.save(self.ctx)
        return result
