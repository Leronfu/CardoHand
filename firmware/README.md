# CardoHand Test Firmware & NeoSim Integration

Прошивка самотестирования всех узлов платы **CardoHand v1.3+** (`ESP32-C3 Super Mini`, `NRF24L01+`, `125 кГц LF RFID`, `Grove I2C`).

## Как запускать в NeoSim (`pcbsim`)

```bash
pcbsim validar ../CardoHand.pcb_sim
pcbsim testar-placa ../CardoHand.pcb_sim
pcbsim testar ../CardoHand.cenarios.toml
pcbsim spice ../CardoHand.pcb_sim --correr   # требует: brew install libngspice
```

> **Важно о NeoSim 0.1.0:** встроенный эмулятор QEMU (`qemu-system-xtensa`) запускает прошивки **классического ESP32, ESP32-S3 и STM32**, но пока не эмулирует **ESP32-C3 (RISC-V)**:
> - **Реальная плата (`CardoHand.pcb_sim`)**: электрическая схема, питание (просадка `ESP32_5V` **`8.5 мВ`**), цепи, `R`/`C`/диоды/транзисторы, `LMV358`, `LM393`, `NRF24L01+`, EMC-проверки и сценарии `CardoHand.cenarios.toml` моделируются **напрямую** с ручным управлением выводами `U2` (`0` / `1` / `Z`).
> - **Классический ESP32-двойник для QEMU (`simulation/neosim_esp32/CardoHand_ESP32_Emu.pcb_sim`)**: позволяет реально запустить прошивку (`env = esp32-neosim`) в `qemu-system-xtensa -machine esp32` прямо поверх настоящей меди `CardoFlipMultiBoard.kicad_pcb`, **не меняя** production-файлы `ESP32-C3`!

### Запуск эмуляции прошивки на классическом ESP32 (QEMU)

```bash
# 1. Пересобрать двойник (если менялась схема)
python3 scripts/build_neosim_esp32_twin.py

# 2. Собрать прошивку под классический ESP32 (безопасные пины без GPIO6-11 и UART0)
pio run -d firmware -e esp32-neosim

# 3. Запустить в NeoSim QEMU (из CLI, указывая встроенный в NeoSim.app QEMU)
PCBSIM_PIO=~/.platformio/penv/bin/pio \
PCBSIM_QEMU=/Applications/NeoSim.app/Contents/Resources/ferramentas/qemu/bin/qemu-system-xtensa \
/Applications/NeoSim.app/Contents/Resources/python/bin/python3 -m pcbsim testar simulation/neosim_esp32/CardoHand_ESP32_Emu.cenarios.toml
```

### Таблица переназначения пинов (`ESP32-C3` → `ESP32` QEMU)

| Цепь | Пин `U2` | Реальный `ESP32-C3` | Двойник `ESP32` (QEMU) | Причина |
| --- | :---: | :---: | :---: | --- |
| `RFID_EMU_MOD` | `9` | `GPIO0` | `GPIO27` | свободный IO |
| `RFID_DEMOD_RX` | `10` | `GPIO1` | `GPIO25` | `GPIO1` занят `U0TXD` |
| `RFID_125K_PWM` | `12` | `GPIO3` | `GPIO26` | `GPIO3` занят `U0RXD` |
| `NRF_SCK` | `13` | `GPIO4` | `GPIO14` | `HSPI SCK` |
| `NRF_MISO` | `1` | `GPIO5` | `GPIO12` | `HSPI MISO` |
| `NRF_MOSI` | `2` | `GPIO6` | `GPIO13` | `GPIO6` — flash |
| `NRF_CSN` | `3` | `GPIO7` | `GPIO15` | `GPIO7` — flash |
| `NRF_CE` | `6` | `GPIO10` | `GPIO4` | `GPIO10` — flash |
| `GROVE_SDA` | `7` | `GPIO20` | `GPIO21` | стандартный I2C SDA |
| `GROVE_SCL` | `8` | `GPIO21` | `GPIO22` | стандартный I2C SCL |

*(На `ESP32` пины `GPIO6–11` подключены к внутренней flash-памяти, а `GPIO1/3` — к UART0 Serial.)*

## Сборка и прошивка на реальную плату (ESP32-C3 Super Mini)

```bash
cd firmware
pio run -e esp32-c3-supermini
pio run -e esp32-c3-supermini -t upload
pio device monitor -b 115200
```

## Что проверяет прошивка

1. **Безопасность strapping-пинов**: `GPIO2`, `GPIO8`, `GPIO9` не задействованы.
2. **Grove I2C Slave (`0x42`, `GPIO20=SDA`, `GPIO21=SCL`)**: карта регистров состояния для хоста **M5Stack Cardputer Zero** (запись `0xA5` в регистр `6` запускает самотестирование).
3. **`NRF24L01+` SPI (`SCK=4, MISO=5, MOSI=6, CSN=7, CE=10`)**: чтение `STATUS`, `CONFIG`, `EN_AA`, `RF_SETUP` и тест запись/чтение `RF_CH` (без внешних библиотек).
4. **Несущая 125 кГц (`GPIO3`, LEDC PWM, 50%)**: раскачка драйвера `Q1/Q2/Q3 → R10 → L1`.
5. **Демодулятор RX (`GPIO1`, прерывание `CHANGE`)**: подсчёт фронтов, оценка частоты и минимальной длительности импульса.
6. **Эмуляция / нагрузочная модуляция (`GPIO0 → Q4 → D4 → R11`)**: пачка 2 кГц (Манчестер) с самопроверкой через петлю `L1 → D5/D6 → U4 → U5A`.

## Команды консоли (`115200`)

- `s` — полный `SELF_TEST`
- `c` — вкл/выкл несущей `125 кГц`
- `e` — тестовая пачка эмуляции `2 кГц`
- `n` — проверка `NRF24L01+` по SPI
- `r` — прослушивание `RFID_DEMOD_RX` в течение `500 мс`
- `i` — дамп регистров I2C (`0x42`)
- `h` — справка

## Лицензия

**GPL-3.0-or-later** (`../LICENSE`).
