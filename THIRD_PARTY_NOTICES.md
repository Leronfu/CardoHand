# Third-Party Notices

This repository contains the following externally sourced 3D STEP models under `3d_models/` (or referenced from the KiCad 10 standard library):

1. **`3d_models/NRF24L01Plus_2x4.step`**
   - Source: `https://github.com/besi/kicad-nrf24l01` (`nrf24l01_pcb_antenna.step`)
   - License: **MIT License**

2. **`3d_models/ESP32-C3_SuperMini.step`**
   - Source: `https://github.com/gtsuid/ESP32-C3-SuperMini-KiCad` (`ESP32-C3-SuperMini_HW-466AB.3dshapes/ESP32-C3-SuperMini_HW-466AB.step`)
   - License note: No explicit `LICENSE` file was present in the upstream repository at download time (2027-01-01). Replace with a self-authored or explicitly GPL/CERN-OHL-compatible STEP model if strict redistribution provenance is required.

3. **`J1` connector (`JST_PH_S4B-PH-K_1x04_P2.00mm_Horizontal.step`)**
   - Referenced via `${KICAD10_3DMODEL_DIR}/Connector_JST.3dshapes/` (not copied into this repository).
   - Source: KiCad Official 3D Library (`https://gitlab.com/kicad/libraries/kicad-packages3D`)
   - License: **CC-BY-SA-4.0** (with KiCad library exception)

4. **`3d_models/NRF24L01L+Antenna.STEP`**
   - User-supplied external-antenna `NRF24L01+PA+LNA` STEP model currently active on `U3` (original `NRF24L01Plus_2x4.step` is kept hidden on `U3`).
   - License note: Upstream source/license is not documented locally — verify redistribution rights before commercial redistribution (many GrabCAD uploads default to non-commercial terms).

5. **`LEGAL_NOTICE.md`**
   - Source template: `https://github.com/swisskyrepo/PayloadsAllTheThings/blob/master/DISCLAIMER.md`
   - License: **MIT License** (Copyright (c) 2019 Swissky)
