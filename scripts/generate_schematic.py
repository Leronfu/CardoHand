#!/usr/bin/env python3
"""Generate Custom.kicad_sym and complete CardoFlipMultiBoard.kicad_sch for KiCad 10.

Every standard symbol is extracted directly from KiCad's installed symbol libraries
(flattening any `extends` inheritance) so graphics and pin numbers are 100% authentic.
All nets use explicit net labels attached cleanly to pin endpoints via short 2.54 mm stubs
so schematic layout is tidy, readable, zero-overlap, and ERC-clean.
"""

from __future__ import annotations

import math
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KICAD_SYM_DIR = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols")
CUSTOM_SYM_FILE = ROOT / "Custom.kicad_sym"
SCH_FILE = ROOT / "CardoFlipMultiBoard.kicad_sch"

PROJECT_NAME = "CardoFlipMultiBoard"
ROOT_UUID = "fb29535d-b4a8-480b-93c7-564d76f1489c"


def uid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Minimal S-expression helpers (string-aware balanced paren parser)
# ---------------------------------------------------------------------------
def extract_top_level_blocks(text: str, keyword: str) -> dict[str, str]:
    """Return {name: block_text} for top-level (keyword "name" ...) blocks."""
    out: dict[str, str] = {}
    i = 0
    n = len(text)
    pat = f'({keyword} "'
    while i < n:
        idx = text.find(pat, i)
        if idx == -1:
            break
        # check depth == 1 by scanning from start? Too slow; check preceding newline+tab
        # KiCad .kicad_sym top-level symbols are indented by a single tab: "\n\t(symbol \""
        if idx > 0 and text[idx - 1] == "\t" and (idx < 2 or text[idx - 2] == "\n"):
            end_q = text.find('"', idx + len(pat))
            name = text[idx + len(pat):end_q]
            depth = 0
            j = idx
            in_str = False
            esc = False
            while j < n:
                ch = text[j]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                else:
                    if ch == '"':
                        in_str = True
                    elif ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            out[name] = text[idx:j + 1]
                            i = j + 1
                            break
                j += 1
            else:
                break
        else:
            i = idx + len(pat)
    return out


_LIB_CACHE: dict[str, dict[str, str]] = {}


def load_lib_symbol(lib_name: str, sym_name: str) -> str:
    """Return flattened KiCad symbol S-expression renamed to 'lib_name:sym_name'."""
    if lib_name == "Custom":
        path = CUSTOM_SYM_FILE
    else:
        path = KICAD_SYM_DIR / f"{lib_name}.kicad_sym"
    if lib_name not in _LIB_CACHE:
        _LIB_CACHE[lib_name] = extract_top_level_blocks(path.read_text(encoding="utf-8"), "symbol")
    blk = _LIB_CACHE[lib_name][sym_name]

    # Flatten (extends "Parent") if present
    m = re.search(r'\(extends\s+"([^"]+)"\)', blk)
    if m:
        parent_name = m.group(1)
        pblk = _LIB_CACHE[lib_name][parent_name]
        # Extract child properties (override parent ones by key)
        child_props = re.findall(r'\(property\s+"([^"]+)"\s+"[^"]*"', blk)
        # Take child full property blocks
        prop_blocks = {}
        for pname in child_props:
            pm = re.search(rf'(\t\t\(property\s+"{re.escape(pname)}"[\s\S]*?\n\t\t\))', blk)
            if pm:
                prop_blocks[pname] = pm.group(1)
        # Replace parent name and sub-symbol names
        new_blk = pblk.replace(f'(symbol "{parent_name}"', f'(symbol "{sym_name}"', 1)
        new_blk = re.sub(rf'\(symbol "{re.escape(parent_name)}_(\d+_\d+)"', rf'(symbol "{sym_name}_\1"', new_blk)
        # Replace matching properties
        for pname, ptext in prop_blocks.items():
            new_blk, cnt = re.subn(
                rf'\t\t\(property\s+"{re.escape(pname)}"[\s\S]*?\n\t\t\)',
                ptext,
                new_blk,
                count=1,
            )
            if cnt == 0:
                new_blk = new_blk.replace(f'(symbol "{sym_name}"', f'(symbol "{sym_name}"\n{ptext}', 1)
        blk = new_blk

    # Rename header to "lib_name:sym_name" for lib_symbols embedding
    blk = blk.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_name}:{sym_name}"', 1)
    return blk


