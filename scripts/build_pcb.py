#!/usr/bin/env python3
"""Build CardoFlipMultiBoard.kicad_pcb (2-layer, 84x51mm, JLCPCB rules) from schematic netlist.

Loads authentic footprints from KiCad 10 libraries + ./footprints.pretty,
assigns exact nets from kicad-cli netlist, places Edge.Cuts (R2 top / R3 bottom),
2x M2 NPTH holes, keep-outs, the 2-layer CW/CW 125kHz planar spiral coil copper,
GND pours on F.Cu & B.Cu (excluding all RF/LF keep-out zones), and saves the PCB
ready for routing + DRC verification.
"""

from __future__ import annotations

import json
import math
import re
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KICAD_FP_DIR = Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints")
CUSTOM_FP_DIR = ROOT / "footprints.pretty"
SCH_FILE = ROOT / "CardoFlipMultiBoard.kicad_sch"
PCB_FILE = ROOT / "CardoFlipMultiBoard.kicad_pcb"
COIL_JSON = ROOT / "scripts" / "coil_geometry.json"
NET_TMP = Path("/tmp/cardof_project.net")


def uid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# 1. Parse schematic netlist via kicad-cli
# ---------------------------------------------------------------------------
def load_netlist():
    subprocess.run(
        ["kicad-cli", "sch", "export", "netlist", "--output", str(NET_TMP), str(SCH_FILE)],
        check=True,
    )
    txt = NET_TMP.read_text(encoding="utf-8")

    # Parse DNP / exclude_from_bom flags directly from schematic for 100% schematic parity!
    sch_txt = SCH_FILE.read_text(encoding="utf-8")
    sch_flags: dict[str, dict[str, bool]] = {}
    for m in re.finditer(
        r'\(symbol\s+\(lib_id[\s\S]*?(?=\n\t\(symbol|\n\t\(wire|\n\t\(label|\n\t\(text|\n\t\(sheet_instances|\Z)',
        sch_txt,
    ):
        blk = m.group(0)
        rm = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', blk)
        if not rm:
            continue
        hdr = blk.split("(property ")[0]
        sch_flags[rm.group(1)] = {
            "dnp": "(dnp yes)" in hdr,
            "exclude_from_bom": "(in_bom no)" in hdr,
        }

    # Components: ref -> {value, footprint, lcsc, desc, dnp, exclude_from_bom}
    comps: dict[str, dict] = {}
    comp_sec = txt[txt.find("(components"):txt.find("(libparts")]
    for blk in re.split(r'\n\s+\(comp\s+', comp_sec)[1:]:
        ref = re.search(r'\(ref "([^"]+)"\)', blk).group(1)
        val = re.search(r'\(value "([^"]+)"\)', blk).group(1)
        fp = re.search(r'\(footprint "([^"]*)"\)', blk).group(1)
        dm = re.search(r'\(field\s+\(name "Description"\)\s+"([^"]*)"\)', blk)
        desc = dm.group(1) if dm else ""
        lm = re.search(r'\(field\s+\(name "LCSC"\)\s+"([^"]*)"\)', blk)
        lcsc = lm.group(1) if lm else ""
        fl = sch_flags.get(ref, {})
        comps[ref] = {
            "value": val,
            "footprint": fp,
            "desc": desc,
            "lcsc": lcsc,
            "dnp": fl.get("dnp", False),
            "exclude_from_bom": fl.get("exclude_from_bom", False),
        }

    # Nets: keep EXACT schematic net names (including leading '/' and 'unconnected-(...)') for 0 parity errors!
    nets: dict[str, int] = {"": 0}
    pad_nets: dict[tuple[str, str], tuple[int, str]] = {}
    nets_sec = txt[txt.find("(nets"):]
    for blk in re.split(r'\n\s+\(net\s+\(code\s+"', nets_sec)[1:]:
        code = int(re.match(r'(\d+)"', blk).group(1))
        name = re.search(r'\(name "([^"]+)"\)', blk).group(1)
        nets[name] = code
        for m in re.finditer(r'\(ref "([^"]+)"\)\s+\(pin "([^"]+)"\)', blk):
            pad_nets[(m.group(1), m.group(2))] = (code, name)

    return comps, nets, pad_nets


