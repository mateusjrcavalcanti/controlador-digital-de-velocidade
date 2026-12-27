"""Update the repository README deliverables and results from a saved session."""

import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote, urlsplit

from app.core.experiment_context import ExperimentContext
from app.core.persistence import RunStore
from app.core.workflow import TITLES
from app.export.bundle import session_files
from app.export.figures import export_figures

START = '<!-- EXPERIMENT_RESULTS_START -->'
END = '<!-- EXPERIMENT_RESULTS_END -->'
DELIVERABLES_START = '<!-- EXPERIMENT_DELIVERABLES_START -->'
DELIVERABLES_END = '<!-- EXPERIMENT_DELIVERABLES_END -->'
REPOSITORY_VIDEO_URL = (
    'https://github.com/mateusjrcavalcanti/controlador-digital-de-velocidade'
    '/raw/refs/heads/main/video.mp4'
)
DRIVE_VIDEO_URL = 'https://drive.google.com/file/d/1AnE7xqxrDy5Xm4ZiYQDj8sWft71zdk9K/view?usp=sharing'

FIGURES = {
    '5': ('Caracterização estática', 'A varredura de subida e descida mostra a relação entre PWM e rotação.'),
    '6': ('Caracterização estática', 'A varredura de subida e descida mostra a relação entre PWM e rotação.'),
    '9': ('Identificação em malha aberta', 'O primeiro ciclo fornece os dados do ajuste. O segundo é reservado para validação.'),
    '12': ('Validação do modelo', 'A previsão livre é comparada com a RPM do trecho reservado.'),
    '15': ('Polos e zeros', 'O círculo unitário é a referência para analisar a estabilidade nominal.'),
    '17': ('Simulação em malha fechada', 'A resposta prevista incorpora a medição por pulsos e os limites de atuação.'),
    '19': ('Malha fechada na bancada', 'A resposta registrada inclui a partida e o rastreamento da referência.'),
    '20': ('Mudança de referência e perturbação', 'A telemetria mostra a transição de referência e a resposta durante o teste de perturbação.'),
    '21': ('Comparação real × simulado', 'As séries são alinhadas no início da atuação e comparadas no intervalo temporal comum.'),
}

METRICS = ('overshoot', 'Tp', 'Tacom', 'steady_error', 'saturation_percent')


def number(value, factor=1):
    return '—' if value is None else f'{value * factor:.7g}'.replace('.', ',')


def verdict(value):
    return {True: 'Atendido', False: 'Reprovado', None: 'Não avaliado'}[value]


def table(headers, rows):
    return [
        '| ' + ' | '.join(headers) + ' |',
        '| ' + ' | '.join('---' for _ in headers) + ' |',
        *['| ' + ' | '.join(row) + ' |' for row in rows],
        '',
    ]


def video_link(url):
    if not url:
        return None
    parsed = urlsplit(url)
    if parsed.scheme not in {'http', 'https'} or not parsed.hostname or any(c.isspace() for c in url):
        raise ValueError('O link do vídeo deve ser uma URL HTTP ou HTTPS válida.')
    return quote(url, safe=":/?#[]@!$&'*+,;=%~-._")


