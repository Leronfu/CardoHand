# CardoHand Test Firmware & NeoSim Integration

Прошивка самотестирования всех узлов платы **CardoHand v1.3+** (`ESP32-C3 Super Mini`, `NRF24L01+`, `125 кГц LF RFID`, `Grove I2C`).

## Как запускать в NeoSim (`pcbsim`)

```bash
pcbsim validar ../CardoHand.pcb_sim
pcbsim testar-placa ../CardoHand.pcb_sim
pcbsim testar ../CardoHand.cenarios.toml
pcbsim spice ../CardoHand.pcb_sim --correr   # требует: brew install libngspice
```

> **Важно о NeoSim 0.1.0:** встроенный эмулятор QEMU (`qemu-system-xtensa`) запускает прошивки **классического ESP32, ESP32-S3 и STM32**. Эмуляция **ESP32-C3 (RISC-V)** в NeoSim 0.1.0 пока отсутствует, поэтому:
> - Электрическая схема, питание, цепи, `R`/`C`/диоды/транзисторы, `LMV358`, `LM393`, `NRF24L01+`, EMC-проверки и сценарии `CardoHand.cenarios.toml` моделируются **напрямую** с ручным управлением выводами `U2` (`0` / `1` / `Z`).
> - В `platformio.ini` добавлено окружение `esp32s3-neosim` для опционального сухого прогона логики прошивки в Xtensa QEMU.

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
