"""Assemble the Linux executable, firmware, source code, and academic artifacts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from app.export.bundle import export_bundle
from app.export.readme import DELIVERABLES_END, DELIVERABLES_START, END, START


def academic_files(root, require_complete):
    readme = (root / 'README.md').read_text(encoding='utf-8')
    deliverables = readme.partition(DELIVERABLES_START)[2].partition(DELIVERABLES_END)[0]
    results = readme.partition(START)[2].partition(END)[0]
    linked = dict.fromkeys(re.findall(
        r'\]\((docs/results/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.[A-Za-z0-9]+)\)',
        deliverables + '\n' + results,
    ))
    files = [root / path for path in linked]
    missing = [path.name for path in files if not path.is_file()]
    if missing:
        raise ValueError('Arquivos referenciados no README ausentes: ' + ', '.join(missing))

    sessions = [path for path in files if path.name == 'session.json']
    if len(sessions) > 1:
        raise ValueError('O README deve vincular uma única sessão experimental.')
    session = next(iter(sessions), None)
    if require_complete:
        video = re.search(r'\[(?:YouTube|Online)\]\(https?://[^\s)]+\)', deliverables)
        if not (session and any(path.suffix == '.pdf' for path in files) and video):
            raise ValueError('A entrega final precisa do PDF, da sessão FINAL e do link do vídeo no README.')
    if session:
        data = session.read_bytes()
        context = json.loads(data)
        manifest = json.loads(session.with_name('manifest.json').read_text(encoding='utf-8'))
        parameters = json.loads(session.with_name('parameters.json').read_text(encoding='utf-8'))
        if (manifest.get('session_sha256') != sha256(data).hexdigest()
                or manifest.get('session') != session.name
                or manifest.get('run_id') != context.get('run_id')
                or manifest.get('run_id') != session.parent.name
                or manifest.get('official') != context.get('official')
                or parameters != context.get('parameters')):
            raise ValueError('Os arquivos versionados da sessão não correspondem ao manifesto.')
        if require_complete:
            measured = [session.parent / 'raw' / f'{stage}.csv' for stage in (5, 9, 19, 20)]
            if (context.get('official') is not True or not all(path.is_file() for path in measured)
                    or not any(path.suffix == '.png' for path in files)):
                raise ValueError('A sessão FINAL precisa dos CSVs dos ensaios e dos gráficos publicados.')
    return files, session


def build_distribution(root, *, require_complete=False):
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise ValueError('O pacote do executável é destinado a Linux x86_64.')
    selected, session = academic_files(root, require_complete)
    dist = root / 'dist'
    app_folder = dist / 'app/digital-control-lab-g2'
    firmware = root / 'firmware/build/board/g2_h723.bin'
    pdf = root / 'relatorio/build/relatorio.pdf'
    for path in (app_folder / 'digital-control-lab-g2', firmware, pdf):
        if not path.is_file():
            raise FileNotFoundError(path)

    with TemporaryDirectory(dir=dist) as temporary:
        staging = Path(temporary) / 'g2-entrega'
        staging.mkdir()
        app = staging / 'digital-control-lab-g2-linux-x86_64.tar.gz'
        # tar keeps the executable bit and the library layout from PyInstaller.
        shutil.make_archive(str(app).removesuffix('.tar.gz'), 'gztar', root_dir=app_folder.parent,
                            base_dir=app_folder.name)
        subprocess.run(
            ['git', 'archive', '--format=zip', '--prefix=digital-control-lab-g2/',
             f'--output={staging / "codigo-fonte.zip"}', 'HEAD'],
            cwd=root, check=True,
        )
        shutil.copy2(firmware, staging / 'g2_h723.bin')
        published_pdf = next((path for path in selected if path.suffix == '.pdf'), None)
        shutil.copy2(published_pdf or pdf, staging / 'relatorio.pdf')
        if session:
            export_bundle(session, output=staging).replace(staging / 'g2-dados.zip')
        (staging / 'LEIA-ME.md').write_text(
            '# Distribuição Digital Control Lab G2\n\n'
            '- Extraia `digital-control-lab-g2-linux-x86_64.tar.gz` e execute '
            '`digital-control-lab-g2/digital-control-lab-g2` em uma sessão gráfica Linux.\n'
            '- `codigo-fonte.zip` contém o repositório com o README, o código Python e o firmware.\n'
            '- `g2_h723.bin` contém o firmware da placa WeAct STM32H723VGT6.\n'
            '- `relatorio.pdf` é o relatório compilado.\n'
            '- Quando houver dados publicados, `g2-dados.zip` reúne a sessão, os CSVs e as figuras. '
            'Os arquivos também estão em `docs/results/` no pacote de código-fonte.\n',
            encoding='utf-8',
        )
        for source in selected:
            if session and source.is_relative_to(session.parent):
                continue
            target = staging / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        zip_path = Path(temporary) / 'g2-entrega.zip'
        with ZipFile(zip_path, 'w', compression=ZIP_DEFLATED) as bundle:
            for path in sorted(staging.rglob('*')):
                if path.is_file():
                    bundle.write(path, path.relative_to(staging))
        outputs = dist / 'distribution'
        outputs.mkdir(exist_ok=True)
        for artifact in staging.iterdir():
            if artifact.is_file() and artifact.name != 'LEIA-ME.md':
                artifact.replace(outputs / artifact.name)
        if not session:
            (outputs / 'g2-dados.zip').unlink(missing_ok=True)
        zip_path.replace(outputs / zip_path.name)
        (outputs / 'g2-codigo-fonte.zip').unlink(missing_ok=True)
    return outputs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-complete', action='store_true',
                        help='Exige PDF, sessão FINAL e link do vídeo referenciados no README')
    args = parser.parse_args()
    try:
        print(build_distribution(Path(__file__).resolve().parents[2], require_complete=args.require_complete))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Não foi possível montar a distribuição. {exc}\n')
