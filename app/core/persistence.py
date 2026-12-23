import csv
import json
import os
import re
import sys
from pathlib import Path
from app.core.experiment_context import ExperimentContext


def default_data_dir():
    configured = os.environ.get('DATA_DIR')
    if configured:
        return Path(configured).expanduser()
    if getattr(sys, 'frozen', False):
        user_data = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
        return user_data / 'digital-control-lab-g2'
    return Path('experiments')


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temp, path)


class RunStore:
    def __init__(self, root=None):
        self.root = Path(root).expanduser() if root is not None else default_data_dir()
        from app.core.calibrations import CalibrationStore
        self.calibrations = CalibrationStore(self.root)

    def path(self, ctx):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', ctx.run_id):
            raise ValueError('Identificador de execução inválido.')
        return self.root / 'runs' / ctx.run_id

    def select_session(self, session=None):
        if session is not None:
            return Path(session).expanduser().resolve()
        reference = self.root / 'final/reference.json'
        if not reference.is_file():
            raise ValueError(f'Ainda não há execução FINAL em {self.root}. Informe uma sessão salva.')
        run_id = json.loads(reference.read_text(encoding='utf-8'))['run_id']
        return (self.path(ExperimentContext(run_id=run_id)) / 'session.json').resolve()

    def save(self, ctx):
        path = self.path(ctx)
        session = path/'session.json'
        if session.exists():
            previous = json.loads(session.read_text(encoding='utf-8'))
            if previous.get('official'):
                if previous != ctx.to_dict():
                    raise ValueError('Execução FINAL é imutável. Inicie uma nova execução.')
                # Opening/closing a historical final must not regenerate its report.
                return path
        for name in ('raw', 'processed', 'figures', 'logs'):
            (path / name).mkdir(parents=True, exist_ok=True)
        write_json(path / 'session.json', ctx.to_dict())
        write_json(path / 'parameters.json', ctx.parameters)
        write_json(path / 'results.json', ctx.results)
        write_json(path / 'logs/events.json', ctx.events)
        for name, result in ctx.results.items():
            if isinstance(result, dict) and result.get('samples'):
                rows = result['samples']
                with (path / 'raw' / f'{name}.csv').open('w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
        import shutil
        assets = Path(__file__).resolve().parents[2] / 'docs/assets'
        shutil.copytree(assets, path/'assets', dirs_exist_ok=True)
        from app.export.markdown import export_markdown
        export_markdown(ctx, path / 'experiment.md')
        return path

    def load(self, path):
        ctx = ExperimentContext(**json.loads(Path(path).read_text(encoding='utf-8')))
        return ctx

    def mark_final(self, ctx):
        from app.control.performance import final_issues
        issues = final_issues(ctx)
        if issues:
            raise ValueError('Execução não elegível para FINAL: '+' '.join(issues))
        ctx.official = True
        self.save(ctx)
        write_json(self.root / 'final' / 'reference.json', {'run_id': ctx.run_id, 'session': str(self.path(ctx).resolve() / 'session.json')})
