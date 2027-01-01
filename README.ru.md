# CardoHand — Expansion PCB for M5Stack Cardputer Zero

**Язык / Language:** [English](README.md) | **Русский**

[![Software License: GPL v3](https://img.shields.io/badge/Software-GPLv3+-blue.svg)](LICENSE)
[![Hardware License: CERN-OHL-S v2](https://img.shields.io/badge/Hardware-CERN--OHL--S--2.0-green.svg)](LICENSE-HARDWARE)
[![KiCad 10](https://img.shields.io/badge/KiCad-10.0-314CB0.svg)](https://www.kicad.org/)

Компактная **2-слойная плата расширения (`78.0 × 49.0 мм`, FR-4, 1.6 мм, JLCPCB)** для **M5Stack Cardputer Zero**, объединяющая:
1. **ESP32-C3 Super Mini** (SMD-монтаж, связь с хостом по I2C через боковой Grove `HY2.0-4P`)
2. **NRF24L01+ 8-pin** (2.4 ГГц, монтаж в `Ø1.0 мм` PTH с обрезкой выводов заподлицо со стороны `B.Cu`)
3. **125 кГц LF RFID** (чтение/запись/эмуляция EM4100 / HID Prox / Indala) с **2-слойной планарной спиральной PCB-катушкой** (`36 × 30 мм`, 80 витков `CW/CW`)
4. **Независимое питание `3.3 В` (`AP2112K-3.3`, 600 мА)** и **защита от обратного питания (`B5819W`)** при прошивке по USB-C

![CardoHand v1.3 Top 3D Render](jlcpcb/renders/pcb_3d_top.png)

![CardoHand v1.3 Bottom 3D Render](jlcpcb/renders/pcb_3d_bottom.png)

---

## Статус проверки (v1.3 — финальная полировка)

| Проверка | Результат |
| --- | --- |
| **ERC (KiCad 10, основная + QEMU-двойник)** | `0 violations` / `0 violations` |
| **DRC (`--schematic-parity --refill-zones`)** | `0 errors`, `0 unconnected items`, `0 schematic parity issues` (`7` `silk_edge_clearance` на библиотечной шелкографии `J1` у левого края) |
| **BOM / CPL / `LCSC`** | `51` позиций в BOM (`0` пропущенных, `0` `CHECK_LCSC`: `C8` = `C2177076`), `56` в CPL (`0` расхождений) |
| **Питание `ESP32_5V` (NeoSim)** | Просадка **`8.1 mV`** @ `51 mA` (было `18 mV` до усиления шины) |
| **3D STEP-экспорт** | Полная модель [jlcpcb/CardoFlipMultiBoard.step](jlcpcb/CardoFlipMultiBoard.step) (`5.2 МБ`, включая THT `J1` и внешний модуль `NRF24L01+PA+LNA`) |
| **Симуляция 125 кГц** | Python RK4 transient + AC sweep: `16 / 16` чистых фронтов на выходе компаратора |

---

## Механика и габариты

- **Размер платы:** `78.0 × 49.0 мм` (уменьшена на `2 мм` сверху и по `3 мм` слева, справа и снизу относительно задней крышки `84 × 54 мм` Cardputer Zero; верхний вырез убран).
- **Скругления:** `R2.0 мм` сверху, `R3.0 мм` снизу.
- **Крепёжные отверстия M2 (NPTH, `Ø2.2 мм`, keep-out `Ø4.8 мм`):**
  - `H1 = (25.00, 2.00) мм`
  - `H2 = (53.00, 2.00) мм`
  - Межцентровое расстояние `28.00 мм`, точно соответствует верхнему ряду отверстий из `CardputerZero.stl`.
- **Обратная сторона (`B.Cu`):** полностью плоская (`0` компонентов). При сборке наклеить **ферритовый лист `0.2–0.3 мм`** под зоной катушки и **подрезать выводы `NRF24L01+` / `J1` заподлицо**.
- Подробные замеры корпуса: [mechanics.md](mechanics.md).

---

## Интерфейс с Cardputer Zero (Grove `J1`, HY2.0-4P THT, левый край)

Разъём `J1` — **выводной (THT) угловой** `JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal` (`Ø0.75 мм` PTH, `LCSC C160235` / `S4B-PH-KL(LF)(SN)`, совместим по шагу `2.00 мм` с `HY2.0-4P` Grove; выводы со стороны `B.Cu` подрезаются заподлицо).

| Пин | Цепь | Назначение |
| --- | --- | --- |
| `1` | `GND` | Общий провод |
| `2` | `GROVE_5V` | Вход `5 В` (через `D1 B5819W` → `+5V_SYS`) |
| `3` | `GROVE_SDA` | I2C SDA → `ESP32-C3 GPIO20` |
| `4` | `GROVE_SCL` | I2C SCL → `ESP32-C3 GPIO21` |

*(На плате предусмотрены DNP-площадки `R1`, `R2` `4.7 kΩ` для опциональной подтяжки I2C.)*

---

## Распределение GPIO (ESP32-C3 Super Mini)

Strapping-пины `GPIO2`, `GPIO8`, `GPIO9` и вывод `3V3` **не подключены** — исключены конфликты загрузки и перегрузка встроенного LDO.

| GPIO | Пин U2 | Цепь | Назначение |
| --- | --- | --- | --- |
| `GPIO0` | `9` | `RFID_EMU_MOD` | Управление MOSFET эмуляции `Q4` |
| `GPIO1` | `10` | `RFID_DEMOD_RX` | Выход компаратора демодулятора `U5A` |
| `GPIO3` | `12` | `RFID_125K_PWM` | Несущая 125 кГц на драйвер `Q1/Q2/Q3` |
| `GPIO4` | `13` | `NRF_SCK` | SPI SCK для `NRF24L01+` |
| `GPIO5` | `1` | `NRF_MISO` | SPI MISO |
| `GPIO6` | `2` | `NRF_MOSI` | SPI MOSI |
| `GPIO7` | `3` | `NRF_CSN` | SPI Chip Select |
| `GPIO10` | `6` | `NRF_CE` | NRF24 Chip Enable |
| `GPIO20` | `7` | `GROVE_SDA` | Хост-связь I2C SDA |
| `GPIO21` | `8` | `GROVE_SCL` | Хост-связь I2C SCL |

---

## 125 кГц LF RFID и симуляция

- **Катушка `L1` (`PlanarCoil_125kHz_2L`):** `36.0 × 30.0 мм`, 2 слоя (`F.Cu` + `B.Cu`), `40` витков/слой (`80` всего), `w = 0.15 мм / s = 0.13 мм`, одинаковое направление намотки **CW / CW** (подтверждено `CCW_segs = 0` на обоих слоях).
- **Расчёт по 3D-формуле Неймана (свободный воздух):** `L = 149.89 мкГн`, `R_dc = 23.28 Ом`, `Q @ 125 кГц = 5.06`, `C_res = 10.82 нФ`.
- **С ферритовым листом `0.2–0.3 мм` (`+20%`):** `L ≈ 179.9 мкГн`, `C_res ≈ 9.01 нФ`.
- **Делитель огибающей (найден и исправлен при симуляции):** `R15 = 22 kΩ` + `R23 = 6.8 kΩ` (`0.236×`), `C12 = 4.7 nF`, ФНЧ ОУ `C16 = 47 pF || R19 = 100 kΩ`, гистерезис компаратора `R20 = 47 kΩ` (`~70 мВ`).
- **Контрольные точки:** `TP1 (3V3)`, `TP2 (GND)`, `TP3 (125K_PWM)`, `TP4 (TANK_ENV)`, `TP5 (DEMOD_OUT)`.

![125 kHz Simulation Waveforms](simulation/rfid_125khz_waveforms.png)

Готовый SPICE-нетлист для `ngspice` / `LTspice`: [simulation/rfid_125khz_sim.cir](simulation/rfid_125khz_sim.cir).

---

## Файлы для производства (JLCPCB)

- Gerber + Drill ZIP: [jlcpcb/CardoFlipMultiBoard_JLCPCB_Gerbers.zip](jlcpcb/CardoFlipMultiBoard_JLCPCB_Gerbers.zip)
- BOM (JLCPCB): [jlcpcb/CardoFlipMultiBoard_BOM_JLCPCB.csv](jlcpcb/CardoFlipMultiBoard_BOM_JLCPCB.csv) *(все LCSC-коды заполнены, включая `C8 = C2177076` — TDK `CGA4C2NP02A152J060AA`, `1.5 nF 100V C0G 0805`; проверьте наличие перед заказом)*
- CPL (Pick & Place, верх): [jlcpcb/CardoFlipMultiBoard_CPL_JLCPCB.csv](jlcpcb/CardoFlipMultiBoard_CPL_JLCPCB.csv)
- 3D STEP платы: [jlcpcb/CardoFlipMultiBoard.step](jlcpcb/CardoFlipMultiBoard.step)
- Схема PDF: [jlcpcb/renders/CardoFlipMultiBoard_schematic.pdf](jlcpcb/renders/CardoFlipMultiBoard_schematic.pdf)

---

## Симуляция в NeoSim (`pcbsim`) и тестовая прошивка

Проект полностью подготовлен к проверке и симуляции в **NeoSim** (`pcbsim`):
- Файл проекта (реальный `ESP32-C3`): [CardoHand.pcb_sim](CardoHand.pcb_sim) (`65 / 65` распознанных компонентов, просадка `ESP32_5V` снижена с `18 мВ` до **`8.1 мВ`** @ `51 мА`)
- Автоматические сценарии: [CardoHand.cenarios.toml](CardoHand.cenarios.toml) *(сценарий пассивов проходит; при установленном `libngspice` transient-тест шин питания сейчас упирается во внутреннюю ошибку сходимости NeoSim `sw_u1_en` при `t = 501 ns`, в DC-режиме все шины и `D3` в норме)*
- **Эмуляция прошивки через классический ESP32 (QEMU-двойник):** [simulation/neosim_esp32/CardoHand_ESP32_Emu.pcb_sim](simulation/neosim_esp32/CardoHand_ESP32_Emu.pcb_sim) (пересобирается скриптом [scripts/build_neosim_esp32_twin.py](scripts/build_neosim_esp32_twin.py); использует **реальную** разводку меди `CardoFlipMultiBoard.kicad_pcb`, но переназначает `U2` на классический `ESP32` с безопасными пинами под `qemu-system-xtensa -machine esp32`, **не меняя** production-файлы `ESP32-C3`)
- Тестовая прошивка PlatformIO/Arduino: [firmware/src/main.cpp](firmware/src/main.cpp) (`esp32-c3-supermini` и `esp32-neosim`) и руководство [firmware/README.md](firmware/README.md)

```bash
# Электрическая проверка реальной платы ESP32-C3
pcbsim validar CardoHand.pcb_sim
pcbsim testar-placa CardoHand.pcb_sim
pcbsim testar CardoHand.cenarios.toml

# Запуск прошивки внутри QEMU на классическом ESP32-двойнике
PCBSIM_PIO=~/.platformio/penv/bin/pio \
PCBSIM_QEMU=/Applications/NeoSim.app/Contents/Resources/ferramentas/qemu/bin/qemu-system-xtensa \
/Applications/NeoSim.app/Contents/Resources/python/bin/python3 -m pcbsim testar simulation/neosim_esp32/CardoHand_ESP32_Emu.cenarios.toml
```

> В **NeoSim 0.1.0** встроенный QEMU (`qemu-system-xtensa`) запускает классический ESP32, ESP32-S3 и STM32, но пока не эмулирует **ESP32-C3 (RISC-V)**. Двойник в `simulation/neosim_esp32/` позволяет реально исполнить тестовую прошивку (`env = esp32-neosim`) в QEMU прямо на меди CardoHand. SPI-ведомого `NRF24L01+` в QEMU нет, а для `Wire.begin()` нужны внешние pull-up резисторы на `SDA/SCL`.

---

## Полная пересборка из скриптов

Требуются **KiCad 10** (`kicad-cli`) и **Python 3.9+** (`numpy` для расчёта индуктивности):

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

## Лицензии (строгий copyleft)

Чтобы все производные разработки (как аппаратные, так и программные) оставались открытыми:
- **Программное обеспечение, скрипты, симуляция и будущие прошивки** (`scripts/`, `simulation/`, `*.py`, `firmware/`): **[GNU General Public License v3.0 or later (`GPL-3.0-or-later`)](LICENSE)**.
- **Аппаратная часть, схемы, PCB и собственные 3D-модели** (`*.kicad_*`, `Custom.kicad_sym`, `footprints.pretty/`, `jlcpcb/`, `mechanics.md`): **[CERN Open Hardware Licence Version 2 — Strongly Reciprocal (`CERN-OHL-S-2.0`)](LICENSE-HARDWARE)**.
- Сторонние 3D-модели и шаблоны перечислены в [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

---

## Legal Notice / Отказ от ответственности

Материалы данного репозитория (схемы, PCB, прошивки, скрипты) предназначены **исключительно для образовательных и исследовательских целей**. Автор и контрибьюторы **не несут ответственности** за любое неправомерное или неавторизованное использование данной платы и сопутствующего ПО.

Полный текст: [LEGAL_NOTICE.md](LEGAL_NOTICE.md) *(шаблон [`swisskyrepo/PayloadsAllTheThings/DISCLAIMER.md`](https://github.com/swisskyrepo/PayloadsAllTheThings/blob/master/DISCLAIMER.md), MIT License)*.
