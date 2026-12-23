"""Reassess a saved experiment in a separate directory, without device I/O."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from app.control.analysis import identify, simulate_cases
from app.control.measurement import align_closed_loop
from app.control.performance import assess_real, evaluate_requirements
from app.core.experiment_context import ExperimentContext, software_metadata
from app.core.persistence import RunStore


def review_session(session, output=None):
    source = Path(session).resolve()
    output = Path(output).resolve() if output else source.parents[2]/'reviews'/source.parent.name
    if output == source.parent or source.parent in output.parents:
        raise ValueError('A revisão deve ficar fora do diretório da execução original.')
    original = source.read_bytes()
    ctx = ExperimentContext(**json.loads(original))
    r, p = ctx.results, ctx.parameters
    real, alignment = (r['19']['samples'], r['19']['alignment']) if r['19'].get('alignment') else align_closed_loop(r['19']['samples'], p['reference'])
    assessment = assess_real(ctx)
    cases = simulate_cases(r['11'], r['14'], p['reference'], max(6., 3*p['requirements']['Tacom']),
                           p['duty_limits'], {'PPR':p['PPR'], 'timeout':1.}, r['5'])
    simulations = [{'phase':case['sensor_model']['initial_phase'], 'metrics':case['metrics'],
                    **evaluate_requirements(case['metrics'], p['requirements'])} for case in cases]
    model_review = identify(r['9']['samples'], p['Ts'])
    report = {'run_id':ctx.run_id, 'source_session':str(source),
              'review_software':software_metadata(),
              'source_sha256':hashlib.sha256(original).hexdigest(),
              'original_final':ctx.official, 'original_metrics':r['19']['metrics'],
              'real':assessment, 'alignment':alignment,
              'model_validation':{key:model_review[key] for key in
                                  ('accepted','validation_dynamic','criterion','warning','fit_percent','rmse')},
              'updated_simulation_cases':simulations,
              'note':'Reanálise, sem alterar a execução original. As simulações revisadas usam o modelo antigo e não o aprovam para novos ensaios.'}
    output.mkdir(parents=True, exist_ok=True)
    (output/'review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(10,7)); FigureCanvasAgg(fig)
    ax, duty=fig.subplots(2,1,sharex=True)
    times=np.asarray([s['t']-real[0]['t'] for s in real])
    ax.plot(times,[s['y'] for s in real],label='Bancada, alinhada à atuação',color='#2459d3')
    ax.axhline(p['reference'],label='Referência',color='#008875',linestyle='--')
    for i,case in enumerate(cases):
        ax.plot([s['t'] for s in case['samples']],[s['y'] for s in case['samples']],
                alpha=.65,linewidth=1,label=f'Simulação aproximada, fase {simulations[i]["phase"]:g}')
    duty.plot(times,[s['u']*100 for s in real],color='#2459d3',label='PWM real')
    ax.set_ylabel('RPM'); duty.set_ylabel('PWM [%]'); duty.set_xlabel('Tempo após início da atuação [s]')
    for panel in (ax,duty): panel.grid(alpha=.25); panel.legend(fontsize=8)
    fig.suptitle(f'Reanálise — {ctx.run_id}\nModelo antigo; simulação revisada não constitui aprovação física')
    fig.tight_layout(); fig.savefig(output/'response.png',dpi=150)
    rows=['# Reanálise do experimento '+ctx.run_id, '', report['note'], '',
          '## Desempenho real alinhado', '',
          '| Métrica | Valor salvo | Valor alinhado | Limite | Atende |',
          '| --- | ---: | ---: | ---: | --- |']
    for key,check in assessment.get('checks',{}).items():
        rows.append(f'| {key} | {r["19"]["metrics"].get(key)} | {check["observed"]} | {check["limit"]} | {"Sim" if check["passed"] else "Não"} |')
    rows += ['',f'Prefixo anterior à atuação: {alignment.get("discarded_prefix_seconds",0):.6g} s. '+
             ('Alinhamento estimado para firmware antigo.' if alignment.get('estimated') else 'Alinhamento pelo índice confirmado pelo firmware.'),
             '', '## Validação do modelo', '', model_review['criterion'], '',
             f'Validação dinâmica independente: {model_review["validation_dynamic"]}. Modelo aceito: {model_review["accepted"]}.',
             '', '## Simulação com sensor e curva estática', '',
             'Mesmos coeficientes antigos, com medição por pulsos, retenção, timeout, velocidade não negativa e curvas de partida/sustentação. '+
             'A constante de tempo identificada localmente é uma aproximação fora daquela faixa. Nenhum novo parâmetro físico foi aferido.',
             '', '```json',json.dumps(simulations,ensure_ascii=False,indent=2),'```','',
             '![Comparação revisada](response.png)', '',
             '## Próximo ensaio', '',
             'Preservar esta execução como histórico. Em uma execução nova, refazer a identificação com dois ciclos de degraus, '+
             'validar o segundo ciclo, revisar a sintonia com o sensor simulado e somente então verificar o desempenho real.', '',
             f'Fonte: `{source}`. SHA-256: `{report["source_sha256"]}`.']
    (output/'review.md').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    return output, report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', help='Caminho de session.json (padrão: execução FINAL)')
    parser.add_argument('--output')
    parser.add_argument('--data-dir', type=Path, help='Pasta de dados (padrão: DATA_DIR ou experiments)')
    args=parser.parse_args()
    store = RunStore(args.data_dir)
    try:
        session = store.select_session(args.session)
        output = args.output
        if output is None:
            output = store.root / 'reviews' / store.path(store.load(session)).name
        directory,_=review_session(session,output)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f'Não foi possível revisar a sessão. {exc}\n')
    print(directory/'review.md')
