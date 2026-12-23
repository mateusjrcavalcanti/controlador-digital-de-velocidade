"""Application-owned light theme, independent of desktop color preferences."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette

INK = '#18263d'
MUTED = '#52647a'
ACCENT = '#2563eb'
SURFACE = '#ffffff'
BACKGROUND = '#f3f6fb'

STYLESHEET = '''
QWidget { color: #18263d; }
QMainWindow, QWidget#Workspace { background: #f3f6fb; }
QFrame#Header, QFrame#Sidebar, QFrame#Footer, QWidget#Page {
    background: #ffffff; border: 1px solid #dce4ef; border-radius: 12px;
}
QFrame#Header QLabel, QFrame#Sidebar QLabel, QFrame#Footer QLabel, QWidget#Page QLabel {
    background: transparent; border: none;
}
QFrame#CalibrationCard { background: #f8fbff; border: 1px solid #d6e3f6; border-radius: 10px; }
QLabel#CalibrationPrompt { font-size: 19px; font-weight: 600; color: #203e65; }
QLabel#PulseCount { font-size: 28px; font-weight: 700; color: #1d4ed8; }
QLabel#CalibrationMessage { padding: 10px; border-radius: 6px; background: #eaf1ff; color: #264773; }
QLabel#CalibrationMessage[tone="error"] { background: #fff0ee; color: #96271d; }
QLabel#CalibrationMessage[tone="success"] { background: #e8f6ef; color: #196044; }
QFrame#ResultCard { background: #ffffff; border: 1px solid #dce4ef; border-radius: 8px; }
QLabel#HeaderTitle { font-size: 22px; font-weight: 700; color: #152c50; }
QLabel#Metadata { color: #52647a; font-size: 12px; }
QLabel#Eyebrow { color: #52647a; font-size: 11px; font-weight: 700; }
QLabel#PageTitle { font-size: 25px; font-weight: 700; color: #152c50; }
QLabel#Badge { background: #eaf1ff; color: #1e4bb8; border-radius: 7px; padding: 7px 11px; font-weight: 600; }
QLabel#Badge[tone="success"] { background: #e8f6ef; color: #196044; }
QLabel#Badge[tone="error"] { background: #fff0ee; color: #a52d24; }
QLabel#Badge[tone="muted"] { background: #eef2f7; color: #52647a; }
QLabel#ConnectionStatus { padding: 10px; color: #52647a; }
QLabel#ConnectionStatus[tone="success"] { color: #196044; }
QLabel#StepLabel { color: #41536d; font-size: 12px; background: transparent; }
QLabel#StepLabel[current="true"] { color: #194db8; font-weight: 600; }
QListWidget#StepNavigation { background: #ffffff; border: none; outline: none; padding: 0; }
QListWidget#StepNavigation::item { padding: 0; margin: 2px 0; border-radius: 7px; color: #41536d; }
QListWidget#StepNavigation::item:hover { background: #f0f5ff; }
QListWidget#StepNavigation::item:selected { background: #eaf1ff; color: #194db8; font-weight: 600; }
QListWidget#StepNavigation:disabled { background: #ffffff; }
QListWidget#StepNavigation::item:disabled { color: #687a91; }
QScrollArea { background: transparent; border: none; }
QSplitter::handle { background: transparent; width: 14px; }
QTextBrowser { background: #ffffff; color: #18263d; border: none; selection-background-color: #cfe0ff; selection-color: #142c51; }
QTextBrowser#TechnicalDetails { background: #f5f7fb; border: 1px solid #dce4ef; border-radius: 7px; font-family: monospace; }
QTextBrowser[tone="error"] { background: #fff3f1; color: #96271d; border-radius: 7px; }
QTextBrowser[tone="warning"] { background: #fff8e8; color: #735112; border-radius: 7px; }
QTextBrowser[tone="info"] { background: #f0f5ff; color: #264773; border-radius: 7px; }
QPushButton { background: #ffffff; color: #263d5c; border: 1px solid #ccd7e6; border-radius: 7px; padding: 10px 16px; font-weight: 600; min-height: 18px; }
QPushButton:hover { background: #f0f5ff; border-color: #7b9ed8; }
QPushButton:pressed { background: #e5edfb; }
QPushButton:focus, QToolButton:focus { border: 2px solid #2563eb; }
QPushButton#Primary { background: #2563eb; border-color: #2563eb; color: #ffffff; }
QPushButton#Primary:hover { background: #1d4ed8; border-color: #1d4ed8; }
QPushButton#Primary:pressed { background: #1e40af; }
QPushButton#Stop { background: #b42318; border-color: #b42318; color: #ffffff; }
QPushButton#Stop:hover { background: #922018; border-color: #922018; }
QPushButton:disabled, QPushButton#Primary:disabled { background: #f0f3f8; border-color: #e0e7ef; color: #78879a; }
QToolButton { background: #ffffff; color: #2555a6; border: 1px solid transparent; border-radius: 5px; padding: 7px; text-align: left; }
QToolButton:hover { background: #f0f5ff; }
QLineEdit, QDoubleSpinBox, QComboBox { background: #ffffff; color: #18263d; border: 1px solid #bfcde0; border-radius: 6px; padding: 8px 10px; min-height: 20px; selection-background-color: #cfe0ff; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 2px solid #2563eb; }
QLineEdit:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { background: #f3f6fa; color: #64748b; border-color: #dce4ef; }
QComboBox QAbstractItemView { background: #ffffff; color: #18263d; selection-background-color: #eaf1ff; selection-color: #194db8; border: 1px solid #ccd7e6; }
QCheckBox { color: #263d5c; spacing: 9px; padding: 8px 0; }
QCheckBox:disabled { color: #78879a; }
QCheckBox::indicator { width: 17px; height: 17px; }
QTabWidget::pane { background: #ffffff; border: 1px solid #dce4ef; border-radius: 8px; padding: 8px; }
QTabBar::tab { background: #f3f6fb; color: #52647a; padding: 10px 12px; border: 1px solid #dce4ef; border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #ffffff; color: #194db8; font-weight: 600; }
QTabBar::tab:hover { background: #eaf1ff; }
QProgressBar { background: #e9eef6; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: #2563eb; border-radius: 3px; }
QScrollBar:vertical { background: #f3f6fb; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #c5d0df; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #9eadc4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QToolTip { background: #ffffff; color: #18263d; border: 1px solid #ccd7e6; padding: 5px; }
'''


def apply_light_theme(application):
    application.setStyle('Fusion')
    application.styleHints().setColorScheme(Qt.ColorScheme.Light)
    application.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    palette = QPalette()
    colors = {
        QPalette.ColorRole.Window: BACKGROUND,
        QPalette.ColorRole.WindowText: INK,
        QPalette.ColorRole.Base: SURFACE,
        QPalette.ColorRole.AlternateBase: '#f5f7fb',
        QPalette.ColorRole.Text: INK,
        QPalette.ColorRole.Button: SURFACE,
        QPalette.ColorRole.ButtonText: INK,
        QPalette.ColorRole.BrightText: SURFACE,
        QPalette.ColorRole.Highlight: '#cfe0ff',
        QPalette.ColorRole.HighlightedText: '#142c51',
        QPalette.ColorRole.Link: '#1d4ed8',
        QPalette.ColorRole.LinkVisited: '#6941a5',
        QPalette.ColorRole.ToolTipBase: SURFACE,
        QPalette.ColorRole.ToolTipText: INK,
        QPalette.ColorRole.PlaceholderText: '#64748b',
        QPalette.ColorRole.Light: SURFACE,
        QPalette.ColorRole.Midlight: '#eef2f7',
        QPalette.ColorRole.Mid: '#ccd7e6',
        QPalette.ColorRole.Dark: '#64748b',
        QPalette.ColorRole.Shadow: '#34445c',
        QPalette.ColorRole.Accent: ACCENT,
    }
    for role, value in colors.items():
        palette.setColor(role, QColor(value))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor('#78879a'))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, QColor('#f3f6fa'))
    application.setPalette(palette)
    application.setFont(QFont('Sans Serif', 10))
    application.setStyleSheet(STYLESHEET)
    from matplotlib import rcParams
    from cycler import cycler
    rcParams.update({
        'figure.facecolor': SURFACE, 'figure.edgecolor': SURFACE, 'axes.facecolor': SURFACE,
        'savefig.facecolor': SURFACE, 'savefig.edgecolor': SURFACE, 'savefig.transparent': False,
        'text.color': INK, 'axes.labelcolor': MUTED, 'axes.edgecolor': '#ccd7e6',
        'xtick.color': MUTED, 'ytick.color': MUTED, 'grid.color': '#dce4ef',
        'legend.facecolor': SURFACE, 'legend.edgecolor': '#dce4ef',
        'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
        'axes.prop_cycle': cycler(color=['#2563eb', '#0f8b78', '#b65c16', '#8956ba']),
    })


def set_tone(widget, tone):
    if widget.property('tone') == tone:
        return
    widget.setProperty('tone', tone)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()
