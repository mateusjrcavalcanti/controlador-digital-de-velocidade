"""Manual sensor calibration feedback. Turns are requested, never inferred from an unknown PPR."""
from datetime import datetime
from PySide6.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QProgressBar
from app.ui.theme import set_tone


class CalibrationPanel(QFrame):
    def __init__(self):
        super().__init__(); self.setObjectName('CalibrationCard')
        layout=QVBoxLayout(self); layout.setContentsMargins(16,16,16,16); layout.setSpacing(10)
        heading=QHBoxLayout()
        title=QLabel('CALIBRAÇÃO MANUAL DO SENSOR'); title.setObjectName('Eyebrow'); heading.addWidget(title)
        heading.addStretch(); self.badge=QLabel('Aguardando'); self.badge.setObjectName('Badge'); heading.addWidget(self.badge)
        layout.addLayout(heading)
        self.prompt=QLabel('Conecte o STM32 na etapa 2 para iniciar.'); self.prompt.setObjectName('CalibrationPrompt'); self.prompt.setWordWrap(True); layout.addWidget(self.prompt)
        self.repetition=QLabel('3 repetições · 5 voltas completas em cada uma'); layout.addWidget(self.repetition)
        self.progress=QProgressBar(); self.progress.setRange(0,3); self.progress.setValue(0); self.progress.setTextVisible(False); layout.addWidget(self.progress)
        self.pulses=QLabel('0 pulsos'); self.pulses.setObjectName('PulseCount')
        self.caption=QLabel('Contagem recebida do STM32 durante o giro manual.'); self.caption.setObjectName('Metadata'); self.caption.setWordWrap(True)
        pulse_row=QHBoxLayout(); pulse_row.addWidget(self.pulses); pulse_row.addSpacing(20); pulse_row.addWidget(self.caption,1); layout.addLayout(pulse_row)
        grid=QGridLayout(); grid.setHorizontalSpacing(22); grid.setVerticalSpacing(8)
        for column,text in enumerate(('Repetição','Pulsos registrados','PPR parcial')):
            label=QLabel(text); label.setObjectName('Eyebrow'); grid.addWidget(label,0,column)
        self.rows=[]
        for i in range(3):
            number=QLabel(f'{i+1} / 3'); count=QLabel('—'); ppr=QLabel('—')
            for column,label in enumerate((number,count,ppr)): grid.addWidget(label,i+1,column)
            self.rows.append((count,ppr))
        layout.addLayout(grid)
        self.message=QLabel('Use uma marca de referência no eixo e complete cinco voltas antes de confirmar.'); self.message.setWordWrap(True); self.message.setObjectName('CalibrationMessage'); layout.addWidget(self.message)
        self.live_sensor=QLabel(); self.live_sensor.setWordWrap(True); self.live_sensor.setObjectName('CalibrationMessage')
        layout.addWidget(self.live_sensor); self.live_sensor.hide()

    def history(self, counts):
        self.live_sensor.hide()
        self.progress.setValue(min(3,len(counts)))
        for i,(count,ppr) in enumerate(self.rows):
            count.setText(str(counts[i]) if i<len(counts) else '—')
            ppr.setText((f'{counts[i]/5:.4g}' if counts[i]>0 else 'Inválido') if i<len(counts) else '—')

    def preparing(self, counts=()):
        self.history(counts); self.badge.setText('Preparando'); set_tone(self.badge,'muted')
        self.prompt.setText('Preparando uma nova contagem no STM32…')
        self.message.setText('Aguarde antes de girar. O contador será zerado e a captura será habilitada.')
        set_tone(self.message,'info'); self.pulses.setText('0 pulsos')

    def collecting(self, counts):
        self.history(counts); self.badge.setText('Contagem ativa'); set_tone(self.badge,'success')
        self.prompt.setText('Gire manualmente o eixo exatamente 5 voltas completas.')
        self.repetition.setText(f'Repetição {len(counts)+1} de 3 · {len(counts)} medições registradas')
        self.pulses.setText('0 pulsos'); self.caption.setText('Contagem recebida do STM32 durante o giro manual.')
        self.message.setText('Ao completar as cinco voltas, clique em “Concluí as 5 voltas”. O número de voltas não é estimado antes de aferir o PPR.')
        set_tone(self.message,'info')

    def reading(self):
        self.badge.setText('Conferindo'); set_tone(self.badge,'muted')
        self.prompt.setText('Lendo a contagem e verificando a consistência…')
        self.message.setText('Aguarde a confirmação antes de iniciar outra repetição.')

    def failed(self, text, counts):
        self.history(counts); self.badge.setText('Teste interrompido'); set_tone(self.badge,'error')
        self.prompt.setText('Esta tentativa não foi aceita.')
        self.message.setText(text+'\nUse “Reiniciar calibração” para zerar o contador e repetir as três medições. Se a conexão caiu, reconecte na etapa 2 antes de reiniciar.')
        set_tone(self.message,'error')

    @staticmethod
    def origin_label(record):
        measured=datetime.fromisoformat(record['calibrated_at']).astimezone()
        return f"{measured:%d/%m/%Y %H:%M %Z} · execução {record['source_run_id']}"

    def searching(self):
        self.badge.setText('Consultando histórico'); set_tone(self.badge,'muted')
        self.prompt.setText('Procurando uma calibração anterior deste conjunto…')
        self.message.setText('Se houver uma aferição salva, você poderá adotá-la ou refazer o giro manual.')
        set_tone(self.message,'info')

    def saved(self, record):
        result=record['result']; self.history(result['counts'])
        self.badge.setText('Calibração salva'); set_tone(self.badge,'success')
        self.prompt.setText(f"PPR disponível: {result['PPR']:g} pulsos por volta")
        self.repetition.setText(self.origin_label(record)); self.repetition.setWordWrap(True)
        self.pulses.setText(f"PPR {result['PPR']:g}")
        self.caption.setText('Contagens da aferição anterior, em cinco voltas por repetição.')
        self.message.setText('Adote este valor se está usando o mesmo motor e o mesmo sensor. Se o conjunto mudou ou desejar conferir a medida, escolha Refazer calibração.')
        set_tone(self.message,'info')

    def applying(self):
        self.badge.setText('Aplicando PPR'); set_tone(self.badge,'muted')
        self.prompt.setText('Enviando o PPR salvo ao STM32…')
        self.message.setText('Aguarde a confirmação da placa antes de avançar.')

    def completed(self, result):
        self.history(result['counts'])
        if result.get('origin')=='user_supplied':
            self.badge.setText('Informada');self.prompt.setText(f'PPR adotado: {result["PPR"]:g} pulsos por volta')
            self.repetition.setText('Valor informado pelo usuário; sem nova aferição de voltas')
            self.pulses.setText(f'PPR {result["PPR"]:g}')
            self.caption.setText('Não foram produzidas contagens de calibração nesta adoção.')
            self.message.setText('O valor informado foi enviado e confirmado pelo STM32 nesta execução. Você pode avançar.')
        elif result.get('origin')=='reused':
            self.badge.setText('Reutilizada'); self.prompt.setText(f'PPR adotado: {result["PPR"]:.6g} pulsos por volta')
            self.repetition.setText(self.origin_label(result)); self.repetition.setWordWrap(True)
            self.pulses.setText(f'PPR {result["PPR"]:g}')
            self.caption.setText('Contagens preservadas da calibração de origem.')
            self.message.setText('O PPR salvo foi enviado e confirmado pelo STM32 nesta execução. Você pode avançar.')
        else:
            self.badge.setText('Concluída'); self.prompt.setText(f'PPR aferido: {result["PPR"]:.6g} pulsos por volta')
            self.repetition.setText('3 de 3 repetições aceitas')
            self.pulses.setText(f'{result["counts"][-1]} pulsos na última repetição')
            self.caption.setText('Contagem recebida do STM32 durante o giro manual.')
            self.message.setText('As contagens foram consistentes. O PPR foi confirmado pelo STM32 e salvo para próximas execuções.')
        set_tone(self.badge,'success'); set_tone(self.message,'success')
        self.message.setText(self.message.text()+' A conferência de pulsos e RPM abaixo é opcional: você pode girar o eixo manualmente para observar, sem iniciar outro ensaio. Parado, o RPM deve retornar a zero.')
        self.live_sensor.setText('Sensor ao vivo: aguardando telemetria após aplicar o PPR…')
        set_tone(self.live_sensor,'muted'); self.live_sensor.show()
