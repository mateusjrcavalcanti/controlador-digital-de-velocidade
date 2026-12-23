import argparse
import sys
from app.core.persistence import default_data_dir


def main():
    parser = argparse.ArgumentParser(description='Digital Control Lab G2')
    parser.add_argument('--session', help='Reabrir session.json')
    parser.add_argument('--port', help='Porta CDC opcional')
    parser.add_argument('--data-dir', default=default_data_dir(), help='Pasta de dados (também configurável por DATA_DIR)')
    parser.add_argument('--check-installation', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from app.ui.main_window import MainWindow
    from app.ui.theme import apply_light_theme
    if args.check_installation:
        from app.hardware.dfu import DEFAULT_FIRMWARE, validate_binary
        from app.ui.content import CIRCUITS
        from app.ui.main_window import ROOT
        validate_binary(DEFAULT_FIRMWARE)
        for filename, *_ in CIRCUITS:
            if not (ROOT / 'docs/assets' / filename).is_file():
                parser.exit(1, f'Diagrama ausente no executável: {filename}\n')
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    application = QApplication(sys.argv)
    apply_light_theme(application)
    window = MainWindow(session=args.session, root=args.data_dir, port=args.port)
    window.show()
    if args.check_installation:
        application.processEvents()
        if window.grab().isNull():
            parser.exit(1, 'A interface não pôde ser renderizada.\n')
        window.hide()
        return
    sys.exit(application.exec())


if __name__ == '__main__': main()
