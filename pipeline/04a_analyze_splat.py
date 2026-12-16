#!/usr/bin/env python3
"""
Step 04a — Analyse a 3DGS .ply scene (read-only) to find the floor plane and a
placement area for the mannequin.

- memory-maps the binary PLY (no full load of the 1+ GB file)
- samples splat centres (opaque ones only), fits the dominant horizontal plane with RANSAC
- writes preview images (top / side views) + a JSON with the plane and suggested transform

Usage:  python pipeline/04a_analyze_splat.py <scene.ply> [--out data/scene]
"""
import argparse
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]

PLY_TYPES = {"float": "<f4", "float32": "<f4", "double": "<f8", "uchar": "u1", "uint8": "u1",
             "int": "<i4", "uint": "<u4", "short": "<i2", "ushort": "<u2"}


def read_ply_memmap(path: Path):
    with open(path, "rb") as f:
        header, n, props = [], 0, []
        while True:
            line = f.readline().decode("ascii", "ignore").strip()
            header.append(line)
            if line.startswith("element vertex"):
                n = int(line.split()[-1])
            elif line.startswith("property"):
                _, t, name = line.split()
                props.append((name, PLY_TYPES[t]))
            elif line == "end_header":
                offset = f.tell()
                break
    dtype = np.dtype(props)
    return np.memmap(path, dtype=dtype, mode="r", offset=offset, shape=(n,)), [p[0] for p in props]


def ransac_plane(P, iters=2000, thresh=0.03, rng=None):
    rng = rng or np.random.default_rng(0)
    best, best_n = None, -1
    for _ in range(iters):
        a, b, c = P[rng.choice(len(P), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-9:
            continue
        n /= np.linalg.norm(n)
        d = -n @ a
        inl = np.abs(P @ n + d) < thresh
        if inl.sum() > best_n:
            best_n, best = inl.sum(), (n, d, inl)
    n, d, inl = best
    # refine with least squares (SVD) on inliers
    Q = P[inl]
    c = Q.mean(0)
    _, _, vt = np.linalg.svd(Q - c)
    n = vt[-1] / np.linalg.norm(vt[-1])
    d = -n @ c
    return n, d, int(inl.sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ply", type=Path)
    ap.add_argument("--out", type=Path, default=REPO / "data" / "scene")
    ap.add_argument("--sample", type=int, default=400_000)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    v, names = read_ply_memmap(args.ply)
    print(f"{len(v):,} splats, {len(names)} props")
    rng = np.random.default_rng(0)
    idx = np.sort(rng.choice(len(v), min(args.sample, len(v)), replace=False))
    s = v[idx]
    P = np.stack([s["x"], s["y"], s["z"]], 1).astype(np.float64)
    op = 1 / (1 + np.exp(-s["opacity"].astype(np.float64)))
    P = P[op > 0.5]
    lo, hi = np.percentile(P, 1, 0), np.percentile(P, 99, 0)
    print("bbox p1..p99:", lo.round(2), hi.round(2), "extent:", (hi - lo).round(2))
    core = P[np.all((P > lo) & (P < hi), 1)]

    # Candidate up axes: the floor is the largest plane whose normal is close to a principal axis
    n, d, ninl = ransac_plane(core, rng=rng)
    print(f"dominant plane n={n.round(4)} d={d:.3f} inliers={ninl}/{len(core)}")

    # Previews: project on the 3 axis planes
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(18, 6))
    for k, (i, j) in enumerate([(0, 2), (0, 1), (2, 1)]):
        ax[k].scatter(core[::4, i], core[::4, j], s=0.05, c="k", alpha=0.3)
        ax[k].set_xlabel("xyz"[i]); ax[k].set_ylabel("xyz"[j]); ax[k].set_aspect("equal")
    fig.tight_layout()
    fig.savefig(args.out / "scene_axes.png", dpi=80)

    # Height histogram along the plane normal
    h = core @ n + d
    fig2, a2 = plt.subplots(figsize=(8, 3))
    a2.hist(h, bins=300, range=(np.percentile(h, 0.5), np.percentile(h, 99.5)))
    a2.set_title("signed distance to dominant plane")
    fig2.savefig(args.out / "plane_hist.png", dpi=80)

    json.dump({"n_splats": int(len(v)), "properties": names,
               "bbox_p1": lo.tolist(), "bbox_p99": hi.tolist(),
               "plane_normal": n.tolist(), "plane_d": float(d), "plane_inliers": ninl},
              open(args.out / "scene_analysis.json", "w"), indent=2)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
