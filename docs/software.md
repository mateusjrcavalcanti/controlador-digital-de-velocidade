# Software e processo experimental

O STM32 executa o controle de velocidade na bancada. A aplicação Python configura a placa, conduz o roteiro e exibe a referência r[k], a rotação y[k] e o PWM aplicado u[k], incluindo as amostras em saturação. A simulação roda no computador durante o projeto para prever a resposta antes do ensaio físico. [Firmware e protocolo USB CDC](firmware.md)

```mermaid
flowchart LR
    M["Motor e ponte PICDEM"] --> S["Sensor óptico"]
    S --> T["STM32 · captura, PI e PWM"]
    T --> M
    T <-->|USB CDC| P["Qt · operação e telemetria"]
    P --> A["Python · identificação, projeto e simulação"]
    P --> R["Sessão experimental"]
    A --> R
```

| Módulo | Responsabilidade |
|---|---|
| `app/ui/` | Interface Qt com tema claro, navegação, formulários e gráficos ao vivo |
| `app/core/` | Dependências das etapas, aquisição, calibrações e persistência das sessões |
| `app/hardware/` | Descoberta de portas, comunicação USB CDC e gravação por DFU |
| `app/control/` | Alinhamento, identificação, sintonia, simulação e métricas |
| `app/export/` | Exportação de dados, figuras, Markdown, revisão e geração do README |

A interface utiliza PySide6, Matplotlib e pyserial. Os cálculos usam NumPy, SciPy e python-control 0.10.2. O ambiente Python é criado pelo alvo `make setup`. O alvo padrão `make` abre uma nova sessão, e `make run ARGS="--session caminho/session.json"` reabre uma execução salva.

## Roteiro de 22 etapas

| Etapa | Função |
|---|---|
| 01 · Apresentação e interface elétrica | Apresenta a montagem e o condicionamento de sinais. |
| 02 · Firmware e conexão | Lista portas CDC e oferece conexão, reconexão e gravação. |
| 03 · Calibração do sensor | Mede o PPR por contagem ou adota um valor salvo ou informado, registrando a origem. |
| 04 · Como a RPM é medida | Explica a conversão por período e o retorno a zero após ausência de pulsos. |
| 05 · Caracterização estática | Mede RPM em função do PWM em subida e descida, dentro dos limites adotados. |
| 06 · Análise da caracterização | Estima partida, sustentação, faixa de trabalho e constante de tempo preliminar. |
| 07 · Período de amostragem | Recomenda Ts e registra o valor adotado. |
| 08 · Plano de identificação | Define os níveis de PWM e a duração dos dois ciclos. |
| 09 · Malha aberta | Executa os degraus e registra os sinais e o contador do sensor. |
| 10 · Dados experimentais | Apresenta a série medida e os indicadores da aquisição. |
| 11 · Identificação da planta | Ajusta o modelo discreto e estima a dinâmica física a partir dos intervalos de pulso. |
| 12 · Validação do modelo | Compara a previsão com a sequência reservada e verifica os critérios de ajuste. |
| 13 · Requisitos de desempenho | Registra limites de sobressinal, acomodação e erro médio em regime. |
| 14 · Projeto do controlador | Calcula o PI nominal e sintoniza os ganhos. |
| 15 · Análise do controlador | Apresenta polos, zeros e estabilidade nominal. |
| 16 · Equação a diferenças | Expõe coeficientes, estados e limites usados no STM32. |
| 17 · Simulação em malha fechada | Verifica a resposta simulada com sensor e saturação. |
| 18 · Configuração do STM32 | Envia PPR, Ts, limites e controlador com o motor parado. |
| 19 · Malha fechada real | Captura a partida para a referência nominal e mede o desempenho. |
| 20 · Mudança de referência e perturbação | Mede a transição entre referências e o retorno à faixa após a perturbação. |
| 21 · Comparação real × simulado | Alinha as curvas, calcula o erro e apresenta as métricas. |
| 22 · Exportação | Consolida a sessão, os CSVs, as figuras, o Markdown e os registros do ensaio. |

