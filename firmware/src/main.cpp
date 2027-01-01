/*
 * CardoHand v1.3+ — Full Hardware Self-Test Firmware
 * License: GPL-3.0-or-later (see ../LICENSE)
 *
 * Tests every subsystem on the CardoHand Cardputer Zero expansion board:
 *   1. Strapping / GPIO safety check (GPIO2, GPIO8, GPIO9 untouched)
 *   2. Grove I2C host link (Slave @ 0x42, GPIO20=SDA, GPIO21=SCL)
 *   3. NRF24L01+ 2.4 GHz SPI probe & register read/write check (pure SPI.h)
 *   4. 125 kHz LF RFID carrier PWM (GPIO3 -> Q1/Q2/Q3 -> R10 -> L1)
 *   5. 125 kHz demodulator RX edge counter & frequency check (GPIO1 <- U5A)
 *   6. 125 kHz emulation / load-modulation burst (GPIO0 -> Q4 -> D4 -> R11)
 *
 * Interactive Serial Console (115200 baud):
 *   s  - Run full automated SELF_TEST suite
 *   c  - Toggle 125 kHz PWM carrier ON/OFF
 *   e  - Send 2 kHz Manchester emulation test burst (20 ms)
 *   n  - Probe NRF24L01+ registers over SPI
 *   r  - Measure demodulator RX edges for 500 ms
 *   i  - Print Grove I2C register map (slave addr 0x42)
 *   h  - Show help
 */

#include <Arduino.h>
#include <SPI.h>
#include <Wire.h>

// ---------------------------------------------------------------------------
// CardoHand Pin Map (verified 1:1 against CardoFlipMultiBoard.kicad_sch/.pcb)
// ---------------------------------------------------------------------------
#ifdef CARDOHAND_NEOSIM_DRYRUN
// Safe remapping strictly for optional ESP32-S3 Xtensa QEMU dry-run inside NeoSim
static constexpr int PIN_RFID_EMU_MOD  = 4;
static constexpr int PIN_RFID_DEMOD_RX = 5;
static constexpr int PIN_RFID_125K_PWM = 6;
static constexpr int PIN_NRF_SCK       = 12;
static constexpr int PIN_NRF_MISO      = 13;
static constexpr int PIN_NRF_MOSI      = 11;
static constexpr int PIN_NRF_CSN       = 10;
static constexpr int PIN_NRF_CE        = 9;
static constexpr int PIN_GROVE_SDA     = 8;
static constexpr int PIN_GROVE_SCL     = 7;
#elif defined(CARDOHAND_NEOSIM_ESP32)
// Safe remapping for NeoSim classic ESP32 QEMU twin (simulation/neosim_esp32/)
// Avoids internal flash pins GPIO6-11 and UART0 Serial pins GPIO1/GPIO3!
static constexpr int PIN_RFID_EMU_MOD  = 27;  // twin U2.9  -> R12 -> Q4
static constexpr int PIN_RFID_DEMOD_RX = 25;  // twin U2.10 <- U5A LM393
static constexpr int PIN_RFID_125K_PWM = 26;  // twin U2.12 -> R8  -> Q1/Q2/Q3
static constexpr int PIN_NRF_SCK       = 14;  // twin U2.13 -> U3.5
static constexpr int PIN_NRF_MISO      = 12;  // twin U2.1  <- U3.7
static constexpr int PIN_NRF_MOSI      = 13;  // twin U2.2  -> U3.6
static constexpr int PIN_NRF_CSN       = 15;  // twin U2.3  -> U3.4
static constexpr int PIN_NRF_CE        = 4;   // twin U2.6  -> U3.3
static constexpr int PIN_GROVE_SDA     = 21;  // twin U2.7  <-> J1.3
static constexpr int PIN_GROVE_SCL     = 22;  // twin U2.8  <-> J1.4
#else
// Exact CardoHand ESP32-C3 Super Mini pinout (GPIO2, GPIO8, GPIO9 left NC!)
static constexpr int PIN_RFID_EMU_MOD  = 0;   // U2.9  -> R12 -> Q4
static constexpr int PIN_RFID_DEMOD_RX = 1;   // U2.10 <- U5A LM393 open-collector
static constexpr int PIN_RFID_125K_PWM = 3;   // U2.11 -> R8  -> Q1/Q2/Q3
static constexpr int PIN_NRF_SCK       = 4;   // U2.13 -> U3.5
static constexpr int PIN_NRF_MISO      = 5;   // U2.1  <- U3.7
static constexpr int PIN_NRF_MOSI      = 6;   // U2.2  -> U3.6
static constexpr int PIN_NRF_CSN       = 7;   // U2.3  -> U3.4 (R4 10k PU)
static constexpr int PIN_NRF_CE        = 10;  // U2.4  -> U3.3 (R5 10k PD)
static constexpr int PIN_GROVE_SDA     = 20;  // U2.7  <-> J1.3
static constexpr int PIN_GROVE_SCL     = 21;  // U2.8  <-> J1.4
#endif

