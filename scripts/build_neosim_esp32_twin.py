#!/usr/bin/env python3
"""Generate a classic-ESP32 NeoSim QEMU emulation twin of CardoHand.

Leaves the REAL production ESP32-C3 schematic & PCB untouched!
Creates inside simulation/neosim_esp32/:
  - Custom.kicad_sym & sym-lib-table  (ESP32-C3_SuperMini pins remapped to safe classic ESP32 GPIOs)
  - CardoHand_ESP32_Emu.kicad_sch     (exact schematic copy with U2 = ESP32_EMU_CLASSIC)
  - CardoHand_ESP32_Emu.pcb_sim       (NeoSim project using ligacoes="esquema" + firmware env="esp32-neosim")
  - CardoHand_ESP32_Emu.cenarios.toml (automated NeoSim verification scenarios)

Why remap? Classic ESP32 uses GPIO6-11 for internal SPI flash and GPIO1/GPIO3 for UART0 Serial.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "simulation" / "neosim_esp32"

# Exact pin-name remapping inside ESP32_EMU_CLASSIC symbol block ONLY (net wiring stays identical!)
PIN_NAME_MAP = {
    '"GPIO0"':     '"GPIO27"',     # RFID_EMU_MOD
    '"GPIO1"':     '"GPIO25"',     # RFID_DEMOD_RX
    '"GPIO3"':     '"GPIO26"',     # RFID_125K_PWM
    '"GPIO4"':     '"GPIO14"',     # NRF_SCK
    '"GPIO5"':     '"GPIO12"',     # NRF_MISO
    '"GPIO6"':     '"GPIO13"',     # NRF_MOSI
    '"GPIO7"':     '"GPIO15"',     # NRF_CSN
    '"GPIO10"':    '"GPIO4"',      # NRF_CE
    '"GPIO20_RX"': '"GPIO21_SDA"', # GROVE_SDA
    '"GPIO21_TX"': '"GPIO22_SCL"', # GROVE_SCL
    '"GPIO2"':     '"GPIO32_NC"',  # NC (keep distinct from real pins)
    '"GPIO8"':     '"GPIO33_NC"',  # NC
    '"GPIO9"':     '"GPIO34_NC"',  # NC
}

PCB_SIM = '''# NeoSim Classic-ESP32 QEMU Emulation Twin for CardoHand
# Lets you run the real test firmware (`firmware`, env = `esp32-neosim`) inside
# NeoSim's bundled `qemu-system-xtensa -machine esp32`!
#
# Production ESP32-C3 hardware files in the repo root are NOT modified.

formato = "pcb_sim"
versao = 1
nome = "CardoHand (Classic ESP32 QEMU Twin)"
notas = "Emulates ESP32-C3 Super Mini as classic ESP32 inside NeoSim QEMU to test power, NRF24, 125 kHz driver/demod, and Grove I2C."

[placa]
esquematico = "CardoHand_ESP32_Emu.kicad_sch"
pcb = "../../CardoFlipMultiBoard.kicad_pcb"
ligacoes = "cobre"

[firmware]
pasta = "../../firmware"
env = "esp32-neosim"

[[externo]]
id = "J1"
tipo = "fonte"
conector = "J1.2"
nome = "Cardputer Zero Grove 5V"
ligado = true
origem = "auto"

[externo.parametros]
tensao_v = 5.0
corrente_max_a = 1.0

[[externo]]
id = "J1.3"
tipo = "sinal"
conector = "J1.3"
nome = "GROVE_SDA (twin GPIO21)"
ligado = true
origem = "auto"

[[externo]]
id = "J1.4"
tipo = "sinal"
conector = "J1.4"
nome = "GROVE_SCL (twin GPIO22)"
ligado = true
origem = "auto"

# Custom part models (same datasheet specs as CardoHand.pcb_sim)
[[peca]]
id = "LMV358"
tipo = "ampop"
descricao = "Dual low-voltage rail-to-rail op-amp"
prioridade = 120
reconhecer.valor = ["LMV358"]
pinos = { vcc = ["#8"], vee = ["#4"] }
unidades = [{ mais = ["#3"], menos = ["#2"], saida = ["#1"] }, { mais = ["#5"], menos = ["#6"], saida = ["#7"] }]
eletrico = { gbw_hz = 1.0e6, slew_v_us = 1.0, ganho_malha_aberta = 1.0e5, queda_alta_v = 0.065, queda_baixa_v = 0.065, r_saida_ohm = 50, i_q_a = 210e-6, v_max_alim_v = 5.5 }

[[peca]]
id = "ESP32_EMU_CLASSIC"
tipo = "mcu"
descricao = "Classic ESP32 emulation twin for CardoHand ESP32-C3 Super Mini"
prioridade = 140
reconhecer.valor = ["ESP32_EMU_CLASSIC"]
pinos = { alimentacao = ["3V3"], massa = ["GND"], entrada = ["5V"] }

[peca.eletrico]
v_io_v = 3.3
r_saida_ohm = 25
i_rec_a = 0.02
i_max_a = 0.04
v_max_pino_v = 3.6
v_min_alim_v = 3.0
v_max_alim_v = 3.6
i_pico_a = 0.5
i_ativo_a = 0.05
regulador = { vout_v = 3.3, dropout_v = 0.3, i_max_a = 0.5 }

[[peca]]
id = "NRF24L01Plus_2x4"
tipo = "ci"
descricao = "NRF24L01+ 2.4 GHz transceiver module (8-pin)"
prioridade = 120
reconhecer.valor = ["NRF24L01\\\\+_2x4", "NRF24L01\\\\+"]
pinos = { vcc = ["VCC", "#2"], gnd = ["GND", "#1"] }
eletrico = { v_max_alim_v = 3.6, icc_a = 0.0135 }
'''

CENARIOS = '''formato = "cenarios"
versao = 1
projeto = "CardoHand_ESP32_Emu.pcb_sim"
duracao_s = 3

[[cenario]]
nome = "Classic ESP32 QEMU boots CardoHand firmware and checks rails + LED"
duracao_s = 2

[[cenario.espera]]
serie = "(CardoHand v1\\\\.3\\\\+ Hardware Self-Test Firmware)"
vezes = 1

[[cenario.espera]]
tensao = "+3V3_AUX"
min_v = 3.15
max_v = 3.45

[[cenario.espera]]
tensao = "VREF"
min_v = 1.55
max_v = 1.75

[[cenario.espera]]
ref = "D3"
campo = "aceso"
valor = true
'''


def patch_esp32_symbol_block(text: str, marker: str, new_lib_id: str) -> str:
    """Rename ESP32-C3_SuperMini symbol, its _0_1/_1_1 sub-symbols, and remap ONLY its pin names."""
    start = text.find(marker)
    assert start != -1, f"Marker not found: {marker}"
    # Find matching closing parenthesis for this S-expression block
    depth = 0
    in_str = False
    esc = False
    end = -1
    for idx in range(start, len(text)):
        ch = text[idx]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
    assert end != -1, f"Unclosed symbol block starting at {start}"

    block = text[start:end]
    # Placeholder pass avoids collisions (e.g. GPIO20 -> GPIO21 -> GPIO22)
    for i, old in enumerate(PIN_NAME_MAP):
        block = block.replace(f"(name {old}", f"(name __EMU_PIN_{i}__")
    for i, new in enumerate(PIN_NAME_MAP.values()):
        block = block.replace(f"(name __EMU_PIN_{i}__", f"(name {new}")
    block = block.replace(marker, new_lib_id, 1)
    block = block.replace('"ESP32-C3_SuperMini_0_1"', '"ESP32_EMU_CLASSIC_0_1"')
    block = block.replace('"ESP32-C3_SuperMini_1_1"', '"ESP32_EMU_CLASSIC_1_1"')
    block = block.replace('(property "Value" "ESP32-C3_SuperMini"', '(property "Value" "ESP32_EMU_CLASSIC"')
    block = block.replace(
        '(property "Description" "ESP32-C3 Super Mini 16-pin SMD module"',
        '(property "Description" "Classic ESP32 QEMU emulation twin (remapped GPIOs)"',
    )
    return text[:start] + block + text[end:]


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    # 1. Copy Custom.kicad_sym and remap ONLY U2's symbol block
    sym = (ROOT / "Custom.kicad_sym").read_text(encoding="utf-8")
    sym = patch_esp32_symbol_block(sym, '(symbol "ESP32-C3_SuperMini"', '(symbol "ESP32_EMU_CLASSIC"')
    (OUT / "Custom.kicad_sym").write_text(sym, encoding="utf-8")

    # 2. Project & library tables so `kicad-cli sch erc` resolves local Custom sym/fp libs with 0 warnings
    shutil.copy2(ROOT / "CardoFlipMultiBoard.kicad_pro", OUT / "CardoHand_ESP32_Emu.kicad_pro")
    shutil.copy2(ROOT / "sym-lib-table", OUT / "sym-lib-table")
    (OUT / "fp-lib-table").write_text(
        '(fp_lib_table\n'
        '  (version 7)\n'
        '  (lib (name "Custom")(type "KiCad")(uri "${KIPRJMOD}/../../footprints.pretty")(options "")(descr "CardoHand root footprints"))\n'
        ')\n',
        encoding="utf-8",
    )

    # 3. Copy schematic, patch ONLY embedded lib_symbols entry + placed U2 instance
    sch = (ROOT / "CardoFlipMultiBoard.kicad_sch").read_text(encoding="utf-8")
    sch = patch_esp32_symbol_block(sch, '(symbol "Custom:ESP32-C3_SuperMini"', '(symbol "Custom:ESP32_EMU_CLASSIC"')
    sch = sch.replace('(lib_id "Custom:ESP32-C3_SuperMini")', '(lib_id "Custom:ESP32_EMU_CLASSIC")')
    sch = sch.replace('(property "Value" "ESP32-C3_SuperMini"', '(property "Value" "ESP32_EMU_CLASSIC"')
    (OUT / "CardoHand_ESP32_Emu.kicad_sch").write_text(sch, encoding="utf-8")

    # 4. Write NeoSim project & scenarios
    (OUT / "CardoHand_ESP32_Emu.pcb_sim").write_text(PCB_SIM, encoding="utf-8")
    (OUT / "CardoHand_ESP32_Emu.cenarios.toml").write_text(CENARIOS, encoding="utf-8")
    print(f"Generated classic ESP32 NeoSim QEMU twin in {OUT}")


if __name__ == "__main__":
    main()