Na calibração medida, a aplicação registra três contagens de cinco voltas. O PPR adotado é confirmado pelo STM32 e a sessão distingue aferição nova, aferição reaproveitada e valor informado. A leitura ao vivo na etapa 3 pode ser consultada após aplicar o valor. O limite de PWM da etapa 5 é configurável em porcentagem. As etapas que movimentam o motor usam os parâmetros já adotados e enviam a parada no encerramento da aquisição. O botão **PARAR** interrompe a aquisição e tem prioridade sobre comandos pendentes.

## Identificação, projeto e comparação

A malha aberta aplica dois ciclos de degraus. O primeiro ajusta por mínimos quadrados os coeficientes de `y[k+1] = a·y[k] + b·u[k] + c`, cujo modelo local é `Gp(z) = b/(z−a)`. O segundo ciclo fornece dados independentes para previsão livre. O critério de validação é FIT de pelo menos 70% e RMSE inferior a 10% da excursão de saída no ciclo reservado. O ajuste da dinâmica física estima a constante de tempo separadamente da retenção da RPM entre pulsos, usando a integral da velocidade no intervalo de cada pulso.

O PI nominal é obtido por alocação de polos com `D(z) = (q0·z + q1)/(z−1)`. A sintonia varia os ganhos proporcional e integral de forma independente e verifica partida e mudança de referência em 20 fases iniciais do sensor. A simulação incorpora a curva PWM × RPM, a zona morta, a medição por pulsos e a saturação. A equação embarcada usa a saída anterior e os erros atual e anterior. A partida usa PWM inicial estimado pela curva estática até o sensor fornecer duas bordas válidas, quando o firmware inicializa os estados do PI.

A comparação alinha as séries pelo primeiro índice de atuação confirmado pelo STM32 e usa seu intervalo temporal comum. A acomodação é medida pela entrada definitiva na faixa de ±2% da referência dentro da aquisição. O erro permanente usa a média dos últimos 10% das amostras. São registrados também sobressinal, tempo de pico e saturação. Na etapa 20, o modo programado reduz o PWM real em cinco pontos percentuais por um segundo. A saída do PI e a atuação registrada comprovam a aplicação da perturbação. O modo manual registra o instante confirmado pelo operador.

## Reexecução e dependências

Ao revisitar uma etapa concluída, a interface mostra o resultado salvo. A reexecução é oferecida quando há nova medição, revisão de entrada, restauração da configuração da placa ou regeneração de arquivos. Os cálculos dependentes são atualizados depois que os dados de entrada mudam. Uma alteração confirmada arquiva os resultados substituídos com os parâmetros usados naquela tentativa.

| Ação | Consequência |
|---|---|
| Reconectar à placa | Restaura a comunicação e permite reenviar a configuração antes do próximo ensaio. |
| Refazer a calibração ou a caracterização | Atualiza a medição de origem e torna pendentes os resultados que dependiam dela. |
| Alterar Ts | Exige nova aquisição em malha aberta, modelo, projeto e validação. O plano de degraus é preservado. |
| Repetir a malha aberta | Atualiza os dados para o ajuste, a validação e os ensaios dependentes. |
| Alterar requisitos | Refaz projeto, simulação e ensaios dependentes, mantendo a planta identificada. |
| Reenviar a configuração do STM32 | Restaura os parâmetros na placa e preserva as aquisições salvas. |
| Repetir malha fechada ou teste de referência | Atualiza o ensaio escolhido, a comparação e a exportação. |
| Regenerar a exportação | Recria arquivos derivados da sessão gravada. |

O ciclo reservado faz parte do método de identificação. Uma repetição pode fornecer dados após uma interrupção, testar um ajuste ou confirmar um resultado. A ausência de pulsos em um patamar de identificação na faixa capaz de girar interrompe a aquisição e preserva a telemetria registrada até então. A ocorrência da atuação da proteção da PICDEM está descrita na documentação da montagem. [Hardware e ocorrência na bancada](hardware.md)

## Dados, reprodução e entrega