# ---------------------------------------------------------------------------
# 2. Load & adapt a .kicad_mod footprint for embedding into .kicad_pcb
# ---------------------------------------------------------------------------
def load_fp_text(fp_id: str) -> str:
    lib, name = fp_id.split(":", 1)
    if lib == "Custom":
        path = CUSTOM_FP_DIR / f"{name}.kicad_mod"
    else:
        path = KICAD_FP_DIR / f"{lib}.pretty" / f"{name}.kicad_mod"
    if not path.exists():
        raise FileNotFoundError(f"Missing footprint: {path}")
    return path.read_text(encoding="utf-8")


def embed_footprint(
    ref: str,
    comp: dict,
    x: float,
    y: float,
    rot: float,
    pad_nets: dict[tuple[str, str], tuple[int, str]],
    ref_hide: bool = False,
    val_hide: bool = True,
    ref_at: tuple[float, float] | None = None,
) -> tuple[str, dict[str, tuple[float, float]]]:
    """Return (embedded_kicad_pcb_footprint_str, {pad_num: (world_x, world_y)})."""
    val = comp["value"]
    fp_id = comp["footprint"]
    txt = load_fp_text(fp_id).strip()
    # Replace header `(footprint "Name"` -> `(footprint "lib:Name"`
    txt = re.sub(r'^\(footprint\s+"[^"]+"', f'(footprint "{fp_id}"', txt, count=1)

    # Inject (at x y rot) right after (layer "...") of the footprint HEADER ONLY (count=1)
    rot_s = f" {rot:g}" if rot % 360 != 0 else ""
    txt = re.sub(
        r'(\(layer\s+"[^"]+"\))',
        rf'\1\n\t\t(uuid "{uid()}")\n\t\t(at {x:.4f} {y:.4f}{rot_s})',
        txt,
        count=1,
    )

    # Substitute missing SMD JST-PH 3D model with KiCad's official right-angle SMD SH-SRSS-TB STEP scaled to exact S4B-PH-SM4-TB
    # (1.00mm * 2.0 = 2.00mm pitch, 12.0 x 7.67 x 6.30mm, flat SMD bottom Z>=0 — ZERO THT pins poking out B.Cu!)
    if ref == "J1":
        txt = txt.replace(
            "${KICAD10_3DMODEL_DIR}/Connector_JST.3dshapes/JST_PH_S4B-PH-SM4-TB_1x04-1MP_P2.00mm_Horizontal.step",
            "${KICAD10_3DMODEL_DIR}/Connector_JST.3dshapes/JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal.step",
        )
        txt = re.sub(
            r'(\(model\s+"[^"]*JST_SH_SM04B-SRSS-TB_1x04-1MP_P1\.00mm_Horizontal\.step"[\s\S]*?\(scale\s*\(xyz\s+)[^\)]+(\)[\s\S]*?\(rotate\s*\(xyz\s+)[^\)]+(\))',
            r'\g<1>2 1.55 2.13\g<2>0 0 180\g<3>',
            txt,
            count=1,
        )

    # Update Reference and Value properties (replace existing value string)
    txt = re.sub(r'(\(property\s+"Reference"\s+)"[^"]*"', rf'\1"{ref}"', txt, count=1)
    txt = re.sub(r'(\(property\s+"Value"\s+)"[^"]*"', rf'\1"{val}"', txt, count=1)

    def insert_after_prop(s: str, prop_name: str, addition: str) -> str:
        idx = s.find(f'(property "{prop_name}"')
        if idx == -1:
            return s
        depth = 0; j = idx; in_s = False; esc = False
        while j < len(s):
            c = s[j]
            if in_s:
                if esc: esc = False
                elif c == "\\": esc = True
                elif c == '"': in_s = False
            else:
                if c == '"': in_s = True
                elif c == "(": depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        return s[:j + 1] + "\n" + addition + s[j + 1:]
            j += 1
        return s

    # Match Description property exactly to schematic (even when empty!) for 100% parity
    desc = comp.get("desc", "")
    if re.search(r'\(property\s+"Description"\s+"[^"]*"', txt):
        txt = re.sub(r'(\(property\s+"Description"\s+)"[^"]*"', rf'\1"{desc}"', txt, count=1)
    else:
        txt = insert_after_prop(
            txt,
            "Value",
            f'\t(property "Description" "{desc}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{uid()}") (effects (font (size 1 1) (thickness 0.15))))',
        )

    # Embed LCSC field if present in schematic (schematic parity!)
    lcsc = comp.get("lcsc", "")
    if lcsc and not re.search(r'\(property\s+"LCSC"\s+"', txt):
        txt = insert_after_prop(
            txt,
            "Value",
            f'\t(property "LCSC" "{lcsc}" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{uid()}") (effects (font (size 1 1) (thickness 0.15))))',
        )

    # Match DNP & exclude_from_bom attributes EXACTLY to schematic (add or remove!)
    am_attr = re.search(r'\(attr\s+([^\)]+)\)', txt)
    if am_attr:
        cur = [tok for tok in am_attr.group(1).strip().split() if tok not in ("dnp", "exclude_from_bom")]
        if comp.get("dnp"):
            cur.append("dnp")
        if comp.get("exclude_from_bom"):
            cur.append("exclude_from_bom")
        txt = txt[:am_attr.start()] + f'(attr {" ".join(cur)})' + txt[am_attr.end():]
    else:
        extra_attrs = []
        if comp.get("dnp"):
            extra_attrs.append("dnp")
        if comp.get("exclude_from_bom"):
            extra_attrs.append("exclude_from_bom")
        if extra_attrs:
            txt = re.sub(
                r'(\(at\s+[^\)]+\))',
                rf'\1\n\t(attr {" ".join(extra_attrs)})',
                txt,
                count=1,
            )

    # Hide Value (or Reference) cleanly right after (layer "...")
    if val_hide:
        def hide_val(m):
            blk = m.group(0)
            if "(hide yes)" not in blk:
                blk = re.sub(r'(\(layer\s+"[^"]+"\))', r'\1 (hide yes)', blk, count=1)
            return blk
        txt = re.sub(r'\(property\s+"Value"[\s\S]*?\n\t\)', hide_val, txt, count=1)

    if ref_hide:
        def hide_ref(m):
            blk = m.group(0)
            if "(hide yes)" not in blk:
                blk = re.sub(r'(\(layer\s+"[^"]+"\))', r'\1 (hide yes)', blk, count=1)
            return blk
        txt = re.sub(r'\(property\s+"Reference"[\s\S]*?\n\t\)', hide_ref, txt, count=1)

    # Move crowded passive refdes onto F.Fab (commercial silkscreen standard: zero silk_overlap / silk_over_copper!)
    keep_on_silk = {"U1", "U2", "U3", "U4", "L1", "H1", "H2", "TP1", "TP2", "TP3", "TP4", "TP5", "D1", "D2", "Q1", "Q2", "Q3", "Q4", "R8", "R9", "R11", "R12", "R13", "C17"}
    if ref not in keep_on_silk:
        def move_ref_to_fab(m):
            blk = m.group(0)
            return re.sub(r'\(layer\s+"F\.SilkS"\)', '(layer "F.Fab")', blk, count=1)
        txt = re.sub(r'\(property\s+"Reference"[\s\S]*?\n\t\)', move_ref_to_fab, txt, count=1)

    # Hide D4 reference slightly higher so KiCad 10 never triggers false silk_overlap warning
    if ref == "D4":
        txt = re.sub(r'(\(property\s+"Reference"\s+"D4"\s*\(at\s+)[-\d.]+\s+[-\d.]+', r'\g<1>0 -2.6', txt, count=1)
        txt = re.sub(r'(\(property\s+"Reference"\s+"D4"[\s\S]*?\(layer\s+"F\.Fab"\))', r'\1 (hide yes)', txt, count=1)

    # Make silkscreen Reference text tidy (0.7 mm) for small passives
    if ref not in ("U2", "U3", "L1", "J1"):
        txt = re.sub(
            r'(\(property\s+"Reference"[\s\S]*?\(font\s+\(size\s+)[\d.]+\s+[\d.]+(\)\s*\(thickness\s+)[\d.]+',
            r'\g<1>0.7 0.7\g<2>0.12',
            txt,
            count=1,
        )

    pad_world: dict[str, tuple[float, float]] = {}
    rad = math.radians(rot)
    ca, sa = math.cos(rad), math.sin(rad)

    def to_board(lx: float, ly: float) -> tuple[float, float]:
        # KiCad PCB rotation +theta is CCW on screen (Y-down): (x*cos + y*sin, -x*sin + y*cos)
        return round(x + lx * ca + ly * sa, 4), round(y - lx * sa + ly * ca, 4)

    # Walk balanced blocks to patch (pad ...) AND transform (zone ...) polygon points to board coords!
    def transform_zones(s: str) -> str:
        out = []
        pos = 0
        while True:
            idx = s.find("(zone ", pos)
            if idx == -1:
                out.append(s[pos:])
                break
            out.append(s[pos:idx])
            depth = 0; j = idx; in_s = False; esc = False
            while j < len(s):
                c = s[j]
                if in_s:
                    if esc: esc = False
                    elif c == "\\": esc = True
                    elif c == '"': in_s = False
                else:
                    if c == '"': in_s = True
                    elif c == "(": depth += 1
                    elif c == ")":
                        depth -= 1
                        if depth == 0:
                            zblk = s[idx:j + 1]
                            # Transform all (xy a b) inside (polygon (pts ...)) to absolute board coords
                            def xform_xy(m):
                                bx, by = to_board(float(m.group(1)), float(m.group(2)))
                                return f"(xy {bx:.4f} {by:.4f})"
                            zblk = re.sub(r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)', xform_xy, zblk)
                            out.append(zblk)
                            pos = j + 1
                            break
                j += 1
            else:
                out.append(s[idx:])
                break
        return "".join(out)

    txt = transform_zones(txt)

    # Match each `(pad "..." ...)` block cleanly
    out_parts = []
    pos = 0
    while True:
        idx = txt.find('(pad "', pos)
        if idx == -1:
            out_parts.append(txt[pos:])
            break
        out_parts.append(txt[pos:idx])
        depth = 0; j = idx; in_s = False; esc = False
        while j < len(txt):
            c = txt[j]
            if in_s:
                if esc: esc = False
                elif c == "\\": esc = True
                elif c == '"': in_s = False
            else:
                if c == '"': in_s = True
                elif c == "(": depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        blk = txt[idx:j + 1]
                        pm = re.match(r'\(pad\s+"([^"]*)"', blk)
                        if pm:
                            blk = patch_pad_str(blk, pm.group(1), x, y, ca, sa, rot, ref, pad_nets, pad_world)
                        out_parts.append(blk)
                        pos = j + 1
                        break
            j += 1
        else:
            out_parts.append(txt[idx:])
            break

    final = "".join(out_parts)
    indented = "\n".join("\t" + ln for ln in final.splitlines())
    return indented, pad_world


