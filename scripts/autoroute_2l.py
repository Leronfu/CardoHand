#!/usr/bin/env python3
"""2-layer A* grid autorouter for CardoFlipMultiBoard.kicad_pcb (JLCPCB 2-layer rules).

Reads actual pads, nets, and keep-out zones directly from CardoFlipMultiBoard.kicad_pcb,
routes every non-GND net (plus GND pads onto a clean stitched network backed by F.Cu & B.Cu pours)
using 0.25 mm grid (0.40 mm power, 0.20 mm signals, 0.3/0.6 mm vias), avoids ALL coil/antenna/hole
keep-outs, writes routed segments & vias back into the PCB, and reports any unrouted connections.
"""

from __future__ import annotations

import heapq
import math
import re
import uuid
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PCB_FILE = ROOT / "CardoFlipMultiBoard.kicad_pcb"

BOARD_W = 78.0
BOARD_H = 49.0
GRID = 0.20  # mm (0.40 mm center-to-center with clr_r=1 -> 0.22 mm real clearance!)
NX = int(round(BOARD_W / GRID)) + 1
NY = int(round(BOARD_H / GRID)) + 1
VIA_DRILL = 0.3
VIA_SIZE = 0.6


def uid() -> str:
    return str(uuid.uuid4())


def parse_pcb_state(text: str):
    """Extract net_code->name, all pads (world pos, size, layers, net), and keepout polygons."""
    nets = {0: ""}
    for m in re.finditer(r'^\t\(net (\d+) "([^"]*)"\)', text, re.M):
        nets[int(m.group(1))] = m.group(2)

    pads = []  # dict: {ref, num, x, y, w, h, layers, net_code, net_name, is_pth}
    no_track_boxes = []  # (x0, y0, x1, y1, layers_set)
    no_via_boxes = []    # (x0, y0, x1, y1, layers_set)

    # Scan every (footprint ...) block
    pos = 0
    while True:
        idx = text.find("\t(footprint ", pos)
        if idx == -1:
            break
        depth = 0; j = idx; in_s = False; esc = False
        while j < len(text):
            c = text[j]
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
                        blk = text[idx:j + 1]
                        pos = j + 1
                        break
            j += 1
        else:
            break

        rm = re.search(r'\(property "Reference" "([^"]+)"', blk)
        ref = rm.group(1) if rm else "?"
        am = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', blk)
        fx, fy = float(am.group(1)), float(am.group(2))
        frot = float(am.group(3)) if am.group(3) else 0.0
        rad = math.radians(frot)
        ca, sa = math.cos(rad), math.sin(rad)

        # Pads inside footprint
        pp = 0
        while True:
            pi = blk.find('(pad "', pp)
            if pi == -1:
                break
            d2 = 0; k = pi; ins = False; e2 = False
            while k < len(blk):
                ch = blk[k]
                if ins:
                    if e2: e2 = False
                    elif ch == "\\": e2 = True
                    elif ch == '"': ins = False
                else:
                    if ch == '"': ins = True
                    elif ch == "(": d2 += 1
                    elif ch == ")":
                        d2 -= 1
                        if d2 == 0:
                            pb = blk[pi:k + 1]
                            pp = k + 1
                            break
                k += 1
            pm_num = re.match(r'\(pad "([^"]*)" (\S+)', pb)
            pnum, ptype = pm_num.group(1), pm_num.group(2)
            pam = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', pb)
            lx, ly = float(pam.group(1)), float(pam.group(2))
            pa = float(pam.group(3)) if pam.group(3) else 0.0
            wx = fx + lx * ca + ly * sa
            wy = fy - lx * sa + ly * ca
            sm = re.search(r'\(size\s+([-\d.]+)\s+([-\d.]+)\)', pb)
            pw, ph = float(sm.group(1)), float(sm.group(2))
            if abs((pa % 180) - 90) < 1.0:
                pw, ph = ph, pw
            nm = re.search(r'\(net (\d+) "([^"]*)"\)', pb)
            nc = int(nm.group(1)) if nm else 0
            nn = nm.group(2) if nm else ""
            if nn.startswith("unconnected-"):
                nc = 0
            lm = re.search(r'\(layers ([^\)]+)\)', pb)
            lstr = lm.group(1) if lm else ""
            if '"*.Cu"' in lstr:
                ls = {0, 1}
            else:
                ls = set()
                if '"F.Cu"' in lstr: ls.add(0)
                if '"B.Cu"' in lstr: ls.add(1)
            pads.append({
                "ref": ref, "num": pnum, "x": wx, "y": wy, "w": pw, "h": ph,
                "layers": ls, "net_code": nc, "net_name": nn,
                "is_pth": ptype in ("thru_hole", "np_thru_hole"),
            })

    # Scan ALL (zone ...) keepouts (both embedded in footprints and board-level)
    zp = 0
    while True:
        zi = text.find("(zone ", zp)
        if zi == -1:
            break
        d2 = 0; k = zi; ins = False; e2 = False
        while k < len(text):
            ch = text[k]
            if ins:
                if e2: e2 = False
                elif ch == "\\": e2 = True
                elif ch == '"': ins = False
            else:
                if ch == '"': ins = True
                elif ch == "(": d2 += 1
                elif ch == ")":
                    d2 -= 1
                    if d2 == 0:
                        zb = text[zi:k + 1]
                        zp = k + 1
                        break
            k += 1
        if "(keepout " not in zb:
            continue
        pts = [(float(a), float(b)) for a, b in re.findall(r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)', zb)]
        if not pts:
            continue
        x0 = min(p[0] for p in pts); x1 = max(p[0] for p in pts)
        y0 = min(p[1] for p in pts); y1 = max(p[1] for p in pts)
        lm = re.search(r'\(layers?\s+"([^"]+)"\)', zb)
        lval = lm.group(1) if lm else "F&B.Cu"
        ls = {0, 1} if ("&" in lval or "*" in lval) else ({0} if "F.Cu" in lval else {1})
        if "(tracks not_allowed)" in zb:
            no_track_boxes.append((x0, y0, x1, y1, ls))
        if "(vias not_allowed)" in zb:
            no_via_boxes.append((x0, y0, x1, y1, ls))

    # Also block the ENTIRE 36x30 mm coil copper region (centered at 30.05, 32.0) — no top notch!
    no_track_boxes.append((11.70, 16.65, 48.40, 47.35, {0, 1}))
    no_via_boxes.append((11.70, 16.65, 48.40, 47.35, {0, 1}))

    return nets, pads, no_track_boxes, no_via_boxes


def g_idx(x: float, y: float) -> tuple[int, int]:
    return max(0, min(NX - 1, int(round(x / GRID)))), max(0, min(NY - 1, int(round(y / GRID))))


def g_xy(ix: int, iy: int) -> tuple[float, float]:
    return ix * GRID, iy * GRID


def route_all():
    text = PCB_FILE.read_text(encoding="utf-8")
    # Remove previously generated autorouted segments/vias (marked by a comment block if re-run)
    marker = "\t; --- AUTOROUTED ---"
    if marker in text:
        end_m = "\t; --- END AUTOROUTED ---"
        i0 = text.find(marker)
        i1 = text.find(end_m) + len(end_m) + 1
        text = text[:i0] + text[i1:]

    nets, pads, no_track_boxes, no_via_boxes = parse_pcb_state(text)
    print(f"Router loaded {len(pads)} pads, {len(nets)-1} nets, {len(no_track_boxes)} track-KO, {len(no_via_boxes)} via-KO")

    # Occupancy grid: cell[layer][iy][ix] = net_code (-1 = blocked forever, 0 = free, >0 = net_code)
    occ = [[[0] * NX for _ in range(NY)] for _ in range(2)]
    via_blocked = [[False] * NX for _ in range(NY)]

    def mark_box(x0, y0, x1, y1, layers, val, pad_margin=0.0):
        ix0 = max(0, int(math.floor((x0 - pad_margin) / GRID)))
        ix1 = min(NX - 1, int(math.ceil((x1 + pad_margin) / GRID)))
        iy0 = max(0, int(math.floor((y0 - pad_margin) / GRID)))
        iy1 = min(NY - 1, int(math.ceil((y1 + pad_margin) / GRID)))
        for l in layers:
            for iy in range(iy0, iy1 + 1):
                row = occ[l][iy]
                for ix in range(ix0, ix1 + 1):
                    row[ix] = val

    def mark_via_box(x0, y0, x1, y1, margin=0.0):
        ix0 = max(0, int(math.floor((x0 - margin) / GRID)))
        ix1 = min(NX - 1, int(math.ceil((x1 + margin) / GRID)))
        iy0 = max(0, int(math.floor((y0 - margin) / GRID)))
        iy1 = min(NY - 1, int(math.ceil((y1 + margin) / GRID)))
        for iy in range(iy0, iy1 + 1):
            row = via_blocked[iy]
            for ix in range(ix0, ix1 + 1):
                row[ix] = True

    # Board edge margin (0.40 mm for signals, >= 0.60 mm for 0.40 mm power tracks!)
    edge_cells = 2  # 0.40 mm
    for l in (0, 1):
        for ix in range(NX):
            for iy in range(edge_cells):
                occ[l][iy][ix] = -1
                occ[l][NY - 1 - iy][ix] = -1
        for iy in range(NY):
            for ix in range(edge_cells):
                occ[l][iy][ix] = -1
                occ[l][iy][NX - 1 - ix] = -1
    for ix in range(NX):
        for iy in range(edge_cells + 1):
            via_blocked[iy][ix] = True
            via_blocked[NY - 1 - iy][ix] = True
    for iy in range(NY):
        for ix in range(edge_cells + 1):
            via_blocked[iy][ix] = True
            via_blocked[iy][NX - 1 - ix] = True

    # Rounded corners (keep extra 1.5 mm clear of outer corner arcs? exact distance!)
    for iy in range(NY):
        y = iy * GRID
        for ix in range(NX):
            x = ix * GRID
            in_corner = False
            if x < 2.0 and y < 2.0 and math.hypot(2.0 - x, 2.0 - y) > 1.5:
                in_corner = True
            elif x > 76.0 and y < 2.0 and math.hypot(x - 76.0, 2.0 - y) > 1.5:
                in_corner = True
            elif x < 3.0 and y > 46.0 and math.hypot(3.0 - x, y - 46.0) > 2.5:
                in_corner = True
            elif x > 75.0 and y > 46.0 and math.hypot(x - 75.0, y - 46.0) > 2.5:
                in_corner = True
            if in_corner:
                occ[0][iy][ix] = -1
                occ[1][iy][ix] = -1
                via_blocked[iy][ix] = True

    # Apply keep-outs
    for (x0, y0, x1, y1, ls) in no_track_boxes:
        mark_box(x0, y0, x1, y1, ls, -1, pad_margin=0.05)
    for (x0, y0, x1, y1, ls) in no_via_boxes:
        mark_via_box(x0, y0, x1, y1, margin=0.25)

    # Mark NPTH holes & unnetted pads as blocked
    for p in pads:
        if p["net_code"] == 0:
            mark_box(p["x"] - p["w"]/2, p["y"] - p["h"]/2, p["x"] + p["w"]/2, p["y"] + p["h"]/2, p["layers"], -1, pad_margin=0.35)
            if p["is_pth"]:
                mark_via_box(p["x"] - p["w"]/2, p["y"] - p["h"]/2, p["x"] + p["w"]/2, p["y"] + p["h"]/2, margin=0.45)

    # Pad occupancy (exact net_code so same net can enter, other nets stay clear!)
    pad_clearance = 0.28  # track half-width (~0.10) + clearance (0.16)
    for p in pads:
        if p["net_code"] > 0:
            mark_box(p["x"] - p["w"]/2, p["y"] - p["h"]/2, p["x"] + p["w"]/2, p["y"] + p["h"]/2, p["layers"], p["net_code"], pad_margin=0.0)

    # Helper: check if cell is legal for routing `net_code` with track clearance `r_cells`
    # Track & via occupancy grids (separate exact center vs halo clearance!)
    # routed_grid[l][iy][ix] stores net_code that owns this cell's halo (-2 if owned by >=2 nets? never happens!)
    routed_grid = [[[0] * NX for _ in range(NY)] for _ in range(2)]
    routed_via_grid = [[0] * NX for _ in range(NY)]  # net_code of any via within 0.60 mm
    routed_vias = []  # (ix, iy, net_code)
    # Build pad clearance lookup (fast integer grid storing net_code if sole owner, -2 if conflict)
    owner = [[[0] * NX for _ in range(NY)] for _ in range(2)]
    def claim_pad(p, margin=0.25):
        if p["net_code"] == 0:
            return
        ix0 = max(0, int(math.floor((p["x"] - p["w"]/2 - margin) / GRID)))
        ix1 = min(NX - 1, int(math.ceil((p["x"] + p["w"]/2 + margin) / GRID)))
        iy0 = max(0, int(math.floor((p["y"] - p["h"]/2 - margin) / GRID)))
        iy1 = min(NY - 1, int(math.ceil((p["y"] + p["h"]/2 + margin) / GRID)))
        nc = p["net_code"]
        for l in p["layers"]:
            for iy in range(iy0, iy1 + 1):
                for ix in range(ix0, ix1 + 1):
                    cur = owner[l][iy][ix]
                    if cur == 0 or cur == nc:
                        owner[l][iy][ix] = nc
                    else:
                        owner[l][iy][ix] = -2  # multi-pad tight clearance zone

    for p in pads:
        if p["net_code"] > 0:
            claim_pad(p, margin=0.26)

    # Group pads by net
    net_pads = defaultdict(list)
    for p in pads:
        if p["net_code"] > 0:
            net_pads[p["net_code"]].append(p)

    # Routing order: tight analog/coil first, then wide power nets before long digital nets?
    # Keep short critical nets + U2/U3 vertical SPI + I2C + PWM clean; GND stitched last!
    priority = [
        "COIL_1", "TANK_NODE", "DRV_OUT", "DRV_PRE", "Q1_G", "Q4_G",
        "EMU_D", "EMU_R", "DET_IN", "ENV_RAW", "ENV_CLAMP",
        "AMP_HP", "AMP_INN", "AMP_OUT", "CMP_INP", "VREF", "VREF_BUF",
        "NRF_MISO", "NRF_SCK", "NRF_MOSI", "NRF_CE", "NRF_CSN",
        "GROVE_SDA", "GROVE_SCL",
        "RFID_DEMOD_RX", "RFID_125K_PWM", "RFID_EMU_MOD",
        "LED_PWR_A",
        "GROVE_5V", "+5V_SYS", "+3V3_AUX", "ESP32_5V",
        "GND",
    ]
    name_to_code = {v.lstrip("/"): k for k, v in nets.items() if v and not v.startswith("unconnected-")}
    ordered_nets = [name_to_code[n] for n in priority if n in name_to_code]

    # Exact A* router: uses exact copper-to-copper radius checks against track_center grid!
    # Signal w=0.18 (r=0.09); Power w=0.40 (r=0.20); GND w=0.20 (r=0.10); Via d=0.60 (r=0.30); min_clr=0.15
    # Track-to-track centers (grid 0.20 mm):
    #   sig(0.09) + sig(0.09) + 0.15 = 0.33 mm -> min 2 cells (0.40 mm) -> mark Chebyshev <= 1!
    #   pwr(0.20) + sig(0.09) + 0.15 = 0.44 mm -> min sqrt(5)*0.20=0.447 mm (or 3 cells=0.60) -> check Chebyshev <= 1 when stepping pwr!
    #   via(0.30) + sig(0.09) + 0.15 = 0.54 mm -> min sqrt(8)*0.20=0.566 mm -> mark radius^2 <= 8!
    #   via(0.30) + pwr(0.20) + 0.15 = 0.65 mm -> min sqrt(11)*0.20=0.663 mm -> check radius^2 <= 10 for pwr!
    def can_step(l, ix, iy, nc, is_pwr=False):
        # Fallback: ONLY block bottom/top edge rows when using WIDE 0.40 mm power tracks!
        if is_pwr and (iy <= 2 or iy >= NY - 3):
            return False
        if occ[l][iy][ix] == -1:
            return False
        o = occ[l][iy][ix]
        if o != 0 and o != nc:
            return False
        ov = owner[l][iy][ix]
        if ov != 0 and ov != nc:
            return False
        rg = routed_grid[l][iy][ix]
        if rg != 0 and rg != nc:
            return False
        vg = routed_via_grid[iy][ix]
        if vg != 0 and vg != nc:
            return False
        # Extra clearance ring when routing WIDE 0.40 mm power tracks (r^2 <= 5 -> 0.447 mm min!)
        if is_pwr:
            for dy in range(-2, 3):
                yy = iy + dy
                if not (0 <= yy < NY): continue
                for dx in range(-2, 3):
                    if dx == 0 and dy == 0: continue
                    if dx * dx + dy * dy > 5: continue
                    xx = ix + dx
                    if not (0 <= xx < NX): continue
                    ro = occ[l][yy][xx]
                    if ro != 0 and ro != nc:
                        return False
                    rr = routed_grid[l][yy][xx]
                    if rr != 0 and rr != nc:
                        return False
                    rv = routed_via_grid[yy][xx]
                    if rv != 0 and rv != nc:
                        return False
        return True

    def can_via(ix, iy, nc):
        if via_blocked[iy][ix]:
            return False
        for l in (0, 1):
            if not can_step(l, ix, iy, nc):
                return False
        # check spacing against already-placed vias (no co-located same-net vias; >= 0.85 mm diff-net!)
        for (vx, vy, vnc) in routed_vias:
            d2 = (vx - ix) ** 2 + (vy - iy) ** 2
            if vnc == nc and d2 < 20:
                return False
            if vnc != nc and d2 < 18:
                return False
        # check spacing against other-net pads & tracks (r^2 <= 8 -> 0.566 mm)
        for dy in range(-3, 4):
            yy = iy + dy
            if not (0 <= yy < NY): continue
            for dx in range(-3, 4):
                xx = ix + dx
                if not (0 <= xx < NX): continue
                if dx * dx + dy * dy <= 8:
                    for l in (0, 1):
                        o = occ[l][yy][xx]
                        if o != 0 and o != nc:
                            return False
                        rg = routed_grid[l][yy][xx]
                        if rg != 0 and rg != nc:
                            return False
        return True

    def astar(sources: list[tuple[int, int, int]], goal_cells: set[tuple[int, int, int]], nc: int, via_cost: float = 16.0, is_pwr: bool = False):
        gx_avg = sum(g[1] for g in goal_cells) / len(goal_cells)
        gy_avg = sum(g[2] for g in goal_cells) / len(goal_cells)

        pq = []
        g_score = {}
        parent = {}
        for s in sources:
            g_score[s] = 0.0
            h = abs(s[1] - gx_avg) + abs(s[2] - gy_avg)
            heapq.heappush(pq, (h, 0.0, s))

        expanded = 0
        max_exp = 450000
        while pq and expanded < max_exp:
            _, cost, cur = heapq.heappop(pq)
            if cur in goal_cells:
                path = [cur]
                while cur in parent:
                    cur = parent[cur]
                    path.append(cur)
                path.reverse()
                return path
            if cost > g_score.get(cur, 1e18):
                continue
            expanded += 1
            l, ix, iy = cur
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = ix + dx, iy + dy
                if not (0 <= nx < NX and 0 <= ny < NY):
                    continue
                nxt = (l, nx, ny)
                if nxt not in goal_cells and not can_step(l, nx, ny, nc, is_pwr):
                    continue
                step = 1.0
                if l == 0 and dx != 0: step += 0.08
                if l == 1 and dy != 0: step += 0.08
                ncost = cost + step
                if ncost < g_score.get(nxt, 1e18):
                    g_score[nxt] = ncost
                    parent[nxt] = cur
                    h = abs(nx - gx_avg) + abs(ny - gy_avg)
                    heapq.heappush(pq, (ncost + h, ncost, nxt))
            nl = 1 - l
            nxt = (nl, ix, iy)
            if can_via(ix, iy, nc):
                ncost = cost + via_cost
                if ncost < g_score.get(nxt, 1e18):
                    g_score[nxt] = ncost
                    parent[nxt] = cur
                    h = abs(ix - gx_avg) + abs(iy - gy_avg)
                    heapq.heappush(pq, (ncost + h, ncost, nxt))
        return None

    segments_out = []  # (layer, x1, y1, x2, y2, width, net_code)
    vias_out = []      # (x, y, net_code)
    failed = []

    def mark_path(path, nc, is_pwr=False):
        # Track center & Chebyshev clearance ring:
        #   Signal (0.18 mm): mark max(|dx|,|dy|) <= 1 (min 0.40 mm center spacing -> 0.22 mm gap!)
        #   Power  (0.40 mm): mark r^2 <= 5 (min 0.447 mm -> 0.16 mm gap vs sig, 0.20+ vs pwr!)
        for i, (l, ix, iy) in enumerate(path):
            if is_pwr:
                for dy in range(-2, 3):
                    yy = iy + dy
                    if not (0 <= yy < NY): continue
                    for dx in range(-2, 3):
                        xx = ix + dx
                        if not (0 <= xx < NX): continue
                        if dx * dx + dy * dy <= 5:
                            if routed_grid[l][yy][xx] == 0:
                                routed_grid[l][yy][xx] = nc
            else:
                for dy in (-1, 0, 1):
                    yy = iy + dy
                    if not (0 <= yy < NY): continue
                    for dx in (-1, 0, 1):
                        xx = ix + dx
                        if not (0 <= xx < NX): continue
                        if routed_grid[l][yy][xx] == 0:
                            routed_grid[l][yy][xx] = nc
            # Stamp via halo (r^2 <= 8 -> 0.566 mm on BOTH layers!)
            if i > 0 and path[i - 1][0] != l:
                routed_vias.append((ix, iy, nc))
                for dy in range(-3, 4):
                    yy = iy + dy
                    if not (0 <= yy < NY): continue
                    for dx in range(-3, 4):
                        xx = ix + dx
                        if not (0 <= xx < NX): continue
                        if dx * dx + dy * dy <= 8:
                            if routed_via_grid[yy][xx] == 0:
                                routed_via_grid[yy][xx] = nc

    def emit_compressed_path(path, w, nc):
        # Merge collinear grid steps into clean long KiCad segments
        i = 0
        while i < len(path) - 1:
            l1, x1, y1 = path[i]
            l2, x2, y2 = path[i + 1]
            if l1 != l2:
                vias_out.append((x1 * GRID, y1 * GRID, nc))
                i += 1
                continue
            dx, dy = x2 - x1, y2 - y1
            j = i + 1
            while j + 1 < len(path):
                la, xa, ya = path[j]
                lb, xb, yb = path[j + 1]
                if la == lb == l1 and (xb - xa) == dx and (yb - ya) == dy:
                    j += 1
                else:
                    break
            ex, ey = path[j][1], path[j][2]
            layer = "F.Cu" if l1 == 0 else "B.Cu"
            segments_out.append((layer, x1 * GRID, y1 * GRID, ex * GRID, ey * GRID, w, nc))
            i = j

    for nc in ordered_nets:
        nname = nets[nc].lstrip("/")
        plist = net_pads[nc]
        if len(plist) < 2:
            continue
        is_pwr = nname in ("GROVE_5V", "+5V_SYS", "ESP32_5V", "+3V3_AUX")
        tw = 0.40 if is_pwr else 0.18
        if nname == "GND":
            tw = 0.20

        # Nearest-neighbor MST (always route the closest unconnected pad to the already-routed tree!)
        def pad_cells(p):
            cs = set()
            ix, iy = g_idx(p["x"], p["y"])
            for l in p["layers"]:
                cs.add((l, ix, iy))
            return cs

        # Start MST from U1.5 (for +3V3_AUX) or largest-clearance pad — never from a boxed-in corner pad!
        if nname == "+3V3_AUX":
            plist = sorted(plist, key=lambda x: 0 if (x["ref"] == "U1" and x["num"] == "5") else 1)
        connected_cells = set(pad_cells(plist[0]))
        remaining = list(plist[1:])
        net_ok = True
        while remaining:
            # Pick remaining pad closest to ANY connected cell
            sample = list(connected_cells)
            if len(sample) > 400:
                sample = sample[::max(1, len(sample) // 200)]
            def min_d(p):
                px, py = p["x"] / GRID, p["y"] / GRID
                return min((s[1] - px) ** 2 + (s[2] - py) ** 2 for s in sample)
            remaining.sort(key=min_d)
            p = remaining.pop(0)
            target = pad_cells(p)
            if target & connected_cells:
                continue
            src_list = list(connected_cells)
            if len(src_list) > 250:
                tx, ty = p["x"] / GRID, p["y"] / GRID
                src_list.sort(key=lambda s: (s[1] - tx) ** 2 + (s[2] - ty) ** 2)
                src_list = src_list[:150]
            # Try exact requested width first, then neck down GND/power if pinched
            path = astar(src_list, target, nc, via_cost=12.0 if nname != "GND" else 5.0, is_pwr=is_pwr)
            if path is None and is_pwr:
                path = astar(src_list, target, nc, via_cost=10.0, is_pwr=False)
                if path is not None:
                    use_pwr_halo = False
                    use_tw = 0.20
                else:
                    use_pwr_halo = is_pwr
                    use_tw = tw
            else:
                use_pwr_halo = is_pwr
                use_tw = tw
            if path is None:
                failed.append((nname, p["ref"], p["num"], round(p["x"], 2), round(p["y"], 2)))
                net_ok = False
                continue
            sl, six, siy = path[0]
            tl, tix, tiy = path[-1]
            mark_path(path, nc, is_pwr=use_pwr_halo)
            emit_compressed_path(path, use_tw, nc)
            for (gl, gix, giy), ppad in [((tl, tix, tiy), p)]:
                if math.hypot(ppad["x"] - gix * GRID, ppad["y"] - giy * GRID) > 0.005:
                    segments_out.append(("F.Cu" if gl == 0 else "B.Cu", gix * GRID, giy * GRID, ppad["x"], ppad["y"], use_tw, nc))
            for cp in plist:
                if cp is p: continue
                cl, cix, ciy = next(iter(pad_cells(cp)))
                if (cl, cix, ciy) == (sl, six, siy) and math.hypot(cp["x"] - six * GRID, cp["y"] - siy * GRID) > 0.005:
                    segments_out.append(("F.Cu" if cl == 0 else "B.Cu", cp["x"], cp["y"], six * GRID, siy * GRID, use_tw, nc))
                    break
            for node in path:
                connected_cells.add(node)
        status = "OK" if net_ok else "PARTIAL"
        if nname in ("COIL_1", "TANK_NODE", "+3V3_AUX", "GND", "GROVE_SDA", "GROVE_SCL", "NRF_SCK", "RFID_125K_PWM") or not net_ok:
            print(f"  Net {nname:16s} ({len(plist):2d} pads): {status}")

    print(f"\nRouted {len(segments_out)} segments, {len(vias_out)} vias. Failed connections: {len(failed)}")
    for f in failed:
        print("  FAIL:", f)

    # Emit routed tracks/vias before closing ')' of PCB (no ';' comments — KiCad s-exp forbids them!)
    lines = []
    for (layer, x1, y1, x2, y2, w, nc) in segments_out:
        if math.hypot(x2 - x1, y2 - y1) < 0.005:
            continue
        lines.append(
            f'\t(segment (start {x1:.4f} {y1:.4f}) (end {x2:.4f} {y2:.4f}) '
            f'(width {w}) (layer "{layer}") (net {nc}) (uuid "{uid()}"))'
        )
    for (vx, vy, nc) in vias_out:
        lines.append(
            f'\t(via (at {vx:.4f} {vy:.4f}) (size {VIA_SIZE}) (drill {VIA_DRILL}) '
            f'(layers "F.Cu" "B.Cu") (net {nc}) (uuid "{uid()}"))'
        )

    last_paren = text.rfind(")")
    new_text = text[:last_paren] + "\n".join(lines) + "\n)\n"
    PCB_FILE.write_text(new_text, encoding="utf-8")
    print(f"Saved routed PCB to {PCB_FILE}")


if __name__ == "__main__":
    route_all()