def parse_symbol_pins(lib_sym_blk: str) -> dict[str, tuple[float, float, float, int]]:
    """Return {pin_num: (px, py, angle_deg, unit)} in symbol-local coordinates (Y-up)."""
    pins: dict[str, tuple[float, float, float, int]] = {}
    # Iterate sub-symbols
    pos = 0
    while True:
        m = re.search(r'\(symbol\s+"[^"]+_(\d+)_(\d+)"', lib_sym_blk[pos:])
        if not m:
            break
        unit = int(m.group(1))
        style = int(m.group(2))
        start = pos + m.start()
        # find matching closing paren
        depth = 0
        j = start
        in_str = False
        esc = False
        while j < len(lib_sym_blk):
            ch = lib_sym_blk[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        sub = lib_sym_blk[start:j + 1]
                        pos = j + 1
                        break
            j += 1
        if style not in (0, 1):
            continue
        # Parse pins inside sub-symbol
        for pm in re.finditer(r'\(pin\s+\S+\s+\S+[\s\S]*?\(at\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\)[\s\S]*?\(number\s+"([^"]+)"', sub):
            px, py, pang, pnum = float(pm.group(1)), float(pm.group(2)), float(pm.group(3)), pm.group(4)
            # Keep unit=0 or unit=1..N; if duplicated across style 0/1 skip
            if pnum not in pins:
                pins[pnum] = (px, py, pang, unit)
    return pins


def pin_world_pos(inst_x: float, inst_y: float, rot_deg: int, px: float, py: float, p_angle: float, mirror_y: bool = False):
    """Transform symbol-local pin (Y-up) into schematic coords (Y-down).

    Returns (wx, wy, outward_dir_dx, outward_dir_dy) where outward points AWAY from symbol body.
    In KiCad symbol coords, pin `p_angle` points FROM pin tip INTO the body.
    """
    lx, ly = px, py
    if mirror_y:
        lx = -lx
    rad = math.radians(rot_deg)
    rx = lx * math.cos(rad) - ly * math.sin(rad)
    ry = lx * math.sin(rad) + ly * math.cos(rad)
    # Schematic Y is downward, so negate Y offset
    wx = inst_x + rx
    wy = inst_y - ry

    # Pin angle in symbol space (0 = points right into body, so outward is 180 deg)
    la = p_angle
    if mirror_y:
        la = (180.0 - la) % 360.0
    out_a = (la + rot_deg + 180.0) % 360.0
    odx = round(math.cos(math.radians(out_a)))
    ody = -round(math.sin(math.radians(out_a)))  # schematic Y-down
    return round(wx, 4), round(wy, 4), int(odx), int(ody)


# ---------------------------------------------------------------------------
# 1. Create Custom.kicad_sym
# ---------------------------------------------------------------------------
def build_custom_sym_lib():
    # ESP32-C3_SuperMini (16 pins matching Custom:ESP32-C3_SuperMini_SMD)
    left_pins = [
        ("1", "GPIO5", "bidirectional", 10.16),
        ("2", "GPIO6", "bidirectional", 7.62),
        ("3", "GPIO7", "bidirectional", 5.08),
        ("4", "GPIO8", "bidirectional", 2.54),
        ("5", "GPIO9", "bidirectional", 0.0),
        ("6", "GPIO10", "bidirectional", -2.54),
        ("7", "GPIO20_RX", "bidirectional", -5.08),
        ("8", "GPIO21_TX", "bidirectional", -7.62),
    ]
    right_pins = [
        ("16", "5V", "power_in", 10.16),
        ("15", "GND", "power_in", 7.62),
        ("14", "3V3", "power_out", 5.08),
        ("13", "GPIO4", "bidirectional", 2.54),
        ("12", "GPIO3", "bidirectional", 0.0),
        ("11", "GPIO2", "bidirectional", -2.54),
        ("10", "GPIO1", "bidirectional", -5.08),
        ("9", "GPIO0", "bidirectional", -7.62),
    ]

    esp_pin_lines = []
    for num, name, etype, py in left_pins:
        esp_pin_lines.append(
            f'\t\t\t(pin {etype} line (at -12.7 {py:.2f} 0) (length 2.54)\n'
            f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t\t(number "{num}" (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t)'
        )
    for num, name, etype, py in right_pins:
        esp_pin_lines.append(
            f'\t\t\t(pin {etype} line (at 12.7 {py:.2f} 180) (length 2.54)\n'
            f'\t\t\t\t(name "{name}" (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t\t(number "{num}" (effects (font (size 1.27 1.27))))\n'
            f'\t\t\t)'
        )

    sym_text = f'''(kicad_symbol_lib
\t(version 20231120)
\t(generator "generate_schematic.py")
\t(generator_version "10.0")
\t(symbol "ESP32-C3_SuperMini"
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(property "Reference" "U" (at 0 13.97 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "ESP32-C3_SuperMini" (at 0 -12.7 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "Custom:ESP32-C3_SuperMini_SMD" (at 0 -15.24 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(property "Description" "ESP32-C3 Super Mini 16-pin SMD module" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(symbol "ESP32-C3_SuperMini_0_1"
\t\t\t(rectangle (start -10.16 12.7) (end 10.16 -10.16) (stroke (width 0.254) (type default)) (fill (type background)))
\t\t)
\t\t(symbol "ESP32-C3_SuperMini_1_1"
{chr(10).join(esp_pin_lines)}
\t\t)
\t)
\t(symbol "PlanarCoil_125kHz_2L"
\t\t(pin_names (offset 1.016))
\t\t(exclude_from_sim no)
\t\t(in_bom no)
\t\t(on_board yes)
\t\t(property "Reference" "L" (at 0 3.81 0) (effects (font (size 1.27 1.27))))
\t\t(property "Value" "PlanarCoil_125kHz_2L" (at 0 -3.81 0) (effects (font (size 1.27 1.27))))
\t\t(property "Footprint" "Custom:PlanarCoil_125kHz_2L" (at 0 -6.35 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(property "Description" "2-layer planar 125kHz PCB spiral antenna (40x32mm, 80t CW, ~183uH)" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))
\t\t(symbol "PlanarCoil_125kHz_2L_0_1"
\t\t\t(arc (start -2.54 0) (mid -1.27 1.27) (end 0 0) (stroke (width 0.254) (type default)) (fill (type none)))
\t\t\t(arc (start 0 0) (mid 1.27 1.27) (end 2.54 0) (stroke (width 0.254) (type default)) (fill (type none)))
\t\t\t(rectangle (start -3.81 2.54) (end 3.81 -2.54) (stroke (width 0.1524) (type dash)) (fill (type none)))
\t\t)
\t\t(symbol "PlanarCoil_125kHz_2L_1_1"
\t\t\t(pin passive line (at -6.35 0 0) (length 3.81)
\t\t\t\t(name "COIL_1" (effects (font (size 1.0 1.0))))
\t\t\t\t(number "1" (effects (font (size 1.0 1.0))))
\t\t\t)
\t\t\t(pin passive line (at 6.35 0 180) (length 3.81)
\t\t\t\t(name "COIL_2" (effects (font (size 1.0 1.0))))
\t\t\t\t(number "2" (effects (font (size 1.0 1.0))))
\t\t\t)
\t\t)
\t)
)
'''
    CUSTOM_SYM_FILE.write_text(sym_text, encoding="utf-8")
    _LIB_CACHE.pop("Custom", None)
    print(f"Wrote {CUSTOM_SYM_FILE}")


# ---------------------------------------------------------------------------
# 2. Schematic builder
# ---------------------------------------------------------------------------
class SchematicBuilder:
    def __init__(self):
        self.lib_syms: dict[str, str] = {}
        self.sym_pins: dict[str, dict[str, tuple[float, float, float, int]]] = {}
        self.elements: list[str] = []
        self.bom: list[dict] = []

    def ensure_sym(self, lib_id: str):
        if lib_id not in self.lib_syms:
            lib, name = lib_id.split(":", 1)
            blk = load_lib_symbol(lib, name)
            self.lib_syms[lib_id] = blk
            self.sym_pins[lib_id] = parse_symbol_pins(blk)

    def add_box(self, x1, y1, x2, y2, title):
        self.elements.append(
            f'\t(rectangle (start {x1:.2f} {y1:.2f}) (end {x2:.2f} {y2:.2f}) '
            f'(stroke (width 0.25) (type dash) (color 80 120 180 1)) (fill (type none)) (uuid "{uid()}"))'
        )
        self.elements.append(
            f'\t(text "{title}" (at {x1 + 2.54:.2f} {y1 + 3.81:.2f} 0) '
            f'(effects (font (size 2.0 2.0) (bold yes)) (justify left bottom)) (uuid "{uid()}"))'
        )

    def add_note(self, x, y, text, size=1.27):
        esc = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        self.elements.append(
            f'\t(text "{esc}" (at {x:.2f} {y:.2f} 0) '
            f'(effects (font (size {size} {size})) (justify left top)) (uuid "{uid()}"))'
        )

    def add_wire(self, x1, y1, x2, y2):
        self.elements.append(
            f'\t(wire (pts (xy {x1:.4f} {y1:.4f}) (xy {x2:.4f} {y2:.4f})) '
            f'(stroke (width 0) (type default)) (uuid "{uid()}"))'
        )

    def add_label(self, x, y, name, angle=0):
        just = "left"
        if angle == 180:
            just = "right"
        elif angle == 90:
            just = "left"
        elif angle == 270:
            just = "right"
        self.elements.append(
            f'\t(label "{name}" (at {x:.4f} {y:.4f} {angle}) (fields_autoplaced yes) '
            f'(effects (font (size 1.0 1.0)) (justify {just} bottom)) (uuid "{uid()}"))'
        )

    def add_nc(self, x, y):
        self.elements.append(f'\t(no_connect (at {x:.4f} {y:.4f}) (uuid "{uid()}"))')

    def place_power(self, lib_id: str, ref: str, value: str, x: float, y: float, rot: int = 0):
        self.ensure_sym(lib_id)
        suid = uid()
        self.elements.append(f'''\t(symbol (lib_id "{lib_id}") (at {x:.4f} {y:.4f} {rot}) (unit 1)
\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)
\t\t(uuid "{suid}")
\t\t(property "Reference" "{ref}" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.0 1.0)) (hide yes)))
\t\t(property "Value" "{value}" (at {x:.4f} {y + (2.54 if rot == 180 else -2.54):.4f} 0) (effects (font (size 1.0 1.0))))
\t\t(property "Footprint" "" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.0 1.0)) (hide yes)))
\t\t(pin "1" (uuid "{uid()}"))
\t\t(instances (project "{PROJECT_NAME}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))
\t)''')

    def place_part(
        self,
        ref: str,
        lib_id: str,
        value: str,
        footprint: str,
        x: float,
        y: float,
        nets: dict[str, str],
        rot: int = 0,
        unit: int = 1,
        lcsc: str = "",
        dnp: bool = False,
        stub: float = 5.08,
        mirror_y: bool = False,
        desc: str = "",
        add_to_bom: bool = True,
        val_offset: tuple[float, float] = (0, 3.81),
        ref_offset: tuple[float, float] = (0, -3.81),
        skip_stubs_for: set[str] | None = None,
    ):
        self.ensure_sym(lib_id)
        pins = self.sym_pins[lib_id]
        suid = uid()
        mir = " (mirror y)" if mirror_y else ""
        dnp_s = "yes" if dnp else "no"
        in_bom_s = "yes" if add_to_bom else "no"

        pin_uuid_lines = []
        # Only list pins belonging to this unit (or unit == 0)
        unit_pins = {p: info for p, info in pins.items() if info[3] in (0, unit)}
        for pnum in sorted(unit_pins.keys(), key=lambda s: (0, int(s)) if s.isdigit() else (1, s)):
            pin_uuid_lines.append(f'\t\t(pin "{pnum}" (uuid "{uid()}"))')

        lcsc_prop = f'\n\t\t(property "LCSC" "{lcsc}" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.0 1.0)) (hide yes)))' if lcsc else ""
        desc_prop = f'\n\t\t(property "Description" "{desc}" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.0 1.0)) (hide yes)))' if desc else ""

        self.elements.append(f'''\t(symbol (lib_id "{lib_id}") (at {x:.4f} {y:.4f} {rot}){mir} (unit {unit})
\t\t(exclude_from_sim no) (in_bom {in_bom_s}) (on_board yes) (dnp {dnp_s})
\t\t(uuid "{suid}")
\t\t(property "Reference" "{ref}" (at {x + ref_offset[0]:.4f} {y + ref_offset[1]:.4f} 0) (effects (font (size 1.1 1.1))))
\t\t(property "Value" "{value}" (at {x + val_offset[0]:.4f} {y + val_offset[1]:.4f} 0) (effects (font (size 1.0 1.0))))
\t\t(property "Footprint" "{footprint}" (at {x:.4f} {y:.4f} 0) (effects (font (size 1.0 1.0)) (hide yes))){lcsc_prop}{desc_prop}
{chr(10).join(pin_uuid_lines)}
\t\t(instances (project "{PROJECT_NAME}" (path "/{ROOT_UUID}" (reference "{ref}") (unit {unit}))))
\t)''')

        # Connect pins via clean short stubs + net labels (or no_connect)
        for pnum, (px, py, pang, _) in unit_pins.items():
            if skip_stubs_for and pnum in skip_stubs_for:
                continue
            target = nets.get(pnum, "NC")
            wx, wy, odx, ody = pin_world_pos(x, y, rot, px, py, pang, mirror_y)
            if target == "NC":
                self.add_nc(wx, wy)
            else:
                sx, sy = wx + odx * stub, wy + ody * stub
                self.add_wire(wx, wy, sx, sy)
                ang = 0
                if odx < 0:
                    ang = 180
                elif ody < 0:
                    ang = 90
                elif ody > 0:
                    ang = 270
                self.add_label(sx, sy, target, angle=ang)

        if add_to_bom and unit == 1:
            self.bom.append({
                "ref": ref, "value": value, "footprint": footprint,
                "lcsc": lcsc, "dnp": dnp, "desc": desc,
            })

    def render(self) -> str:
        def indent_sym(blk: str) -> str:
            return "\n".join("\t" + ln for ln in blk.splitlines())
        libs_txt = "\n".join(indent_sym(b) for b in self.lib_syms.values())
        elems_txt = "\n".join(self.elements)
        return f'''(kicad_sch
\t(version 20251024)
\t(generator "generate_schematic.py")
\t(generator_version "10.0")
\t(uuid "{ROOT_UUID}")
\t(paper "A3")
\t(title_block
\t\t(title "CardoFlipMultiBoard — Cardputer Zero Expansion Backpack")
\t\t(date "2026-12-31")
\t\t(rev "1.0")
\t\t(comment 1 "2-layer JLCPCB 1.6mm FR-4 | 78x49mm (no top notch)")
\t\t(comment 2 "ESP32-C3 Super Mini + NRF24L01+ + 125kHz 2L Planar Coil + Grove I2C")
\t)
\t(lib_symbols
{libs_txt}
\t)
{elems_txt}
\t(sheet_instances
\t\t(path "/" (page "1"))
\t)
)
'''


def main():
    build_custom_sym_lib()
    sch = SchematicBuilder()

    # =========================================================================
    # SECTION 1: GROVE HY2.0-4P & POWER SUPPLY (Top-Left)
    # =========================================================================
    sch.add_box(15.24, 15.24, 172.72, 106.68, "1. GROVE I2C HOST LINK & POWER (BACK-FEED PROTECTED)")

    sch.place_part(
        "J1", "Connector_Generic:Conn_01x04", "HY2.0-4P_Grove",
        "Connector_JST:JST_PH_S4B-PH-SM4-TB_1x04-1MP_P2.00mm_Horizontal",
        38.10, 43.18,
        nets={"1": "GND", "2": "GROVE_5V", "3": "GROVE_SDA", "4": "GROVE_SCL"},
        lcsc="C160404", stub=7.62,
        ref_offset=(0, -8.89), val_offset=(0, 8.89),
        desc="Right-angle SMD HY2.0-4P Grove (1:GND 2:5V 3:SDA 4:SCL)",
    )
    sch.add_note(20.32, 58.42, "Grove Pinout: 1=GND, 2=5V, 3=SDA, 4=SCL\nI2C 3.3V logic (Left edge, Y_pcb=23.6mm)")

    # Back-feed Schottky diodes D1 (GROVE_5V -> +5V_SYS), D2 (+5V_SYS -> ESP32_5V)
    sch.place_part(
        "D1", "Device:D_Schottky", "B5819W",
        "Diode_SMD:D_SOD-123",
        81.28, 35.56,
        nets={"2": "GROVE_5V", "1": "+5V_SYS"},
        rot=180, lcsc="C8598", stub=5.08,
        ref_offset=(0, -3.5), val_offset=(0, 3.5),
        desc="Schottky 40V 1A back-feed protection (Grove -> +5V_SYS)",
    )
    sch.place_part(
        "D2", "Device:D_Schottky", "B5819W",
        "Diode_SMD:D_SOD-123",
        81.28, 53.34,
        nets={"2": "+5V_SYS", "1": "ESP32_5V"},
        rot=180, lcsc="C8598", stub=5.08,
        ref_offset=(0, -3.5), val_offset=(0, 3.5),
        desc="Schottky 40V 1A USB-C isolation (+5V_SYS -> ESP32_5V)",
    )
    sch.place_part(
        "JP1", "Jumper:SolderJumper_2_Open", "USB_AUX_PWR",
        "Jumper:SolderJumper-2_P1.3mm_Open_Pad1.0x1.5mm",
        81.28, 71.12,
        nets={"1": "ESP32_5V", "2": "+5V_SYS"},
        stub=5.08, dnp=True,
        ref_offset=(0, -3.5), val_offset=(0, 3.5),
        desc="Optional DNP jumper to power aux rail from USB-C on bench",
    )

    # Dedicated 3.3V LDO AP2112K-3.3 (600 mA)
    sch.place_part(
        "U1", "Regulator_Linear:AP2112K-3.3", "AP2112K-3.3",
        "Package_TO_SOT_SMD:SOT-23-5",
        127.00, 40.64,
        nets={"1": "+5V_SYS", "2": "GND", "3": "+5V_SYS", "4": "NC", "5": "+3V3_AUX"},
        lcsc="C51118", stub=6.35,
        ref_offset=(0, -8.89), val_offset=(0, 8.89),
        desc="600mA low-noise LDO +5V_SYS -> +3V3_AUX",
    )

    # Bulk + bypass caps on +5V_SYS and +3V3_AUX
    sch.place_part("C1", "Device:C", "10uF_16V", "Capacitor_SMD:C_0805_2012Metric", 111.76, 68.58,
                   nets={"1": "+5V_SYS", "2": "GND"}, lcsc="C15850", stub=2.54, ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2))
    sch.place_part("C2", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 127.00, 68.58,
                   nets={"1": "+5V_SYS", "2": "GND"}, lcsc="C14663", stub=2.54, ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2))
    sch.place_part("C3", "Device:C", "10uF_16V", "Capacitor_SMD:C_0805_2012Metric", 142.24, 68.58,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C15850", stub=2.54, ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2))
    sch.place_part("C4", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 157.48, 68.58,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C14663", stub=2.54, ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2))

    # Optional I2C pull-ups (DNP so we don't double-pull Cardputer Zero)
    sch.place_part("R1", "Device:R", "4.7k_DNP", "Resistor_SMD:R_0603_1608Metric", 38.10, 81.28,
                   nets={"1": "+3V3_AUX", "2": "GROVE_SDA"}, lcsc="C23162", dnp=True, stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="Optional I2C SDA pull-up (DNP)")
    sch.place_part("R2", "Device:R", "4.7k_DNP", "Resistor_SMD:R_0603_1608Metric", 55.88, 81.28,
                   nets={"1": "+3V3_AUX", "2": "GROVE_SCL"}, lcsc="C23162", dnp=True, stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="Optional I2C SCL pull-up (DNP)")

    # Power LED (+3V3_AUX indicator)
    sch.place_part("R3", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", 127.00, 91.44,
                   nets={"1": "+3V3_AUX", "2": "LED_PWR_A"}, lcsc="C21190", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2))
    sch.place_part("D3", "Device:LED", "GREEN", "LED_SMD:LED_0603_1608Metric", 147.32, 91.44,
                   nets={"2": "LED_PWR_A", "1": "GND"}, rot=180, lcsc="C72043", stub=2.54,
                   ref_offset=(0, -3.5), val_offset=(0, 3.5), desc="3.3V power indicator LED")

    # PWR_FLAGs to satisfy ERC power-driven checks cleanly
    sch.place_power("power:PWR_FLAG", "#FLG01", "PWR_FLAG", 27.94, 96.52, rot=0)
    sch.add_wire(27.94, 96.52, 33.02, 96.52)
    sch.add_label(33.02, 96.52, "GROVE_5V", angle=0)

    sch.place_power("power:PWR_FLAG", "#FLG02", "PWR_FLAG", 55.88, 96.52, rot=0)
    sch.add_wire(55.88, 96.52, 60.96, 96.52)
    sch.add_label(60.96, 96.52, "GND", angle=0)

    sch.place_power("power:PWR_FLAG", "#FLG03", "PWR_FLAG", 81.28, 96.52, rot=0)
    sch.add_wire(81.28, 96.52, 86.36, 96.52)
    sch.add_label(86.36, 96.52, "+5V_SYS", angle=0)

    sch.place_power("power:PWR_FLAG", "#FLG04", "PWR_FLAG", 106.68, 96.52, rot=0)
    sch.add_wire(106.68, 96.52, 111.76, 96.52)
    sch.add_label(111.76, 96.52, "ESP32_5V", angle=0)

    # =========================================================================
    # SECTION 2: MCU (ESP32-C3 SUPER MINI) & MECHANICAL (Bottom-Left)
    # =========================================================================
    sch.add_box(15.24, 116.84, 172.72, 213.36, "2. MCU — ESP32-C3 SUPER MINI (10 SAFE GPIOs, ZERO STRAPPING CONFLICTS)")

    sch.place_part(
        "U2", "Custom:ESP32-C3_SuperMini", "ESP32-C3_SuperMini",
        "Custom:ESP32-C3_SuperMini_SMD",
        78.74, 157.48,
        nets={
            "1": "NRF_MISO",
            "2": "NRF_MOSI",
            "3": "NRF_CSN",
            "4": "NC",          # GPIO8 strapping / onboard LED
            "5": "NC",          # GPIO9 strapping / BOOT button
            "6": "NRF_CE",
            "7": "GROVE_SDA",   # GPIO20 (I2C SDA to Cardputer Zero)
            "8": "GROVE_SCL",   # GPIO21 (I2C SCL to Cardputer Zero)
            "9": "RFID_EMU_MOD",# GPIO0
            "10": "RFID_DEMOD_RX", # GPIO1
            "11": "NC",         # GPIO2 strapping
            "12": "RFID_125K_PWM", # GPIO3
            "13": "NRF_SCK",    # GPIO4
            "14": "NC",         # Super Mini onboard 3V3 isolated from +3V3_AUX
            "15": "GND",
            "16": "ESP32_5V",
        },
        stub=10.16,
        ref_offset=(0, -16.5), val_offset=(0, 15.0),
        desc="ESP32-C3 Super Mini flat SMD module (USB-C native JTAG free)",
    )

    # Boot-safety pull resistors
    sch.place_part("R4", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 30.48, 193.04,
                   nets={"1": "+3V3_AUX", "2": "NRF_CSN"}, lcsc="C25804", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="NRF CSN pull-up")
    sch.place_part("R5", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 53.34, 193.04,
                   nets={"1": "NRF_CE", "2": "GND"}, lcsc="C25804", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="NRF CE pull-down")
    sch.place_part("R6", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 76.20, 193.04,
                   nets={"1": "RFID_125K_PWM", "2": "GND"}, lcsc="C25804", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="125kHz PWM gate pull-down")
    sch.place_part("R7", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 99.06, 193.04,
                   nets={"1": "RFID_EMU_MOD", "2": "GND"}, lcsc="C25804", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="EMU gate pull-down")

    # 2x M2 NPTH Mounting Holes (top colinear line from CardputerZero.stl: Y=4.00 mm)
    sch.place_part("H1", "Mechanical:MountingHole", "M2_NPTH_2.2mm",
                   "MountingHole:MountingHole_2.2mm_M2",
                   137.16, 147.32, nets={}, add_to_bom=False, desc="Top-line M2 hole (25.0, 2.0 mm on 78x49mm PCB)")
    sch.place_part("H2", "Mechanical:MountingHole", "M2_NPTH_2.2mm",
                   "MountingHole:MountingHole_2.2mm_M2",
                   157.48, 147.32, nets={}, add_to_bom=False, desc="Top-line M2 hole (53.0, 2.0 mm on 78x49mm PCB)")

    # Test points (TP_3V3, TP_GND, TP_125K_PWM, TP_TANK_ENV, TP_DEMOD_OUT)
    tps = [
        ("TP1", "TP_3V3", "+3V3_AUX", 129.54, 177.80),
        ("TP2", "TP_GND", "GND", 149.86, 177.80),
        ("TP3", "TP_125K_PWM", "RFID_125K_PWM", 129.54, 190.50),
        ("TP4", "TP_TANK_ENV", "ENV_CLAMP", 149.86, 190.50),
        ("TP5", "TP_DEMOD_OUT", "RFID_DEMOD_RX", 139.70, 203.20),
    ]
    for ref, val, net, tx, ty in tps:
        sch.place_part(ref, "Connector:TestPoint", val, "TestPoint:TestPoint_Pad_D1.5mm",
                       tx, ty, nets={"1": net}, stub=2.54, add_to_bom=False,
                       ref_offset=(0, -3.5), val_offset=(0, 3.0), desc=f"Scope test point {val}")

    # =========================================================================
    # SECTION 3: NRF24L01+ 2.4 GHz TRANSCEIVER (Top-Right)
    # =========================================================================
    sch.add_box(185.42, 15.24, 398.78, 86.36, "3. 2.4 GHz TRANSCEIVER — NRF24L01+ (STANDARD 8-PIN 2x4 SMD)")

    sch.place_part(
        "U3", "RF:NRF24L01_Breakout", "NRF24L01+_2x4",
        "Custom:NRF24L01Plus_2x4_SMD",
        248.92, 50.80,
        nets={
            "1": "GND",
            "2": "+3V3_AUX",
            "3": "NRF_CE",
            "4": "NRF_CSN",
            "5": "NRF_SCK",
            "6": "NRF_MOSI",
            "7": "NRF_MISO",
            "8": "NC",   # Polling mode over SPI preserves strapping pins
        },
        stub=7.62,
        ref_offset=(0, -14.0), val_offset=(0, 14.0),
        desc="Standard AliExpress 8-pin NRF24L01+ module (28.5x15.2mm)",
    )
    sch.place_part("C5", "Device:C", "10uF_16V", "Capacitor_SMD:C_0805_2012Metric", 317.50, 50.80,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C15850", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="NRF24 bulk decoupling")
    sch.place_part("C6", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 342.90, 50.80,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C14663", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="NRF24 HF bypass")
    sch.add_note(299.72, 66.04, "Place C5 & C6 directly beside U3 pins 1 (GND) & 2 (VCC).\nAntenna meander keep-out built into footprint.")

    # =========================================================================
    # SECTION 4: 125 kHz LF RFID SUBSYSTEM (Bottom-Right)
    # =========================================================================
    sch.add_box(185.42, 96.52, 398.78, 254.00, "4. 125 kHz LF RFID SUBSYSTEM (PUSH-PULL DRIVER + 2L COIL + ENVELOPE DEMOD + EMULATION)")

    # 4A. Carrier Driver (Q1 level shift inverter + Q2/Q3 emitter-follower push-pull)
    sch.add_note(190.50, 104.14, "4A. 125 kHz Push-Pull Carrier Driver (+5V_SYS, shoot-through-free)")
    sch.place_part("R8", "Device:R", "100", "Resistor_SMD:R_0603_1608Metric", 205.74, 121.92,
                   nets={"1": "RFID_125K_PWM", "2": "Q1_G"}, rot=90, lcsc="C22775", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("Q1", "Transistor_FET:AO3400A", "AO3400A", "Package_TO_SOT_SMD:SOT-23", 226.06, 121.92,
                   nets={"1": "Q1_G", "2": "GND", "3": "DRV_PRE"}, lcsc="C20917", stub=3.81,
                   ref_offset=(4.5, -3.5), val_offset=(4.5, 2.5), desc="3.3V->5V driver inverter")
    sch.place_part("R9", "Device:R", "470", "Resistor_SMD:R_1206_3216Metric", 243.84, 114.30,
                   nets={"1": "+5V_SYS", "2": "DRV_PRE"}, lcsc="C4502", stub=2.54,
                   ref_offset=(4.0, -1.2), val_offset=(4.0, 1.2), desc="0.25W pull-up (low heating)")
    sch.place_part("Q2", "Transistor_BJT:MMBT3904", "MMBT3904", "Package_TO_SOT_SMD:SOT-23", 264.16, 114.30,
                   nets={"1": "DRV_PRE", "2": "DRV_OUT", "3": "+5V_SYS"}, lcsc="C20526", stub=2.54,
                   ref_offset=(4.5, -3.0), val_offset=(4.5, 2.5), desc="Push-pull NPN high-side follower")
    sch.place_part("Q3", "Transistor_BJT:MMBT3906", "MMBT3906", "Package_TO_SOT_SMD:SOT-23", 264.16, 142.24,
                   nets={"1": "DRV_PRE", "2": "DRV_OUT", "3": "GND"}, lcsc="C2145", stub=2.54,
                   ref_offset=(4.5, -3.0), val_offset=(4.5, 2.5), desc="Push-pull PNP low-side follower")
    sch.place_part("R10", "Device:R", "10", "Resistor_SMD:R_0805_2012Metric", 287.02, 124.46,
                   nets={"1": "DRV_OUT", "2": "COIL_1"}, rot=90, lcsc="C17415", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2), desc="Series tank damping resistor")

    # 4B. Planar 2L Coil & 100V C0G/NP0 Resonant Bank
    sch.add_note(304.80, 104.14, "4B. 2L Planar Coil (40x32mm, 80t CW, ~183uH) + 100V C0G Tank Bank")
    sch.place_part("L1", "Custom:PlanarCoil_125kHz_2L", "183uH_2L_CW",
                   "Custom:PlanarCoil_125kHz_2L", 322.58, 124.46,
                   nets={"1": "COIL_1", "2": "TANK_NODE"}, stub=5.08, add_to_bom=False,
                   ref_offset=(0, -5.0), val_offset=(0, 5.0), desc="PCB planar spiral antenna")

    tank_caps = [
        ("C7", "6.8nF_100V_C0G", "Capacitor_SMD:C_0805_2012Metric", "C2200501", False, 309.88),
        ("C8", "1.5nF_100V_C0G", "Capacitor_SMD:C_0805_2012Metric", "CHECK_LCSC", False, 327.66),
        ("C9", "470pF_100V_C0G", "Capacitor_SMD:C_0603_1608Metric", "C1670", True,  345.44),
        ("C10", "220pF_100V_C0G", "Capacitor_SMD:C_0603_1608Metric", "C1653", True, 363.22),
        ("C11", "100pF_100V_C0G", "Capacitor_SMD:C_0603_1608Metric", "C1634", True, 381.00),
    ]
    for ref, val, fp, lcsc, dnp, cx in tank_caps:
        sch.place_part(ref, "Device:C", val, fp, cx, 144.78,
                       nets={"1": "TANK_NODE", "2": "GND"}, lcsc=lcsc, dnp=dnp, stub=2.54,
                       ref_offset=(3.2, -1.2), val_offset=(3.2, 1.2), desc="C0G/NP0 100V tank tuning cap")

    # 4C. Emulation / Load-Modulation Stage (Q4 + D4 series diode prevents body-diode clamping)
    sch.add_note(190.50, 157.48, "4C. Tag Emulation / Load-Modulation Stage (series D4 blocks negative swing)")
    sch.place_part("R12", "Device:R", "100", "Resistor_SMD:R_0603_1608Metric", 205.74, 175.26,
                   nets={"1": "RFID_EMU_MOD", "2": "Q4_G"}, rot=90, lcsc="C22775", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("Q4", "Transistor_FET:AO3400A", "AO3400A", "Package_TO_SOT_SMD:SOT-23", 226.06, 175.26,
                   nets={"1": "Q4_G", "2": "GND", "3": "EMU_D"}, lcsc="C20917", stub=3.81,
                   ref_offset=(4.5, -3.5), val_offset=(4.5, 2.5), desc="Load-modulation N-MOSFET")
    sch.place_part("D4", "Device:D_Schottky", "B5819W", "Diode_SMD:D_SOD-123", 248.92, 170.18,
                   nets={"2": "EMU_R", "1": "EMU_D"}, rot=180, lcsc="C8598", stub=3.81,
                   ref_offset=(0, -3.5), val_offset=(0, 3.5), desc="Blocks negative tank swing via body diode")
    sch.place_part("R11", "Device:R", "100", "Resistor_SMD:R_0805_2012Metric", 271.78, 170.18,
                   nets={"1": "TANK_NODE", "2": "EMU_R"}, rot=90, lcsc="C17408", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2), desc="Modulation damping resistor")

    # 4D. Envelope Detector & 3.3V Clamp
    sch.add_note(292.10, 157.48, "4D. Envelope Detector + 3.3V Clamp (BAT54S)")
    sch.place_part("R13", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", 304.80, 175.26,
                   nets={"1": "TANK_NODE", "2": "DET_IN"}, rot=90, lcsc="C21190", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("D5", "Diode:BAT54S", "BAT54S", "Package_TO_SOT_SMD:SOT-23", 325.12, 175.26,
                   nets={"1": "GND", "3": "DET_IN", "2": "ENV_RAW"}, lcsc="C37704", stub=3.81,
                   ref_offset=(0, -6.0), val_offset=(0, 6.0), desc="Dual Schottky envelope detector")
    sch.place_part("C12", "Device:C", "4.7nF_C0G", "Capacitor_SMD:C_0603_1608Metric", 347.98, 182.88,
                   nets={"1": "ENV_RAW", "2": "GND"}, lcsc="C53987", stub=2.54,
                   ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2), desc="Envelope filter cap (tuned for ripple rejection)")
    sch.place_part("R14", "Device:R", "100k", "Resistor_SMD:R_0603_1608Metric", 365.76, 182.88,
                   nets={"1": "ENV_RAW", "2": "GND"}, lcsc="C25803", stub=2.54,
                   ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))
    sch.place_part("R15", "Device:R", "22k", "Resistor_SMD:R_0603_1608Metric", 347.98, 167.64,
                   nets={"1": "ENV_RAW", "2": "ENV_CLAMP"}, rot=90, lcsc="C25768", stub=2.54,
                   ref_offset=(0, -3.2), val_offset=(0, 3.2), desc="Envelope divider top resistor (0.236x)")
    sch.place_part("R23", "Device:R", "6.8k", "Resistor_SMD:R_0603_1608Metric", 386.08, 182.88,
                   nets={"1": "ENV_CLAMP", "2": "GND"}, lcsc="C23212", stub=2.54,
                   ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2), desc="Envelope divider bottom (prevents D6 clipping!)")
    sch.place_part("D6", "Diode:BAT54S", "BAT54S", "Package_TO_SOT_SMD:SOT-23", 375.92, 167.64,
                   nets={"1": "GND", "3": "ENV_CLAMP", "2": "+3V3_AUX"}, lcsc="C37704", stub=3.81,
                   ref_offset=(0, -6.0), val_offset=(0, 6.0), desc="3.3V input protection clamp")

    # 4E. AC-Coupled Amplifier (U4 LMV358) & Comparator (U5 LM393)
    sch.add_note(190.50, 195.58, "4E. Virtual 1.65V Bias + 10x AC Amplifier (LMV358) + Hysteresis Comparator (LM393)")
    sch.place_part("R16", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 200.66, 210.82,
                   nets={"1": "+3V3_AUX", "2": "VREF"}, lcsc="C25804", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))
    sch.place_part("R17", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 200.66, 228.60,
                   nets={"1": "VREF", "2": "GND"}, lcsc="C25804", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))
    sch.place_part("C13", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 218.44, 228.60,
                   nets={"1": "VREF", "2": "GND"}, lcsc="C14663", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))

    # AC coupling + gain resistors for U4A (f_hp = 72 Hz, f_lp = 33.8 kHz, Av = -10)
    sch.place_part("C14", "Device:C", "220nF", "Capacitor_SMD:C_0603_1608Metric", 233.68, 210.82,
                   nets={"1": "ENV_CLAMP", "2": "AMP_HP"}, rot=90, lcsc="C21120", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("R18", "Device:R", "10k", "Resistor_SMD:R_0603_1608Metric", 251.46, 210.82,
                   nets={"1": "AMP_HP", "2": "AMP_INN"}, rot=90, lcsc="C25804", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("R19", "Device:R", "100k", "Resistor_SMD:R_0603_1608Metric", 271.78, 203.20,
                   nets={"1": "AMP_INN", "2": "AMP_OUT"}, rot=90, lcsc="C25803", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("C16", "Device:C", "47pF_C0G", "Capacitor_SMD:C_0603_1608Metric", 271.78, 213.36,
                   nets={"1": "AMP_INN", "2": "AMP_OUT"}, rot=90, lcsc="C1671", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2))

    # U4: LMV358 (3 units: A, B, Power)
    sch.place_part("U4", "Amplifier_Operational:LMV358", "LMV358", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   274.32, 231.14, unit=1, nets={"1": "AMP_OUT", "2": "AMP_INN", "3": "VREF_BUF"},
                   lcsc="C7972", stub=3.81, ref_offset=(0, -7.0), val_offset=(0, 7.0), desc="Dual RRIO op-amp (10x demod amp)")
    sch.place_part("U4", "Amplifier_Operational:LMV358", "LMV358", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   241.30, 241.30, unit=2, nets={"5": "VREF", "6": "VREF_BUF", "7": "VREF_BUF"},
                   lcsc="C7972", stub=3.81, ref_offset=(0, -7.0), val_offset=(0, 7.0))
    sch.place_part("U4", "Amplifier_Operational:LMV358", "LMV358", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   198.12, 243.84, unit=3, nets={"8": "+3V3_AUX", "4": "GND"},
                   lcsc="C7972", stub=2.54, ref_offset=(3.5, -1.5), val_offset=(3.5, 1.5))
    sch.place_part("C15", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 215.90, 243.84,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C14663", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))

    # U5: LM393 (3 units: A, B, Power) with hysteresis — kept cleanly above A3 title block!
    sch.place_part("R21", "Device:R", "1k", "Resistor_SMD:R_0603_1608Metric", 309.88, 210.82,
                   nets={"1": "AMP_OUT", "2": "CMP_INP"}, rot=90, lcsc="C21190", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2))
    sch.place_part("R20", "Device:R", "47k", "Resistor_SMD:R_0603_1608Metric", 335.28, 203.20,
                   nets={"1": "CMP_INP", "2": "RFID_DEMOD_RX"}, rot=90, lcsc="C25819", stub=2.54, ref_offset=(0, -3.2), val_offset=(0, 3.2), desc="~70mV hysteresis")
    sch.place_part("R22", "Device:R", "4.7k", "Resistor_SMD:R_0603_1608Metric", 378.46, 205.74,
                   nets={"1": "+3V3_AUX", "2": "RFID_DEMOD_RX"}, lcsc="C23162", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2), desc="Open-collector pull-up")

    sch.place_part("U5", "Comparator:LM393", "LM393", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   332.74, 226.06, unit=1, nets={"1": "RFID_DEMOD_RX", "2": "VREF_BUF", "3": "CMP_INP"},
                   lcsc="C6206", stub=3.81, ref_offset=(0, -7.0), val_offset=(0, 7.0), desc="Dual comparator (data slicer)")
    sch.place_part("U5", "Comparator:LM393", "LM393", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   373.38, 228.60, unit=2, nets={"5": "+3V3_AUX", "6": "GND", "7": "NC"},
                   lcsc="C6206", stub=3.81, ref_offset=(0, -7.0), val_offset=(0, 7.0))
    sch.place_part("U5", "Comparator:LM393", "LM393", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                   312.42, 241.30, unit=3, nets={"8": "+3V3_AUX", "4": "GND"},
                   lcsc="C6206", stub=2.54, ref_offset=(3.5, -1.5), val_offset=(3.5, 1.5))
    sch.place_part("C17", "Device:C", "100nF", "Capacitor_SMD:C_0603_1608Metric", 332.74, 243.84,
                   nets={"1": "+3V3_AUX", "2": "GND"}, lcsc="C14663", stub=2.54, ref_offset=(3.5, -1.2), val_offset=(3.5, 1.2))

    # Write schematic
    SCH_FILE.write_text(sch.render(), encoding="utf-8")
    print(f"Wrote {SCH_FILE} ({len(sch.lib_syms)} unique symbols, {len(sch.bom)} BOM entries)")

    # Save BOM CSV snapshot for review
    bom_lines = ["Ref,Value,Footprint,LCSC,DNP,Description"]
    for b in sch.bom:
        bom_lines.append(f'{b["ref"]},"{b["value"]}","{b["footprint"]}","{b["lcsc"]}","{"YES" if b["dnp"] else "NO"}","{b["desc"]}"')
    bom_path = ROOT / "scripts" / "phase3_bom.csv"
    bom_path.write_text("\n".join(bom_lines) + "\n", encoding="utf-8")
    print(f"Wrote {bom_path}")


if __name__ == "__main__":
    main()