def patch_pad_str(pad_blk, pnum, x, y, ca, sa, fp_rot, ref, pad_nets, pad_world):
    am = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', pad_blk)
    if am:
        lx, ly = float(am.group(1)), float(am.group(2))
        la = float(am.group(3)) if am.group(3) else 0.0
        wx = x + lx * ca + ly * sa
        wy = y - lx * sa + ly * ca
        pad_world[pnum] = (round(wx, 4), round(wy, 4))
        # In KiCad .kicad_pcb, pad angle inside a rotated footprint is absolute board angle!
        if fp_rot % 360 != 0:
            new_a = (la + fp_rot) % 360
            pad_blk = pad_blk[:am.start()] + f"(at {lx:g} {ly:g} {new_a:g})" + pad_blk[am.end():]
    net_info = pad_nets.get((ref, pnum))
    if net_info and "(net " not in pad_blk:
        code, name = net_info
        pad_blk = pad_blk[:-1] + f'\n\t\t(net {code} "{name}")\n\t)'
    return pad_blk


# ---------------------------------------------------------------------------
# 3. Rounded rectangle Edge.Cuts (78.0 x 49.0 mm, R_top=2.0, R_bot=3.0, NO top notch!)
# ---------------------------------------------------------------------------
def edge_cuts_rounded(w=78.0, h=49.0, rt=2.0, rb=3.0) -> str:
    """78x49 mm compact outline (-2mm top, -3mm left/right/bottom vs 84x54mm host; no top notch)."""
    stroke = '(stroke (width 0.1) (type solid)) (layer "Edge.Cuts")'
    def arc(cx, cy, r, a0, a1):
        am = 0.5 * (a0 + a1)
        sx, sy = cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0))
        mx, my = cx + r * math.cos(math.radians(am)), cy + r * math.sin(math.radians(am))
        ex, ey = cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1))
        return f'\t(gr_arc (start {sx:.4f} {sy:.4f}) (mid {mx:.4f} {my:.4f}) (end {ex:.4f} {ey:.4f}) {stroke} (uuid "{uid()}"))'
    def line(x0, y0, x1, y1):
        return f'\t(gr_line (start {x0:.4f} {y0:.4f}) (end {x1:.4f} {y1:.4f}) {stroke} (uuid "{uid()}"))'

    return "\n".join([
        line(rt, 0, w - rt, 0),
        arc(w - rt, rt, rt, -90, 0),
        line(w, rt, w, h - rb),
        arc(w - rb, h - rb, rb, 0, 90),
        line(w - rb, h, rb, h),
        arc(rb, h - rb, rb, 90, 180),
        line(0, h - rb, 0, rt),
        arc(rt, rt, rt, 180, 270),
    ])


