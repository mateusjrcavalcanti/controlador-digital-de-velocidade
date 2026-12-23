import json
import time
from pathlib import Path
from PySide6.QtCore import QThread, Signal, QTimer, Qt, QSize
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QStackedWidget, QListWidget, QScrollArea, QFormLayout, QCheckBox,
    QFileDialog, QComboBox, QToolButton, QSplitter, QTabWidget, QFrame, QProgressBar, QSizePolicy)
from app.core.experiment_context import ExperimentContext
from app.core.workflow import Workflow, STEPS, TITLES
from app.core.service import ExperimentService
from app.control.performance import final_issues, assess_real
from app.core.persistence import RunStore
from app.ui.blocks import TextBlock, ParameterBlock, LivePlotBlock, PolePlotBlock, CharacterizationPlotBlock, ResultBlock
from app.ui.content import CONTENT, CIRCUITS
from app.ui.theme import set_tone
from app.ui.calibration import CalibrationPanel
from app.hardware.ports import available_ports
from app.hardware.serial_client import SerialDevice

ROOT = Path(__file__).resolve().parents[2]


class Worker(QThread):
    result = Signal(object)
    error = Signal(str)
    telemetry = Signal(dict)

    def __init__(self, fn):
        super().__init__(); self.fn = fn

    def run(self):
        try: self.result.emit(self.fn())
        except Exception as exc: self.error.emit(f'{type(exc).__name__}: {exc}')


