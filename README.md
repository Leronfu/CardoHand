# CardoHand — Expansion PCB for M5Stack Cardputer Zero

**Language / Язык:** **English** | [Русский](README.ru.md)

[![Software License: GPL v3](https://img.shields.io/badge/Software-GPLv3+-blue.svg)](LICENSE)
[![Hardware License: CERN-OHL-S v2](https://img.shields.io/badge/Hardware-CERN--OHL--S--2.0-green.svg)](LICENSE-HARDWARE)
[![KiCad 10](https://img.shields.io/badge/KiCad-10.0-314CB0.svg)](https://www.kicad.org/)

A compact **2-layer expansion PCB (`78.0 × 49.0 mm`, FR-4, 1.6 mm, JLCPCB)** for **M5Stack Cardputer Zero**, integrating:
1. **ESP32-C3 Super Mini** (flat SMD mount, host communication over I2C via the left-edge Grove `HY2.0-4P` connector)
2. **NRF24L01+ 8-pin** (2.4 GHz transceiver, `Ø1.0 mm` PTH mounting with pins trimmed flush on `B.Cu`)
3. **125 kHz LF RFID** (read / write / emulate EM4100 / HID Prox / Indala) with a **2-layer planar spiral PCB coil** (`36 × 30 mm`, 80 turns `CW/CW`)
4. **Dedicated `3.3 V` supply (`AP2112K-3.3`, 600 mA)** and **back-feed protection (`B5819W`)** when flashing over USB-C

![CardoHand v1.3 Top 3D Render](jlcpcb/renders/pcb_3d_top.png)

![CardoHand v1.3 Bottom 3D Render](jlcpcb/renders/pcb_3d_bottom.png)

---

## Verification Status (v1.3 — Final Polish)

| Check | Result |
| --- | --- |
| **ERC (KiCad 10, main + QEMU twin)** | `0 violations` / `0 violations` |
| **DRC (`--schematic-parity --refill-zones`)** | `0 errors`, `0 unconnected items`, `0 schematic parity issues` (`7` `silk_edge_clearance` warnings on library silkscreen of flush-mounted `J1`) |
| **BOM / CPL / `LCSC`** | `51` BOM parts (`0` missing, `0` `CHECK_LCSC`: `C8` = `C2177076`), `56` CPL entries (`0` mismatches) |
| **`ESP32_5V` rail drop (NeoSim)** | **`8.1 mV`** @ `51 mA` (reduced from `18 mV` after widening the power bus) |
| **3D STEP export** | Full model [jlcpcb/CardoFlipMultiBoard.step](jlcpcb/CardoFlipMultiBoard.step) (`5.2 MB`, including THT `J1` and external-antenna `NRF24L01+PA+LNA` module) |
| **125 kHz simulation** | Python RK4 transient + AC sweep: `16 / 16` clean comparator edges |

---

## Mechanics & Dimensions

- **Board size:** `78.0 × 49.0 mm` (trimmed `2 mm` from the top and `3 mm` from left, right, and bottom relative to the `84 × 54 mm` Cardputer Zero rear panel; top-center notch removed).
- **Corner radii:** `R2.0 mm` top, `R3.0 mm` bottom.
- **M2 mounting holes (NPTH, `Ø2.2 mm`, keep-out `Ø4.8 mm`):**
  - `H1 = (25.00, 2.00) mm`
  - `H2 = (53.00, 2.00) mm`
  - `28.00 mm` center-to-center spacing, aligned directly with the colinear top hole pair in `CardputerZero.stl`.
- **Host-facing side (`B.Cu`):** completely flat (`0` components). During assembly, stick a **`0.2–0.3 mm` ferrite sheet** under the coil zone and **trim `NRF24L01+` / `J1` leads flush**.
- Detailed enclosure measurements: [mechanics.md](mechanics.md).

---

## Host Interface (Grove `J1`, HY2.0-4P THT, Left Edge)

Connector `J1` is a **right-angle through-hole (THT)** `JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal` (`Ø0.75 mm` PTH, `LCSC C160235` / `S4B-PH-KL(LF)(SN)`, compatible with the `2.00 mm` `HY2.0-4P` Grove footprint; trim pins flush on `B.Cu`).

| Pin | Net | Function |
| --- | --- | --- |
| `1` | `GND` | Ground |
| `2` | `GROVE_5V` | `5 V` input (via `D1 B5819W` → `+5V_SYS`) |
| `3` | `GROVE_SDA` | I2C SDA → `ESP32-C3 GPIO20` |
| `4` | `GROVE_SCL` | I2C SCL → `ESP32-C3 GPIO21` |

*(Optional DNP pull-up footprints `R1`, `R2` `4.7 kΩ` are provided on the PCB for I2C.)*

---

## GPIO Allocation (ESP32-C3 Super Mini)

Strapping pins `GPIO2`, `GPIO8`, `GPIO9`, and the `3V3` pin are **left unconnected (NC)** to avoid boot conflicts and prevent overloading the onboard LDO.

| GPIO | U2 Pin | Net | Function |
| --- | --- | --- | --- |
| `GPIO0` | `9` | `RFID_EMU_MOD` | Emulation MOSFET `Q4` gate drive |
| `GPIO1` | `10` | `RFID_DEMOD_RX` | Demodulator comparator `U5A` output |
| `GPIO3` | `12` | `RFID_125K_PWM` | 125 kHz carrier to driver `Q1/Q2/Q3` |
| `GPIO4` | `13` | `NRF_SCK` | SPI SCK for `NRF24L01+` |
| `GPIO5` | `1` | `NRF_MISO` | SPI MISO |
| `GPIO6` | `2` | `NRF_MOSI` | SPI MOSI |
| `GPIO7` | `3` | `NRF_CSN` | SPI Chip Select |
| `GPIO10` | `6` | `NRF_CE` | NRF24 Chip Enable |
| `GPIO20` | `7` | `GROVE_SDA` | Host link I2C SDA |
| `GPIO21` | `8` | `GROVE_SCL` | Host link I2C SCL |

---

## 125 kHz LF RFID & Simulation

- **Coil `L1` (`PlanarCoil_125kHz_2L`):** `36.0 × 30.0 mm`, 2 layers (`F.Cu` + `B.Cu`), `40` turns/layer (`80` total), `w = 0.15 mm / s = 0.13 mm`, constructive **CW / CW** winding direction (verified `CCW_segs = 0` on both layers).
- **3D Neumann calculation (free air):** `L = 149.89 µH`, `R_dc = 23.28 Ω`, `Q @ 125 kHz = 5.06`, `C_res = 10.82 nF`.
- **With `0.2–0.3 mm` ferrite sheet (`+20%`):** `L ≈ 179.9 µH`, `C_res ≈ 9.01 nF`.
- **Envelope divider (verified and tuned in simulation):** `R15 = 22 kΩ` + `R23 = 6.8 kΩ` (`0.236×`), `C12 = 4.7 nF`, op-amp LPF `C16 = 47 pF || R19 = 100 kΩ`, comparator hysteresis `R20 = 47 kΩ` (`~70 mV`).
- **Test points:** `TP1 (3V3)`, `TP2 (GND)`, `TP3 (125K_PWM)`, `TP4 (TANK_ENV)`, `TP5 (DEMOD_OUT)`.

![125 kHz Simulation Waveforms](simulation/rfid_125khz_waveforms.png)

Ready-to-run SPICE netlist for `ngspice` / `LTspice`: [simulation/rfid_125khz_sim.cir](simulation/rfid_125khz_sim.cir).

---

## Manufacturing Files (JLCPCB)

- Gerber + Drill ZIP: [jlcpcb/CardoFlipMultiBoard_JLCPCB_Gerbers.zip](jlcpcb/CardoFlipMultiBoard_JLCPCB_Gerbers.zip)
- BOM (JLCPCB): [jlcpcb/CardoFlipMultiBoard_BOM_JLCPCB.csv](jlcpcb/CardoFlipMultiBoard_BOM_JLCPCB.csv) *(all LCSC part numbers populated, including `C8 = C2177076` — TDK `CGA4C2NP02A152J060AA`, `1.5 nF 100V C0G 0805`; verify live stock before ordering)*
- CPL (Pick & Place, top): [jlcpcb/CardoFlipMultiBoard_CPL_JLCPCB.csv](jlcpcb/CardoFlipMultiBoard_CPL_JLCPCB.csv)
- 3D STEP assembly: [jlcpcb/CardoFlipMultiBoard.step](jlcpcb/CardoFlipMultiBoard.step)
- Schematic PDF: [jlcpcb/renders/CardoFlipMultiBoard_schematic.pdf](jlcpcb/renders/CardoFlipMultiBoard_schematic.pdf)

---

## NeoSim (`pcbsim`) Simulation & Test Firmware

The project is prepared for inspection and simulation in **NeoSim** (`pcbsim`):
- Main project (real `ESP32-C3`): [CardoHand.pcb_sim](CardoHand.pcb_sim) (`65 / 65` recognized parts, `ESP32_5V` drop reduced from `18 mV` to **`8.1 mV`** @ `51 mA`)
- Automated scenarios: [CardoHand.cenarios.toml](CardoHand.cenarios.toml) *(passives scenario passes; when `libngspice` is installed, the rail-voltage transient currently hits NeoSim's internal `sw_u1_en` convergence error at `t = 501 ns`, while DC rails and `D3` remain valid)*
- **Classic-ESP32 QEMU emulation twin:** [simulation/neosim_esp32/CardoHand_ESP32_Emu.pcb_sim](simulation/neosim_esp32/CardoHand_ESP32_Emu.pcb_sim) (generated by [scripts/build_neosim_esp32_twin.py](scripts/build_neosim_esp32_twin.py); uses the **real** `CardoFlipMultiBoard.kicad_pcb` copper netlist while remapping `U2` to safe classic `ESP32` GPIOs for `qemu-system-xtensa -machine esp32`, **without altering** production `ESP32-C3` files)
- PlatformIO / Arduino self-test firmware: [firmware/src/main.cpp](firmware/src/main.cpp) (`esp32-c3-supermini` and `esp32-neosim`) and guide [firmware/README.md](firmware/README.md)

```bash
# Electrical validation of the real ESP32-C3 board
pcbsim validar CardoHand.pcb_sim
pcbsim testar-placa CardoHand.pcb_sim
pcbsim testar CardoHand.cenarios.toml

# Run the firmware inside QEMU using the classic-ESP32 twin
PCBSIM_PIO=~/.platformio/penv/bin/pio \
PCBSIM_QEMU=/Applications/NeoSim.app/Contents/Resources/ferramentas/qemu/bin/qemu-system-xtensa \
/Applications/NeoSim.app/Contents/Resources/python/bin/python3 -m pcbsim testar simulation/neosim_esp32/CardoHand_ESP32_Emu.cenarios.toml
```

> **NeoSim 0.1.0 note:** bundled QEMU (`qemu-system-xtensa`) runs classic ESP32, ESP32-S3, and STM32, but does not yet emulate **ESP32-C3 (RISC-V)**. The twin in `simulation/neosim_esp32/` lets you execute the test firmware (`env = esp32-neosim`) inside QEMU on top of the real CardoHand copper. `NRF24L01+` has no SPI slave model in QEMU, and `Wire.begin()` requires pull-ups on `SDA/SCL`.

---

## Full Rebuild from Scripts

Requires **KiCad 10** (`kicad-cli`) and **Python 3.9+** (`numpy` for inductance calculation):

```bash
python3 scripts/generate_footprints.py
python3 scripts/generate_schematic.py
kicad-cli sch erc --format json --output /tmp/erc.json CardoFlipMultiBoard.kicad_sch
python3 scripts/build_pcb.py
python3 scripts/autoroute_2l.py
kicad-cli pcb drc --schematic-parity --refill-zones --save-board --format json --output /tmp/drc.json CardoFlipMultiBoard.kicad_pcb
python3 scripts/simulate_rfid_125khz.py
```

---

## Licenses (Strong Copyleft)

To keep all derivative hardware and software open:
- **Software, scripts, simulation, and firmware** (`scripts/`, `simulation/`, `*.py`, `firmware/`): **[GNU General Public License v3.0 or later (`GPL-3.0-or-later`)](LICENSE)**.
- **Hardware, schematics, PCB, and original 3D/CAD assets** (`*.kicad_*`, `Custom.kicad_sym`, `footprints.pretty/`, `jlcpcb/`, `mechanics.md`): **[CERN Open Hardware Licence Version 2 — Strongly Reciprocal (`CERN-OHL-S-2.0`)](LICENSE-HARDWARE)**.
- Third-party 3D models and templates are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Legal Notice / Disclaimer

The materials in this repository (schematics, PCB layouts, firmware, scripts) are provided **strictly for educational and research purposes**. The author and contributors **disclaim all responsibility** for any misuse, damage, or unauthorized application of this hardware and accompanying software.

Full text: [LEGAL_NOTICE.md](LEGAL_NOTICE.md) *(template from [`swisskyrepo/PayloadsAllTheThings/DISCLAIMER.md`](https://github.com/swisskyrepo/PayloadsAllTheThings/blob/master/DISCLAIMER.md), MIT License)*.
