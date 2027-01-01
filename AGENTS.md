# AGENTS.md — Guide for AI & Automated Contributors

Repository: **CardoHand** (`CardoFlipMultiBoard` KiCad 10 project) — a 2-layer JLCPCB expansion PCB (`78.0 × 49.0 mm`, FR-4, 1.6 mm) for **M5Stack Cardputer Zero**.

## Key Architecture & Invariants

- **MCU**: `U2` = `ESP32-C3 Super Mini` (flat SMD mount, `GPIO2/8/9` & `3V3` left NC — zero strapping conflicts).
- **Host link**: `J1` = right-angle THT Grove `HY2.0-4P` / JST PH (`JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal`, `C160235`, `Ø0.75 mm` PTH) on left edge (`1:GND, 2:GROVE_5V, 3:GROVE_SDA→GPIO20, 4:GROVE_SCL→GPIO21`).
- **2.4 GHz RF**: `U3` = standard 8-pin `NRF24L01+` (`Ø1.0 mm` PTH holes, pins trimmed flush on `B.Cu`).
- **125 kHz LF RFID**: `L1` = `36.0 × 30.0 mm` 2-layer CW/CW spiral coil (`40 turns/layer`, `w=0.15/s=0.13 mm`, `L=149.89 µH`, `R_dc=23.28 Ω`, `Q=5.06`, `CCW_segs=0` on both layers). Keep all-layer copper keep-out under antenna zones and inside/around `L1`.
- **Flat host side**: **0 components on `B.Cu`**.
- **Mechanical alignment**: Top-line colinear M2 NPTH holes `H1 = (25.00, 2.00)` and `H2 = (53.00, 2.00)` (`Ø2.2 mm` drill, `28.00 mm` spacing, matching `CardputerZero.stl` after `-2 mm` top / `-3 mm` side+bottom trim; **no top-center notch**).
- **3D models**: Use **`.step`** only (no `.wrl` mesh models) so `kicad-cli pcb export step` embeds all components cleanly.

## Programmatic Build Pipeline

Do **not** manually draw the spiral coil or patch generated files out-of-sync. Update the generator scripts and re-run:

```bash
python3 scripts/generate_footprints.py      # -> footprints.pretty/, scripts/coil_geometry.json
python3 scripts/generate_schematic.py       # -> Custom.kicad_sym, CardoFlipMultiBoard.kicad_sch, scripts/phase3_bom.csv
python3 scripts/build_pcb.py                # -> CardoFlipMultiBoard.kicad_pcb (preserves schematic parity!)
python3 scripts/autoroute_2l.py             # -> 2-layer A* routing adhering to JLCPCB rules
python3 scripts/simulate_rfid_125khz.py     # -> simulation/rfid_125khz_sim.cir & waveforms PNG
```

### Verification Commands (Always Run Before Finishing)

```bash
kicad-cli sch erc --format json --output /tmp/erc.json CardoFlipMultiBoard.kicad_sch
kicad-cli pcb drc --schematic-parity --refill-zones --save-board --format json --output /tmp/drc.json CardoFlipMultiBoard.kicad_pcb
kicad-cli pcb export step --subst-models --force -o jlcpcb/CardoFlipMultiBoard.step CardoFlipMultiBoard.kicad_pcb
```

Requirements for any PCB/schematic change:
- **ERC**: `0 violations`.
- **DRC (`--schematic-parity`)**: `0 errors`, `0 warnings`, `0 schematic parity issues`, all component pads connected.
- Keep **exact net names including leading `/` and `unconnected-(...)`** when embedding footprints in `scripts/build_pcb.py`.
- Keep `LCSC`, `Description`, `dnp`, and `exclude_from_bom` synchronized with the schematic.
- Never invent or leave unverified LCSC part numbers (mark uncertain parts `CHECK_LCSC`).
- Do **not** claim `ngspice` ran unless it is installed; `scripts/simulate_rfid_125khz.py` runs an exact Python RK4/AC simulation and emits an ngspice/LTspice-compatible `.cir`.

## Repository Rules & Licensing

- **Software/scripts/firmware** (`scripts/`, `simulation/`): **GPL-3.0-or-later** (`LICENSE`).
- **Hardware/PCB/schematics/CAD**: **CERN-OHL-S-2.0** (`LICENSE-HARDWARE`).
- Document any new third-party files/models in `THIRD_PARTY_NOTICES.md`.
- Keep temporary files (`*-unsaved-*.kicad_prl`, `*.lck`, `.history/`, `nvim.log`) out of git via `.gitignore`.
- Note: `scripts/generate_pcb.py` does not exist; PCB generation lives in `scripts/build_pcb.py`.
- All BOM LCSC codes are populated (`C8` = `C2177076` TDK `CGA4C2NP02A152J060AA`, `J1` = `C160235` JST `S4B-PH-KL(LF)(SN)` THT R/A, `R9` = `C4502` 470Ω 1206). Verify live stock before ordering.
- `U3` currently shows the user-supplied `3d_models/NRF24L01L+Antenna.STEP` (`NRF24L01+PA+LNA` SMA variant); `NRF24L01Plus_2x4.step` remains in `3d_models/` (hidden on `U3`).
