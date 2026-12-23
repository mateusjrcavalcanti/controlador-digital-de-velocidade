# Montagem elétrica

A bancada usa uma WeAct STM32H723VGT6 e um kit PICDEM Mechatronics DM163029 com motor CC e sensor óptico. A protoboard adapta os sinais lógicos entre as placas. A ponte da PICDEM aciona o motor.

## Materiais e sinais

| Item | Função |
|---|---|
| WeAct STM32H723VGT6 e cabo USB de dados | Captura de pulsos, controle de velocidade, PWM, gravação e telemetria |
| PICDEM Mechatronics, motor CC e fonte do kit | Planta, estágio de potência e sensor óptico |
| Protoboard e jumpers | Interface entre os domínios lógicos |
| 4 BC547, 4 resistores de 1 kΩ, 5 de 4,7 kΩ, 2 de 10 kΩ e 1 de 7,5 kΩ | Dois conversores e divisor do sensor conforme o esquema |
| Multímetro e, se disponível, osciloscópio | Verificação de alimentação, continuidade e sinais |

| STM32 | Direção | Interface | PICDEM |
|---|---|---|---|
| PA2 · TIM15_CH1 | → | Q1 e Q2 | J1 N2 · PWM |
| PA1 · GPIO | → | Q3 e Q4 | J1 P1 · habilitação |
| PA0 · TIM2_CH1 | ← | Divisor de 4,7 kΩ e 7,5 kΩ | J7 Optical · pulsos |
| GND | ↔ | Barramento de terra comum | GND |

## Placas da bancada

### Kit PICDEM Mechatronics

![Fotografia do kit PICDEM Mechatronics usado na bancada](assets/07-foto-picdem.jpeg)

### WeAct STM32H723VGT6

![Fotografia da placa WeAct STM32H723VGT6 usada na bancada](assets/09-foto-stm32.jpeg)

## Condicionamento

Cada conversor de saída usa dois estágios inversores. O primeiro recebe 3,3 V e comuta o coletor no domínio de 5 V. O segundo restaura a polaridade. O firmware espera PWM e habilitação ativos em nível alto na montagem.

- [Estágio inversor](assets/01-inversor-bc547.svg)
- [Conversor de dois estágios](assets/02-conversor-bc547.svg)
- [Canais PWM e habilitação](assets/03-dois-canais.svg)

No sensor, 4,7 kΩ entre J7 e PA0 e 7,5 kΩ entre PA0 e GND produzem, nominalmente, 5 × 7,5 / (4,7 + 7,5) ≈ 3,07 V para uma entrada de 5 V. O cálculo descreve a tensão nominal do divisor. [Divisor do sensor](assets/04-divisor-sensor.svg)

![Esquema completo da protoboard](assets/05-protoboard.svg)

![Fotografia da protoboard de condicionamento montada na bancada](assets/08-foto-protoboard.jpeg)

## Alimentação e ocorrência na bancada

Na montagem documentada, a WeAct recebe alimentação pelo USB e a PICDEM usa uma fonte dedicada de 5 V, com JP8 em +5 V. O barramento de 5 V da PICDEM alimenta os conversores. As placas compartilham GND e mantêm separados os barramentos positivos.

![Interligação das placas](assets/06-ligacoes-bancada.svg)

Durante uma aquisição em malha aberta, na etapa de identificação, a PICDEM entrou em proteção enquanto o STM32 comandava um patamar de 70% de PWM. O motor perdeu velocidade e o contador deixou de registrar novos pulsos. A telemetria continuou indicando o comando do STM32 enquanto o estágio de potência estava desabilitado. A aquisição foi descartada para o ajuste do modelo. O acionamento foi restabelecido pelo botão **CLEAR FAULT**, e uma nova aquisição foi concluída com pulsos ao longo dos dois ciclos do ensaio.

A PICDEM dispõe de proteção por sobrecorrente. A ocorrência foi identificada pela indicação de falha da placa e pelo restabelecimento após o CLEAR FAULT. A telemetria da aplicação registra PWM e rotação, sem medir a corrente do motor, portanto a causa elétrica do disparo permaneceu indeterminada. [Manual Microchip DS51557C, seções 1.8.3 e 3.2.3](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/UserGuides/51557C.pdf)
