"""Regenerate report figures from a saved session, without connecting hardware."""
import argparse
from pathlib import Path
from app.core.persistence import RunStore
from app.export.figures import export_figures

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', help='Caminho de session.json (padrão: execução FINAL)')
    parser.add_argument('--data-dir', type=Path, help='Pasta de dados (padrão: DATA_DIR ou experiments)')
    args = parser.parse_args()
    store = RunStore(args.data_dir)
    try:
        session = store.select_session(args.session)
        ctx = store.load(session)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f'Não foi possível reproduzir a sessão. {exc}\n')
    path = session.parent
    export_figures(ctx, path/'figures')
    from app.export.markdown import export_markdown
    export_markdown(ctx, path/'experiment.md')
    print(path/'figures')