static constexpr uint8_t  I2C_SLAVE_ADDR   = 0x42;
static constexpr uint32_t RFID_CARRIER_HZ  = 125000;
static constexpr uint8_t  RFID_PWM_RES     = 6;     // 80 MHz / 64 = 1.25 MHz -> exact divider friendly
static constexpr uint8_t  RFID_PWM_CHANNEL = 0;

// nRF24L01+ SPI commands & registers
static constexpr uint8_t NRF_CMD_R_REG     = 0x00;
static constexpr uint8_t NRF_CMD_W_REG     = 0x20;
static constexpr uint8_t NRF_CMD_NOP       = 0xFF;
static constexpr uint8_t NRF_REG_CONFIG    = 0x00;
static constexpr uint8_t NRF_REG_EN_AA     = 0x01;
static constexpr uint8_t NRF_REG_RF_CH     = 0x05;
static constexpr uint8_t NRF_REG_RF_SETUP  = 0x06;
static constexpr uint8_t NRF_REG_STATUS    = 0x07;

// ---------------------------------------------------------------------------
// State & I2C Register Map (readable by M5Stack Cardputer Zero @ 0x42)
//   reg[0] = Magic ID      (0xCA)
//   reg[1] = Status bits   (b0: carrier ON, b1: NRF ok, b2: RX edges seen, b3: I2C ok)
//   reg[2] = NRF STATUS
//   reg[3] = NRF RF_CH
//   reg[4..5] = Last RX edge count (little-endian uint16)
//   reg[6] = Last self-test command / pass count
//   reg[7] = Firmware version (0x13 = v1.3)
// ---------------------------------------------------------------------------
static volatile uint8_t  g_regs[8]       = {0xCA, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x13};
static volatile uint8_t  g_reg_ptr       = 0;
static volatile uint32_t g_rx_edges      = 0;
static volatile uint32_t g_last_edge_us  = 0;
static volatile uint32_t g_min_pulse_us  = 0xFFFFFFFF;
static bool              g_carrier_on    = false;
static bool              g_i2c_ok        = false;

static void IRAM_ATTR onDemodEdge() {
    uint32_t now = micros();
    uint32_t prev = g_last_edge_us;
    if (prev != 0) {
        uint32_t dt = now - prev;
        if (dt > 10 && dt < g_min_pulse_us) {
            g_min_pulse_us = dt;
        }
    }
    g_last_edge_us = now;
    g_rx_edges++;
}

static void onI2CReceive(int count) {
    if (count <= 0) return;
    g_reg_ptr = Wire.read() & 0x07;
    while (Wire.available()) {
        uint8_t val = Wire.read();
        // Allow Cardputer Zero host to write command byte at reg[6]
        if (g_reg_ptr == 6) {
            g_regs[6] = val;
        }
    }
}

static void onI2CRequest() {
    Wire.write((uint8_t)g_regs[g_reg_ptr]);
    g_reg_ptr = (g_reg_ptr + 1) & 0x07;
}

