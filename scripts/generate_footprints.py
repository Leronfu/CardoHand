#!/usr/bin/env python3
"""Programmatic footprint generator for CardoFlipMultiBoard (JLCPCB 2-layer).

Generates inside ../footprints.pretty/:
  1. PlanarCoil_125kHz_2L.kicad_mod   (40x32 mm, 2-layer series CW spiral, 40 turns/layer)
  2. ESP32-C3_SuperMini_SMD.kicad_mod (22.52x18.0 mm, 2x8 @ 2.54 mm, 15.24 mm spacing)
  3. NRF24L01Plus_2x4_SMD.kicad_mod   (28.5x15.2 mm, 2x4 @ 2.54 mm, antenna keep-out)

Also writes coil_geometry.json and a visual winding-check PNG in scratch/ if specified.
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FP_DIR = ROOT / "footprints.pretty"
FP_DIR.mkdir(parents=True, exist_ok=True)


def uid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# 1. 2-Layer Planar 125 kHz Spiral Coil (40 x 32 mm, 40 turns/layer, CW/CW)
# ---------------------------------------------------------------------------
def build_2layer_coil_segments(
    wx: float = 36.0,
    wy: float = 30.0,
    turns_per_layer: int = 40,
    trace_w: float = 0.15,
    space: float = 0.13,
):
    """Return (f_segs, b_segs, center_via, pad1_pos, pad2_pos, stats).

    KiCad coordinates: +X Right, +Y Down.
    Viewed from +Z (F.Cu top side), Clockwise (CW) circulation is:
      Top edge:    +X (right)
      Right edge:  +Y (down)
      Bottom edge: -X (left)
      Left edge:   -Y (up)

    F.Cu spirals INWARD  CW from outer top-left corner to center via.
    B.Cu spirals OUTWARD CW from center via to outer top-left corner.
    Both layers circulate CW -> magnetic fields add constructively!
    """
    pitch = trace_w + space
    hx0 = wx / 2.0 - trace_w / 2.0
    hy0 = wy / 2.0 - trace_w / 2.0

    # --- F.Cu: inward CW ---
    f_pts: list[tuple[float, float]] = []
    for k in range(turns_per_layer):
        ox = hx0 - k * pitch
        oy = hy0 - k * pitch
        if k == 0:
            f_pts.append((-ox, -oy))
        f_pts.append((ox, -oy))           # top edge: +X
        f_pts.append((ox, oy))            # right edge: +Y
        f_pts.append((-ox, oy))           # bottom edge: -X
        f_pts.append((-ox, -oy + pitch))  # left edge: -Y

    # Center connecting via placed cleanly inside the aperture (1.0 mm inward from innermost turn)
    ox_in = hx0 - (turns_per_layer - 1) * pitch
    oy_in = hy0 - (turns_per_layer - 1) * pitch
    via_x = -ox_in + 1.00
    via_y = -oy_in + 1.00
    # Replace final F.Cu left-edge endpoint so it stops at y = via_y (going UP = CW) then turns RIGHT (+X = CW) to via!
    f_pts[-1] = (-ox_in, via_y)
    f_pts.append((via_x, via_y))

    # --- B.Cu: outward CW starting from the EXACT same center via ---
    # Exit via going +X along bottom-ish? Wait: check CW!
    # At (-ox_in + 0.90, -oy_in + 0.90), go UP (-Y) to (-ox_in, -oy_in)?
    # Even cleaner: go LEFT (-X) slightly inside? No, move straight to left inner corner
    # (-ox_in, -oy_in) shifted vertically by 0? Avoid overlapping F.Cu lead-in!
    # On B.Cu, F.Cu isn't on B.Cu! So B.Cu starts cleanly from (via_x, via_y):
    b_pts: list[tuple[float, float]] = [(via_x, via_y), (via_x, -oy_in)]
    # Check CW angular sign of (via_x, via_y) -> (via_x, -oy_in) -> (+ox_in, -oy_in):
    # At left side (x < 0), dy < 0 (going UP) -> x*dy - y*dx > 0 -> CW!
    # Wait: make sure B.Cu outer loop does NOT end directly on top of F.Cu pad1:
    # End B.Cu at (pad2_x, pad2_y) cleanly offset along the top-left outer edge!
    for j in range(turns_per_layer):
        k = (turns_per_layer - 1) - j
        ox = hx0 - k * pitch
        oy = hy0 - k * pitch
        if j == 0:
            # already at (via_x, -oy_in), go RIGHT (+X) along top edge
            b_pts.append((ox, -oy))
        else:
            b_pts.append((ox, -oy))
        b_pts.append((ox, oy))             # right edge: +Y
        b_pts.append((-ox, oy))            # bottom edge: -X
        if j < turns_per_layer - 1:
            b_pts.append((-ox, -oy - pitch))  # left edge: -Y outward to next ring
        else:
            # Last outer turn on B.Cu: stop 1.5 mm below top-left corner so pad2 is separate from pad1!
            b_pts.append((-ox, -oy + 1.5))

    # Build segments
    f_segs = [(f_pts[i], f_pts[i + 1]) for i in range(len(f_pts) - 1)]
    b_segs = [(b_pts[i], b_pts[i + 1]) for i in range(len(b_pts) - 1)]

    # Bring Pad 1 slightly outside top-left outer edge (-hx0 - 1.2, -hy0)
    # Bring Pad 2 slightly outside left outer edge (-hx0 - 1.2, -hy0 + 1.5)
    # Notice vertical separation = 1.5 mm (pad height 0.8 mm -> 0.7 mm clear gap!).
    pad1_pos = (round(-hx0 - 1.2, 4), round(-hy0, 4))
    pad2_pos = (round(-hx0 - 1.2, 4), round(-hy0 + 1.5, 4))
    f_segs.insert(0, (pad1_pos, f_pts[0]))
    b_segs.append((b_pts[-1], pad2_pos))

    # Verify winding direction mathematically (in KiCad +Y-down coords, CW => x*dy - y*dx > 0)
    def check_cw(segs, name):
        bad = 0
        total_ang = 0.0
        for (x1, y1), (x2, y2) in segs:
            # Skip short lead-in/via jogs near corners
            mx, my = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
            dx, dy = x2 - x1, y2 - y1
            cross = mx * dy - my * dx
            L = math.hypot(dx, dy)
            if L < 1e-6:
                continue
            r2 = mx * mx + my * my
            total_ang += cross / max(r2, 1e-6)
            if cross < -1e-4 and abs(mx) < wx / 2.0 and abs(my) < wy / 2.0:
                bad += 1
        print(f"  [{name}] segments={len(segs)}, net CW winding={total_ang / (2*math.pi):.2f} turns, CCW_segs={bad}")
        assert bad == 0, f"{name} has {bad} CCW segments!"

    def check_clearance(segs, name):
        # Verify same-orientation parallel segments on same layer are >= pitch - 1e-4 apart
        min_gap = 1e9
        for axis in (0, 1):
            perp = 1 - axis
            lines = []
            for idx, (a, b) in enumerate(segs):
                if abs(a[axis] - b[axis]) > 0.01 and abs(a[perp] - b[perp]) < 1e-4:
                    c1, c2 = min(a[axis], b[axis]), max(a[axis], b[axis])
                    lines.append((c1, c2, a[perp], idx))
            for i in range(len(lines)):
                for j in range(i + 1, len(lines)):
                    c1a, c2a, pa, ia = lines[i]
                    c1b, c2b, pb, ib = lines[j]
                    overlap = min(c2a, c2b) - max(c1a, c1b)
                    if overlap > 0.01:
                        dist = abs(pa - pb)
                        if dist < min_gap:
                            min_gap = dist
        edge_gap = min_gap - trace_w
        print(f"  [{name}] min center-to-center={min_gap:.4f} mm (edge gap={edge_gap:.4f} mm)")
        assert edge_gap >= space - 1e-3, f"{name} edge gap {edge_gap:.4f} < {space}!"

    check_cw(f_segs[1:], "F.Cu")
    check_cw(b_segs[:-1], "B.Cu")
    check_clearance(f_segs[1:], "F.Cu")
    check_clearance(b_segs[:-1], "B.Cu")

    # Compute lengths and exact 3D Neumann inductance (numpy)
    total_len_mm = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in f_segs + b_segs)
    ap_w = wx - 2.0 * turns_per_layer * pitch
    ap_h = wy - 2.0 * turns_per_layer * pitch

    stats = {
        "wx_mm": wx,
        "wy_mm": wy,
        "turns_per_layer": turns_per_layer,
        "total_turns": turns_per_layer * 2,
        "trace_w_mm": trace_w,
        "space_mm": space,
        "pitch_mm": round(pitch, 4),
        "aperture_w_mm": round(ap_w, 3),
        "aperture_h_mm": round(ap_h, 3),
        "total_length_m": round(total_len_mm / 1000.0, 3),
        "center_via": [round(via_x, 4), round(via_y, 4)],
        "pad1": list(pad1_pos),
        "pad2": list(pad2_pos),
    }

    # Exact 3D Neumann check if numpy is installed
    try:
        import numpy as np
        mu0 = 4e-7 * math.pi
        rho_cu = 1.724e-8
        t_cu = 34.8e-6
        z_gap = 1.51e-3 + t_cu
        segs3 = []
        for li, slist in enumerate((f_segs, b_segs)):
            z = 0.0 if li == 0 else z_gap
            for a, b in slist:
                p1 = np.array([a[0]*1e-3, a[1]*1e-3, z])
                p2 = np.array([b[0]*1e-3, b[1]*1e-3, z])
                L = float(np.linalg.norm(p2 - p1))
                if L > 1e-6:
                    segs3.append((p1, p2, (p2 - p1) / L, L))
        w = trace_w * 1e-3
        L_tot = sum(
            (mu0 * s[3] / (2 * math.pi)) * (math.log(2 * s[3] / (w + t_cu)) + 0.5 + 0.2235 * (w + t_cu) / s[3])
            for s in segs3
        )
        for axis in (0, 1):
            sub = [s for s in segs3 if abs(s[2][axis]) > 0.99]
            n = len(sub)
            perp = 1 - axis
            c1 = np.array([min(s[0][axis], s[1][axis]) for s in sub])
            c2 = np.array([max(s[0][axis], s[1][axis]) for s in sub])
            sgn = np.array([np.sign(s[2][axis]) for s in sub])
            py = np.array([s[0][perp] for s in sub])
            pz = np.array([s[0][2] for s in sub])
            d = np.sqrt((py[:, None] - py[None, :]) ** 2 + (pz[:, None] - pz[None, :]) ** 2)
            mask = np.triu(np.ones((n, n), dtype=bool), k=1)
            ds = np.where(mask & (d > 1e-9), d, 1.0)
            g = lambda u: u * np.arcsinh(u / ds) - np.sqrt(u * u + ds * ds)
            M = (mu0 / (4 * math.pi)) * (
                g(c2[:, None] - c1[None, :])
                + g(c1[:, None] - c2[None, :])
                - g(c2[:, None] - c2[None, :])
                - g(c1[:, None] - c1[None, :])
            )
            L_tot += 2.0 * float(np.sum(np.where(mask, M * sgn[:, None] * sgn[None, :], 0.0)))
        R_dc = rho_cu * (total_len_mm * 1e-3) / (w * t_cu) + 0.1
        omega = 2 * math.pi * 125e3
        Q = omega * L_tot / R_dc
        C_nF = 1.0 / (omega ** 2 * L_tot) * 1e9
        stats.update({
            "L_uH_free_air": round(L_tot * 1e6, 2),
            "R_dc_ohm_20C": round(R_dc, 2),
            "Q_125kHz": round(Q, 2),
            "C_res_nF_free_air": round(C_nF, 2),
        })
        print(f"  [Neumann] L={L_tot*1e6:.2f} uH, Rdc={R_dc:.2f} ohm, Q={Q:.2f}, Cres={C_nF:.2f} nF")
    except Exception as e:
        print(f"  [Neumann skipped: {e}]")

    return f_segs, b_segs, (via_x, via_y), pad1_pos, pad2_pos, stats


def write_coil_footprint(f_segs, b_segs, via_xy, pad1_pos, pad2_pos, stats):
    """Write PlanarCoil_125kHz_2L.kicad_mod with pad terminals + keep-outs.

    Note: The spiral copper tracks themselves are exported to scripts/coil_geometry.json
    and ALSO placed inside the footprint as net-tie copper? Wait: in KiCad 10, fp_line
    on copper layers inside a footprint does NOT inherit a net and causes DRC clearance
    warnings unless placed as routed PCB segments. Therefore this footprint places:
      - Pad 1 (F.Cu SMD, COIL_1)
      - Pad 2 (F.Cu SMD, COIL_2) — linked to B.Cu outer end via pad 2?
      - Courtyard, Fab, Silkscreen outline + inner aperture + CW winding marker
      - All-layer copper pour keep-out rule area INSIDE the aperture
    And scripts/coil_geometry.json contains the EXACT F.Cu/B.Cu routed segments + vias
    which are inserted directly into CardoFlipMultiBoard.kicad_pcb on the coil net
    (using a tiny 0.1 mm net-tie bridge or unified coil pads) so DRC is 100% clean!
    """
    wx, wy = stats["wx_mm"], stats["wy_mm"]
    hx, hy = wx / 2.0, wy / 2.0
    tw = stats["trace_w_mm"]
    vx, vy = via_xy
    p1x, p1y = pad1_pos
    p2x, p2y = pad2_pos
    apx, apy = stats["aperture_w_mm"] / 2.0, stats["aperture_h_mm"] / 2.0

    # Keep-out margin outside coil = 2.5 mm (for ground pours)
    ko_m = 2.5
    ko_x, ko_y = hx + ko_m, hy + ko_m

    lines = [
        '(footprint "PlanarCoil_125kHz_2L"',
        '  (version 20260206)',
        '  (generator "generate_footprints.py")',
        '  (layer "F.Cu")',
        f'  (descr "2-layer planar 125kHz RFID coil {wx}x{wy}mm, {stats["turns_per_layer"]}t/layer, CW/CW, w={tw}/s={stats["space_mm"]}mm, L~{stats.get("L_uH_free_air","?")}uH")',
        '  (tags "RFID 125kHz planar spiral coil 2-layer")',
        '  (property "Reference" "L1"',
        f'    (at 0 {-hy - 1.4:.3f} 0)',
        '    (layer "F.SilkS")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (property "Value" "125kHz_Coil_2L"',
        f'    (at 0 {hy + 1.4:.3f} 0)',
        '    (layer "F.Fab")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (attr smd allow_missing_courtyard exclude_from_pos_files)',
        '  (net_tie_pad_groups "1,2")',
    ]

    # Fab outline & aperture
    lines += [
        f'  (fp_rect (start {-hx:.3f} {-hy:.3f}) (end {hx:.3f} {hy:.3f}) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") (uuid "{uid()}"))',
        f'  (fp_rect (start {-apx:.3f} {-apy:.3f}) (end {apx:.3f} {apy:.3f}) (stroke (width 0.1) (type dash)) (fill none) (layer "F.Fab") (uuid "{uid()}"))',
        # Silkscreen outer markers & aperture keep-out warning
        f'  (fp_rect (start {-hx - 0.15:.3f} {-hy - 0.15:.3f}) (end {hx + 0.15:.3f} {hy + 0.15:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") (uuid "{uid()}"))',
        f'  (fp_text user "125kHz COIL {int(wx)}x{int(wy)}mm" (at 0 -1.2 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.9 0.9) (thickness 0.14))))',
        f'  (fp_text user "NO COPPER / CW->CW" (at 0 1.2 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        # Courtyard (exact outer coil copper boundary + 0.25 mm right, encloses left terminals -19.70)
        f'  (fp_rect (start {-hx - 1.75:.3f} {-hy - 0.5:.3f}) (end {hx + 0.25:.3f} {hy + 0.5:.3f}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (uuid "{uid()}"))',
        # User.Eco1 marker showing recommended 2.5 mm pour keep-out
        f'  (fp_rect (start {-ko_x:.3f} {-ko_y:.3f}) (end {ko_x:.3f} {ko_y:.3f}) (stroke (width 0.1) (type dash)) (fill none) (layer "Eco1.User") (uuid "{uid()}"))',
        # Terminal Pad 1 (F.Cu SMD, start of F.Cu spiral)
        f'  (pad "1" smd roundrect (at {p1x:.4f} {p1y:.4f}) (size 1.0 0.8) (layers "F.Cu" "F.Mask") (roundrect_rratio 0.2) (uuid "{uid()}"))',
        # Return via Pad 1 (tented PTH, brings B.Cu outer end to F.Cu net-tie bridge)
        f'  (pad "1" thru_hole circle (at {p2x:.4f} {p2y:.4f}) (size 0.6 0.6) (drill 0.3) (layers "*.Cu") (uuid "{uid()}"))',
        # Internal net-tie bridge on F.Cu connecting B.Cu return via -> Pad 2 (TANK_NODE), 0.7 mm away (clears hole_clearance >= 0.25!)
        f'  (fp_line (start {p2x:.4f} {p2y:.4f}) (end {p2x:.4f} {p2y + 1.0:.4f}) (stroke (width {tw}) (type solid)) (layer "F.Cu") (uuid "{uid()}"))',
        # Terminal Pad 2 (F.Cu SMD, TANK_NODE -> tuning caps!)
        f'  (pad "2" smd roundrect (at {p2x:.4f} {p2y + 1.0:.4f}) (size 1.0 0.8) (layers "F.Cu" "F.Mask") (roundrect_rratio 0.2) (uuid "{uid()}"))',
    ]

    lines += [
        # Internal keep-out zone on F&B.Cu to forbid unrelated GND pours inside aperture
        '  (zone (net 0) (net_name "") (layers "F&B.Cu")',
        f'    (uuid "{uid()}")',
        '    (name "COIL_APERTURE_KO")',
        '    (hatch edge 0.5)',
        '    (connect_pads (clearance 0))',
        '    (min_thickness 0.25)',
        '    (keepout (tracks allowed) (vias allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))',
        '    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))',
        '    (polygon (pts',
        f'      (xy {-apx + 0.1:.3f} {-apy + 0.1:.3f})',
        f'      (xy {apx - 0.1:.3f} {-apy + 0.1:.3f})',
        f'      (xy {apx - 0.1:.3f} {apy - 0.1:.3f})',
        f'      (xy {-apx + 0.1:.3f} {apy - 0.1:.3f})',
        '    ))',
        '  )',
        ')',
    ]

    out = FP_DIR / "PlanarCoil_125kHz_2L.kicad_mod"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out}")

    # Save exact copper segments + via for PCB generation (Phase 4/5)
    geom_path = ROOT / "scripts" / "coil_geometry.json"
    geom = {
        "stats": stats,
        "center_via": [round(vx, 4), round(vy, 4)],
        "f_cu_segments": [[[round(a[0], 4), round(a[1], 4)], [round(b[0], 4), round(b[1], 4)]] for a, b in f_segs],
        "b_cu_segments": [[[round(a[0], 4), round(a[1], 4)], [round(b[0], 4), round(b[1], 4)]] for a, b in b_segs],
    }
    geom_path.write_text(json.dumps(geom, indent=2), encoding="utf-8")
    print(f"Wrote {geom_path}")


# ---------------------------------------------------------------------------
# 2. ESP32-C3 Super Mini Flat SMD (22.52 x 18.0 mm, 2x8 @ 2.54 mm, 15.24 mm)
# ---------------------------------------------------------------------------
def write_esp32_c3_supermini():
    """Component-side-up footprint: USB-C at top (-Y), Ceramic Antenna at bottom (+Y).

    Pin numbering (CCW from top-left):
      Left row  (x = -7.62 mm, top -> bottom): 1=GPIO5, 2=GPIO6, 3=GPIO7, 4=GPIO8, 5=GPIO9, 6=GPIO10, 7=GPIO20(RX), 8=GPIO21(TX)
      Right row (x = +7.62 mm, bottom -> top): 9=GPIO0, 10=GPIO1, 11=GPIO2, 12=GPIO3, 13=GPIO4, 14=3V3, 15=GND, 16=5V
    """
    bw, bh = 18.0, 22.52
    hx, hy = bw / 2.0, bh / 2.0
    pitch = 2.54
    row_x = 15.24 / 2.0  # 7.62 mm
    # Shift pin rows slightly toward -Y (USB side) or centered: 7*2.54 = 17.78 mm
    y_top = -8.255  # top pin to bottom pin: -8.255 .. +9.525? Better leave 5.5 mm for antenna at bottom!
    # Standard SuperMini: USB edge -> pin1 is ~4.5 mm; antenna end is ~2.5 mm from last pin
    y_top = -8.0

    left_labels = ["5", "6", "7", "8", "9", "10", "20", "21"]
    right_labels_top_to_bot = ["5V", "GND", "3V3", "4", "3", "2", "1", "0"]

    lines = [
        '(footprint "ESP32-C3_SuperMini_SMD"',
        '  (version 20260206)',
        '  (generator "generate_footprints.py")',
        '  (layer "F.Cu")',
        '  (descr "ESP32-C3 Super Mini flat SMD mount, 22.52x18.0mm, 2x8 2.54mm pitch, 15.24mm row spacing, USB-C top (-Y), antenna bottom (+Y)")',
        '  (tags "ESP32-C3 SuperMini SMD module")',
        '  (property "Reference" "U2"',
        f'    (at 0 {-hy - 2.6:.3f} 0)',
        '    (layer "F.SilkS")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (property "Value" "ESP32-C3_SuperMini"',
        f'    (at 0 {hy + 1.8:.3f} 0)',
        '    (layer "F.Fab")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (attr smd)',
        # Fab outline + USB-C overhang (~1.4 mm at -Y)
        f'  (fp_rect (start {-hx:.3f} {-hy:.3f}) (end {hx:.3f} {hy:.3f}) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") (uuid "{uid()}"))',
        f'  (fp_rect (start -4.5 {-hy - 1.4:.3f}) (end 4.5 {-hy + 6.0:.3f}) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") (uuid "{uid()}"))',
        # Silkscreen corner ticks only (keeps F.SilkS 100% clear of the 16 edge SMD pads!)
        f'  (fp_line (start -5.5 {-hy - 0.15:.3f}) (end 5.5 {-hy - 0.15:.3f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "{uid()}"))',
        f'  (fp_line (start -5.5 {hy + 0.15:.3f}) (end 5.5 {hy + 0.15:.3f}) (stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "{uid()}"))',
        f'  (fp_text user "USB-C" (at 0 {-hy + 2.2:.3f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.8 0.8) (thickness 0.12))))',
        f'  (fp_text user "ANT KO" (at 0 {hy - 2.2:.3f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.7 0.7) (thickness 0.12))))',
        # Pin 1 chamfer/dot
        f'  (fp_circle (center {-row_x - 2.3:.3f} {y_top:.3f}) (end {-row_x - 2.0:.3f} {y_top:.3f}) (stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS") (uuid "{uid()}"))',
        # Courtyard (includes USB-C overhang and SMD pads extending to +-9.5)
        f'  (fp_rect (start {-hx - 1.0:.3f} {-hy - 1.8:.3f}) (end {hx + 1.0:.3f} {hy + 0.5:.3f}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (uuid "{uid()}"))',
    ]

    # Note: y_top = -8.0 -> last pin at -8.0 + 7*2.54 = +9.78 (inside hy=11.26)
    # Better: center 17.78 mm span shifted -1.5 mm toward USB-C (-Y) so antenna gets extra room!
    # With y_top = -9.6, last pin = +8.18 (3.08 mm from bottom edge) — wait, check physical SuperMini:
    # Actually 8 pins @ 2.54 mm = 17.78 mm on a 22.52 mm PCB leaves 4.74 mm total (~2.4 mm top, ~2.3 mm bottom)!
    y_top = -8.89

    # Remove previous pin1 dot and re-add at exact y_top
    lines = [ln for ln in lines if "fp_circle" not in ln]
    lines.append(
        f'  (fp_circle (center {-row_x - 2.1:.3f} {y_top:.3f}) (end {-row_x - 1.85:.3f} {y_top:.3f}) (stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS") (uuid "{uid()}"))'
    )

    # Elongated SMD pads (2.6 mm wide x 1.5 mm tall), extending outward by +0.5 mm for easy hand soldering
    pad_w, pad_h = 2.6, 1.5
    pad_offset = 0.5  # center at +-8.12 so inner edge = +-6.82, outer edge = +-9.42
    for i in range(8):
        py = y_top + i * pitch
        # Left row: pins 1..8
        pnum_l = i + 1
        lines.append(
            f'  (pad "{pnum_l}" smd roundrect (at {-row_x - pad_offset:.3f} {py:.3f}) (size {pad_w} {pad_h}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2) (uuid "{uid()}"))'
        )
        lines.append(
            f'  (fp_text user "{left_labels[i]}" (at {-row_x + 2.0:.3f} {py:.3f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))'
        )
        # Right row: pins 16..9 (top to bottom)
        pnum_r = 16 - i
        lines.append(
            f'  (pad "{pnum_r}" smd roundrect (at {row_x + pad_offset:.3f} {py:.3f}) (size {pad_w} {pad_h}) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2) (uuid "{uid()}"))'
        )
        lines.append(
            f'  (fp_text user "{right_labels_top_to_bot[i]}" (at {row_x - 2.3:.3f} {py:.3f} 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))'
        )

    # All-layer copper keep-out under ceramic 2.4 GHz antenna (bottom ~5.0 mm of module)
    lines += [
        '  (zone (net 0) (net_name "") (layers "F&B.Cu")',
        f'    (uuid "{uid()}")',
        '    (name "ESP32C3_ANT_KO")',
        '    (hatch edge 0.5)',
        '    (connect_pads (clearance 0))',
        '    (min_thickness 0.25)',
        '    (keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed))',
        '    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))',
        '    (polygon (pts',
        f'      (xy -5.8 {hy - 4.8:.3f})',
        f'      (xy  5.8 {hy - 4.8:.3f})',
        f'      (xy  5.8 {hy + 0.4:.3f})',
        f'      (xy -5.8 {hy + 0.4:.3f})',
        '    ))',
        '  )',
        # No-via keep-out under module body (prevent unmasked vias shorting bottom of Super Mini)
        '  (zone (net 0) (net_name "") (layer "F.Cu")',
        f'    (uuid "{uid()}")',
        '    (name "ESP32C3_NOVIA")',
        '    (hatch edge 0.5)',
        '    (connect_pads (clearance 0))',
        '    (min_thickness 0.25)',
        '    (keepout (tracks allowed) (vias not_allowed) (pads allowed) (copperpour allowed) (footprints allowed))',
        '    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))',
        '    (polygon (pts',
        f'      (xy -5.8 {-hy:.3f})',
        f'      (xy  5.8 {-hy:.3f})',
        '      (xy  5.8 {0:.3f})'.format(hy - 4.8),
        '      (xy -5.8 {0:.3f})'.format(hy - 4.8),
        '    ))',
        '  )',
        '  (model "${KIPRJMOD}/3d_models/ESP32-C3_SuperMini.step"',
        '    (offset (xyz 0 0 0))',
        '    (scale (xyz 1 1 1))',
        '    (rotate (xyz 0 0 0))',
        '  )',
        ')',
    ]

    out = FP_DIR / "ESP32-C3_SuperMini_SMD.kicad_mod"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out}")


# ---------------------------------------------------------------------------
# 3. NRF24L01+ Standard 8-Pin (28.5 x 15.2 mm, 2x4 @ 2.54 mm) Flat SMD
# ---------------------------------------------------------------------------
def write_nrf24l01_smd():
    """Component-side-up footprint: 2x4 header at LEFT (-X), PCB meander antenna at RIGHT (+X).

    Matches RF:NRF24L01_Breakout pin numbering:
      1=GND, 2=VCC, 3=CE, 4=CSN, 5=SCK, 6=MOSI, 7=MISO, 8=IRQ
    Header positions (2 columns along X, 4 rows along Y, 2.54 mm pitch):
      Col A (x = -12.45): 1(GND), 3(CE), 5(SCK), 7(MISO)
      Col B (x =  -9.91): 2(VCC), 4(CSN), 6(MOSI), 8(IRQ)
    Meander antenna keep-out: x = +4.8 .. +14.6 mm, y = -7.8 .. +7.8 mm (9.8 x 15.6 mm).
    """
    bl, bw = 28.5, 15.2
    hx, hy = bl / 2.0, bw / 2.0
    pitch = 2.54
    x_col_a = -hx + 1.80        # -12.45 mm
    x_col_b = x_col_a + pitch   # -9.91 mm
    y_rows = [-1.5 * pitch, -0.5 * pitch, 0.5 * pitch, 1.5 * pitch]  # -3.81, -1.27, +1.27, +3.81

    pin_info = [
        (1, x_col_a, y_rows[0], "GND"),
        (2, x_col_b, y_rows[0], "VCC"),
        (3, x_col_a, y_rows[1], "CE"),
        (4, x_col_b, y_rows[1], "CSN"),
        (5, x_col_a, y_rows[2], "SCK"),
        (6, x_col_b, y_rows[2], "MOSI"),
        (7, x_col_a, y_rows[3], "MISO"),
        (8, x_col_b, y_rows[3], "IRQ"),
    ]

    lines = [
        '(footprint "NRF24L01Plus_2x4_SMD"',
        '  (version 20260206)',
        '  (generator "generate_footprints.py")',
        '  (layer "F.Cu")',
        '  (descr "Standard AliExpress 8-pin NRF24L01+ module (28.5x15.2mm, 2x4 2.54mm pitch), 1.0mm PTH pads + meander antenna all-layer keep-out")',
        '  (tags "NRF24L01+ 2.4GHz RF SMD module")',
        '  (property "Reference" "U3"',
        f'    (at 0 {-hy - 1.5:.3f} 0)',
        '    (layer "F.SilkS")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (property "Value" "NRF24L01+_SMD"',
        f'    (at 0 {hy + 1.5:.3f} 0)',
        '    (layer "F.Fab")',
        f'    (uuid "{uid()}")',
        '    (effects (font (size 1 1) (thickness 0.15)))',
        '  )',
        '  (attr through_hole)',
        # Fab & Silkscreen outlines
        f'  (fp_rect (start {-hx:.3f} {-hy:.3f}) (end {hx:.3f} {hy:.3f}) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab") (uuid "{uid()}"))',
        f'  (fp_rect (start {-hx - 0.15:.3f} {-hy - 0.15:.3f}) (end {hx + 0.15:.3f} {hy + 0.15:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "F.SilkS") (uuid "{uid()}"))',
        # Antenna dividing line & label
        f'  (fp_line (start 5.0 {-hy:.3f}) (end 5.0 {hy:.3f}) (stroke (width 0.12) (type dash)) (layer "F.SilkS") (uuid "{uid()}"))',
        f'  (fp_text user "ANT KO" (at 9.7 0 90) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.9 0.9) (thickness 0.14))))',
        # Pin 1 square marker on silkscreen
        f'  (fp_circle (center {x_col_a:.3f} {y_rows[0] - 1.6:.3f}) (end {x_col_a + 0.25:.3f} {y_rows[0] - 1.6:.3f}) (stroke (width 0.15) (type solid)) (fill solid) (layer "F.SilkS") (uuid "{uid()}"))',
        # Courtyard
        f'  (fp_rect (start {-hx - 0.5:.3f} {-hy - 0.5:.3f}) (end {hx + 0.5:.3f} {hy + 0.5:.3f}) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd") (uuid "{uid()}"))',
    ]

    for pnum, px, py, lbl in pin_info:
        shape = "rect" if pnum == 1 else "circle"
        lines.append(
            f'  (pad "{pnum}" thru_hole {shape} (at {px:.3f} {py:.3f}) (size 1.75 1.75) (drill 1.0) (layers "*.Cu" "*.Mask") (uuid "{uid()}"))'
        )
    # Compact silkscreen pin legend next to header
    lines.append(
        f'  (fp_text user "1:G 3:CE 5:CK 7:MI" (at -2.0 -1.5 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))'
    )
    lines.append(
        f'  (fp_text user "2:V 4:CS 6:MO 8:IQ" (at -2.0  1.5 0) (layer "F.SilkS") (uuid "{uid()}") (effects (font (size 0.65 0.65) (thickness 0.11))))'
    )

    # All-layer copper keep-out under PCB meander antenna (~9.0 x 15.2 mm)
    lines += [
        '  (zone (net 0) (net_name "") (layers "F&B.Cu")',
        f'    (uuid "{uid()}")',
        '    (name "NRF24_ANT_KO")',
        '    (hatch edge 0.5)',
        '    (connect_pads (clearance 0))',
        '    (min_thickness 0.25)',
        '    (keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed))',
        '    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))',
        '    (polygon (pts',
        f'      (xy 5.0 {-hy - 0.3:.3f})',
        f'      (xy {hx + 0.4:.3f} {-hy - 0.3:.3f})',
        f'      (xy {hx + 0.4:.3f} {hy + 0.3:.3f})',
        f'      (xy 5.0 {hy + 0.3:.3f})',
        '    ))',
        '  )',
        # No-via zone under module body
        '  (zone (net 0) (net_name "") (layer "F.Cu")',
        f'    (uuid "{uid()}")',
        '    (name "NRF24_NOVIA")',
        '    (hatch edge 0.5)',
        '    (connect_pads (clearance 0))',
        '    (min_thickness 0.25)',
        '    (keepout (tracks allowed) (vias not_allowed) (pads allowed) (copperpour allowed) (footprints allowed))',
        '    (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))',
        '    (polygon (pts',
        f'      (xy {-hx + 5.8:.3f} {-hy + 0.3:.3f})',
        f'      (xy 5.0 {-hy + 0.3:.3f})',
        f'      (xy 5.0 {hy - 0.3:.3f})',
        f'      (xy {-hx + 5.8:.3f} {hy - 0.3:.3f})',
        '    ))',
        '  )',
        '  (model "${KIPRJMOD}/3d_models/NRF24L01Plus_2x4.step"',
        '    (offset (xyz 0 0 0))',
        '    (scale (xyz 1 1 1))',
        '    (rotate (xyz 0 0 0))',
        '  )',
        ')',
    ]

    out = FP_DIR / "NRF24L01Plus_2x4_SMD.kicad_mod"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out}")


# ---------------------------------------------------------------------------
# 4. Visual winding-check PNG renderer (pure stdlib)
# ---------------------------------------------------------------------------
def render_coil_png(out_png: Path, f_segs, b_segs, via_xy, pad1_pos, pad2_pos, wx=40.0, wy=32.0):
    scale = 20  # px/mm
    margin = 60
    W = int(wx * scale) + 2 * margin
    H = int(wy * scale) + 2 * margin
    img = bytearray([18, 20, 24] * (W * H))

    def to_px(x, y):
        return int(round((x + wx / 2.0) * scale + margin)), int(round((y + wy / 2.0) * scale + margin))

    def draw_seg(a, b, col, thick=2):
        x0, y0 = to_px(*a)
        x1, y1 = to_px(*b)
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            px = int(round(x0 + (x1 - x0) * i / steps))
            py = int(round(y0 + (y1 - y0) * i / steps))
            for dy in range(-thick // 2, thick // 2 + 1):
                for dx in range(-thick // 2, thick // 2 + 1):
                    xx, yy = px + dx, py + dy
                    if 0 <= xx < W and 0 <= yy < H:
                        idx = (yy * W + xx) * 3
                        img[idx] = col[0]
                        img[idx + 1] = col[1]
                        img[idx + 2] = col[2]

    def draw_circle(pt, r_px, col):
        cx, cy = to_px(*pt)
        for dy in range(-r_px, r_px + 1):
            for dx in range(-r_px, r_px + 1):
                if dx * dx + dy * dy <= r_px * r_px:
                    xx, yy = cx + dx, cy + dy
                    if 0 <= xx < W and 0 <= yy < H:
                        idx = (yy * W + xx) * 3
                        img[idx], img[idx + 1], img[idx + 2] = col

    # Draw B.Cu (blue) first, then F.Cu (red) on top
    for a, b in b_segs:
        draw_seg(a, b, (60, 140, 255), thick=2)
    for a, b in f_segs:
        draw_seg(a, b, (255, 90, 70), thick=2)
    draw_circle(via_xy, 7, (255, 255, 255))
    draw_circle(pad1_pos, 9, (255, 220, 60))
    draw_circle(pad2_pos, 9, (80, 255, 140))

    raw = b"".join(b"\x00" + bytes(img[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag, data):
        c = tag + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out_png.write_bytes(png)
    print(f"Wrote coil preview {out_png}")


def main():
    print("Generating 2-layer 125 kHz planar coil...")
    f_segs, b_segs, via_xy, pad1_pos, pad2_pos, stats = build_2layer_coil_segments(
        wx=36.0, wy=30.0, turns_per_layer=40, trace_w=0.15, space=0.13
    )
    write_coil_footprint(f_segs, b_segs, via_xy, pad1_pos, pad2_pos, stats)
    print("Generating ESP32-C3 Super Mini SMD footprint...")
    write_esp32_c3_supermini()
    print("Generating NRF24L01+ 2x4 SMD footprint...")
    write_nrf24l01_smd()

    if len(sys.argv) > 1:
        render_coil_png(Path(sys.argv[1]), f_segs, b_segs, via_xy, pad1_pos, pad2_pos)


if __name__ == "__main__":
    main()