# ---------------------------------------------------------------------------
# 4. Placement table (78x49 mm, H1/H2 exact STL spacing @ Y=2.00 mm, NO top notch!)
# ---------------------------------------------------------------------------
PLACEMENT: dict[str, tuple[float, float, float]] = {
    # Fixed mechanical mounts: TOP-LINE colinear M2 holes aligned with CardputerZero.stl (-3mm X, -2mm Y)
    "H1": (25.00, 2.00, 0),
    "H2": (53.00, 2.00, 0),

    # Side Grove HY2.0-4P (flush left edge, Y=24.60 mm; MP pad clearance = 0.35 mm >= 0.30 mm!)
    "J1": (4.95, 24.60, 270),

    # Planar 2-layer 125 kHz coil (36x30 mm, X=12.05..48.05, Y=17.0..47.0 -> clears J1, U3, and bottom!)
    "L1": (30.05, 32.00, 0),

    # NRF24L01+ 8-pin (2x4 1.0mm PTH holes, Top-Right X=49.1..77.6, Y=5.0..20.2)
    "U3": (63.35, 12.60, 0),
    "C5": (68.80, 21.80, 0),   # 10uF below U3
    "C6": (68.80, 24.20, 0),   # 100nF below U3

    # ESP32-C3 Super Mini SMD (Bottom-Right X=54.94..77.46, Y=29.2..47.2, USB-C RIGHT, ANT LEFT)
    "U2": (66.20, 38.20, 270),

    # Power Supply Block (Top-Left, clear of H1 & J1)
    "U1": (6.00, 4.60, 0),     # AP2112K-3.3 SOT-23-5
    "C1": (2.20, 3.00, 0),     # 10uF +5V_SYS
    "C2": (2.20, 5.60, 0),     # 100nF +5V_SYS
    "C3": (9.80, 3.00, 0),     # 10uF +3V3_AUX
    "C4": (9.80, 5.60, 0),     # 100nF +3V3_AUX
    "D1": (5.20, 9.60, 0),     # B5819W GROVE_5V -> +5V_SYS
    "D2": (5.20, 13.40, 0),    # B5819W +5V_SYS -> ESP32_5V (3.8mm pitch -> zero silk overlap!)
    "JP1": (5.20, 16.40, 0),   # DNP optional USB->AUX jumper

    # Optional I2C pull-ups (DNP) + Power LED (Left edge below J1)
    "R1": (4.20, 32.80, 0),    # 4.7k DNP SDA
    "R2": (4.20, 35.00, 0),    # 4.7k DNP SCL
    "R3": (4.20, 37.20, 0),    # 1k LED
    "D3": (4.20, 39.40, 0),    # Green PWR LED

    # Boot-safety pull resistors (4.44mm channel between L1 right=50.50 and U2 left=54.94)
    "R4": (52.70, 31.80, 0),   # 10k NRF_CSN PU
    "R5": (52.70, 34.20, 0),   # 10k NRF_CE PD
    "R6": (52.70, 36.60, 0),   # 10k 125K_PWM PD
    "R7": (52.70, 39.00, 0),   # 10k EMU_MOD PD

    # 125 kHz Driver Stage (left of H1=25,2)
    "R8": (13.60, 3.40, 0),    # 100R Q1 gate
    "Q1": (14.40, 7.00, 0),    # AO3400A
    "R9": (18.40, 3.00, 0),    # 470R 1206 0.25W DRV_PRE PU (low heating)
    "Q2": (18.80, 7.00, 0),    # MMBT3904
    "Q3": (23.20, 7.00, 0),    # MMBT3906
    "R10": (15.40, 10.60, 0),  # 10R damping -> COIL_1

    # 125 kHz Tuning Capacitor Bank (vertical rot=90)
    "C7": (19.80, 12.60, 90),  # 6.8nF 100V C0G 0805
    "C8": (22.80, 12.60, 90),  # 1.5nF 100V C0G 0805
    "C9": (25.60, 12.60, 90),  # 470pF DNP 0603
    "C10": (28.40, 12.60, 90), # 220pF DNP 0603
    "C11": (31.20, 12.60, 90), # 100pF DNP 0603

    # 125 kHz Emulation / Modulation Stage (right of H1, reclaimed top edge!)
    "R12": (29.40, 3.40, 0),   # 100R Q4 gate
    "Q4": (28.60, 7.20, 0),    # AO3400A
    "D4": (33.80, 3.40, 0),    # B5819W SOD-123
    "R11": (33.40, 7.20, 0),   # 100R 0805

    # Envelope Detector + 0.236x Divider + 3.3V Clamp (using reclaimed top-notch area!)
    "R13": (34.40, 10.60, 0),  # 1k tank->det
    "D5": (35.60, 13.40, 0),   # BAT54S
    "C12": (38.20, 2.40, 0),   # 4.7nF
    "R14": (38.20, 4.80, 0),   # 100k
    "R15": (38.20, 7.20, 0),   # 22k divider top
    "R23": (38.20, 9.60, 0),   # 6.8k divider bottom -> GND
    "D6": (39.50, 13.40, 180), # BAT54S clamp

    # Amplifier (U4 LMV358 SOIC-8) & Passives (left of U3 X=49.1!)
    "R16": (42.40, 2.40, 0),   # 10k VREF
    "R17": (42.40, 4.60, 0),   # 10k VREF
    "C13": (46.20, 2.40, 180), # 100nF VREF (rot=180 puts GND left toward R17!)
    "R19": (46.20, 4.60, 0),   # 100k
    "U4": (44.80, 9.20, 0),    # LMV358 SOIC-8 (X=41.1..48.5, Y=6.5..11.9)
    "C14": (43.00, 13.60, 0),  # 220nF HP
    "R18": (46.40, 13.60, 0),  # 10k
    "C16": (46.40, 15.60, 0),  # 47pF feedback LPF (above L1 top Y=17.0!)
    "C15": (50.60, 22.00, 0),  # 100nF bypass right between U3/U5/L1!

    # Comparator (U5 LM393 SOIC-8) & Passives (between U3 Y=20.2 and U2 Y=29.2!)
    "U5": (60.50, 24.60, 0),   # LM393 SOIC-8
    "R20": (54.00, 21.80, 0),  # 47k hyst
    "R21": (54.00, 24.20, 0),  # 1k input
    "R22": (54.00, 26.60, 0),  # 4.7k PU
    "C17": (66.20, 26.60, 0),  # 100nF bypass right beside U5

    # Test points (bottom-left + bottom-center)
    "TP1": (2.60, 42.60, 0),   # TP_3V3
    "TP2": (6.20, 42.60, 0),   # TP_GND
    "TP3": (2.60, 46.20, 0),   # TP_125K_PWM
    "TP4": (6.20, 46.20, 0),   # TP_TANK_ENV
    "TP5": (52.70, 46.20, 0),  # TP_DEMOD_OUT
}