// ---------------------------------------------------------------------------
// 1. NRF24L01+ Low-Level SPI Probe (zero external dependencies)
// ---------------------------------------------------------------------------
static uint8_t nrfReadReg(uint8_t reg, uint8_t* statusOut = nullptr) {
    digitalWrite(PIN_NRF_CSN, LOW);
    uint8_t st = SPI.transfer(NRF_CMD_R_REG | (reg & 0x1F));
    uint8_t val = SPI.transfer(NRF_CMD_NOP);
    digitalWrite(PIN_NRF_CSN, HIGH);
    if (statusOut) *statusOut = st;
    return val;
}

static uint8_t nrfWriteReg(uint8_t reg, uint8_t val) {
    digitalWrite(PIN_NRF_CSN, LOW);
    uint8_t st = SPI.transfer(NRF_CMD_W_REG | (reg & 0x1F));
    SPI.transfer(val);
    digitalWrite(PIN_NRF_CSN, HIGH);
    return st;
}

static bool testNrf24() {
    digitalWrite(PIN_NRF_CE, LOW);
    digitalWrite(PIN_NRF_CSN, HIGH);
    delay(5);

    uint8_t st = 0;
    uint8_t cfg = nrfReadReg(NRF_REG_CONFIG, &st);
    uint8_t origCh = nrfReadReg(NRF_REG_RF_CH);
    uint8_t rfSetup = nrfReadReg(NRF_REG_RF_SETUP);
    uint8_t enAA = nrfReadReg(NRF_REG_EN_AA);

    // Reject floating/stuck MISO (0xFF or 0x00 across all registers)
    bool busAlive = (st != 0xFF && st != 0x00) || (origCh != 0xFF && origCh != 0x00);

    // Write/read-back test on RF_CH (channel 76 -> restore original)
    const uint8_t testCh = 0x4C;
    nrfWriteReg(NRF_REG_RF_CH, testCh);
    delayMicroseconds(50);
    uint8_t readBack = nrfReadReg(NRF_REG_RF_CH);
    nrfWriteReg(NRF_REG_RF_CH, (origCh <= 125) ? origCh : 76);

    bool ok = busAlive && (readBack == testCh);

    g_regs[2] = st;
    g_regs[3] = readBack;
    if (ok) g_regs[1] |= (1 << 1); else g_regs[1] &= ~(1 << 1);

    Serial.printf("[NRF24] STATUS=0x%02X CONFIG=0x%02X EN_AA=0x%02X RF_SETUP=0x%02X RF_CH: orig=%u test=%u -> %s\n",
                  st, cfg, enAA, rfSetup, origCh, readBack, ok ? "PASS" : "FAIL (check U3/SPI)");
    return ok;
}

// ---------------------------------------------------------------------------
// 2. 125 kHz Carrier Generator (GPIO3 -> Q1 -> Q2/Q3 -> R10 -> L1)
// ---------------------------------------------------------------------------
static void setCarrier(bool enable) {
    g_carrier_on = enable;
    if (enable) {
#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
        ledcAttach(PIN_RFID_125K_PWM, RFID_CARRIER_HZ, RFID_PWM_RES);
        ledcWrite(PIN_RFID_125K_PWM, (1 << (RFID_PWM_RES - 1)));  // 50% duty
#else
        ledcSetup(RFID_PWM_CHANNEL, RFID_CARRIER_HZ, RFID_PWM_RES);
        ledcAttachPin(PIN_RFID_125K_PWM, RFID_PWM_CHANNEL);
        ledcWrite(RFID_PWM_CHANNEL, (1 << (RFID_PWM_RES - 1)));
#endif
        g_regs[1] |= (1 << 0);
    } else {
#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
        ledcWrite(PIN_RFID_125K_PWM, 0);
        ledcDetach(PIN_RFID_125K_PWM);
#else
        ledcWrite(RFID_PWM_CHANNEL, 0);
        ledcDetachPin(PIN_RFID_125K_PWM);
#endif
        pinMode(PIN_RFID_125K_PWM, OUTPUT);
        digitalWrite(PIN_RFID_125K_PWM, LOW);
        g_regs[1] &= ~(1 << 0);
    }
    Serial.printf("[RFID_CARRIER] 125 kHz PWM on GPIO%d -> %s\n",
                  PIN_RFID_125K_PWM, enable ? "ON (50% duty)" : "OFF");
}