def results_markdown(ctx, completed, figures):
    parameters = ctx.parameters
    done = sum(ctx.steps.get(str(stage)) == 'done' for stage in range(1, len(TITLES) + 1))
    state = 'FINAL' if ctx.official else 'Sem marcação FINAL'
    lines = [
        '## 📈 Resultados experimentais', '',
        f'**Execução de bancada:** `{ctx.run_id}` · **{state}** · {done}/{len(TITLES)} etapas concluídas.', '',
        '### Configuração e identificação', '',
    ]
    calibration = completed.get('3', {})
    origin = calibration.get('origin') or parameters.get('calibration', {}).get('origin')
    ppr_source = {
        'measured': 'Aferido na execução',
        'reused': 'Aferição reaproveitada',
        'user_supplied': 'Informado pelo operador',
    }.get(origin, '—')
    ppr = calibration.get('PPR', parameters.get('PPR'))
    limits = parameters.get('duty_limits', [])
    lines += table(
        ('PPR', 'Origem do PPR', 'Ts (ms)', 'Teto de PWM (%)', 'Referência nominal (RPM)'),
        [(number(ppr), ppr_source, number(parameters.get('Ts'), 1000),
          number(limits[-1] if limits else None, 100), number(parameters.get('reference')))],
    )

    characterization = completed.get('5', {})
    if characterization:
        lines += table(
            ('PWM de partida (%)', 'PWM de sustentação (%)', 'Maior RPM medida nos patamares'),
            [(number(characterization.get('start_duty'), 100),
              number(characterization.get('sustain_duty'), 100), number(characterization.get('rpm_max')))],
        )

    model = completed.get('11', {})
    if all(key in model for key in ('a', 'b', 'offset')):
        lines += [
            'Modelo local `Gp(z) = b/(z − a)`, obtido por mínimos quadrados. '
            'O termo constante é usado na previsão de RPM absoluta.', '',
        ]
        lines += table(
            ('Coeficiente a', 'Coeficiente b', 'Termo constante', 'FIT (%)', 'RMSE (RPM)', 'Validação'),
            [(number(model['a']), number(model['b']), number(model['offset']),
              number(model.get('fit_percent')), number(model.get('rmse')),
              verdict(model.get('accepted')))],
        )
        physical = model.get('physical')
        if physical:
            lines += [
                f'O modelo físico estimou uma constante de tempo de **{number(physical.get("tau"), 1000)} ms**. '
                f'A validação pelos intervalos de pulso registrou FIT de **{number(physical.get("fit_percent"))}%**.', '',
            ]

    controller = completed.get('14', {})
    gains = controller.get('num', [])
    if len(gains) == 2:
        lines += [
            '### Controlador digital', '',
            'O PI usa a forma `u[k] = u[k−1] + q0·e[k] + q1·e[k−1]`, '
            'com `e[k] = r[k] − y[k]` e atuação limitada no STM32.', '',
        ]
        startup = controller.get('startup', {})
        lines += table(
            ('q0', 'q1', 'PWM inicial (%)', 'Estabilidade nominal'),
            [(number(gains[0]), number(gains[1]), number(startup.get('duty'), 100),
              verdict(controller.get('stable')))],
        )

    simulation = completed.get('17', {})
    closed_loop = completed.get('19', {})
    setpoint = completed.get('20', {})
    rows = []
    for label, metrics, passed in (
        ('Simulação', simulation.get('metrics'), simulation.get('meets_requirements')),
        ('Malha fechada real', closed_loop.get('metrics'), closed_loop.get('meets_requirements')),
        ('Mudança real de referência', setpoint.get('setpoint_metrics'),
         setpoint.get('setpoint_assessment', {}).get('meets_requirements')),
    ):
        if metrics:
            rows.append((label, *(number(metrics.get(key)) for key in METRICS), verdict(passed)))
    if rows:
        lines += ['### Desempenho', '']
        requirements = parameters.get('requirements', {})
        if requirements:
            lines += [
                f'Limites adotados de **{number(requirements.get("overshoot"))}%** de sobressinal, '
                f'**{number(requirements.get("Tacom"))} s** de acomodação e '
                f'**{number(requirements.get("steady_error"))} RPM** de erro médio em regime em valor absoluto.', '',
            ]
        lines += table(
            ('Resposta', 'Sobressinal (%)', 'Pico (s)', 'Acomodação ±2% (s)', 'Erro em regime (RPM)',
             'Saturação (%)', 'Requisitos'), rows,
        )
        lines += ['A mudança de referência é avaliada antes da perturbação. '
                  'O erro em regime é a referência menos a média do trecho final.', '']

    disturbance = setpoint.get('disturbance', {})
    if setpoint.get('setpoint') is not None:
        lines += [f'A mudança de referência levou o controlador a **{number(setpoint["setpoint"])} RPM**.', '']
    if disturbance:
        lines += ['### Perturbação e recuperação', '']
        if disturbance.get('type') == 'programmed_actuator_bias':
            lines += [
                f'O comando programado aplicou um viés solicitado de **{number(disturbance.get("requested_delta"), 100)} '
                f'pontos percentuais** no PWM durante **{number(disturbance.get("duration"))} s**.',
                '',
            ]
        elif disturbance.get('type') == 'external_manual':
            lines += ['A sessão registra uma perturbação externa confirmada pelo operador.', '']
        recovery = disturbance.get('recovery_metrics', {})
        if recovery:
            lines += table(
                ('Recuperação confirmada', 'Acomodação após retirada (s)', 'Desvio máximo (RPM)'),
                [(verdict(disturbance.get('recovered')), number(recovery.get('Tacom')),
                  number(recovery.get('peak_deviation_RPM')))],
            )

    comparison = completed.get('21', {})
    if comparison.get('rmse') is not None:
        lines += [
            f'A comparação entre as curvas real e simulada obteve RMSE de **{number(comparison["rmse"])} RPM** '
            f'no intervalo comum de **{number(comparison.get("overlap_seconds"))} s**.', '',
        ]

    if figures:
        lines += ['### Gráficos da execução', '']
        for stage, path in figures.items():
            title, explanation = FIGURES[stage]
            lines += [f'#### {title}', '', explanation, '', f'![{title}]({path})', '']
    return '\n'.join(lines).rstrip()


