# Contributing to CardoHand

Thank you for your interest in improving **CardoHand**! Ideas, hardware reviews, firmware improvements, enclosure designs, and bug reports are all welcome.

*(Кратко на русском: см. [ниже](#как-предложить-идею-или-доработку).)*

---

## How to Propose an Idea

1. **Open an Issue** using the **[Feature / Hardware Idea](.github/ISSUE_TEMPLATE/feature_idea.yml)** template (or start a discussion in the **Discussions** tab if enabled).
2. Share the problem or goal, your proposed approach, and how it fits CardoHand's core constraints (size, power, cost, Cardputer Zero clearance).
3. Feel free to attach sketches, datasheets, simulations, or KiCad screenshots.

## How to Report a Bug

Use the **[Bug / Hardware Issue Report](.github/ISSUE_TEMPLATE/bug_report.yml)** template and include the commit/revision, affected references (e.g., `J1`, `U2`, `L1`), and ERC/DRC/log output if available.

## How to Submit a Pull Request

1. Fork the repository and create a branch from `main` (e.g., `feat/grove-esd-tvs` or `fix/spi-gnd-stitching`).
2. Keep changes focused and document any new third-party files or 3D models in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
3. Before opening a PR that modifies the schematic or PCB, run:
   ```bash
   kicad-cli sch erc --format json --output /tmp/erc.json CardoFlipMultiBoard.kicad_sch
   kicad-cli pcb drc --schematic-parity --refill-zones --save-board --format json --output /tmp/drc.json CardoFlipMultiBoard.kicad_pcb
   ```
   Requirements: **0 ERC violations**, **0 DRC errors**, **0 unconnected items**, **0 schematic parity issues**, and **0 components on `B.Cu`**.
4. Re-export `jlcpcb/` outputs if you changed the schematic or PCB.
5. Never invent LCSC part numbers — verify them or mark uncertain parts `CHECK_LCSC`.
6. For repository architecture details and generator scripts, see [AGENTS.md](AGENTS.md).

### Key Design Constraints to Keep in Mind

- **Outline:** `78.0 × 49.0 mm`, 2-layer FR-4 (1.6 mm), JLCPCB-manufacturable.
- **Mechanical alignment:** M2 NPTH holes `H1 = (25.00, 2.00)` and `H2 = (53.00, 2.00)`, left-edge right-angle Grove `J1`.
- **Flat host side:** `0` components on `B.Cu`.
- **ESP32-C3 safety:** Keep `GPIO2`, `GPIO8`, `GPIO9`, and `3V3` unconnected (NC).
- **125 kHz coil:** `L1` must keep constructive **CW / CW** winding (`CCW_segs = 0`) and copper pour keep-outs.

## Licensing

By submitting a contribution, you agree that it is licensed under:
- **Software / scripts / simulation / firmware:** [GPL-3.0-or-later](LICENSE)
- **Hardware / schematics / PCB / CAD:** [CERN-OHL-S-2.0](LICENSE-HARDWARE)

Please also review [LEGAL_NOTICE.md](LEGAL_NOTICE.md) — CardoHand is strictly for educational and research purposes.

---

## Как предложить идею или доработку

1. Открой **Issue** по шаблону **[Feature / Hardware Idea](.github/ISSUE_TEMPLATE/feature_idea.yml)** (или напиши в разделе **Discussions**, если он включён в репозитории).
2. Опиши задачу, предложенное решение и совместимость с ограничениями платы (`78 × 49 мм`, 2 слоя, пустая сторона `B.Cu`, отверстия `H1/H2`, свободные strapping-пины `GPIO2/8/9` и `3V3`).
3. Для багов и ошибок схемы/разводки используй шаблон **[Bug / Hardware Issue Report](.github/ISSUE_TEMPLATE/bug_report.yml)**.
4. Для Pull Request перед отправкой проверь **ERC (`0`)** и **DRC (`--schematic-parity --refill-zones`: `0 errors`, `0 unconnected`, `0 parity`)**, обнови `jlcpcb/` и соблюдай лицензии [GPL-3.0-or-later](LICENSE) (код) / [CERN-OHL-S-2.0](LICENSE-HARDWARE) (железо).
