.DEFAULT_GOAL := run

PYTHON ?= python3
VENV ?= .venv
PY := $(VENV)/bin/python
MPLCONFIGDIR ?= /tmp/g2-mpl
ARGS ?=
DATA_DIR ?= experiments
# URL pública do vídeo de demonstração. Pode ser sobrescrita na linha de comando.
VIDEO_URL ?= https://youtu.be/VQgqhqfv-lw
export DATA_DIR VIDEO_URL

FIRMWARE_VENDOR := firmware/vendor
FIRMWARE_DEPS := cmsis_core cmsis_device_h7 stm32h7xx_hal_driver stm32_mw_usb_device
FIRMWARE_DEP_TARGETS := $(addprefix firmware-dep-,$(FIRMWARE_DEPS))
FIRMWARE_REV_cmsis_core := 1f0cb46299afcb71934d25ce1763915d407c2a5b
FIRMWARE_REV_cmsis_device_h7 := 693f8f0a37e7396b234e177f7570b818de0f45bd
FIRMWARE_REV_stm32h7xx_hal_driver := 983e052cab4ff085978aaa7c598911b97561970c
FIRMWARE_REV_stm32_mw_usb_device := 6ca0212fa43dc48af532c31283b09446cd39e6e5

.PHONY: help setup run reproduce report relatorio relatorio-build entrega review executable distribution firmware firmware-deps flash simulador simulador-teste simulacao-linear $(FIRMWARE_DEP_TARGETS)

help:
	@printf '%s\n' \
	  'make                Abre a aplicação (alvo padrão)' \
	  'make setup          Instala as dependências no ambiente virtual' \
	  'make run            Abre a aplicação para a bancada real' \
	  'make reproduce ARGS="caminho/session.json"  Recria figuras e Markdown' \
	  'make report ARGS="caminho/session.json"  Prepara README e entregáveis (padrão: sessão FINAL)' \
	  'make relatorio      Compila e atualiza docs/results/relatorio.pdf' \
	  'make entrega        Empacota a sessão selecionada em DATA_DIR/deliveries' \
	  'make executable     Empacota a aplicação Linux com PyInstaller (requer requirements-build.txt)' \
	  'make distribution   Reúne executável, fontes, firmware, PDF e resultados disponíveis' \
	  'make review ARGS="caminho/session.json"  Reanalisa em diretório separado, sem conectar a placa' \
	  'make firmware-deps  Prepara as dependências ST nas revisões fixadas' \
	  'make firmware       Compila o binário ARM para a placa STM32H723' \
	  'make flash          Salva backup, atualiza por USB e valida a conexão' \
	  'make simulador      Gera a bancada virtual em HTML (requer requirements-simulador.txt)' \
	  'make simulador-teste  Compara a bancada virtual com os ensaios reais (requer Node.js)' \
	  'DATA_DIR define a pasta de dados da aplicação e dos exportadores' \
	  'Use ARGS para opções extras, por exemplo: make run ARGS="--port /dev/ttyACM0"'

$(PY):
	$(PYTHON) -m venv "$(VENV)"

setup: $(PY)
	"$(PY)" -m pip install -r requirements.txt

run:
	MPLCONFIGDIR="$(MPLCONFIGDIR)" "$(PY)" -m app.main $(ARGS)

reproduce:
	MPLCONFIGDIR="$(MPLCONFIGDIR)" "$(PY)" -m app.export.reproduce $(ARGS)

report:
	MPLCONFIGDIR="$(MPLCONFIGDIR)" "$(PY)" -m app.export.readme $(ARGS)

relatorio: relatorio-build
	@set -eu; \
	if ! cmp -s relatorio/build/relatorio.pdf docs/results/relatorio.pdf; then \
	  mkdir -p docs/results; \
	  temp=$$(mktemp docs/results/.relatorio.XXXXXX); \
	  trap 'rm -f "$$temp"' EXIT; \
	  install -m 644 relatorio/build/relatorio.pdf "$$temp"; \
	  mv -f "$$temp" docs/results/relatorio.pdf; \
	fi

relatorio-build:
	cd relatorio && latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build relatorio.tex

entrega:
	"$(PY)" -m app.export.bundle $(ARGS)

executable: firmware
	"$(PY)" -m PyInstaller --noconfirm --onedir --name digital-control-lab-g2 --paths "$(CURDIR)" \
	  --workpath dist/pyinstaller --distpath dist/app --specpath dist/pyinstaller \
	  --add-data "$(CURDIR)/docs/assets:docs/assets" \
	  --add-data "$(CURDIR)/firmware/build/board/g2_h723.bin:firmware/build/board" "$(CURDIR)/app/main.py"

distribution: executable relatorio-build
	"$(PY)" -m app.export.distribution $(ARGS)

review:
	MPLCONFIGDIR="$(MPLCONFIGDIR)" "$(PY)" -m app.export.review $(ARGS)

firmware-deps: $(FIRMWARE_DEP_TARGETS)

$(FIRMWARE_DEP_TARGETS): firmware-dep-%:
	@set -eu; \
	dependency_dir="$(FIRMWARE_VENDOR)/$*"; \
	revision="$(FIRMWARE_REV_$*)"; \
	if test -f "$$dependency_dir/.revision" && test "$$(cat "$$dependency_dir/.revision")" = "$$revision"; then \
		exit 0; \
	fi; \
	if test -e "$$dependency_dir"; then \
		printf 'Dependência sem revisão confirmada: %s; preserve-a antes de substituir.\n' "$$dependency_dir" >&2; \
		exit 1; \
	fi; \
	mkdir -p "$(FIRMWARE_VENDOR)"; \
	git init -q "$$dependency_dir"; \
	git -C "$$dependency_dir" fetch --depth 1 "https://github.com/STMicroelectronics/$*.git" "$$revision"; \
	git -C "$$dependency_dir" checkout -q --detach FETCH_HEAD; \
	printf '%s\n' "$$revision" > "$$dependency_dir/.revision"

firmware: firmware-deps
	$(MAKE) -f firmware/board.mk

flash: firmware
	"$(PY)" -m app.hardware.dfu $(ARGS)

simulador:
	"$(PY)" simulador/gerar.py $(ARGS)

simulador-teste:
	node simulador/verificar.js

simulacao-linear:
	MPLCONFIGDIR="$(MPLCONFIGDIR)" "$(PY)" -m app.export.linear $(ARGS)
