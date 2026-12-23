import html
import json
import math
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (QTextBrowser, QDoubleSpinBox, QFrame, QVBoxLayout,
                              QLabel, QToolButton, QSizePolicy)
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from app.ui.theme import set_tone


class TextBlock(QTextBrowser):
    """Expand with the text so the page has one vertical scrollbar."""
    def __init__(self, text=''):
        super().__init__()
        self.setOpenExternalLinks(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(12)
        self.document().setDefaultStyleSheet(
            'body { color: #18263d; } p { margin: 0 0 10px; line-height: 140%; } '
            'h2 { font-size: 17px; color: #203e65; margin: 4px 0 14px; } '
            'a { color: #1d4ed8; } td { padding: 7px 12px; } '
            'pre { background-color: #f5f7fb; }')
        option=QTextOption(Qt.AlignmentFlag.AlignLeft)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDefaultTextOption(option)
        self.document().documentLayout().documentSizeChanged.connect(self._fit_height)
        self.setMarkdown(text)

    def _fit_height(self, *_):
        height = min(30000, max(36, math.ceil(self.document().size().height())+6))
        if self.height() != height:
            self.setFixedHeight(height)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_height()


class ParameterBlock(QDoubleSpinBox):
    def __init__(self, value=0, minimum=0, maximum=100000, decimals=5):
        super().__init__(); self.setDecimals(decimals); self.setRange(minimum, maximum); self.setValue(value)


class WarningBlock(TextBlock): pass
class EquationBlock(TextBlock): pass
class RecommendationBlock(TextBlock): pass
class CalculationBlock(TextBlock): pass
class CommandBlock(TextBlock): pass
class TableBlock(TextBlock): pass
class ExportBlock(TextBlock): pass


class LivePlotBlock(FigureCanvasQTAgg):
    def __init__(self):
        self.figure = Figure(figsize=(8, 4), layout='constrained')
        super().__init__(self.figure)
        self.axes = self.figure.subplots(2, 1, sharex=True)
        self.setMinimumHeight(320)
        self.rows = []

    def plot(self, rows):
        self.rows = rows[-2500:]
        for ax in self.axes: ax.clear()
        if self.rows:
            rows = self.rows; t0 = rows[0]['t']; t = [s['t']-t0 for s in rows]
            self.axes[0].plot(t, [s['y'] for s in rows], label='y[k]')
            if any(s['r'] for s in rows): self.axes[0].plot(t, [s['r'] for s in rows], '--', label='r[k]')
            if 'predicted' in rows[0]: self.axes[0].plot(t, [s['predicted'] for s in rows], label='Modelo')
            self.axes[1].plot(t, [s['u']*100 for s in rows], label='u[k]')
            sat = [s for s in rows if s.get('sat')]
            if sat: self.axes[1].scatter([s['t']-t0 for s in sat], [s['u']*100 for s in sat], s=12, color='red', label='Saturação')
            for ax in self.axes: ax.legend(loc='upper right'); ax.grid(alpha=.25)
        self.axes[0].set_ylabel('RPM'); self.axes[1].set_ylabel('PWM [%]'); self.axes[1].set_xlabel('t [s]')
        self.draw_idle()


PlotBlock = LivePlotBlock


class PolePlotBlock(FigureCanvasQTAgg):
    def __init__(self):
        self.figure = Figure(figsize=(6, 4), layout='constrained')
        super().__init__(self.figure); self.setMinimumHeight(350)

    def plot(self, result):
        import numpy as np
        self.figure.clear(); ax = self.figure.subplots()
        angle = np.linspace(0, 2*np.pi, 300)
        ax.plot(np.cos(angle), np.sin(angle), '--', color='gray', label='Círculo unitário')
        poles, zeros = result.get('poles', []), result.get('zeros', [])
        if poles: ax.scatter(*zip(*poles), marker='x', color='red', label='Polos de malha fechada')
        if zeros: ax.scatter(*zip(*zeros), marker='o', facecolors='none', edgecolors='blue', label='Zeros de D(z)')
        ax.set_aspect('equal'); ax.grid(alpha=.3); ax.set_xlabel('Real'); ax.set_ylabel('Imaginário'); ax.legend()
        self.draw_idle()


class CharacterizationPlotBlock(FigureCanvasQTAgg):
    def __init__(self):
        self.figure = Figure(figsize=(8, 4), layout='constrained')
        super().__init__(self.figure); self.setMinimumHeight(320)

    def plot(self, result):
        self.figure.clear(); ax = self.figure.subplots()
        for direction, label in [('up','Subida'), ('down','Descida')]:
            points = [p for p in result.get('points', []) if p['direction']==direction]
            if points: ax.plot([p['duty']*100 for p in points], [p['rpm'] for p in points], 'o-', label=label)
        ax.set_xlabel('PWM [%]'); ax.set_ylabel('RPM'); ax.legend(); ax.grid(alpha=.3); self.draw_idle()


RESULT_LABELS = {
    'sensor_divider_V': 'Tensão teórica do divisor [V]', 'PPR': 'Pulsos por volta',
    'origin': 'Origem', 'calibrated_at': 'Data da aferição', 'source_run_id': 'Execução de origem', 'calibration_id': 'Registro da calibração',
    'firmware': 'Firmware', 'version': 'Versão', 'protocol': 'Protocolo',
    'spread': 'Dispersão entre repetições', 'revolutions': 'Voltas por repetição',
    'counts': 'Contagens recebidas', 'start_duty': 'Duty de partida',
    'sustain_duty': 'Duty de sustentação', 'rpm_max': 'Rotação máxima [RPM]',
    'rpm_range': 'Faixa de rotação [RPM]', 'tau_preliminary': 'τ preliminar [s]',
    'dead_zone': 'Zona morta [duty]', 'Ts_adopted': 'Ts adotado [s]',
    'candidates': 'Alternativas de Ts [s]', 'initial': 'Nível inicial', 'final': 'Nível final',
    'duration': 'Duração [s]', 'noise_std_tail': 'Desvio no patamar final [RPM]',
    'count': 'Amostras', 'a': 'a₁', 'b': 'b₁', 'offset': 'Termo constante',
    'Ts': 'Ts [s]', 'tau': 'τ identificado [s]', 'gain': 'Ganho estático',
    'fit_percent': 'Ajuste [%]', 'rmse': 'RMSE [RPM]', 'accepted': 'Modelo aceito',
    'stable': 'Malha fechada estável', 'num': 'Numerador', 'den': 'Denominador',
    'coefficients': 'Coeficientes', 'limits': 'Limites de duty',
    'overshoot': 'Sobressinal [%]', 'Tacom': 'Tacom ±2% [s]', 'Tp': 'Tp [s]',
    'steady_error': 'Erro permanente [RPM]', 'saturation_percent': 'Saturação [%]',
    'meets_requirements': 'Atende aos requisitos', 'acknowledged': 'Configuração confirmada',
    'setpoint': 'Setpoint [RPM]', 'disturbance_confirmed': 'Perturbação confirmada',
    'adopted': 'Valores adotados', 'metrics': 'Métricas', 'real': 'Bancada', 'simulated': 'Simulação',
    'eligible_for_final':'Elegível para FINAL', 'observed':'Medido', 'limit':'Limite', 'passed':'Atende',
    'checks':'Verificação dos requisitos', 'validation_dynamic':'Validação dinâmica independente',
}


def result_value(key, value):
    if key=='origin': return {'measured':'Aferida nesta execução','reused':'Calibração anterior adotada','user_supplied':'Informado pelo usuário'}.get(value,str(value))
    if isinstance(value, bool): return 'Sim' if value else 'Não'
    if value is None: return 'Não atingido' if key == 'Tacom' else '—'
    if isinstance(value, float):
        if key in ('start_duty', 'sustain_duty'): return f'{value*100:.2f}%'
        return f'{value:.6g}'
    if isinstance(value, list):
        return ', '.join(result_value(key, item) for item in value)
    return str(value)


class ResultBlock(QFrame):
    """Readable result summary with complete coefficients available on demand."""
    def __init__(self):
        super().__init__(); self.setObjectName('ResultCard')
        layout=QVBoxLayout(self); layout.setContentsMargins(12,12,12,12); layout.setSpacing(8)
        self.heading=QLabel('RESULTADO DA ETAPA'); self.heading.setObjectName('Eyebrow')
        layout.addWidget(self.heading)
        self.summary=TextBlock(); layout.addWidget(self.summary)
        self.toggle=QToolButton(); self.toggle.setCheckable(True)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setText('Ver dados e coeficientes'); self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle.toggled.connect(self._toggle_details); layout.addWidget(self.toggle)
        self.details=TextBlock(); self.details.setObjectName('TechnicalDetails')
        layout.addWidget(self.details); self.details.hide(); self.toggle.hide(); self.hide()

    def _toggle_details(self, checked):
        self.details.setVisible(checked)
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow)
        self.toggle.setText('Ocultar detalhes' if checked else 'Ver dados e coeficientes')

    def setMarkdown(self, text):
        self.show(); self.toggle.setChecked(False); self.toggle.hide()
        self.heading.setText('ORIENTAÇÃO'); set_tone(self.summary, 'info')
        self.summary.setMarkdown(text)

    def setPlainText(self, text):
        self.set_message(text)

    def set_message(self, text, tone='info'):
        self.show(); self.toggle.setChecked(False); self.toggle.hide()
        self.heading.setText({'error':'ATENÇÃO', 'warning':'OPERAÇÃO INTERROMPIDA'}.get(tone, 'ORIENTAÇÃO'))
        set_tone(self.summary, tone); self.summary.setPlainText(text)

    def toPlainText(self):
        return self.summary.toPlainText()

    def set_result(self, result, title='RESULTADO DA ETAPA'):
        self.show(); self.heading.setText(title)
        rejected=(result.get('meets_requirements') is False or result.get('accepted') is False
                  or result.get('eligible_for_final') is False)
        if rejected: self.heading.setText('VALIDAÇÃO PENDENTE' if result.get('eligible_for_final') is False else 'REQUISITOS NÃO ATENDIDOS')
        self.toggle.setChecked(False); self.toggle.show(); set_tone(self.summary, 'error' if rejected else '')
        compact={k:v for k,v in result.items() if k not in ('samples','predicted','residuals')}
        rows=[]; paragraphs=[]
        def add_value(key, value, prefix=''):
            label=prefix+RESULT_LABELS.get(key, key.replace('_',' ').capitalize())
            if isinstance(value, dict):
                for child, item in value.items(): add_value(child, item, label+' · ')
            elif isinstance(value, list) and (len(value)>12 or any(isinstance(v,(dict,list)) for v in value)):
                return
            elif key in ('equation','Gp','D') and isinstance(value,str):
                paragraphs.append('<pre>'+html.escape(value)+'</pre>')
            elif isinstance(value, str) and (key not in RESULT_LABELS or len(value)>100):
                if key != 'title': paragraphs.append('<p>'+html.escape(value).replace('\n','<br>')+'</p>')
            else:
                rendered=html.escape(result_value(key,value))
                rows.append(f'<tr><td style="color:#52647a">{html.escape(label)}</td><td><b>{rendered}</b></td></tr>')
        for key,value in compact.items(): add_value(key,value)
        if result.get('samples'):
            rows.insert(0,f'<tr><td style="color:#52647a">Amostras registradas</td><td><b>{len(result["samples"])}</b></td></tr>')
        table='<table width="100%" cellspacing="0">'+''.join(rows)+'</table>' if rows else ''
        self.summary.setHtml(table+''.join(paragraphs) or '<p>Etapa concluída. Os dados estão salvos nesta execução.</p>')
        self.details.setPlainText(json.dumps(compact,ensure_ascii=False,indent=2))
