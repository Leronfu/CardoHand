#!/usr/bin/env python3
"""Generate detailed VRML 2.0 (.wrl) and STL 3D models for custom modules.

Outputs inside ../3d_models/:
  - ESP32-C3_SuperMini.wrl  & .stl  (18.0 x 22.52 mm, flat SMD mount on F.Cu)
  - NRF24L01Plus_2x4.wrl    & .stl  (28.5 x 15.2 mm, 2x4 PTH header mounted flush)

Units in KiCad VRML (.wrl): 1 VRML unit = 0.1 inch = 2.54 mm!
Units in STL (.stl): 1 unit = 1 mm!
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "3d_models"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MM_TO_VRML = 1.0 / 2.54  # KiCad VRML standard scale: 1 unit = 2.54 mm


class WrlBuilder:
    def __init__(self, name: str):
        self.name = name
        self.nodes: list[str] = []
        self.stl_tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []

    def add_box(self, cx, cy, cz, sx, sy, sz, rgb, spec=(0.2, 0.2, 0.2), shine=0.3, stl=True):
        """Add axis-aligned box centered at (cx, cy, cz) with size (sx, sy, sz) in mm.
        Note: KiCad footprint +Y is down, VRML +Y is up -> negate cy!
        """
        vx, vy, vz = cx * MM_TO_VRML, -cy * MM_TO_VRML, cz * MM_TO_VRML
        vsx, vsy, vsz = sx * MM_TO_VRML, sy * MM_TO_VRML, sz * MM_TO_VRML
        r, g, b = rgb
        sr, sg, sb = spec
        self.nodes.append(f"""Transform {{
  translation {vx:.5f} {vy:.5f} {vz:.5f}
  children [
    Shape {{
      appearance Appearance {{
        material Material {{
          diffuseColor {r:.3f} {g:.3f} {b:.3f}
          specularColor {sr:.3f} {sg:.3f} {sb:.3f}
          shininess {shine:.2f}
        }}
      }}
      geometry Box {{ size {vsx:.5f} {vsy:.5f} {vsz:.5f} }}
    }}
  ]
}}""")
        if stl:
            x0, x1 = cx - sx / 2, cx + sx / 2
            y0, y1 = cy - sy / 2, cy + sy / 2
            z0, z1 = cz - sz / 2, cz + sz / 2
            v = [
                (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
            ]
            faces = [
                (0, 2, 1), (0, 3, 2),  # bottom
                (4, 5, 6), (4, 6, 7),  # top
                (0, 1, 5), (0, 5, 4),  # -y
                (2, 3, 7), (2, 7, 6),  # +y
                (0, 4, 7), (0, 7, 3),  # -x
                (1, 2, 6), (1, 6, 5),  # +x
            ]
            for a, b_i, c in faces:
                self.stl_tris.append((v[a], v[b_i], v[c]))

    def write(self):
        wrl_path = OUT_DIR / f"{self.name}.wrl"
        wrl_text = "#VRML V2.0 utf8\n" + "\n".join(self.nodes) + "\n"
        wrl_path.write_text(wrl_text, encoding="utf-8")

        stl_path = OUT_DIR / f"{self.name}.stl"
        lines = [f"solid {self.name}"]
        for a, b, c in self.stl_tris:
            # normal
            ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
            lines.append(f"  facet normal {nx/ln:.5f} {ny/ln:.5f} {nz/ln:.5f}")
            lines.append("    outer loop")
            for p in (a, b, c):
                lines.append(f"      vertex {p[0]:.4f} {p[1]:.4f} {p[2]:.4f}")
            lines.append("    endloop")
            lines.append("  endfacet")
        lines.append(f"endsolid {self.name}")
        stl_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {wrl_path.name} & {stl_path.name} ({len(self.nodes)} VRML primitives)")


def build_esp32_c3_supermini():
    m = WrlBuilder("ESP32-C3_SuperMini")
    # Colors
    pcb_dark = (0.08, 0.10, 0.13)
    ic_black = (0.09, 0.09, 0.10)
    silver = (0.78, 0.80, 0.83)
    gold = (0.85, 0.68, 0.22)
    ant_red = (0.72, 0.14, 0.12)
    cavity = (0.03, 0.03, 0.04)
    white = (0.88, 0.88, 0.86)
    blue = (0.15, 0.45, 0.95)
    cap_tan = (0.68, 0.52, 0.32)

    # Module PCB: 18.0 x 22.52 x 1.0 mm (sits flat at z = 0..1.0)
    m.add_box(0, 0, 0.50, 18.0, 22.52, 1.00, pcb_dark, spec=(0.2, 0.25, 0.25), shine=0.35)

    # USB-C receptacle at top (-Y), overhanging ~1.4 mm past -11.26
    m.add_box(0, -8.90, 2.60, 8.94, 7.35, 3.20, silver, spec=(0.9, 0.9, 0.95), shine=0.85)
    m.add_box(0, -12.48, 2.60, 7.80, 0.25, 2.20, cavity, shine=0.05, stl=False)
    m.add_box(0, -11.80, 2.60, 6.20, 1.00, 0.50, ic_black, shine=0.2, stl=False)

    # ESP32-C3 QFN-32 IC (5.0 x 5.0 x 0.85 mm)
    m.add_box(0, 0.60, 1.425, 5.0, 5.0, 0.85, ic_black, spec=(0.15, 0.15, 0.15), shine=0.25)

    # 40 MHz Crystal can (3.2 x 2.5 x 0.7 mm)
    m.add_box(-3.80, 3.40, 1.35, 3.2, 2.5, 0.70, silver, spec=(0.85, 0.85, 0.88), shine=0.8)

    # Ceramic 2.4 GHz chip antenna at bottom (+Y)
    m.add_box(0, 9.60, 1.60, 5.2, 1.6, 1.20, ant_red, spec=(0.4, 0.3, 0.3), shine=0.4)
    m.add_box(-2.70, 9.60, 1.60, 0.4, 1.6, 1.20, silver, shine=0.8, stl=False)
    m.add_box(2.70, 9.60, 1.60, 0.4, 1.6, 1.20, silver, shine=0.8, stl=False)

    # BOOT (right) & RST (left) tactile micro-buttons
    for bx in (-4.80, 4.80):
        m.add_box(bx, -5.20, 1.45, 3.0, 2.0, 0.90, silver, spec=(0.85, 0.85, 0.88), shine=0.75)
        m.add_box(bx, -5.20, 2.05, 1.6, 1.0, 0.45, white, shine=0.3)

    # Onboard LDO SOT-23-5 + status LED + SMD passives
    m.add_box(4.60, -1.00, 1.50, 2.9, 1.6, 1.00, ic_black, shine=0.2)
    m.add_box(-4.60, -1.50, 1.30, 1.6, 0.8, 0.60, blue, shine=0.6)
    for cx, cy in [(-2.2, 5.6), (0.0, 5.6), (2.2, 5.6), (4.2, 3.8), (-4.2, 0.8)]:
        m.add_box(cx, cy, 1.30, 1.2, 0.7, 0.60, cap_tan, shine=0.2, stl=False)

    # 16 gold-plated edge half-pads matching 15.24 mm spacing, 2.54 mm pitch
    y_top = -8.89
    for i in range(8):
        py = y_top + i * 2.54
        m.add_box(-8.12, py, 0.50, 1.9, 1.2, 1.04, gold, spec=(0.9, 0.75, 0.3), shine=0.8, stl=False)
        m.add_box(8.12, py, 0.50, 1.9, 1.2, 1.04, gold, spec=(0.9, 0.75, 0.3), shine=0.8, stl=False)

    m.write()


def build_nrf24l01_plus():
    m = WrlBuilder("NRF24L01Plus_2x4")
    pcb_black = (0.07, 0.08, 0.09)
    ic_black = (0.09, 0.09, 0.10)
    silver = (0.80, 0.82, 0.85)
    gold = (0.86, 0.70, 0.24)
    ant_gold = (0.82, 0.65, 0.20)
    cap_tan = (0.68, 0.52, 0.32)

    # Module PCB raised on 2.5 mm pin header spacer (z = 2.5 .. 4.1 mm)
    z_bot = 2.50
    t_pcb = 1.60
    z_top = z_bot + t_pcb
    m.add_box(0, 0, z_bot + t_pcb / 2.0, 28.5, 15.2, t_pcb, pcb_black, spec=(0.2, 0.2, 0.2), shine=0.35)

    # 2x4 black plastic pin-header shroud under PCB (left end x = -12.45 / -9.91)
    m.add_box(-11.18, 0, z_bot / 2.0, 5.08, 10.16, z_bot, ic_black, shine=0.2)
    # 8 gold square pins extending from top of module PCB down flush into PTH holes
    for x in (-12.45, -9.91):
        for y in (-3.81, -1.27, 1.27, 3.81):
            m.add_box(x, y, 2.00, 0.64, 0.64, 6.20, gold, spec=(0.95, 0.8, 0.35), shine=0.9, stl=False)

    # nRF24L01+ QFN-20 IC (4.0 x 4.0 x 0.85 mm)
    m.add_box(-2.80, 1.50, z_top + 0.425, 4.0, 4.0, 0.85, ic_black, shine=0.25)

    # 16 MHz metal crystal can (10.0 x 3.8 x 3.0 mm)
    m.add_box(-2.60, -3.60, z_top + 1.50, 9.8, 3.8, 3.00, silver, spec=(0.9, 0.9, 0.94), shine=0.88)

    # SMD passives
    for cx, cy in [(1.2, 1.0), (1.2, 3.2), (2.8, 2.0), (-6.2, 1.5), (-6.2, -1.5), (0.8, -0.5)]:
        m.add_box(cx, cy, z_top + 0.32, 1.2, 0.7, 0.64, cap_tan, shine=0.2, stl=False)

    # PCB meander 2.4 GHz copper/gold antenna trace at right end (+X: 5.5 .. 13.6 mm)
    bars = [
        (6.2, 0.0, 0.7, 12.6),
        (7.7, -5.9, 3.7, 0.7),
        (9.2, 0.0, 0.7, 12.6),
        (10.7, 5.9, 3.7, 0.7),
        (12.2, 0.0, 0.7, 12.6),
    ]
    for bx, by, bsx, bsy in bars:
        m.add_box(bx, by, z_top + 0.03, bsx, bsy, 0.06, ant_gold, spec=(0.9, 0.75, 0.3), shine=0.85, stl=False)

    m.write()


if __name__ == "__main__":
    build_esp32_c3_supermini()
    build_nrf24l01_plus()
