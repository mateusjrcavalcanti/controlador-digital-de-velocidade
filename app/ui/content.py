"""Explanations shown to the experimenter; workflow metadata stays internal."""
CONTENT = {
1: '''## Do circuito ao resultado experimental
Grupo G2 · Hellian Sampaio, Mateus Jr. e Paulo Henrique · Trabalho final de Sistemas de Controle II · Modalidade A (planta física) · Caminho 1 (identificação experimental e projeto discreto).

Vamos aferir o sensor, caracterizar o motor, identificar Gₚ(z), projetar D(z) e
comparar simulação com a bancada. O STM32H723 executa o controle; o computador
registra, analisa e documenta.

A bancada usa motor DC de 5 V e sensor óptico do PICDEM. Os seis diagramas abaixo
explicam a adaptação elétrica. Confira a pinagem dos BC547, resistores, GND comum,
ausência de curto entre trilhos e tensões medidas antes de conectar o STM32.
Nunca alimente o motor diretamente por um GPIO.

**Origem dos valores:** hardware e método são preestabelecidos; PPR, RPM e modelo
são aferidos/calculados; Ts, requisitos e setpoints são adotados pelo grupo a
partir de recomendações fundamentadas.''',
2: '''## Uma conexão, dois modos
O USB-C serve para gravar o firmware em modo DFU e, depois da reinicialização,
para configurar e monitorar a bancada em modo CDC. A aplicação procura o firmware
Controle Digital G2 e verifica a compatibilidade da comunicação.

Se o firmware já estiver operacional, avance. Para DFU, selecione o binário
compilado para a variante exata da placa. Depois da gravação, a conexão é
procurada novamente. A versão detectada fica registrada nesta execução.''',
3: '''## Quantos eventos correspondem a uma volta?
Uma aferição aceita fica salva para próximas execuções. Se o motor e o sensor
continuarem os mesmos, adote o PPR anterior; para conferir ou trocar o conjunto,
escolha refazer a calibração. A origem e a data acompanham o valor adotado.

Para uma nova aferição, com o motor desabilitado, gire o eixo **exatamente cinco voltas completas** e
confirme. Repita três vezes para verificar a consistência da contagem.

**PPR = N_pulsos / N_voltas**

Na aferição, o PPR é calculado das contagens recebidas do STM32.
Se o PPR já for conhecido, a opção **Usar PPR conhecido** permite informá-lo:
a origem fica registrada como informada pelo usuário, sem novas contagens aferidas.
Dispersão excessiva exige repetir a calibração, verificando alinhamento e ruído.
Ao concluir ou adotar o PPR salvo, pulsos e RPM ficam disponíveis ao vivo nesta
tela para conferência opcional, sem outra aquisição ou giro obrigatório.''',
4: '''## De período de pulso a RPM
O STM32 mede o intervalo Δt
entre eventos e calcula **RPM = 60 / (PPR · Δt)**.

Pulsos e RPM ao vivo podem ser conferidos na própria tela de calibração, após
concluir a aferição ou adotar o PPR salvo. Esta tela é explicativa: não inicia
uma captura e não exige um novo giro manual.

Sem pulsos por um segundo, a velocidade retorna a zero. O período de atualização da medida depende da rotação;
o período de controle Ts é determinado separadamente pelo timer.

Nos ensaios posteriores, o período bruto, a contagem e a RPM são preservados
com as amostras. Não é aplicada suavização oculta aos dados.''',
5: '''## Caracterizar antes de escolher a faixa
Informe o limite do mapeamento em porcentagem para iniciar o ensaio.
A varredura sobe e desce progressivamente; cada patamar aguarda estabilização.
**O padrão é 100%: mapeamento de 0 a 100% de PWM.** Para limitar a faixa,
informe, por exemplo, 60 para mapear de 0 a 60%.

A curva permite observar PWM de partida, sustentação, zona morta e histerese.
O limite informado é uma restrição da bancada, não uma potência que o aplicativo
possa determinar sozinho. PARAR desabilita o atuador e interrompe o ensaio.''',
6: '''## Faixa operacional e margem de atuação
Compare as curvas de subida e descida. Diferença entre elas sugere histerese;
regiões planas indicam zona morta ou saturação. A partida pode exigir duty maior
que a sustentação.

A faixa central da rotação observada é recomendada para manter margem de
controle. Avalie a linearidade pelos pontos medidos antes de adotar os setpoints.
O maior RPM registrado é um resultado do ensaio, não uma especificação do motor.''',
7: '''## Escolher Ts com base na dinâmica medida
A recomendação inicial usa **Ts ≈ τ / 15**, em que τ é o tempo característico
estimado na caracterização. São comparadas alternativas Ts/2, Ts e 2Ts.

Ts menor aumenta a demanda temporal e a quantidade de telemetria; Ts maior reduz
a resolução da dinâmica. A captura temporal dos pulsos funciona independentemente
da janela de controle, mas sua resolução e seu jitter precisam ser verificados.

O valor adotado é enviado ao STM32 e passa a acompanhar o modelo e o controlador.''',
8: '''## Por que aplicar um degrau em malha aberta?
Um degrau de duty revela o ganho e a dinâmica do motor sem a ação de um
controlador de velocidade. Os níveis são escolhidos dentro do limite definido.

A próxima etapa executa dois ciclos inicial → final. O primeiro ajusta o modelo;
o segundo fica reservado para verificar a dinâmica sem reajustar os coeficientes.
São registrados k, t, u[k], y[k] e dados brutos do sensor. A atuação termina
automaticamente ao concluir a aquisição.''',
9: '''## Resposta experimental ao degrau
O STM32 aplica o PWM programado em malha aberta. O computador registra a entrada
u[k] e a rotação y[k], sem calcular comandos de controle amostra a amostra.

Observe o atraso, a subida e o patamar final. PARAR continua disponível durante
toda a aquisição. Dados incompletos ficam no log e não são aceitos como ensaio
concluído.''',
10: '''## Conferir a qualidade dos dados
A resposta ao degrau deve conter excitação suficiente, amostragem regular e um
patamar final observável. São apresentados níveis inicial/final, quantidade de
amostras e dispersão no trecho final.

Esses dados alimentam o ajuste e sua validação. A análise não apaga as amostras
brutas; qualquer repetição preserva os resultados anteriores.''',
11: '''## Identificação por mínimos quadrados
O modelo inicial é **y[k] = a₁ y[k−1] + b₁ u[k−1] + c**. O termo c representa
o deslocamento do ponto de operação; a dinâmica incremental é
**Gₚ(z) = b₁ / (z − a₁)**.

Os coeficientes minimizam a soma dos quadrados dos resíduos. O ajuste usa o
primeiro ciclo de degraus; o segundo fica reservado para validação dinâmica em
simulação livre. Ausência de excitação ou polos inadequados impedem o avanço.''',
12: '''## Validar além do ajuste
A saída prevista é simulada recursivamente no trecho reservado, sem substituir
cada estado pela medida real. Compare a curva prevista com a experimental e
verifique os resíduos.

A aprovação exige outra sequência de degraus reservada, FIT de pelo menos 70%
e RMSE inferior a 10% da excursão de validação. Uma cauda de velocidade constante
não valida a dinâmica. Esses critérios são escolhas de software, não exigências
atribuídas ao professor. Se o modelo for inadequado, revise o ensaio ou sua ordem.''',
13: '''## Requisitos adotados pelo grupo
A recomendação usa a dinâmica identificada para propor sobressinal máximo,
Tacom e erro permanente. Estes valores são propostas de projeto, não valores
atribuídos ao professor.

**Tacom usa uma faixa de ±2% da referência.** Tp é calculado como tempo de pico.
Os polos de malha fechada devem permanecer dentro do círculo unitário. Aceite ou
altere os requisitos; o desempenho será conferido na simulação com saturação.''',
14: '''## Projeto analítico de D(z)
Para a planta de primeira ordem, um PI discreto é projetado por alocação de dois
polos reais. Não há busca de ganhos aleatórios na bancada.

**D(z) = (q₀ z + q₁) / (z − 1)**

A equação característica é (z − a₁)(z − 1) + b₁(q₀ z + q₁).
Os coeficientes são calculados para o polinômio desejado (z − p)², com p definido
pelo Tacom adotado. Depois, Kp e Ki são variados independentemente em uma grade
determinística com refinamento local. Os candidatos mais promissores são
verificados em vinte fases iniciais entre pulsos, com curvas medidas e sensor
simulado. Os polos são recalculados para cada candidato. Os requisitos adotados não
são relaxados; se nenhum candidato atender, a configuração física fica bloqueada.''',
15: '''## Polos, zeros e esforço de controle
Os polos de malha fechada precisam ter módulo menor que 1. O círculo unitário
representa o limite de estabilidade discreta; os zeros de D(z) também são mostrados.

Estabilidade linear não garante desempenho sob limites de PWM. Um comando
excessivo pode saturar o atuador, atrasar a acomodação e alterar o sobressinal.
A simulação seguinte quantifica esse esforço antes da execução física.''',
16: '''## Da função de transferência ao algoritmo
Para D(z) = (b₀ + b₁z⁻¹ + …) / (1 + a₁z⁻¹ + …):

**u[k] = Σ bᵢ e[k−i] − Σ aⱼ u[k−j]**, com **e[k] = r[k] − y[k]**.

O PI utiliza e[k−1] e u[k−1]. A saída é limitada ao duty definido e o valor
saturado é armazenado como estado para a próxima amostra. Essa mesma regra é
usada no simulador e no controlador do STM32.''',
17: '''## Conferir os requisitos com sensor e saturação
A simulação usa as curvas de partida/sustentação medidas, dinâmica de primeira
ordem, velocidade não negativa, medição por período de pulso, retenção entre
eventos e timeout. São verificadas vinte fases iniciais do sensor. Os gráficos
mostram a RPM medida simulada, a referência e o PWM, com marcas de saturação.
A dinâmica fora da faixa identificada é aproximada e exige validação real.

São calculados sobressinal, Tp, Tacom (±2%), erro permanente e tempo relativo
em saturação. O envio do controlador físico fica bloqueado se a simulação não
atender aos requisitos. Revise os requisitos na etapa 13 quando necessário.''',
18: '''## Parametrizar o controlador no STM32
Ts, PPR, limites e coeficientes são enviados ao firmware e precisam de confirmação.
O firmware parametrizável não exige recompilar para trocar o controlador.

O timer do STM32 determina cada amostra: ler sensor → calcular u[k] → aplicar PWM
→ atualizar estados → disponibilizar telemetria. A transmissão acontece depois
da atuação e não participa do caminho crítico do controle.''',
19: '''## Controle real em malha fechada
O STM32 executa integralmente a equação a diferenças. O computador acompanha
r[k], y[k], u[k] e saturação, preservando a telemetria recebida.

Compare visualmente a resposta com a simulação, sem ajustar ganhos durante o
ensaio. A coleta começa no índice confirmado pelo firmware; no firmware antigo,
o início é estimado pela referência e pelo PWM aplicado. As métricas são
conferidas contra os requisitos, e concluir a coleta não significa aprovação.
A aquisição termina e desabilita a atuação automaticamente. Perda de
comunicação deve desligar a saída pelo watchdog do firmware.''',
20: '''## Rastrear referência e rejeitar perturbação
Adote um novo setpoint dentro da faixa medida. A aplicação registra um patamar
inicial e faz a mudança automaticamente.

No modo **programado**, o STM32 reduz o PWM aplicado em 5 pontos percentuais
durante um segundo. A telemetria confirma a aplicação e o aplicativo verifica
a recuperação. Essa perturbação atua na entrada do motor e não representa uma
carga mecânica externa aferida.

No modo **manual**, aguarde **Aplique a perturbação agora**, realize o procedimento
previsto para a montagem e confirme durante a aquisição. Descreva a intensidade
da carga no relatório. Não toque em partes móveis ou energizadas sem o
procedimento de bancada adequado.''',
21: '''## O que a bancada confirma sobre o modelo?
A comparação usa a mesma referência, alinha pelo início da atuação e utiliza
somente o intervalo temporal comum, sem extrapolar a curva simulada.
Verifique a curva sobreposta, RMSE e as métricas de desempenho real e simulado.

A porcentagem de saturação é uma observação objetiva. Ruído, quantização, atraso
e erro de modelagem são hipóteses a avaliar com os registros brutos; diferenças
entre curvas não provam isoladamente qual dessas causas predominou.''',
22: '''## Resultados reproduzíveis
A execução contém Markdown consolidado, CSVs brutos, JSON de parâmetros e
resultados, figuras e logs. O relatório parcial acompanha cada etapa concluída.

Uma execução pode ser marcada como FINAL somente com as 22 etapas concluídas,
modelo validado dinamicamente e requisitos atendidos na simulação com sensor e
no ensaio real. Ensaios reprovados continuam exportáveis para análise e correção.

Os gráficos podem ser recriados a partir da sessão salva, sem conectar a bancada.'''
}

