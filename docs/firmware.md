# Firmware STM32H723VGT6

O firmware executa o controle de velocidade na WeAct STM32H723VGT6. A placa inicializa com a habilitação em nível inativo e PWM zero. PPR, limites de duty e coeficientes do PI são configurados pela aplicação a partir dos parâmetros da sessão.

## Organização

```text
firmware/
├── include/        # Cabeçalhos e configuração da placa, HAL e USB
├── src/            # Núcleo de controle, inicialização, periféricos e USB
├── linker/         # Mapa de memória do STM32H723VGT6
├── vendor/         # Dependências ST preparadas pelo Makefile da raiz
├── build/          # Artefatos da compilação para a placa
├── backups/        # Cópias da flash preservadas antes da atualização
└── board.mk        # Compilação ARM, chamada pelo Makefile da raiz
```

## Compilação e gravação

O Makefile da raiz compila o firmware ARM com `make firmware` e gera `firmware/build/board/g2_h723.bin`. O alvo `make firmware-deps` prepara CMSIS, HAL e USB Device em `firmware/vendor/` com revisões fixadas. A atualização usa `dfu-util`, disponível pelo alvo `make flash` e pela etapa de conexão na interface.

Na bancada, a placa foi colocada no modo DFU pela sequência BOOT0 e RESET. A rotina lê a flash de 1 MiB para `firmware/backups/` antes de gravar a imagem em `0x08000000`. Depois da gravação, valida a comunicação USB CDC com `GET_INFO` e o estado `IDLE` com `GET_STATUS`. A rotina cancela a gravação quando a leitura de backup é incompleta.

## Configuração da placa

O núcleo de controle e o processamento dos comandos ficam em [g2.c](../firmware/src/g2.c).
A configuração dos periféricos e o transporte ficam em [app.c](../firmware/src/app.c).
A ligação entre os pinos e a PICDEM está no [esquema da bancada](hardware.md).

| Recurso | Configuração |
|---|---|
| MCU | STM32H723VGT6, Flash de 1 MiB |
| Clock | HSE 25 MHz → PLL 400 MHz; fallback HSI 64 MHz |
| USB | OTG HS em Full Speed com PHY interno, PA11/PA12; HSI48 + CRS |
| PWM | PA2, AF4, TIM15_CH1, 1 kHz, dupla inversão externa |
| Habilitação | PA1, GPIO ativo alto, dupla inversão externa |
| Sensor | PA0, AF1, TIM2_CH1, contador 32 bits a 1 MHz |
| Controle | TIM6, Ts configurável de 1 ms a 1 s |
| LED | PE3 |

TIM2 e TIM6 usam a mesma prioridade, evitando preempção entre captura e controle.
O timer de controle lê a medida, calcula a equação a diferenças, atualiza o PWM,
atualiza os estados e só então enfileira telemetria. Preload do CCR de PWM fica
desabilitado para aplicar o novo compare imediatamente. Formatação e transmissão
USB são realizadas no loop principal, fora da interrupção de controle.

O buffer USB de transmissão permanece estável até a conclusão do envio.
Perda de DTR, overflow de recepção e comandos inválidos desligam a atuação.
O núcleo também para por ausência de heartbeat por 1 s e por ausência de pulsos
em malha fechada, após a tolerância inicial de partida. Ausência de pulsos em
malha aberta é permitida para medir a zona morta. Glitches menores que 50 µs são
rejeitados e o timeout de medida é 1 s; são parâmetros de software.

## Protocolo USB CDC

Host envia ASCII `id COMANDO argumento ...\n`; resposta JSON por linha, com o
mesmo id e `ok`. STOP de emergência usa id 0. O host envia GET_STATUS a cada
300 ms. Telemetria CSV:
`DATA,k,t,r,y,u,sat,raw_sensor,period,u_controller,disturbance,startup\n`.
`u` é o PWM aplicado; `u_controller`, a saída limitada do PI; `disturbance`,
a diferença aplicada; `startup`, o indicador de partida. Duty usa [0,1], RPM
usa rotações/minuto e tempos usam segundos. O tempo vem do TIM2 de 1 µs, com
tratamento de transbordamento.

| Comando | Argumentos |
|---|---|
| GET_INFO / GET_STATUS | nenhum |
| STOP / RESET_COUNTER / START_SENSOR_CAL / STOP_SENSOR_CAL | nenhum |
| SET_PPR | PPR adotado, com procedência registrada na sessão |
| SET_SAMPLING | Ts em segundos; valores não representáveis são rejeitados |
| SET_LIMITS | duty_min duty_max, frações [0,1] |
| CONFIG_CONTROLLER | m n b0 ... bm a1 ... an; a0=1, ordem máxima 8 |
| RESET_CONTROLLER | nenhum |
| SET_STARTUP | duty timeout; configura a partida antes de iniciar o PI |
| SET_DISTURBANCE | delta duration; perturbação no PWM em malha fechada |
| START_OPEN_LOOP | duty |
| START_CLOSED_LOOP / SET_SETPOINT | RPM |
| MARK_DISTURBANCE | nenhum; host registra instante no log |
| BOOT | nenhum, somente IDLE; solicita reinício para o bootloader |

O estado usa a saída saturada. Iniciar um ensaio prepara a atuação com os limites
já definidos, sem autorização manual separada. PARAR cancela o ensaio e bloqueia
comandos pendentes. O STM32 controla; o computador configura, monitora e registra.

Os ACKs de `START_OPEN_LOOP`, `START_CLOSED_LOOP`, `SET_SETPOINT` e
`SET_DISTURBANCE` incluem `start_k`, o índice do primeiro tick afetado pelo
comando. Esse marcador orienta o alinhamento da aquisição.

Após um intervalo sem pulsos maior ou igual a um segundo, a primeira nova borda
reinicia a medição, e a próxima borda válida estabelece o novo período. O
contador continua registrando os pulsos para calibração.

Referência do bootloader: [ST AN2606](https://www.st.com/resource/en/application_note/an2606-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf).
