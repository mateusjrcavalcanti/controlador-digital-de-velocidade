# Bancada virtual

> **O projeto foi validado em hardware físico.** Este simulador foi criado para que os integrantes sem acesso à placa e à bancada pudessem contribuir. Os resultados do relatório vêm dos ensaios reais, não daqui.

A bancada virtual executa o arquivo original `firmware/src/g2.c` no navegador, ligado a um motor simulado. O controle, a partida, a perturbação e as proteções são os do firmware. O motor e o sensor seguem o modelo de `app/control/simulation.py`, com os parâmetros identificados na sessão FINAL.

Abra [`simulador/bancada-virtual-g2.html`](../simulador/bancada-virtual-g2.html) em um navegador, a partir de uma cópia local do repositório. O arquivo funciona sem instalação e sem internet.

| Aba | Função |
|---|---|
| Operar ao vivo | Liga e para o motor, muda a referência, aplica a perturbação e testa as proteções. |
| Comparar com a bancada real | Sobrepõe a simulação aos ensaios das etapas 19 e 20 e apresenta as métricas. |

## Comparação com os ensaios reais

O critério é o mesmo da validação do modelo: FIT de pelo menos 70% e RMSE inferior a 10% da excursão de velocidade. A comparação usa 20 posições iniciais do disco, porque a posição na bancada não foi registrada.

| Trecho | FIT (%) | RMSE (RPM) | Posições dentro do critério |
|---|---|---|---|
| Partida até 913 RPM | 55,1 a 89,8 | 11,1 a 48,8 | 13 de 20 |
| Mudança de referência | 70,7 a 88,8 | 9,9 a 25,9 | 20 de 20 |
| Ensaio completo da etapa 20 | 87,8 a 95,7 | 12,1 a 33,9 | 20 de 20 |

Na partida, a posição do disco define quando chegam os primeiros pulsos e desloca a curva no tempo. O RMSE ficou abaixo de 10% da excursão nas 20 posições. Os requisitos de sobressinal, acomodação e erro em regime foram atendidos em todas elas.

| Medida | Bancada real | Bancada virtual |
|---|---|---|
| Sobressinal na partida | 1,12% | 0,68 a 2,60% |
| Acomodação na partida | 0,289 s | 0,261 a 0,317 s |
| Sobressinal na mudança de referência | 1,87% | 1,56 a 1,59% |
| Acomodação na mudança de referência | 0,289 s | 0,196 a 0,215 s |

## Limites

- O motor simulado foi ajustado com a caracterização e o ensaio em malha aberta. Dos ensaios em malha fechada saiu apenas a diferença entre as duas marcas do disco.
- Na mudança de referência, o motor real acomoda mais devagar que o simulado.
- USB CDC, temporizadores do STM32, transistores e ponte H não são simulados.
- A bancada virtual complementa os ensaios e não substitui a validação física.

## Gerar e verificar

```sh
.venv/bin/python -m pip install -r requirements-simulador.txt
make simulador
make simulador-teste
```

`make simulador` compila o firmware para WebAssembly e atualiza o HTML. Execute-o após alterar o firmware ou a interface do simulador. `make simulador-teste` requer Node.js, repete a comparação acima e confere o corte do motor quando o PC ou o sensor deixa de responder.