def deliverables_markdown(pdf, video, local_video, session_dir):
    videos = []
    if local_video:
        videos.append(f'[Baixar MP4]({REPOSITORY_VIDEO_URL})')
    if video:
        label = 'YouTube' if urlsplit(video).hostname in {'youtu.be', 'youtube.com', 'www.youtube.com'} else 'Online'
        videos.append(f'[{label}]({video})')
    videos.append(f'[Google Drive]({DRIVE_VIDEO_URL})')
    return '\n'.join([
        '## 📦 Entregáveis', '',
        f'- [Relatório acadêmico em PDF]({pdf})' if pdf else '- Relatório em PDF ainda não incluído.',
        ' · '.join(['- Vídeo de demonstração', *videos]),
        '- Código-fonte da [aplicação](app/) e do [firmware](firmware/) · [Fonte do relatório em LaTeX](relatorio/relatorio.tex)',
        f'- [Dados, CSVs e figuras da execução]({session_dir}/)',
        f'- [Sessão para reprodução]({session_dir}/session.json)',
    ])


def update_readme(session=None, *, root=None, data_dir=None, pdf=None, video_url=None):
    root = Path(root) if root is not None else Path(__file__).resolve().parents[2]
    readme = root / 'README.md'
    original = readme.read_bytes()
    start = START.encode()
    end = END.encode()
    if original.count(start) != 1 or original.count(end) != 1 or original.index(start) > original.index(end):
        raise ValueError('O README precisa de um único par de marcadores de resultados na ordem esperada.')
    before, _, previous = original.partition(start)
    previous, _, after = previous.partition(end)
    delivery_start = DELIVERABLES_START.encode()
    delivery_end = DELIVERABLES_END.encode()
    if (original.count(delivery_start) != 1 or original.count(delivery_end) != 1
            or delivery_start not in before or delivery_end not in before
            or before.index(delivery_start) > before.index(delivery_end)):
        raise ValueError('O README precisa dos marcadores dos entregáveis antes dos resultados.')
    if data_dir is None:
        data_dir = os.environ.get('DATA_DIR') or root / 'experiments'
    store = RunStore(data_dir)
    selected = store.select_session(session)
    session_bytes = selected.read_bytes()
    ctx = ExperimentContext(**json.loads(session_bytes))
    store.path(ctx)  # Validates the identifier before displaying it in Markdown.
    video = video_link(video_url)
    published_pdf = root / 'docs/results/relatorio.pdf'
    pdf_path = Path(pdf).expanduser() if pdf is not None else published_pdf
    if pdf is None and not pdf_path.is_file():
        pdf_path = root / 'relatorio/build/relatorio.pdf'
    if pdf is not None and not pdf_path.is_file():
        raise FileNotFoundError(pdf_path)
    completed = {key: result for key, result in ctx.results.items() if ctx.steps.get(key) == 'done'}
    session_dir = f'docs/results/{ctx.run_id}'
    figures = {}
    with TemporaryDirectory(dir=root) as temporary:
        temporary = Path(temporary)
        plot_results = {key: completed[key] for key in FIGURES if key in completed}
        characterization = plot_results.pop('5', {})
        if '6' not in plot_results and characterization.get('points'):
            plot_results['5'] = {'points': characterization['points']}
        if plot_results:
            export_figures(replace(ctx, results=plot_results), temporary)
        files = session_files(selected, session_bytes, ctx)
        for stage in FIGURES:
            image = temporary / f'{stage}.png'
            if image.is_file():
                files[f'figures/{stage}.png'] = image.read_bytes()
                figures[stage] = f'{session_dir}/figures/{stage}.png'
        artifacts = {}
        for name, data in files.items():
            source = temporary / 'session' / name
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_bytes(data)
            artifacts[f'{session_dir}/{name}'] = source
        pdf_link = None
        if pdf_path.is_file():
            pdf_bytes = pdf_path.read_bytes()
            if not pdf_bytes.startswith(b'%PDF-'):
                raise ValueError(f'O arquivo {pdf_path} não é um PDF.')
            pdf_link = 'docs/results/relatorio.pdf'
            if pdf_path.resolve() != published_pdf.resolve():
                artifacts[pdf_link] = temporary / 'relatorio.pdf'
                artifacts[pdf_link].write_bytes(pdf_bytes)
        if selected.read_bytes() != session_bytes:
            raise ValueError('A sessão mudou durante a geração. Gere novamente após concluir a gravação.')
        newline = '\r\n' if b'\r\n' in original else '\n'
        body = results_markdown(ctx, completed, figures).replace('\n', newline)
        deliverables = deliverables_markdown(pdf_link, video, (root / 'video.mp4').is_file(), session_dir)
        deliverables = deliverables.replace('\n', newline)
        before = (before.partition(delivery_start)[0] + delivery_start
                  + (newline * 2 + deliverables + newline * 2).encode()
                  + delivery_end + before.partition(delivery_end)[2])
        report = temporary / 'README.md'
        report.write_bytes(before + start + (newline * 2 + body + newline * 2).encode() + end + after)
        for relative, artifact in artifacts.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            artifact.replace(target)
        report.replace(readme)

    old_artifacts = set(re.findall(
        r'\]\((docs/results/(?:[0-9]+-[0-9a-f]{16}\.png|relatorio-[0-9a-f]{16}\.pdf|sessao-[0-9a-f]{16}\.zip))\)',
        previous.decode(),
    ))
    for relative in old_artifacts.difference(artifacts):
        if relative.encode() not in before + after:
            (root / relative).unlink(missing_ok=True)
    return readme


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', help='Caminho de session.json (padrão: execução FINAL)')
    parser.add_argument('--data-dir', type=Path, help='Pasta de dados (padrão: DATA_DIR ou experiments)')
    parser.add_argument('--pdf', type=Path, help='PDF para publicar em docs/results/relatorio.pdf')
    parser.add_argument('--video-url', default=os.environ.get('VIDEO_URL'), help='Link do vídeo (também configurável por VIDEO_URL)')
    arguments = parser.parse_args()
    try:
        print(update_readme(arguments.session, data_dir=arguments.data_dir, pdf=arguments.pdf, video_url=arguments.video_url))
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f'Não foi possível gerar o README. {exc}\n')
