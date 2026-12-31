# Mechanical & Physical Specification — Cardputer Zero Expansion Backpack

> **AGENT RULE:** Do NOT invent or assume any `[TODO]` value below. If any required dimension is still marked `[TODO]`, STOP during Phase 1 and ask the user to provide the exact numbers before generating `Edge.Cuts` or placing mounting holes.

---

## 1. Coordinate System & Orientation (KiCad PCBnew Convention)

To prevent mirroring errors between the host device and the PCB:
- **Viewpoint**: Looking directly at the **rear panel** of the Cardputer Zero (backpack mounted on the back).
- **Origin `(0, 0)`**: **Top-Left corner** of the PCB `Edge.Cuts` bounding box.
- **Axes**: `+X` goes **Right**, `+Y` goes **Down** (matches KiCad PCBnew native coordinates).
- **PCB Sides**:
  - `B.Cu` (Bottom): Faces **toward** the Cardputer Zero rear case. **Strictly no tall components or protruding through-hole leads** on `B.Cu` (flat solder mask only, plus planar 125 kHz coil layer).
  - `F.Cu` (Top): Faces **outward** (away from the Cardputer Zero). Mount ESP32-C3 Super Mini, NRF24L01+, Grove connector, active ICs, passives, and test points here.

---

## 2. Board Outline (`Edge.Cuts`) — APPROVED

- **Target Host**: M5Stack Cardputer Zero
- **Reference Docs**: `https://cardputer.cc/#/documents/cp0-peripheral`, `https://cardputer.cc/#/documents/`
- **Source Geometry**: `CardputerZero.stl` (binary STL, 2 shells: front `84.0 x 54.0 x 9.1 mm`, rear `84.0 x 54.0 x 19.9 mm`, assembled thickness `23.1 mm`)
- **PCB Outline (`Edge.Cuts`)**: **`84.0 mm x 54.0 mm`** *(full host rear footprint with a **`3.0 mm` deep center top notch** at `X = 32.0–52.0 mm, Y = 0.0–3.0 mm` to clear the Cap/Hat expansion port)*
- **Origin `(0, 0)`**: Top-Left corner of the Cardputer Zero rear panel / PCB `Edge.Cuts` bounding box
- **Outer Corner Radii**: **`2.0 mm`** (top corners TL/TR), **`3.0 mm`** (bottom corners BL/BR)
- **Overall Host Thickness (Z)**: `23.1 mm`
- **PCB Thickness / Stackup**: **`1.6 mm`, 2-layer FR-4** (`F.Cu` + `B.Cu`, `1 oz` copper both sides, JLCPCB standard 2-layer rules: min trace/space `0.127 mm / 0.127 mm`, preferred `≥ 0.15 mm`, vias `0.3 mm drill / 0.6 mm pad`)

---

## 3. Rear Mounting Holes — APPROVED (2 × M2 Top-Line Colinear Holes from STL)

All mounting holes are **NPTH** (non-plated through-hole) with a circular copper/silkscreen/component keep-out around each screw head.

- **Screw Thread Size**: **`M2`** (STL exact round bores `Ø2.000 mm` at `Y = 4.000 mm`)
- **NPTH Drill**: **`2.2 mm`**
- **Screw Head Keep-out Diameter**: **`4.8 mm`**

### A. Selected Backpack Mounting Holes (exact `CardputerZero.stl` coordinates, `Y = 4.000 mm` line)

| Hole ID | Host `(X, Y)` (mm) | PCB `X` (mm) | PCB `Y` (mm) | Drill (mm) | Keep-out Dia (mm) | Notes |
|---|---|---|---|---|---|---|
| `H1` (`T_M2_1`) | `(28.00, 4.00)` | **`28.00`** | **`4.00`** | **`2.2`** | **`4.8`** | Top-line left M2 hole (NPTH) |
| `H2` (`T_M2_2`) | `(56.00, 4.00)` | **`56.00`** | **`4.00`** | **`2.2`** | **`4.8`** | Top-line right M2 hole (NPTH, `28.00 mm` from `H1`) |

### B. Other Reference Holes in `CardputerZero.stl` (Host Coordinates, Unused for Mounting)

