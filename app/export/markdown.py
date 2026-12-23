import json
from pathlib import Path
from app.core.workflow import TITLES
from app.ui.content import CONTENT, CIRCUITS


def export_markdown(ctx, path):
    from app.control.performance import assess_real, final_issues
    assessment=assess_real(ctx)
    parts = [f'# Digital Control Lab G2 — {ctx.run_id}',
             f'\nOrigem dos dados: **{ctx.mode}**. Resultado oficial: **{ctx.official}**.',
             '\nGrupo G2 — Hellian Sampaio, Mateus Jr. e Paulo Henrique\nTrabalho final de Sistemas de Controle II · Modalidade A (planta física) · Caminho 1 (identificação experimental e projeto discreto) · STM32H723 · PICDEM',
             '\n## Parâmetros adotados\n```json\n'+json.dumps(ctx.parameters, ensure_ascii=False, indent=2)+'\n```']
    parts.append('\n## Validação do desempenho real\n'+
                 ('**Requisitos reais atendidos.**' if assessment['meets_requirements'] else '**Atendimento aos requisitos reais não comprovado.**')+
                 '\nConcluir as etapas ou arquivar uma execução não equivale a aprovar o desempenho.\n```json\n'+
                 json.dumps(assessment,ensure_ascii=False,indent=2)+'\n```\n'+
                 '\n'.join('- '+issue for issue in final_issues(ctx)))
    for i, title in enumerate(TITLES, 1):
        result = ctx.results.get(str(i), {})
        compact = {k:v for k,v in result.items() if k not in ('samples', 'predicted', 'residuals')}
        parts.append(f'\n## {i:02d}. {title}\nEstado: {ctx.steps.get(str(i), "pendente")}\n')
        parts.append(CONTENT[i])
        if i == 1:
            for filename, caption, explanation in CIRCUITS:
                parts.append(f'\n### {caption}\n{explanation}\n\n![{caption}](assets/{filename})\n')
        parts.append('```json\n'+json.dumps(compact, ensure_ascii=False, indent=2)+'\n```')
        if result.get('samples'):
            parts.append(f'\nDados: [CSV](raw/{i}.csv) · {len(result["samples"])} amostras.\n')
        if (Path(path).parent / 'figures' / f'{i}.png').exists():
            parts.append(f'![Etapa {i}](figures/{i}.png)')
    parts.append('\n## Metadados de reprodução\n```json\n'+json.dumps(ctx.metadata, ensure_ascii=False, indent=2)+'\n```')
    parts.append('\n## Interface elétrica\nR1=4,7 kΩ, R2=7,5 kΩ: 5 V → 3,074 V. PA0 ← J7 Optical; PA2 → Q1/Q2 → J1 N2; PA1 → Q3/Q4 → J1 P1. GND comum. Validar pinagem BC547 e tensões antes da conexão.\n')
    Path(path).write_text('\n'.join(parts), encoding='utf-8')
