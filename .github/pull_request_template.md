## Summary

<!-- Briefly describe what this PR changes and link any related issue (e.g., Closes #12). -->

## Type of Change

- [ ] Hardware / Schematic / PCB (`*.kicad_*`, `footprints.pretty/`, `Custom.kicad_sym`)
- [ ] Scripts / Generators (`scripts/`, `simulation/`)
- [ ] Firmware (`firmware/`)
- [ ] 3D Models / Mechanics (`3d_models/`, `mechanics.md`)
- [ ] Documentation (`README*.md`, `CONTRIBUTING.md`, etc.)

## Verification Checklist (Hardware / PCB changes)

- [ ] `kicad-cli sch erc` reports **0 violations**
- [ ] `kicad-cli pcb drc --schematic-parity --refill-zones` reports **0 errors**, **0 unconnected items**, **0 schematic parity issues**
- [ ] Host-facing side (`B.Cu`) still has **0 components**
- [ ] Antenna & coil keep-out zones remain clear; `L1` stays **CW / CW** (`CCW_segs = 0`)
- [ ] Manufacturing outputs in `jlcpcb/` re-exported (if schematic/PCB changed)
- [ ] Any new BOM parts include verified LCSC codes (or are marked `CHECK_LCSC`)
- [ ] Any new third-party files/3D models are documented in `THIRD_PARTY_NOTICES.md`

## Licensing

- [ ] I confirm my contribution may be distributed under **GPL-3.0-or-later** (software/scripts/firmware) and **CERN-OHL-S-2.0** (hardware/PCB/CAD), and complies with `LEGAL_NOTICE.md`.