| Hole ID | Host `(X, Y)` (mm) | STL Bore (mm) | Notes |
|---|---|---|---|
| `T_HEX1..4` | `(6,4), (22,4), (62,4), (78,4)` | `4.86` (hex, `4.22` AF) | Top rail LEGO holes (mostly cleared by `3.0 mm` top inset) |
| `T_M2_1..2` | `(28,4), (56,4)` | `Ø2.00` | Top rail round holes |
| `T_CTR` | `(42,6.2)` | `2.50` (hex) | Top-center boss (ends at `Y_host = 9.8` / `Y_pcb = 6.8 mm`) |
| `T_REC1..2` | `(14,4), (70,4)` | Deep well | Case assembly screws |

### C. Additional Rear Face Features / Keep-Outs (PCB coords `Y_pcb = Y_host - 3.0 mm`)

| Feature | PCB X Range (mm) | PCB Y Range (mm) | Z Depth from Rear (mm) | Notes |
|---|---|---|---|---|
| Right rear slot | `60.7–73.3` | `25.5–26.5` | `1.9 mm` | Horizontal slot (`12.6 x 1.0 mm`) |
| Left-edge rear vents (x3) | `1.85–3.85` (top to `5.95`) | `29.1–30.1`, `31.1–33.1`, `34.1–36.1` | recessed | 3 vents wrapping onto left wall |
| Bottom raised `M5` trapezoid | `24.5–59.5` | `42.0–48.0` | raised `0.20 mm` | Flush with perimeter rim (`Z_rear = 0.00 mm`) |

---

## 4. Cardputer Zero Hat / Cap Clearance — APPROVED

- **Hat Location Edge**: `Top` edge (`Y_host = 0.0 mm`)
- **Exclusion Type**: **`3.0 mm` top board inset** (`Edge.Cuts` starts at `Y_host = 3.0 mm`, i.e., `Y_pcb = 0.0 mm`) + low-height keep-out margin along top edge
- **Keep-out Margin on PCB** (for Cap/Hat clearance): `Y_pcb = 0.0–3.0 mm` across top edge (keep tall components out of this strip, especially around `X = 32.7–51.3 mm`)

---

## 5. Side Grove Connector (HY2.0-4P) Alignment — APPROVED

- **Connector Type**: Right-angle SMD HY2.0-4P (Grove compatible, `2.0 mm` pitch), shroud opening facing outward flush with the left board edge.
- **Host Edge**: **`Left` edge (`X_pcb = 0.0 mm`)** looking at the rear of the Cardputer Zero.
- **Protocol**: **`I2C`** (`GPIO20 = SDA`, `GPIO21 = SCL` on ESP32-C3 Super Mini)
- **Pinout Order** *(user wrote `gnd, 4v, sda, scl` — treated as standard `5V` rail)*:
  - Pin 1: **`GND`**
  - Pin 2: **`5V`**
  - Pin 3: **`SDA`**
  - Pin 4: **`SCL`**
- **Connector Center Coordinate**: `X = 0.0 mm` (mouth flush with left edge), **`Y_pcb = 23.6 mm`** (`Y_host = 26.6 mm`, aligns with STL left-wall opening `Y_host = 23.9–29.2 mm`, fully clears `H1 (14, 11)` and rear vents `Y_pcb = 29.1–36.1 mm`).
- **Cable Clearance**: Leave at least `8 mm` of unobstructed space behind/around the connector edge on `F.Cu` for plug insertion.

---

## 6. Reference Module Mechanical Dimensions

### A. ESP32-C3 Super Mini (Flat SMD Mount)
- **Module Outline**: `22.52 mm x 18.0 mm` (USB-C port overhang `~1.0–1.5 mm`)
- **Pinout**: 2 rows x 8 pins, `2.54 mm` pitch, `15.24 mm` (`600 mil`) row-to-row center spacing.
- **SMD Pad Strategy**: Elongated SMD pads (`2.6 mm x 1.5 mm`) extending slightly outward for easy hand soldering.
- **Keep-outs**: No exposed vias under module body; all-layer copper keep-out under ceramic 2.4 GHz antenna (`~5.5 mm x 18.0 mm`).