CIRCUITS = [
('04-divisor-sensor.svg', 'Sensor: 5 V → 3,3 V',
 'J7 Optical → R1=4,7 kΩ → PA0; R2=7,5 kΩ para GND. V_PA0 = V_sensor × 7,5/(4,7+7,5) ≈ 0,6148 V_sensor: com 5 V, resulta em 3,07 V. Verifique a tensão e os limites do GPIO. O sinal representa pulsos digitais.'),
('01-inversor-bc547.svg', 'Primeira inversão',
 'PA2 em LOW deixa Q1 cortado: o coletor vai a aproximadamente 5 V pelo pull-up. PA2 em HIGH faz Q1 conduzir: o coletor vai a LOW. A conversão de nível inverte a lógica; PWM de 70% se tornaria aproximadamente 30% nesse nó.'),
('02-conversor-bc547.svg', 'Dupla inversão',
 'O segundo BC547 reinverte o sinal: LOW → HIGH → LOW; HIGH → LOW → HIGH. A saída opera em 5 V e preserva a polaridade do comando. Confirme a pinagem C-B-E do componente efetivamente utilizado.'),
('03-dois-canais.svg', 'PWM e habilitação',
 'PA2 → Q1/Q2 → J1 N2 (PWM). PA1 → Q3/Q4 → J1 P1 (habilitação). Os dois canais usam dupla inversão. Resistores de base limitam corrente; pull-ups definem o nível alto dos coletores.'),
('05-protoboard.svg', 'Protoboard completa',
 'Localize os quatro BC547, resistores de base/polarização, pull-ups de 5 V, divisor do sensor e trilhos de alimentação. GND STM32 = GND protoboard = GND PICDEM. Verifique continuidade e ausência de curto entre 5 V e 3,3 V.'),
('06-ligacoes-bancada.svg', 'Interligação da bancada',
 'O PICDEM usa sua fonte de 5 V e circuito de potência. PA0 recebe o sensor adaptado; PA1 e PA2 acionam a interface lógica. USB-C conecta o STM32 ao computador. Confirme J1 N2, J1 P1 e J7 Optical e as tensões antes de energizar.')]