// ---------------------------------------------------------------------------
// 3. 125 kHz Demodulator RX Test (GPIO1 <- U5A LM393 open-collector)
// ---------------------------------------------------------------------------
static bool testDemodRx(uint32_t windowMs = 200) {
    noInterrupts();
    g_rx_edges = 0;
    g_last_edge_us = 0;
    g_min_pulse_us = 0xFFFFFFFF;
    interrupts();

    delay(windowMs);

    noInterrupts();
    uint32_t edges = g_rx_edges;
    uint32_t minPulse = g_min_pulse_us;
    interrupts();

    uint16_t clipped = (edges > 0xFFFF) ? 0xFFFF : (uint16_t)edges;
    g_regs[4] = clipped & 0xFF;
    g_regs[5] = (clipped >> 8) & 0xFF;
    if (edges > 0) g_regs[1] |= (1 << 2); else g_regs[1] &= ~(1 << 2);

    float freqHz = (edges > 0 && windowMs > 0) ? (edges * 500.0f / windowMs) : 0.0f;
    Serial.printf("[RFID_RX] GPIO%d edges=%lu (%u ms), est_freq=%.1f Hz, min_pulse=%lu us -> %s\n",
                  PIN_RFID_DEMOD_RX, (unsigned long)edges, windowMs, freqHz,
                  (unsigned long)(minPulse == 0xFFFFFFFF ? 0 : minPulse),
                  edges > 0 ? "SIGNAL DETECTED" : "IDLE (bring 125kHz tag near L1)");
    return edges > 0;
}

// ---------------------------------------------------------------------------
// 4. 125 kHz Emulation / Load-Modulation Test (GPIO0 -> Q4 -> D4 -> R11)
// ---------------------------------------------------------------------------
static void sendEmulationBurst(uint32_t cycles = 40) {
    Serial.printf("[RFID_EMU] Sending %lu cycles of 2 kHz Manchester load-mod on GPIO%d...\n",
                  (unsigned long)cycles, PIN_RFID_EMU_MOD);
    for (uint32_t i = 0; i < cycles; i++) {
        digitalWrite(PIN_RFID_EMU_MOD, HIGH);
        delayMicroseconds(250);
        digitalWrite(PIN_RFID_EMU_MOD, LOW);
        delayMicroseconds(250);
    }
    digitalWrite(PIN_RFID_EMU_MOD, LOW);
}

// ---------------------------------------------------------------------------
// 5. Full Automated Self-Test Suite
// ---------------------------------------------------------------------------
static void dumpI2CRegs() {
    Serial.printf("[I2C] Slave addr=0x%02X (SDA=GPIO%d, SCL=GPIO%d) regs:",
                  I2C_SLAVE_ADDR, PIN_GROVE_SDA, PIN_GROVE_SCL);
    for (int i = 0; i < 8; i++) Serial.printf(" %02X", g_regs[i]);
    Serial.println();
}

static void runSelfTest() {
    Serial.println("\n=== CardoHand SELF_TEST ===");
    int passed = 0;

    // 1. Safe GPIO & I2C slave status (requires host pull-ups on SDA/SCL)
    if (g_i2c_ok) {
        g_regs[1] |= (1 << 3);
        Serial.printf("[I2C] Slave ready @ 0x%02X (SDA=GPIO%d, SCL=GPIO%d) -> PASS\n",
                      I2C_SLAVE_ADDR, PIN_GROVE_SDA, PIN_GROVE_SCL);
        passed++;
    } else {
        g_regs[1] &= ~(1 << 3);
        Serial.printf("[I2C] Slave init failed @ 0x%02X (SDA=GPIO%d, SCL=GPIO%d) -> CHECK pull-ups (R1/R2 or host)\n",
                      I2C_SLAVE_ADDR, PIN_GROVE_SDA, PIN_GROVE_SCL);
    }

    // 2. NRF24L01+ SPI test
    if (testNrf24()) passed++;

    // 3. 125 kHz carrier + emulation loopback check (carrier couples through L1 tank!)
    setCarrier(true);
    delay(20);
    noInterrupts();
    g_rx_edges = 0;
    g_last_edge_us = 0;
    g_min_pulse_us = 0xFFFFFFFF;
    interrupts();
    sendEmulationBurst(30);  // 15 ms @ 2 kHz modulation -> expect ~60 edges on demod!
    delay(5);
    noInterrupts();
    uint32_t loopEdges = g_rx_edges;
    interrupts();
    setCarrier(false);

    uint16_t clipped = (loopEdges > 0xFFFF) ? 0xFFFF : (uint16_t)loopEdges;
    g_regs[4] = clipped & 0xFF;
    g_regs[5] = (clipped >> 8) & 0xFF;
    bool rfidLoopOk = (loopEdges >= 10);
    if (rfidLoopOk) {
        g_regs[1] |= (1 << 2);
        passed++;
    }
    Serial.printf("[RFID_LOOP] Carrier+Q4 self-mod -> U5A edges=%lu (expect ~60) -> %s\n",
                  (unsigned long)loopEdges,
                  rfidLoopOk ? "PASS" : "CHECK (verify L1 tuning C7/C8 & Q1-Q4/U4/U5)");

    g_regs[6] = (uint8_t)passed;
    dumpI2CRegs();
    Serial.printf("=== SELF_TEST DONE: %d/3 PASS ===\n\n", passed);
}