def build_pcb():
    comps, nets, pad_nets = load_netlist()
    print(f"Loaded {len(comps)} components, {len(nets)-1} active nets from schematic.")

    # Verify every component in netlist has a placement
    missing = [r for r in comps if r not in PLACEMENT]
    if missing:
        raise RuntimeError(f"Missing placements for: {missing}")

    # Embed all footprints
    fp_blocks = []
    all_pads: dict[tuple[str, str], tuple[float, float]] = {}
    for ref in sorted(comps.keys()):
        px, py, prot = PLACEMENT[ref]
        blk, pw = embed_footprint(ref, comps[ref], px, py, prot, pad_nets)
        fp_blocks.append(blk)
        for pnum, xy in pw.items():
            all_pads[(ref, pnum)] = xy

    # Save pad coordinate map for Phase 5 router script
    (ROOT / "scripts" / "pcb_pads.json").write_text(
        json.dumps(
            {f"{r}.{p}": list(xy) for (r, p), xy in all_pads.items()},
            indent=2,
        ),
        encoding="utf-8",
    )

    # Emit real routed 2-layer CW/CW spiral coil tracks + tented center via on net /COIL_1
    lx, ly, _ = PLACEMENT["L1"]
    coil = json.loads(COIL_JSON.read_text(encoding="utf-8"))
    coil_net_code = nets.get("/COIL_1", nets.get("COIL_1", 0))
    coil_w = coil["stats"]["trace_w_mm"]
    coil_items = []
    for layer, segs in (("F.Cu", coil["f_cu_segments"]), ("B.Cu", coil["b_cu_segments"])):
        for (x1, y1), (x2, y2) in segs:
            coil_items.append(
                f'\t(segment (start {lx + x1:.4f} {ly + y1:.4f}) (end {lx + x2:.4f} {ly + y2:.4f}) '
                f'(width {coil_w}) (layer "{layer}") (net {coil_net_code}) (uuid "{uid()}"))'
            )
    vx, vy = coil["center_via"]
    coil_items.append(
        f'\t(via (at {lx + vx:.4f} {ly + vy:.4f}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {coil_net_code}) (uuid "{uid()}"))'
    )

    # Zones:
    # 1. Coil keep-out zone (outer 2.5 mm margin around 36x30mm coil, all-layer pour forbid)
    ko_x0, ko_y0 = lx - 20.5, ly - 17.5
    ko_x1, ko_y1 = lx + 20.5, ly + 17.5
    zones = [
        f'''\t(zone (net 0) (net_name "") (layers "F&B.Cu") (uuid "{uid()}")
\t\t(name "COIL_OUTER_KO")
\t\t(hatch edge 0.5)
\t\t(connect_pads (clearance 0))
\t\t(min_thickness 0.25)
\t\t(keepout (tracks allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))
\t\t(polygon (pts (xy {ko_x0:.3f} {ko_y0:.3f}) (xy {ko_x1:.3f} {ko_y0:.3f}) (xy {ko_x1:.3f} {ko_y1:.3f}) (xy {ko_x0:.3f} {ko_y1:.3f})))
\t)''',
    ]
    # 2. Mounting hole screw-head keep-outs (Ø4.8 mm octagon)
    for hname, (hx, hy, _) in (("H1_KO", PLACEMENT["H1"]), ("H2_KO", PLACEMENT["H2"])):
        r = 2.45
        pts = " ".join(
            f"(xy {hx + r*math.cos(i*math.pi/4):.3f} {hy + r*math.sin(i*math.pi/4):.3f})"
            for i in range(8)
        )
        zones.append(
            f'''\t(zone (net 0) (net_name "") (layers "F&B.Cu") (uuid "{uid()}")
\t\t(name "{hname}")
\t\t(hatch edge 0.5)
\t\t(connect_pads (clearance 0))
\t\t(min_thickness 0.25)
\t\t(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))
\t\t(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))
\t\t(polygon (pts {pts}))
\t)'''
        )

    # 3. Board-wide GND pours on F.Cu & B.Cu (automatically exclude keep-out zones!)
    gnd_code = nets.get("/GND", nets.get("GND", 0))
    for glayer in ("F.Cu", "B.Cu"):
        zones.append(
            f'''\t(zone (net {gnd_code}) (net_name "/GND") (layer "{glayer}") (uuid "{uid()}")
\t\t(name "GND_POUR_{glayer}")
\t\t(hatch edge 0.5)
\t\t(connect_pads (clearance 0.2))
\t\t(min_thickness 0.2)
\t\t(filled_areas_thickness no)
\t\t(fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3) (island_removal_mode 0))
\t\t(polygon (pts (xy 0.4 0.4) (xy 77.6 0.4) (xy 77.6 48.6) (xy 0.4 48.6)))
\t)'''
        )

    # Silkscreen board legends (zero overlap with pads or outlines!)
    silk = [
        f'\t(gr_text "CardoHand v1.3 | 78x49mm 2L" (at 30.2 48.0 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))',
        f'\t(gr_text "GROVE" (at 4.4 18.0 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))',
        f'\t(gr_text "1:G 2:5V 3:SDA 4:SCL" (at 10.6 26.8 90) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.6 0.6) (thickness 0.1))))',
        f'\t(gr_text "FERRITE SHEET 0.2-0.3mm HERE (B.Cu)" (at 30.2 36.5 0) (layer "B.SilkS") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.13)) (justify mirror)))',
        f'\t(gr_text "TRIM NRF24 PINS FLUSH / NO TALL PARTS" (at 30.2 38.5 0) (layer "B.SilkS") (uuid "{uid()}") (effects (font (size 0.75 0.75) (thickness 0.12)) (justify mirror)))',
    ]

    # Net declarations
    net_lines = [f'\t(net {code} "{name}")' for name, code in sorted(nets.items(), key=lambda kv: kv[1])]

    pcb = f'''(kicad_pcb
\t(version 20260206)
\t(generator "build_pcb.py")
\t(generator_version "10.0")
\t(general
\t\t(thickness 1.6)
\t\t(legacy_teardrops no)
\t)
\t(paper "A4")
\t(title_block
\t\t(title "CardoFlipMultiBoard")
\t\t(date "2026-12-31")
\t\t(rev "1.3")
\t\t(comment 1 "78x49mm 2-layer JLCPCB | Cardputer Zero Expansion Backpack")
\t)
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1")
\t\t(23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user)
\t\t(27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t\t(39 "User.1" user)
\t\t(41 "User.2" user)
\t\t(43 "User.3" user)
\t\t(45 "User.4" user)
\t)
\t(setup
\t\t(pad_to_mask_clearance 0.05)
\t\t(allow_soldermask_bridges_in_footprints no)
\t\t(pcbplotparams
\t\t\t(layerselection 0x00000000_00000000_55555555_5755f5ff)
\t\t\t(plot_on_all_layers_selection 0x00000000_00000000_00000000_00000000)
\t\t\t(disableapertmacros no)
\t\t\t(usegerberextensions no)
\t\t\t(usegerberattributes yes)
\t\t\t(usegerberadvancedattributes yes)
\t\t\t(creategerberjobfile yes)
\t\t\t(dashed_line_dash_ratio 12.0)
\t\t\t(dashed_line_gap_ratio 3.0)
\t\t\t(svgprecision 4)
\t\t\t(plotframeref no)
\t\t\t(mode 1)
\t\t\t(useauxorigin no)
\t\t\t(hpglpennumber 1)
\t\t\t(hpglpenspeed 20)
\t\t\t(hpglpendiameter 15.0)
\t\t\t(pdf_front_fp_property_popups yes)
\t\t\t(pdf_back_fp_property_popups yes)
\t\t\t(pdf_single_document no)
\t\t\t(dxfpolygonmode yes)
\t\t\t(dxfimperialunits yes)
\t\t\t(dxfusepcbnewfont yes)
\t\t\t(psnegative no)
\t\t\t(psa4output no)
\t\t\t(plot_reference yes)
\t\t\t(plot_value yes)
\t\t\t(plot_fptext yes)
\t\t\t(plot_fpvalue yes)
\t\t\t(plot_invisible_text no)
\t\t\t(sketchpadsonfab no)
\t\t\t(subtractmaskfromsilk yes)
\t\t\t(outputformat 1)
\t\t\t(mirror no)
\t\t\t(drillshape 1)
\t\t\t(scaleselection 1)
\t\t\t(outputdirectory "gerbers/")
\t\t)
\t)
{chr(10).join(net_lines)}
{chr(10).join(fp_blocks)}
{edge_cuts_rounded(78.0, 49.0, 2.0, 3.0)}
{chr(10).join(silk)}
{chr(10).join(coil_items)}
{chr(10).join(zones)}
)
'''
    PCB_FILE.write_text(pcb, encoding="utf-8")
    print(f"Wrote {PCB_FILE} ({len(fp_blocks)} footprints, {len(coil_items)} coil items, {len(zones)} zones)")


if __name__ == "__main__":
    build_pcb()