### B. NRF24L01+ 8-Pin Module (AliExpress Standard 2x4, Flat SMD Mount) — APPROVED
- **Module Outline**: **`28.5 mm x 15.2 mm`** (standard 8-pin variant)
- **Pinout**: 2x4 header, `2.54 mm` pitch (adapted to SMD landing pads `1.8 mm x 1.8 mm`).
- **RF Keep-out**: All-layer copper keep-out directly beneath the PCB meander antenna section (`~9.0 mm x 15.2 mm`), placed on a board edge separated from ESP32-C3 antenna and 125 kHz coil.

### C. 125 kHz Planar 2-Layer Spiral Antenna Zone — APPROVED (2-Layer Redesign)
- **Stackup**: **2-layer FR-4 (`1.6 mm`, `1 oz` F.Cu + `1 oz` B.Cu)**
- **Selected Geometry**: **`40.0 x 32.0 mm`**, **`40 turns/layer` (`80 total turns`)**, **`w = 0.15 mm / s = 0.13 mm`** (`pitch = 0.28 mm`, JLCPCB 2-layer standard min is `0.127 mm`).
- **Winding Direction**: **CW on BOTH `F.Cu` and `B.Cu`** (viewed from `+Z`): `F.Cu` spirals inward CW → center via (`0.3/0.6 mm`) → `B.Cu` spirals outward CW → outer return via to `F.Cu` pad.
- **Calculated Parameters (3D Neumann, free-air, 20°C)**:
  - `L ≈ 183.4 µH` (with `0.2–0.3 mm` ferrite absorber sheet: expect `~210–238 µH`)
  - `R_dc ≈ 26.4 Ω` (total trace length `7.98 m`)
  - `Q @ 125 kHz ≈ 5.45`
  - `C_res ≈ 8.84 nF` free-air (`~7.37 nF` with `+20%` ferrite boost); 5-slot parallel **C0G/NP0 100 V** bank covers `6.8–9.1 nF`.
  - Inner aperture: **`17.6 x 9.6 mm`**
- **All-Layer Copper Keep-out**: No GND pours, power planes, or unrelated traces inside the spiral aperture or within **`2.5 mm`** outside the outermost turn.
- **Z-Axis Detuning Mitigation**: `0.2–0.3 mm` 125 kHz ferrite absorber sheet placed between Cardputer Zero rear case/battery and `B.Cu` of this PCB during final assembly.

---

## 7. Z-Height & Assembly Notes — APPROVED

- **Standoffs / Fasteners**: **Direct flush mount** with `2 × M2` screws (`H1`, `H2`); strictly flat `B.Cu` (no tall parts or protruding THT leads).
- **Max Overall Component Height on `F.Cu`**: `≤ 6.5 mm` (dominated by Grove HY2.0-4P shroud & ESP32-C3 Super Mini USB-C).
- **Exposed Test Points (`F.Cu`)**: Keep `TP_TANK_ENV`, `TP_DEMOD_OUT`, `TP_125K_PWM`, `TP_3V3`, `TP_GND` accessible when mounted on the Cardputer Zero for oscilloscope tuning.


---

## Обновление v1.3 (2027-01-01)

- Верхний вырез по центру (`X = 32..52 мм, Y = 0..3.0 мм`) **убран**.
- Плата уменьшена относительно габарита задней крышки `84.0 × 54.0 мм`: **`-2.0 мм` сверху**, **`-3.0 мм` слева, справа и снизу** → итоговый габарит **`78.0 × 49.0 мм`** (`R2.0` сверху, `R3.0` снизу).
- Координаты верхних крепёжных отверстий M2 (в локальной СК новой платы, физическая позиция относительно Cardputer Zero сохранена):
  - `H1 = (25.00, 2.00) мм` (`Ø2.2 мм` NPTH, keep-out `Ø4.8 мм`)
  - `H2 = (53.00, 2.00) мм` (`Ø2.2 мм` NPTH, keep-out `Ø4.8 мм`)
- `J1` (Grove HY2.0-4P): левый край, `Y = 24.60 мм` (вплотную к левой кромке).
- Катушка `L1`: `36.0 × 30.0 мм`, центр `(30.05, 32.00) мм`, 2 слоя `CW/CW`.
