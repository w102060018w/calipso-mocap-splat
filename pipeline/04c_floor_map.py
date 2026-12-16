"""Local floor height of the splat scene around the character.

The Capitoline courtyard is not flat: the paving is dished towards the centre (drainage), so the
global RANSAC plane from 04a_analyze_splat.py is ~0 near the walls but up to 20 cm above the real
paving in the middle. This script prints a coarse height map (world Y-up, metres, using the CURRENT
splat transform in scene.json) and the median floor height under the character, i.e. the correction
to add to scene.json splat.position[1] so the paving under the dancer lands on y = 0.

    .venv/bin/python pipeline/04c_floor_map.py [--ply "../Capitoline Museum Courtyard/scene.ply"]
"""
import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def read_ply(path):
    types = {"float": "<f4", "double": "<f8", "uchar": "u1"}
    with open(path, "rb") as f:
        props, n = [], 0
        while True:
            line = f.readline().decode().strip()
            if line.startswith("element vertex"):
                n = int(line.split()[-1])
            elif line.startswith("property"):
                props.append((line.split()[-1], types[line.split()[1]]))
            elif line == "end_header":
                off = f.tell()
                break
    return np.memmap(path, dtype=np.dtype(props), mode="r", offset=off, shape=(n,))


ap = argparse.ArgumentParser()
ap.add_argument("--ply", default=str(ROOT.parent / "Capitoline Museum Courtyard" / "scene.ply"))
ap.add_argument("--radius", type=float, default=1.5)
args = ap.parse_args()

cfg = json.loads((ROOT / "web/public/assets/scene.json").read_text())
assert cfg["splat"]["rotation_euler_deg"] == [180, 0, 0], "script assumes a 180 deg X rotation"
ty = cfg["splat"]["position"][1]
cx, _, cz = cfg["character"]["position"]

v = read_ply(args.ply)
x = np.asarray(v["x"])
wy = -np.asarray(v["y"]) + ty          # rotate 180 about X: (x, y, z) -> (x, -y, -z)
wz = -np.asarray(v["z"])
op = 1 / (1 + np.exp(-np.asarray(v["opacity"])))
m = (op > 0.5) & (np.abs(wy) < 0.6)
x, wy, wz = x[m], wy[m], wz[m]

xs, zs = np.arange(-6, 9, 1.5), np.arange(-7, 6, 1.5)
print("floor height (cm, world Y) - rows: world z, cols: world x")
print("  z\\x " + " ".join(f"{a:5.1f}" for a in xs))
for zc in zs:
    row = []
    for xc in xs:
        s = (np.abs(x - xc) < 0.5) & (np.abs(wz - zc) < 0.5)
        row.append(f"{np.median(wy[s]) * 100:5.0f}" if s.sum() > 200 else "    .")
    print(f"{zc:5.1f} " + " ".join(row))

s = (np.abs(x - cx) < args.radius) & (np.abs(wz - cz) < args.radius)
h = float(np.median(wy[s]))
print(f"\nlocal floor under character ({cx}, {cz}), r={args.radius} m: {h:+.3f} m "
      f"(p10 {np.percentile(wy[s], 10):+.3f}, p90 {np.percentile(wy[s], 90):+.3f}, n={s.sum()})")
print(f"-> set scene.json splat.position[1] to {ty - h:.3f} to put it on y=0")
