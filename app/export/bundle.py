"""Package the selected experiment data for sharing and reproduction."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from app.core.experiment_context import ExperimentContext
from app.core.persistence import RunStore


def session_files(session, original, ctx):
    manifest = {
        'run_id': ctx.run_id,
        'official': ctx.official,
        'session_sha256': sha256(original).hexdigest(),
        'session': 'session.json',
    }
    files = {
        'session.json': original,
        'manifest.json': json.dumps(manifest, ensure_ascii=False, indent=2).encode(),
        'parameters.json': json.dumps(ctx.parameters, ensure_ascii=False, indent=2).encode(),
    }
    for relative, pattern in (('raw', '*.csv'), ('figures', '*.png')):
        for path in sorted((session.parent / relative).glob(pattern)):
            if path.is_file() and not path.is_symlink() and path.stem.isdecimal():
                files[f'{relative}/{path.name}'] = path.read_bytes()
    return files


def export_bundle(session=None, *, data_dir=None, output=None):
    store = RunStore(data_dir)
    session = store.select_session(session)
    original = session.read_bytes()
    ctx = ExperimentContext(**json.loads(original))
    run_id = store.path(ctx).name
    directory = Path(output).expanduser() if output else store.root / 'deliveries'
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / f'{run_id}.zip'
    files = session_files(session, original, ctx)

    with TemporaryDirectory(dir=directory) as temp:
        archive = Path(temp) / destination.name
        with ZipFile(archive, 'w', compression=ZIP_DEFLATED) as bundle:
            for name, data in files.items():
                # A sessão e os arquivos iguais devem produzir o mesmo ZIP.
                bundle.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
        archive.replace(destination)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', help='Caminho de session.json (padrão: execução FINAL)')
    parser.add_argument('--data-dir', type=Path, help='Pasta de dados (padrão: DATA_DIR ou experiments)')
    parser.add_argument('--output', type=Path, help='Pasta de saída (padrão: DATA_DIR/deliveries)')
    args = parser.parse_args()
    try:
        print(export_bundle(args.session, data_dir=args.data_dir, output=args.output))
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f'Não foi possível empacotar a sessão. {exc}\n')