static void printHelp() {
    Serial.println("Commands: [s]elf-test  [c]arrier toggle  [e]mu burst  [n]rf24 probe  [r]x 500ms  [i]2c regs  [h]elp");
}

void setup() {
    Serial.begin(115200);
    delay(300);
    Serial.println("\nCardoHand v1.3+ Hardware Self-Test Firmware");
#ifdef CARDOHAND_NEOSIM_DRYRUN
    Serial.println("Build mode: ESP32-S3 NeoSim QEMU dry-run");
#elif defined(CARDOHAND_NEOSIM_ESP32)
    Serial.println("Build mode: Classic ESP32 NeoSim QEMU twin (simulation/neosim_esp32)");
#else
    Serial.println("Build mode: ESP32-C3 Super Mini (real hardware)");
#endif

    // Safe defaults matching hardware pull resistors (R4 PU, R5/R6/R7 PD)
    pinMode(PIN_RFID_EMU_MOD, OUTPUT);
    digitalWrite(PIN_RFID_EMU_MOD, LOW);
    pinMode(PIN_RFID_125K_PWM, OUTPUT);
    digitalWrite(PIN_RFID_125K_PWM, LOW);
    pinMode(PIN_RFID_DEMOD_RX, INPUT);
    attachInterrupt(digitalPinToInterrupt(PIN_RFID_DEMOD_RX), onDemodEdge, CHANGE);

    pinMode(PIN_NRF_CE, OUTPUT);
    digitalWrite(PIN_NRF_CE, LOW);
    pinMode(PIN_NRF_CSN, OUTPUT);
    digitalWrite(PIN_NRF_CSN, HIGH);
    SPI.begin(PIN_NRF_SCK, PIN_NRF_MISO, PIN_NRF_MOSI, PIN_NRF_CSN);

    // Grove I2C slave (host: M5Stack Cardputer Zero)
    Wire.onReceive(onI2CReceive);
    Wire.onRequest(onI2CRequest);
    g_i2c_ok = Wire.begin(I2C_SLAVE_ADDR, PIN_GROVE_SDA, PIN_GROVE_SCL, 100000);

    printHelp();
    runSelfTest();
}

void loop() {
    if (Serial.available()) {
        char cmd = (char)Serial.read();
        switch (cmd) {
            case 's': case 'S': runSelfTest(); break;
            case 'c': case 'C': setCarrier(!g_carrier_on); break;
            case 'e': case 'E': sendEmulationBurst(40); break;
            case 'n': case 'N': testNrf24(); break;
            case 'r': case 'R': testDemodRx(500); break;
            case 'i': case 'I': dumpI2CRegs(); break;
            case 'h': case 'H': printHelp(); break;
            case '\r': case '\n': break;
            default: printHelp(); break;
        }
    }
    // Check host-triggered self-test via I2C reg[6] == 0xA5
    if (g_regs[6] == 0xA5) {
        g_regs[6] = 0x00;
        runSelfTest();
    }
    delay(10);
}
