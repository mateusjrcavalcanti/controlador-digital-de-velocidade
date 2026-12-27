# ⚙️ Controle digital de velocidade de motor CC

![Python](https://img.shields.io/badge/Python-aplica%C3%A7%C3%A3o-3776AB?logo=python&logoColor=white)
![Qt](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)
![C11](https://img.shields.io/badge/C11-firmware-00599C?logo=c&logoColor=white)
![STM32](https://img.shields.io/badge/STM32-H723VGT6-03234B?logo=stmicroelectronics&logoColor=white)
![PICDEM](https://img.shields.io/badge/PICDEM-DM163029-BF2230)
![USB CDC](https://img.shields.io/badge/USB-CDC-536471)

Trabalho final de **Sistemas de Controle II**, desenvolvido pelo **Grupo G2** do curso de Engenharia de Computação da **UNIVASF**. O projeto segue as especificações do grupo para a **Modalidade A**, que envolve o controle de uma planta física, e o **Caminho 1**, dedicado à identificação experimental da planta e ao projeto discreto do controlador. Juracy Emanuel Magalhães da Franca é o docente responsável pela disciplina.

A **WeAct STM32H723VGT6** controla a velocidade do motor do kit **PICDEM Mechatronics**. A aplicação desktop em Python guia os ensaios, recebe a telemetria por USB CDC e registra os resultados da bancada.

<!-- EXPERIMENT_DELIVERABLES_START -->

## 📦 Entregáveis

- [Relatório acadêmico em PDF](docs/results/relatorio.pdf)
- Vídeo de demonstração · [Baixar MP4](https://github.com/mateusjrcavalcanti/controlador-digital-de-velocidade/raw/refs/heads/main/video.mp4) · [YouTube](https://youtu.be/VQgqhqfv-lw) · [Google Drive](https://drive.google.com/file/d/1AnE7xqxrDy5Xm4ZiYQDj8sWft71zdk9K/view?usp=sharing)
- Código-fonte da [aplicação](app/) e do [firmware](firmware/) · [Fonte do relatório em LaTeX](relatorio/relatorio.tex)
- [Dados, CSVs e figuras da execução](docs/results/20261223T154811_1bce0577/)
- [Sessão para reprodução](docs/results/20261223T154811_1bce0577/session.json)

<!-- EXPERIMENT_DELIVERABLES_END -->

> [!IMPORTANT]
> **O projeto foi feito e validado em hardware físico** (STM32H723 e PICDEM Mechatronics). Os resultados experimentais abaixo foram medidos na bancada. A [bancada virtual](docs/simulador.md) é um complemento, criado para que os integrantes sem acesso ao hardware pudessem contribuir. Ela não gerou nenhum dado experimental.

## 🎯 Como funciona

1. **Identificação.** Ensaios de PWM em malha aberta fornecem os dados para ajustar o modelo discreto do motor e verificar sua previsão em um ciclo reservado.
2. **Projeto e simulação.** O PI digital é projetado por alocação de polos e avaliado com a curva do motor, a medição por pulsos e os limites de atuação.
3. **Validação na bancada.** O STM32 executa o PI. A aplicação mostra referência, velocidade e PWM, registra a mudança de setpoint e a perturbação e compara os dados reais com a simulação.

![Diagrama da bancada com STM32, interface elétrica e PICDEM](docs/assets/06-ligacoes-bancada.svg)

## 🛠️ Tecnologias e operação

| Área | Tecnologias e componentes |
|---|---|
| Bancada | WeAct STM32H723VGT6, PICDEM DM163029, motor CC e sensor óptico |
| Firmware | C11, PWM, captura de pulsos, PI discreto e USB CDC |
| Aplicação desktop | Python, PySide6, Matplotlib e pyserial |
| Projeto e análise | NumPy, SciPy e python-control 0.10.2 |
| Registros | Sessões JSON, séries CSV, gráficos e resultados em Markdown |

O alvo `make setup` prepara o ambiente Python e `make` abre a aplicação desktop. O roteiro tem **22 etapas**, da montagem elétrica à exportação da sessão.

O [fluxo de distribuição no GitHub Actions](.github/workflows/distribuicao.yml) compila o executável para **Linux x86_64** e reúne o programa, o firmware, o PDF e os fontes. As instruções de download e de preparação da Release estão na [documentação do software](docs/software.md#distribuição).

## 📦 Resultados e entrega

A aplicação e o Makefile usam `experiments/` como pasta de dados padrão. `DATA_DIR` permite usar outra pasta para a mesma sessão:

```sh
make DATA_DIR="/caminho/para/dados"
make relatorio
make report DATA_DIR="/caminho/para/dados"
```

`make relatorio` compila o [relatório acadêmico em LaTeX](relatorio/relatorio.tex) e atualiza o [PDF da entrega](docs/results/relatorio.pdf). A [seção de resultados do relatório](relatorio/resultados.tex) pode ser editada em LaTeX. `make report` exporta a sessão, os parâmetros, os CSVs e as figuras em `docs/results/<id-da-execução>/` e atualiza os entregáveis e os resultados do README. O valor padrão de `VIDEO_URL` fica no [Makefile](Makefile) e pode ser sobrescrito com `make report VIDEO_URL="https://endereco-do-video"`.

`make report` seleciona a execução FINAL por padrão e aceita `ARGS="caminho/session.json"` para escolher uma sessão. O commit da entrega inclui o README e os arquivos descompactados em `docs/results/`. O workflow de distribuição gera `g2-dados.zip` e `g2-entrega.zip`. O alvo `make entrega` gera um ZIP apenas com os dados na pasta local de experimentos.

## 📚 Documentação

- 🔌 [Hardware](docs/hardware.md) · montagem, condicionamento dos sinais e ocorrência de proteção na bancada.
- 💾 [Firmware](docs/firmware.md) · controle em tempo real, gravação DFU e protocolo USB CDC.
- 📊 [Software](docs/software.md) · roteiro experimental, reexecução, análise e arquivos produzidos.
- 🕹️ [Bancada virtual](docs/simulador.md) · firmware original com motor simulado e comparação com os ensaios reais.

<!-- EXPERIMENT_RESULTS_START -->

## 📈 Resultados experimentais

**Execução de bancada:** `20261223T154811_1bce0577` · **FINAL** · 22/22 etapas concluídas.

### Configuração e identificação

| PPR | Origem do PPR | Ts (ms) | Teto de PWM (%) | Referência nominal (RPM) |
| --- | --- | --- | --- | --- |
| 2 | Aferição reaproveitada | 9,33327 | 100 | 913,499 |

| PWM de partida (%) | PWM de sustentação (%) | Maior RPM medida nos patamares |
| --- | --- | --- |
| 37,5 | 25 | 1903,123 |

Modelo local `Gp(z) = b/(z − a)`, obtido por mínimos quadrados. O termo constante é usado na previsão de RPM absoluta.

| Coeficiente a | Coeficiente b | Termo constante | FIT (%) | RMSE (RPM) | Validação |
| --- | --- | --- | --- | --- | --- |
| 0,9157652 | 190,9009 | -8,745429 | 91,41696 | 30,27136 | Atendido |

O modelo físico estimou uma constante de tempo de **42,16637 ms**. A validação pelos intervalos de pulso registrou FIT de **94,42358%**.

### Controlador digital

O PI usa a forma `u[k] = u[k−1] + q0·e[k] + q1·e[k−1]`, com `e[k] = r[k] − y[k]` e atuação limitada no STM32.

| q0 | q1 | PWM inicial (%) | Estabilidade nominal |
| --- | --- | --- | --- |
| 0,0004511404 | -0,0003870646 | 43,01673 | Atendido |

### Desempenho

Limites adotados de **5%** de sobressinal, **0,42426 s** de acomodação e **2 RPM** de erro médio em regime em valor absoluto.

| Resposta | Sobressinal (%) | Pico (s) | Acomodação ±2% (s) | Erro em regime (RPM) | Saturação (%) | Requisitos |
| --- | --- | --- | --- | --- | --- | --- |
| Simulação | 0,7663374 | 0,1773321 | 0,3079979 | 0,001543319 | 0 | Atendido |
| Malha fechada real | 1,12315 | 0,18666 | 0,289323 | -0,8392881 | 0 | Atendido |
| Mudança real de referência | 1,872693 | 1,11996 | 0,289323 | 0,2293524 | 0 | Atendido |

A mudança de referência é avaliada antes da perturbação. O erro em regime é a referência menos a média do trecho final.

A mudança de referência levou o controlador a **1522,498 RPM**.

### Perturbação e recuperação

O comando programado aplicou um viés solicitado de **-5 pontos percentuais** no PWM durante **1 s**.

| Recuperação confirmada | Acomodação após retirada (s) | Desvio máximo (RPM) |
| --- | --- | --- |
| Atendido | 0,158661 | 49,0016 |

A comparação entre as curvas real e simulada obteve RMSE de **40,11994 RPM** no intervalo comum de **5,991786 s**.

### Gráficos da execução

#### Caracterização estática

A varredura de subida e descida mostra a relação entre PWM e rotação.

![Caracterização estática](docs/results/20261223T154811_1bce0577/figures/6.png)

#### Identificação em malha aberta

O primeiro ciclo fornece os dados do ajuste. O segundo é reservado para validação.

![Identificação em malha aberta](docs/results/20261223T154811_1bce0577/figures/9.png)

#### Validação do modelo

A previsão livre é comparada com a RPM do trecho reservado.

![Validação do modelo](docs/results/20261223T154811_1bce0577/figures/12.png)

#### Polos e zeros

O círculo unitário é a referência para analisar a estabilidade nominal.

![Polos e zeros](docs/results/20261223T154811_1bce0577/figures/15.png)

#### Simulação em malha fechada

A resposta prevista incorpora a medição por pulsos e os limites de atuação.

![Simulação em malha fechada](docs/results/20261223T154811_1bce0577/figures/17.png)

#### Malha fechada na bancada

A resposta registrada inclui a partida e o rastreamento da referência.

![Malha fechada na bancada](docs/results/20261223T154811_1bce0577/figures/19.png)

#### Mudança de referência e perturbação

A telemetria mostra a transição de referência e a resposta durante o teste de perturbação.

![Mudança de referência e perturbação](docs/results/20261223T154811_1bce0577/figures/20.png)

#### Comparação real × simulado

As séries são alinhadas no início da atuação e comparadas no intervalo temporal comum.

![Comparação real × simulado](docs/results/20261223T154811_1bce0577/figures/21.png)

<!-- EXPERIMENT_RESULTS_END -->

## 👥 Equipe

<table>
  <tr>
    <td align="center" width="200">
      <a href="https://github.com/HellianP"><img src="https://github.com/HellianP.png?size=160" width="96" alt="Avatar de Hellian Sampaio"/><br/><b>Hellian Sampaio</b></a><br/><sub>@HellianP</sub>
    </td>
    <td align="center" width="200">
      <a href="https://github.com/mateusjrcavalcanti"><img src="https://github.com/mateusjrcavalcanti.png?size=160" width="96" alt="Avatar de Mateus Jr."/><br/><b>Mateus Jr.</b></a><br/><sub>@mateusjrcavalcanti</sub>
    </td>
    <td align="center" width="200">
      <a href="https://github.com/pauloh-fm"><img src="https://github.com/pauloh-fm.png?size=160" width="96" alt="Avatar de Paulo Henrique"/><br/><b>Paulo Henrique</b></a><br/><sub>@pauloh-fm</sub>
    </td>
  </tr>
</table>