Cada sessão fica em `DATA_DIR/runs/ID/`, com `session.json`, parâmetros, resultados, CSVs em `raw/`, figuras em `figures/`, telemetria e eventos em `logs/` e o relatório de acompanhamento em `experiment.md`. Aferições reutilizáveis ficam em `DATA_DIR/calibrations/`. O padrão de `DATA_DIR` é `experiments/`. A configuração vale para a aplicação e os alvos de exportação do Makefile. A opção `--data-dir` substitui esse valor em uma chamada específica.

| Alvo | Resultado |
|---|---|
| `make reproduce ARGS="caminho/session.json"` | Figuras e Markdown derivados da execução salva |
| `make review ARGS="caminho/session.json"` | Reanálise em diretório separado |
| `make report ARGS="caminho/session.json"` | Resultados no README e arquivos versionáveis em `docs/results/` |

A marcação **FINAL** indica que as 22 etapas foram concluídas e que o modelo, a simulação e os ensaios reais passaram nos critérios da aplicação. Ela exige início de atuação confirmado, desempenho aprovado na malha fechada e na mudança de referência, além de recuperação confirmada após a perturbação. A sessão marcada permanece disponível para consulta e regeneração dos arquivos. Novos ensaios são registrados em outra sessão.

Os alvos de exportação usam a referência FINAL quando nenhum caminho de sessão é informado. Um caminho explícito permite apresentar também uma sessão parcial com resultados disponíveis. `make report` atualiza a seção de resultados do README e grava `session.json`, `manifest.json`, `parameters.json`, `raw/` e `figures/` em `docs/results/<id-da-execução>/`. Esses arquivos entram descompactados no commit. O alvo `make entrega` gera um ZIP com os dados em `DATA_DIR/deliveries/`.

Os links dos entregáveis aparecem no início do [README](../README.md). Os comandos de geração e exportação estão na seção [Resultados e entrega](../README.md#-resultados-e-entrega).

## Distribuição

O fluxo **Distribuição G2** executa ao publicar uma Release no GitHub, ao enviar uma tag `v*` ou por acionamento manual no GitHub Actions. O runner Ubuntu 24.04 x86_64 compila o aplicativo, o firmware STM32 e o relatório LaTeX. O artefato **digital-control-lab-g2** contém:

| Arquivo | Conteúdo |
|---|---|
| `digital-control-lab-g2-linux-x86_64.tar.gz` | Aplicativo executável e suas bibliotecas em uma pasta do PyInstaller |
| `codigo-fonte.zip` | Código e documentação do commit compilado, incluindo resultados versionados |
| `g2_h723.bin` | Binário do firmware para a placa WeAct STM32H723VGT6 |
| `relatorio.pdf` | PDF compilado, ou o PDF já vinculado à entrega no README |
| `g2-dados.zip` | Sessão, parâmetros, CSVs e figuras empacotados a partir de `docs/results/<id-da-execução>/` |
| `g2-entrega.zip` | Pacote com o código, o executável, o firmware, o relatório e o ZIP de dados |

O pacote do programa é distribuído em `.tar.gz` para preservar permissões e o layout das bibliotecas. No Linux compatível, execute `digital-control-lab-g2/digital-control-lab-g2` da pasta extraída. O aplicativo empacotado usa `$XDG_DATA_HOME/digital-control-lab-g2` ou `~/.local/share/digital-control-lab-g2` por padrão. `DATA_DIR` e `--data-dir` continuam disponíveis. A gravação pela interface usa o `dfu-util` instalado no sistema.

Os artefatos ficam na página da execução do workflow. Ao publicar uma Release no GitHub, o workflow valida os vínculos do README para o PDF, a sessão FINAL e o vídeo, gera os pacotes a partir do commit da tag e anexa os arquivos que ainda faltam na Release. O modo manual também pode validar a entrega de uma tag existente e anexar os pacotes a um **rascunho de Release** para publicação posterior.

Localmente, as dependências de empacotamento são instaladas com `.venv/bin/python -m pip install -r requirements-build.txt`. Em Linux x86_64, com a ferramenta ARM e a distribuição LaTeX configuradas, `make distribution` gera os mesmos arquivos em `dist/distribution/`. O pacote de fontes é gerado a partir do commit atual.