class MainWindow(QMainWindow):
    def __init__(self, session=None, root='experiments', port=None):
        super().__init__(); self.device = SerialDevice(); self.store = RunStore(root)
        self.ctx = self.store.load(session) if session else ExperimentContext()
        self.service = ExperimentService(self.ctx, self.device, self.store)
        self.workflow = Workflow(self.ctx, self.service, self.store)
        self.busy = False; self.worker = None; self.workers = []; self.live = []; self.index = 0
        self.port_name = port; self.last_plot = 0
        self.calibration_phase='idle'; self._calibration_pulse_k=-1; self.calibration_completed_at=0.; self.saved_calibration=None; self.editing_step=None
        self.setWindowTitle('Digital Control Lab G2')
        self.resize(1280, 880); self.setMinimumSize(980, 680)
        central = QWidget(); central.setObjectName('Workspace'); self.setCentralWidget(central)
        main = QVBoxLayout(central); main.setContentsMargins(18,18,18,18); main.setSpacing(14)
        header = QFrame(); header.setObjectName('Header'); header_layout=QVBoxLayout(header)
        header_layout.setContentsMargins(20,16,20,14); header_layout.setSpacing(10)
        headline=QHBoxLayout()
        title = QLabel('Controle digital de velocidade · STM32H723 + PICDEM')
        title.setObjectName('HeaderTitle')
        title.setWordWrap(True)
        headline.addWidget(title, 1)
        self.connection_chip=QLabel(); self.connection_chip.setObjectName('Badge'); headline.addWidget(self.connection_chip)
        self.state_chip=QLabel(); self.state_chip.setObjectName('Badge'); headline.addWidget(self.state_chip)
        header_layout.addLayout(headline)
        self.status=QLabel(); self.status.setObjectName('Metadata'); self.status.setWordWrap(True)
        header_layout.addWidget(self.status); main.addWidget(header)
        splitter = QSplitter(); splitter.setChildrenCollapsible(False); main.addWidget(splitter,1)
        sidebar=QFrame(); sidebar.setObjectName('Sidebar'); sidebar.setMinimumWidth(285); sidebar.setMaximumWidth(370)
        side=QVBoxLayout(sidebar); side.setContentsMargins(14,18,14,14); side.setSpacing(12)
        caption=QLabel('ROTEIRO EXPERIMENTAL'); caption.setObjectName('Eyebrow'); side.addWidget(caption)
        self.progress_label=QLabel(); self.progress_label.setObjectName('Metadata'); side.addWidget(self.progress_label)
        self.progress=QProgressBar(); self.progress.setRange(0,22); self.progress.setTextVisible(False); side.addWidget(self.progress)
        self.navigation=QListWidget(); self.navigation.setObjectName('StepNavigation'); self.navigation.setWordWrap(True)
        self.navigation.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.step_labels=[]
        for i,title in enumerate(TITLES,1):
            self.navigation.addItem('')
            item=self.navigation.item(i-1); item.setSizeHint(QSize(240,56))
            item.setData(Qt.ItemDataRole.AccessibleTextRole,f'Etapa {i}: {title}')
            label=QLabel(f'{i:02d}  {title}'); label.setObjectName('StepLabel'); label.setWordWrap(True)
            label.setContentsMargins(10,6,8,6); self.navigation.setItemWidget(item,label)
            self.step_labels.append(label)
        side.addWidget(self.navigation,1); splitter.addWidget(sidebar)
        self.stack=QStackedWidget(); splitter.addWidget(self.stack); splitter.setSizes([310,930])
        self.pages = []; self.forms = {}; self.action_buttons = {}; self.notes = {}; self.plots = {}
        for i in range(1, 23): self.build_page(i)
        footer=QFrame(); footer.setObjectName('Footer'); footer_layout=QVBoxLayout(footer)
        footer_layout.setContentsMargins(14,12,14,12); footer_layout.setSpacing(7)
        bar=QHBoxLayout(); bar.setSpacing(10); footer_layout.addLayout(bar); main.addWidget(footer)
        self.previous=QPushButton('← Anterior'); self.next=QPushButton('Próximo →'); self.next.setObjectName('Primary')
        self.repeat=QPushButton(); self.stop=QPushButton('■ PARAR'); self.stop.setObjectName('Stop')
        self.stop.setAccessibleName('Parada de emergência'); self.stop.setMinimumWidth(130)
        self.previous.setToolTip('Revisar a etapa anterior')
        self.repeat_effect=QLabel(); self.repeat_effect.setObjectName('Metadata'); self.repeat_effect.setWordWrap(True)
        self.repeat_effect.hide(); footer_layout.addWidget(self.repeat_effect)
        bar.addWidget(self.previous); bar.addWidget(self.repeat); bar.addStretch(); bar.addWidget(self.next); bar.addWidget(self.stop)
        self.previous.clicked.connect(lambda: self.go(self.index-1)); self.next.clicked.connect(self.advance)
        self.repeat.clicked.connect(self.repeat_current); self.stop.clicked.connect(self.emergency)
        for control in self.forms[5].values():
            signal=control.toggled if isinstance(control,QCheckBox) else control.valueChanged
            signal.connect(lambda *_:self.update_status())
        self.navigation.currentRowChanged.connect(self.go)
        self.navigation.setCurrentRow(0)
        QTimer.singleShot(0, lambda: self.enter(1))
        self.status_timer = QTimer(self); self.status_timer.timeout.connect(self.update_status); self.status_timer.start(1000)
        self.port_timer=QTimer(self); self.port_timer.timeout.connect(self.refresh_ports_if_visible); self.port_timer.start(2000)
        self.calibration_timer=QTimer(self); self.calibration_timer.timeout.connect(self.update_calibration_feedback); self.calibration_timer.start(200)

    def content(self, number):
        return CONTENT[number]

    def build_page(self, number):
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        widget = QWidget(); widget.setObjectName('Page'); layout = QVBoxLayout(widget)
        layout.setContentsMargins(24,24,24,24); layout.setSpacing(16)
        counter=QLabel(f'ETAPA {number:02d} DE 22'); counter.setObjectName('Eyebrow'); layout.addWidget(counter)
        title=QLabel(TITLES[number-1]); title.setObjectName('PageTitle'); title.setWordWrap(True); layout.addWidget(title)
        theory=TextBlock(self.content(number))
        if number==3:
            self.calibration_theory_toggle=QToolButton(); self.calibration_theory_toggle.setText('Ver método e fórmula do PPR')
            self.calibration_theory_toggle.setCheckable(True); self.calibration_theory_toggle.setArrowType(Qt.ArrowType.RightArrow)
            self.calibration_theory_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            def show_theory(checked):
                theory.setVisible(checked)
                self.calibration_theory_toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
            self.calibration_theory_toggle.toggled.connect(show_theory)
            layout.addWidget(self.calibration_theory_toggle,0,Qt.AlignmentFlag.AlignLeft); theory.hide()
        layout.addWidget(theory)
        if number == 1:
            tabs = QTabWidget(); tabs.setMinimumHeight(480); tabs.setMaximumHeight(600); tabs.setUsesScrollButtons(True)
            tabs.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            for filename, caption, explanation in CIRCUITS:
                panel = QWidget(); inner = QVBoxLayout(panel); inner.setSpacing(14)
                text = QLabel(explanation); text.setWordWrap(True); text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                text.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum); inner.addWidget(text)
                svg = QSvgWidget(str(ROOT/'docs/assets'/filename)); svg.setFixedHeight(400); inner.addWidget(svg)
                tabs.addTab(panel, caption)
            layout.addWidget(tabs)
        form=QFormLayout(); form.setSpacing(12); form.setHorizontalSpacing(24)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addLayout(form); self.forms[number] = {}
        if number == 2:
            port=QComboBox(); port.setEditable(False); port.setMinimumContentsLength(28)
            port.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            form.addRow('Porta CDC',port); self.forms[number]['port']=port
            self.connection_feedback=QLabel('Selecione uma porta USB para conectar.'); self.connection_feedback.setWordWrap(True)
            self.connection_feedback.setObjectName('ConnectionStatus'); layout.addWidget(self.connection_feedback)
            connection_actions=QHBoxLayout()
            self.refresh_ports_button=QPushButton('Atualizar portas'); self.refresh_ports_button.clicked.connect(lambda: self.refresh_ports())
            connection_actions.addWidget(self.refresh_ports_button)
            self.connect_button=QPushButton('Conectar à porta selecionada'); self.connect_button.setObjectName('Primary')
            self.connect_button.clicked.connect(lambda: self.run_step(2,repeat=True)); connection_actions.addWidget(self.connect_button)
            self.flash_button=QPushButton('Atualizar firmware por USB'); self.flash_button.clicked.connect(self.flash_firmware); connection_actions.addWidget(self.flash_button)
            connection_actions.addStretch(); layout.addLayout(connection_actions)
            self.refresh_ports()
        if number == 3:
            self.calibration_panel=CalibrationPanel(); layout.addWidget(self.calibration_panel)
        fields = {5: [('duty_max','Limite do mapeamento [%]', 100, 0, 100)],
                  7: [('Ts','Ts adotado [s]', .02, .001, 1)],
                  13: [('overshoot','Sobressinal máximo [%]', 5, 0, 99), ('Tacom','Tacom máximo [s]', 2, .01, 1000), ('steady_error','Erro permanente máximo [RPM]', 2, 0, 10000)],
                  20: [('setpoint','Novo setpoint [RPM]', 0, 0, 100000)]}
        for key,label,value,lo,hi in fields.get(number, []):
            control = ParameterBlock(value,lo,hi,decimals=8 if number==7 else (2 if number==5 else 5)); control.setMaximumWidth(360)
            if number==5: control.setSuffix(' %'); control.setSingleStep(1)
            form.addRow(label, control); self.forms[number][key] = control
        if number == 5:
            self.duty_hint=QLabel(); self.duty_hint.setObjectName('Metadata'); self.duty_hint.setWordWrap(True); layout.addWidget(self.duty_hint)
        if number in (3, 5, 7, 13, 20):
            label = {3: 'Concluí as 5 voltas', 5: 'Iniciar caracterização', 7: 'Adotar Ts', 13: 'Adotar requisitos', 20: 'Iniciar teste de setpoint e perturbação'}[number]
            action=QPushButton(label); action.setObjectName('Primary'); self.action_buttons[number]=action
            action.clicked.connect(lambda checked=False,n=number:self.action(n))
            if number==3:
                calibration_actions=QHBoxLayout()
                self.calibration_adopt=QPushButton('Adotar calibração salva'); self.calibration_adopt.setObjectName('Primary')
                self.calibration_adopt.clicked.connect(self.adopt_saved_calibration); self.calibration_adopt.hide()
                calibration_actions.addWidget(self.calibration_adopt); calibration_actions.addWidget(action)
                self.calibration_restart=QPushButton('Reiniciar calibração')
                self.calibration_restart.clicked.connect(self.restart_calibration); calibration_actions.addWidget(self.calibration_restart)
                calibration_actions.addStretch(); layout.addLayout(calibration_actions)
                self.known_ppr_toggle=QToolButton();self.known_ppr_toggle.setText('Usar PPR conhecido')
                self.known_ppr_toggle.setCheckable(True);layout.addWidget(self.known_ppr_toggle,0,Qt.AlignmentFlag.AlignLeft)
                self.known_ppr_form=QWidget();known_row=QHBoxLayout(self.known_ppr_form);known_row.setContentsMargins(0,0,0,0)
                known_row.addWidget(QLabel('PPR informado [pulsos/volta]'))
                known_input=ParameterBlock(2,.001,100000,decimals=3);self.forms[3]['known_ppr']=known_input
                known_row.addWidget(known_input)
                self.known_ppr_adopt=QPushButton('Adotar PPR informado');known_row.addWidget(self.known_ppr_adopt);known_row.addStretch()
                self.known_ppr_adopt.clicked.connect(self.adopt_known_ppr)
                self.known_ppr_toggle.toggled.connect(self.known_ppr_form.setVisible)
                layout.addWidget(self.known_ppr_form);self.known_ppr_form.hide()
            else:
                layout.addWidget(action,0,Qt.AlignmentFlag.AlignLeft)
        if number == 20:
            mode=QComboBox();mode.addItem('Variação programada do PWM por 1 s','programmed');mode.addItem('Perturbação externa com confirmação manual','manual')
            self.forms[20]['disturbance_mode']=mode;form.addRow('Tipo de perturbação',mode)
            self.disturbance = QPushButton('Confirmar perturbação'); self.disturbance.setEnabled(False)
            layout.addWidget(self.disturbance); self.disturbance.clicked.connect(self.confirm_disturbance)
        if number in (5, 9, 10, 12, 17, 19, 20, 21):
            plot = LivePlotBlock(); layout.addWidget(plot); self.plots[number] = plot
        if number == 15:
            plot = PolePlotBlock(); layout.addWidget(plot); self.plots[number] = plot
        if number == 6:
            plot = CharacterizationPlotBlock(); layout.addWidget(plot); self.plots[number] = plot
        note=ResultBlock(); layout.addWidget(note); self.notes[number]=note
        if number == 22:
            self.final_button=QPushButton('Marcar execução real como FINAL'); layout.addWidget(self.final_button); self.final_button.clicked.connect(self.mark_final)
        layout.addStretch(); scroll.setWidget(widget); self.stack.addWidget(scroll); self.pages.append(scroll)

    def values(self, number):
        values = {}
        for key, control in self.forms[number].items():
            if isinstance(control, QCheckBox): values[key] = control.isChecked()
            elif isinstance(control,QComboBox): values[key]=control.currentData()
            else: values[key] = control.value()/100 if number==5 and key=='duty_max' else control.value()
        return values

    def refresh_ports(self, prefer_active=False):
        combo=self.forms[2]['port']
        if self.busy or combo.view().isVisible(): return
        selected=combo.currentData(); active=self.device.connected_port
        choices=available_ports()
        preferred=active if prefer_active and active else (selected or active or self.port_name or self.ctx.parameters.get('port'))
        if preferred and not any(item['device']==preferred for item in choices):
            if preferred==active:
                choices.insert(0,{'device':preferred,'description':'Conexão ativa','preferred':True})
            elif preferred==self.port_name:
                choices.append({'device':preferred,'description':'Porta informada · não detectada','preferred':False})
        combo.blockSignals(True); combo.clear()
        for item in choices:
            suffix=' · conectada' if item['device']==active else ''
            combo.addItem(f"{item['device']} — {item['description']}{suffix}",item['device'])
        if not choices: combo.addItem('Nenhuma porta USB encontrada',None)
        chosen=combo.findData(preferred) if preferred else -1
        combo.setCurrentIndex(chosen if chosen>=0 else 0); combo.blockSignals(False)
        if hasattr(self,'next'): self.update_status()

    def refresh_ports_if_visible(self):
        if self.index==1: self.refresh_ports()

    def prepare_calibration_attempt(self):
        self.workflow.validate_dependencies(3)
        self.workflow.invalidate(3)
        previous=list(self.service.calibration_counts)
        if previous: self.ctx.event(f'Calibração reiniciada; contagens da tentativa anterior: {previous}')
        self.ctx.parameters.pop('PPR',None); self.ctx.parameters.pop('calibration',None)
        self.ctx.steps['3']='waiting'
        counts=self.service.begin_calibration(new_attempt=True)
        self.ctx.event('Calibração: contador zerado e captura habilitada para nova tentativa')
        self.store.save(self.ctx)
        return counts

    def choose_calibration(self):
        self.calibration_phase='loading'; self.notes[3].hide(); self.calibration_panel.searching()
        self.service.cancel.clear()
        def lookup():
            if self.service.calibration_active:
                self.device.request('STOP'); self.service.calibration_active=False
            record=self.store.calibrations.latest(self.ctx)
            if self.service.cancel.is_set(): raise InterruptedError('Consulta de calibração interrompida.')
            if record: return {'saved':record}
            return {'counts':self.prepare_calibration_attempt()}
        def ready(payload):
            if 'saved' in payload:
                self.saved_calibration=payload['saved']; self.calibration_phase='offered'
                self.calibration_panel.saved(self.saved_calibration)
                self.calibration_adopt.setText(f"Adotar PPR {self.saved_calibration['result']['PPR']:g} salvo")
            else: self.calibration_ready(payload['counts'])
        self.start_job(lookup,ready)

    def restart_calibration(self):
        if self.busy: return
        try:
            self.workflow.validate_dependencies(3)
            if self.ctx.official: raise ValueError('Execução FINAL é imutável. Inicie uma nova execução.')
        except Exception as exc:
            self.notes[3].set_message(str(exc),'error'); return
        self.service.cancel.clear(); self.calibration_phase='starting'
        self._calibration_pulse_k=-1; self.notes[3].hide(); self.calibration_panel.preparing()
        self.calibration_theory_toggle.setChecked(False)
        self.start_job(self.prepare_calibration_attempt,self.calibration_ready)

    def adopt_saved_calibration(self):
        if self.busy or self.calibration_phase!='offered' or not self.saved_calibration: return
        self.service.cancel.clear(); self.calibration_phase='adopting'
        self.calibration_panel.applying()
        identifier=self.saved_calibration['id']
        self.start_job(lambda:self.workflow.execute(3,{'calibration_id':identifier},repeat=bool(self.ctx.results.get('3'))),
                       lambda result:self.show_result(3,result))

    def calibration_ready(self, counts):
        self.calibration_phase='collecting'; self._calibration_pulse_k=self.service.calibration_start_k
        self.calibration_panel.collecting(counts)

    def adopt_known_ppr(self):
        if self.busy: return
        value=self.forms[3]['known_ppr'].value()
        self.service.cancel.clear();self.calibration_phase='applying_known'
        self.calibration_panel.applying()
        self.start_job(lambda:self.workflow.execute(3,{'known_ppr':value},repeat=bool(self.ctx.results.get('3'))),
                       lambda result:self.show_result(3,result))

    def finish_calibration_round(self):
        self.calibration_phase='reading'; self.calibration_panel.reading()
        def finish():
            counts=self.service.calibration_round()
            if len(counts)==3:
                result=self.workflow.execute(3,repeat=bool(self.ctx.results.get('3')))
                return {'result':result}
            self.store.save(self.ctx)
            return {'counts':counts}
        def done(payload):
            if 'result' in payload: self.show_result(3,payload['result'])
            else: self.calibration_ready(payload['counts'])
        self.start_job(finish,done)

    def update_calibration_feedback(self):
        if self.index!=2 or self.busy: return
        if self.calibration_phase=='complete':
            field=self.calibration_panel.live_sensor
            if self.device.closed.is_set() or not self.device.info:
                field.setText('Sensor ao vivo indisponível: STM32 desconectado. O PPR salvo foi preservado.')
                set_tone(field,'muted'); return
            sample=self.device.latest_sample; received=self.device.latest_sample_at
            if not sample or received<self.calibration_completed_at or time.monotonic()-received>1.:
                field.setText('Sensor ao vivo: aguardando telemetria atualizada…')
                set_tone(field,'muted'); return
            field.setText(f'Sensor ao vivo · Contador: {sample["raw_sensor"]} pulsos · {sample["y"]:.6g} RPM')
            set_tone(field,'info'); return
        if self.calibration_phase!='collecting': return
        if self.device.closed.is_set():
            self.on_error('Conexão com o STM32 perdida.'); return
        sample=self.device.latest_sample
        if (sample and sample['k']>self._calibration_pulse_k
                and self.device.latest_sample_at>=self.service.calibration_started_at):
            self.calibration_panel.pulses.setText(f"{sample['raw_sensor']} pulsos")
            self._calibration_pulse_k=sample['k']

    def adopted_values(self,number):
        p=self.ctx.parameters; result=self.ctx.results.get(str(number),{})
        if number==5:
            limits=p.get('duty_limits') or result.get('duty_limits')
            maximum=limits[1] if limits else max((point['duty'] for point in result.get('points',[])),default=1.)
            return {'duty_max':maximum}
        if number==7: return {'Ts':p.get('Ts',result.get('Ts_adopted',.02))}
        if number==13: return p.get('requirements',result.get('adopted',{}))
        if number==20: return {'setpoint':p.get('test_reference',result.get('setpoint',0.)),'disturbance_mode':result.get('disturbance_mode','programmed')}
        return {}

    def fill_values(self,number,values):
        for key,value in values.items():
            control=self.forms[number].get(key)
            if control is None: continue
            if isinstance(control,QCheckBox): control.setChecked(bool(value))
            elif isinstance(control,QComboBox): control.setCurrentIndex(control.findData(value))
            else: control.setValue(value*100 if number==5 and key=='duty_max' else value)

    def begin_review(self,number):
        self.editing_step=number; self.fill_values(number,self.adopted_values(number))
        action=self.workflow.repeat_action(number,connected=bool(self.device.info) and not self.device.closed.is_set(),
                                           configured=self.service.controller_configured())
        self.notes[number].set_message((action.description if action else '')+' Altere os valores e confirme para aplicar; cancelar mantém os resultados salvos.')
        self.update_status()
        control=next(iter(self.forms[number].values()),None)
        if control: control.setFocus()

    def cancel_review(self):
        number=self.editing_step
        if number is None: return
        self.editing_step=None
        self.show_result(number,self.ctx.results.get(str(number),{}))

    def update_status(self, state=None):
        if state is None:
            current = self.ctx.steps.get(str(self.index+1), 'pending')
            state = 'executando' if self.busy else ('revisando' if self.editing_step==self.index+1 else ('falha' if current == 'failed' else ('pronto' if current == 'done' else 'aguardando')))
            if state=='pronto':
                result=self.ctx.results.get(str(self.index+1),{})
                if (result.get('meets_requirements') is False or result.get('accepted') is False
                        or self.index+1 in (19,21,22) and self.ctx.steps.get('19')=='done'
                        and not assess_real(self.ctx)['meets_requirements']):
                    state='requisitos não atendidos'
        connected = bool(self.device.info) and not self.device.closed.is_set()
        firmware = self.device.info.get('version', '—')
        self.connection_chip.setText('● STM32 conectado' if connected else '○ STM32 desconectado')
        set_tone(self.connection_chip, 'success' if connected else 'muted')
        self.state_chip.setText({'pronto':'Etapa concluída', 'executando':'Em execução', 'falha':'Requer atenção', 'aguardando':'Aguardando','revisando':'Revisando parâmetros'}.get(state,state))
        set_tone(self.state_chip, 'error' if state in ('falha','requisitos não atendidos') else ('success' if state == 'pronto' else 'muted'))
        self.status.setText(f'Firmware {firmware}   ·   Execução {self.ctx.run_id}   ·   Etapa {self.index+1:02d} de 22')
        completed=sum(value == 'done' for value in self.ctx.steps.values())
        self.progress.setValue(completed); self.progress_label.setText(f'{completed} de 22 etapas concluídas')
        symbols={'done':'✓', 'failed':'!', 'running':'●', 'stale':'↻'}
        for i,title in enumerate(TITLES,1):
            status=self.ctx.steps.get(str(i),'pending'); item=self.navigation.item(i-1)
            label=self.step_labels[i-1]; label.setText(f'{symbols.get(status, "○")}  {i:02d}  {title}')
            current=i == self.index+1
            if label.property('current') != current:
                label.setProperty('current',current); label.style().unpolish(label); label.style().polish(label)
            item.setToolTip(title+' · '+{'done':'concluída','failed':'falha','running':'executando','stale':'desatualizada'}.get(status,'pendente'))
        number=self.index+1
        simulation_ok=number!=17 or self.ctx.results.get('17',{}).get('meets_requirements',False)
        self.next.setEnabled(not self.busy and self.editing_step is None and self.ctx.steps.get(str(number))=='done' and self.index<21 and simulation_ok)
        self.previous.setEnabled(not self.busy and self.index>0)
        offer=self.workflow.repeat_action(number,connected=connected,
                                           configured=self.service.controller_configured())
        reviewing=self.editing_step==number
        self.repeat.setVisible(not self.busy and (reviewing or offer is not None))
        self.repeat.setEnabled(not self.busy)
        self.repeat.setText('Cancelar revisão' if reviewing else (offer.label if offer else ''))
        description='As alterações serão aplicadas apenas ao confirmar os valores.' if reviewing else (offer.description if offer else '')
        self.repeat.setToolTip(description); self.repeat_effect.setText(description)
        self.repeat_effect.setVisible(not self.busy and bool(description))
        self.refresh_ports_button.setEnabled(not self.busy)
        self.connect_button.setEnabled(not self.busy and not self.ctx.official and self.forms[2]['port'].currentData() is not None)
        self.flash_button.setEnabled(not self.busy and not self.ctx.official)
        self.final_button.setText('Execução marcada como FINAL' if self.ctx.official else 'Marcar execução real como FINAL')
        issues=final_issues(self.ctx)
        self.final_button.setToolTip('\n'.join(issues))
        self.final_button.setEnabled(not self.busy and not self.ctx.official and not issues)
        self.calibration_restart.setVisible(not self.ctx.official)
        self.calibration_restart.setEnabled(not self.busy and connected and self.ctx.steps.get('2')=='done' and not self.ctx.official)
        self.navigation.setEnabled(not self.busy)
        self.disturbance.setVisible(self.forms[20]['disturbance_mode'].currentData()=='manual')
        for n,button in self.action_buttons.items():
            pending=self.ctx.steps.get(str(n))!='done' or self.editing_step==n
            try: self.workflow.validate_dependencies(n); dependencies_ready=True
            except ValueError: dependencies_ready=False
            button.setVisible(pending and not self.ctx.official)
            button.setEnabled(not self.busy and pending and not self.ctx.official and dependencies_ready)
        self.action_buttons[3].setVisible(not self.ctx.official and self.calibration_phase in ('starting','collecting','reading'))
        self.action_buttons[3].setEnabled(not self.busy and self.calibration_phase=='collecting' and self.service.calibration_active)
        self.calibration_adopt.setVisible(self.calibration_phase in ('offered','adopting'))
        self.calibration_adopt.setEnabled(not self.busy and connected and self.calibration_phase=='offered')
        self.calibration_restart.setText('Refazer calibração' if self.calibration_phase in ('offered','complete') else 'Reiniciar calibração')
        self.known_ppr_toggle.setVisible(not self.ctx.official and self.calibration_phase!='complete')
        self.known_ppr_toggle.setEnabled(not self.busy)
        self.known_ppr_adopt.setEnabled(not self.busy and connected and not self.ctx.official and self.ctx.steps.get('2')=='done')
        reusable=self.ctx.steps.get('5')=='done' and self.editing_step!=5
        self.action_buttons[5].setVisible(not self.ctx.official and not reusable)
        self.action_buttons[5].setText('Repetir caracterização' if self.editing_step==5 else 'Iniciar caracterização')
        limit=self.forms[5]['duty_max'].value()
        self.action_buttons[5].setEnabled(not self.busy and not self.ctx.official and connected and 0<limit<=100 and self.ctx.steps.get('4')=='done' and not reusable)
        self.duty_hint.setText(f'Mapeamento de 0 a {limit:g}% de PWM.' if limit>0 else 'Informe um limite de mapeamento maior que 0%.')
        for n,fields in self.forms.items():
            for key,control in fields.items():
                editable=self.ctx.steps.get(str(n))!='done' or self.editing_step==n or n==2
                control.setEnabled(not self.busy and not self.ctx.official and editable)

    def go(self, index):
        if self.busy or not 0 <= index < 22: return
        if index!=self.index and self.editing_step is not None: self.cancel_review()
        self.index = index; self.stack.setCurrentIndex(index)
        if self.navigation.currentRow() != index:
            self.navigation.blockSignals(True); self.navigation.setCurrentRow(index); self.navigation.blockSignals(False)
        self.enter(index+1)

    def enter(self, number):
        if number==2: self.refresh_ports()
        if number==5: self.fill_values(5,self.adopted_values(5))
        self.update_status()
        if self.ctx.steps.get(str(number)) == 'done':
            self.show_result(number, self.ctx.results.get(str(number), {})); return
        try: self.workflow.validate_dependencies(number)
        except ValueError as exc:
            self.notes[number].setPlainText(str(exc)); return
        if number in (7, 13, 20):
            recommendations = self.service.recommendations(number)
            for key,value in recommendations.items(): self.forms[number][key].setValue(value)
            self.notes[number].setMarkdown('**Recomendação calculada:**\n```json\n'+json.dumps(recommendations, indent=2)+'\n```\nPode aceitar ou alterar. Ts usa tau/15; os requisitos preservam margem em relação à dinâmica aferida; setpoints ficam na faixa central medida.')
        elif number == 3:
            self.choose_calibration()
        elif STEPS[number-1].auto_execute:
            self.run_step(number)

    def advance(self): self.go(self.index+1)

    def action(self, number):
        if self.busy: return
        if number==3:
            if self.calibration_phase=='collecting' and self.service.calibration_active:
                self.finish_calibration_round()
        else: self.run_step(number,repeat=self.editing_step==number)

    def start_job(self, fn, done):
        if self.busy: return
        self.busy = True; self.update_status('executando')
        worker = Worker(fn); self.worker = worker; self.workers.append(worker)
        self.service.callback = worker.telemetry.emit
        worker.telemetry.connect(self.on_telemetry)
        worker.result.connect(done); worker.error.connect(self.on_error)
        worker.finished.connect(lambda: self.job_finished(worker))
        worker.start()

    def job_finished(self, worker):
        self.busy = False; self.disturbance.setEnabled(False)
        if self.live and self.index+1 in self.plots: self.plots[self.index+1].plot(self.live)
        self.update_status(); self.workers.remove(worker); worker.deleteLater()

    def run_step(self, number, repeat=False):
        if self.busy: return
        self.live = []; self.service.disturbance_marked = False
        inputs = self.values(number)
        self.service.cancel.clear()
        self.start_job(lambda: self.workflow.execute(number, inputs, repeat), lambda result: self.show_result(number, result))

    def show_result(self, number, result):
        if self.editing_step==number: self.editing_step=None
        self.fill_values(number,self.adopted_values(number))
        title=STEPS[number-1].result_title
        if title is None: self.notes[number].hide()
        else:
            display=result
            if number in (19,21) and result.get('samples'):
                assessment=assess_real(self.ctx)
                display={**result,'meets_requirements':assessment['meets_requirements'],
                         'checks':assessment.get('checks',{}),
                         'warning':'' if assessment['meets_requirements'] else 'Ensaio registrado; requisitos reais não atendidos. Revise a modelagem e a sintonia antes de marcar FINAL.'}
            if number==22:
                issues=final_issues(self.ctx)
                display={**result,'eligible_for_final':not issues,
                         'warning':' '.join(issues) if issues else 'Modelo, simulação e ensaio real aprovados nos critérios adotados.'}
            self.notes[number].set_result(display,title)
        if number==2:
            port=self.device.connected_port
            if port:
                self.connection_feedback.setText(f'Conexão confirmada em {port} · Firmware {result.get("version","—")} · Comunicação OK')
                if result.get('version')=='1.1.0':
                    self.connection_feedback.setText(self.connection_feedback.text()+
                        ' · Alinhamento estimado: atualize para o firmware 1.2.0 para confirmar o início da atuação e corrigir a retomada do sensor.')
            else:
                self.connection_feedback.setText('Conexão ainda não estabelecida nesta sessão. Selecione a porta e clique em Conectar.')
            set_tone(self.connection_feedback,'success' if port and result.get('version')!='1.1.0' else 'info')
            QTimer.singleShot(0,lambda:self.refresh_ports(prefer_active=True))
        if number==3:
            self.calibration_phase='complete'; self.calibration_completed_at=time.monotonic(); self.calibration_panel.completed(result)
            self.known_ppr_toggle.setChecked(False)
        if number in (6, 15): self.plots[number].plot(result)
        elif result.get('samples') and number in self.plots: self.plots[number].plot(result['samples'])
        self.update_status()

    def on_telemetry(self, row):
        if 'progress' in row:
            self.notes[self.index+1].set_message(row['progress']);return
        if 'notice' in row:
            self.notes[self.index+1].setPlainText(row['notice']); self.disturbance.setEnabled(True); return
        self.live.append(row)
        if len(self.live) > 2500: self.live = self.live[-2500:]
        if time.monotonic()-self.last_plot > .2 and self.index+1 in self.plots:
            self.plots[self.index+1].plot(self.live); self.last_plot = time.monotonic()

    def on_error(self, text):
        if self.index==2:
            adopting=self.calibration_phase=='adopting' and self.saved_calibration is not None
            self.calibration_phase='offered' if adopting else 'failed'
            try: self.service.stop()
            except Exception: pass
            if adopting:
                self.calibration_panel.saved(self.saved_calibration)
                self.calibration_panel.badge.setText('Falha ao aplicar PPR'); set_tone(self.calibration_panel.badge,'error')
                self.calibration_panel.message.setText(text+'\nA calibração salva continua disponível. Reconecte a placa se necessário e tente adotar novamente.')
                set_tone(self.calibration_panel.message,'error')
            else:
                self.calibration_panel.failed(text,list(self.service.calibration_counts))
            self.notes[3].hide()
            QTimer.singleShot(0,lambda:self.pages[2].ensureWidgetVisible(self.calibration_restart,0,18))
            if self.ctx.steps.get('2')=='done' and not self.ctx.official:
                self.ctx.steps['3']='failed'; self.ctx.event('Falha de calibração: '+text); self.store.save(self.ctx)
        else:
            self.notes[self.index+1].set_message(text,'error')
        self.update_status('falha')

    def emergency(self):
        try:
            self.service.stop()
            if self.index==2:
                if self.ctx.steps.get('3')=='done':
                    self.notes[3].set_message('STOP enviado. Use Reiniciar calibração para realizar uma nova aferição.','warning')
                else:
                    self.calibration_phase='failed'
                    self.calibration_panel.failed('Operação interrompida pelo botão PARAR.',list(self.service.calibration_counts))
                    self.notes[3].hide()
                    if not self.ctx.official and self.ctx.steps.get('2')=='done':
                        self.ctx.steps['3']='failed'
                        self.ctx.event('Calibração interrompida pelo botão PARAR')
                        if not self.busy: self.store.save(self.ctx)
                self.update_status()
                return
            self.notes[self.index+1].set_message('STOP enviado. Para repetir, inicie o ensaio novamente; a caracterização concluída pode ser reutilizada.','warning')
        except Exception as exc: self.on_error(str(exc))

    def repeat_current(self):
        if self.busy: return
        number=self.index+1
        if self.editing_step==number:
            self.cancel_review(); return
        offer=self.workflow.repeat_action(number,connected=bool(self.device.info) and not self.device.closed.is_set(),
                                           configured=self.service.controller_configured())
        if offer is None: return
        if offer.action=='navigate': self.go(offer.target-1)
        elif offer.action=='edit': self.begin_review(number)
        else: self.run_step(number,repeat=True)

    def confirm_disturbance(self):
        # Command acknowledgment occurs outside the GUI thread.
        self.disturbance.setEnabled(False)
        import threading
        def mark():
            try: self.service.mark_disturbance()
            except Exception as exc: self.worker.error.emit(str(exc))
        threading.Thread(target=mark, daemon=True).start()

    def flash_firmware(self):
        if self.busy: return
        from app.hardware.dfu import DEFAULT_FIRMWARE, update_firmware
        path = str(DEFAULT_FIRMWARE)
        if not DEFAULT_FIRMWARE.is_file():
            path,_ = QFileDialog.getOpenFileName(self, 'Firmware compilado para WeAct STM32H723', '', 'Firmware (*.bin)')
            if not path:
                self.notes[2].setPlainText('Compile o firmware com make firmware e clique em Atualizar firmware.'); return
        inputs = self.values(2)
        self.service.cancel.clear()
        def job():
            self.device.close()
            try:
                result = update_firmware(path, inputs.get('port'), data_dir=self.store.root)
            except Exception as exc:
                self.ctx.steps['2']='failed'
                self.ctx.event('Atualização de firmware não concluída: '+str(exc))
                self.store.save(self.ctx)
                raise
            image=Path(path).read_bytes()
            if Path(result['backup']).read_bytes()[:len(image)]!=image:
                self.workflow.invalidate(3)
                self.ctx.event('Imagem do firmware alterada: revalidar calibração e resultados dependentes')
            self.ctx.event('Firmware atualizado; backup anterior: '+result['backup'])
            return self.workflow.execute(2, inputs, repeat=True)
        self.start_job(job, lambda result: self.show_result(2, result))

    def mark_final(self):
        if self.busy: return
        try:
            self.store.mark_final(self.ctx); self.notes[22].setPlainText('Execução marcada como FINAL; referência salva em experiments/final/reference.json.')
        except Exception as exc: self.on_error(str(exc))

    def closeEvent(self, event):
        self.emergency()
        if self.busy:
            event.ignore(); self.notes[self.index+1].setPlainText('Parando aquisição; feche novamente quando a operação terminar.'); return
        self.device.close(); self.store.save(self.ctx); event.accept()
