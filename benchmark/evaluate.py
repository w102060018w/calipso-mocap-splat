#!/usr/bin/env python3
"""
Benchmark: Pose2Sim (6-camera triangulation) vs Apple Vision (monocular 3D), plus the retargeted rig.

No marker ground truth is available for this markerless dataset, so we report
  * intrinsic quality metrics for every method:
      - bone-length coefficient of variation (CV, %)  -> "deformation" of the skeleton over time
      - jitter: mean joint acceleration (m/s^2), root-relative
      - detection rate (% frames with a valid pose)
      - throughput on this machine (frames/s)
  * agreement with the multi-view reference (Pose2Sim):
      - PA-MPJPE (mm): per-frame similarity Procrustes, root-relative (standard monocular metric)
      - R-MPJPE  (mm): per-frame rigid alignment only (rotation+translation) -> includes scale error

Usage:
  python benchmark/evaluate.py --trial Trial_1 \
      --ref data/P2S/Trial_1/pose-3d/Trial_1_0-249_filt_butterworth.trc \
      --vision data/bench/Trial_1/vision_cam_*.json \
      --rig data/retarget/qa_Trial_1_traj.npz \
      --p2s-log data/P2S/run_02c.log --out benchmark/results
"""
import argparse
import glob
import json
import re
from pathlib import Path

import numpy as np

JOINTS = ["LHip", "RHip", "LKnee", "RKnee", "LAnkle", "RAnkle",
          "LShoulder", "RShoulder", "LElbow", "RElbow", "LWrist", "RWrist"]
BONES = {"thigh": [("LHip", "LKnee"), ("RHip", "RKnee")], "shank": [("LKnee", "LAnkle"), ("RKnee", "RAnkle")],
         "upper arm": [("LShoulder", "LElbow"), ("RShoulder", "RElbow")],
         "forearm": [("LElbow", "LWrist"), ("RElbow", "RWrist")]}


# ----------------------------------------------------------------------------- loaders
def read_trc(path):
    lines = Path(path).read_text().splitlines()
    rate = float(dict(zip(lines[1].split("\t"), lines[2].split("\t"))).get("DataRate", 25))
    labels = [l for l in lines[3].split("\t")[2:] if l.strip()]
    rows = [[float(v) if v.strip() else np.nan for v in ln.split("\t")[2:2 + 3 * len(labels)]]
            for ln in lines[5:] if ln.strip()]
    A = np.array(rows).reshape(len(rows), len(labels), 3)
    return np.stack([A[:, labels.index(j)] for j in JOINTS], 1), rate


def vision_name_map(names):
    """Map Apple Vision joint raw names to our joint list by side/part tokens."""
    out = {}
    for j in JOINTS:
        side = "left" if j[0] == "L" else "right"
        part = j[1:].lower()
        for n in names:
            ln = n.lower()
            if side in ln and part in ln:
                out[j] = n
    return out


def read_vision(path, n_ref):
    d = json.loads(Path(path).read_text())
    frames = d["frames"]
    names = sorted({k for f in frames for k in f.get("joints", {})})
    m = vision_name_map(names)
    A = np.full((n_ref, len(JOINTS), 3), np.nan)
    for f in frames[:n_ref]:
        if "joints" in f:
            for k, j in enumerate(JOINTS):
                if j in m and m[j] in f["joints"]:
                    A[f["frame"], k] = f["joints"][m[j]]
    return A, d, m


# ----------------------------------------------------------------------------- metrics
def root_relative(A):
    pelvis = (A[:, JOINTS.index("LHip")] + A[:, JOINTS.index("RHip")]) / 2
    return A - pelvis[:, None]


def procrustes(X, Y, scale=True):
    """Align X to Y (k x 3). Returns aligned X."""
    mx, my = X.mean(0), Y.mean(0)
    X0, Y0 = X - mx, Y - my
    U, S, Vt = np.linalg.svd(X0.T @ Y0)
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    s = (S * np.diag(D)).sum() / (X0 ** 2).sum() if scale else 1.0
    return s * X0 @ R + my


def mpjpe(A, ref, scale):
    errs = []
    for a, r in zip(A, ref):
        ok = ~np.isnan(a).any(1) & ~np.isnan(r).any(1)
        if ok.sum() < 6:
            continue
        errs.append(np.linalg.norm(procrustes(a[ok], r[ok], scale) - r[ok], axis=1).mean())
    return 1000 * float(np.mean(errs)) if errs else np.nan


def bone_cv(A):
    out = {}
    for name, pairs in BONES.items():
        cvs = []
        for a, b in pairs:
            L = np.linalg.norm(A[:, JOINTS.index(a)] - A[:, JOINTS.index(b)], axis=1)
            L = L[~np.isnan(L)]
            if len(L) > 5:
                cvs.append(100 * L.std() / L.mean())
        out[name] = float(np.mean(cvs)) if cvs else np.nan
    out["mean"] = float(np.nanmean(list(out.values())))
    return out


def jitter(A, fps):
    R = root_relative(A)
    acc = np.diff(R, n=2, axis=0) * fps ** 2
    return float(np.nanmean(np.linalg.norm(acc, axis=2)))


def detection_rate(A):
    return 100 * float((~np.isnan(A).any(axis=(1, 2))).mean())


def pose2sim_fps(log_path, n_frames, n_cams=6):
    if not log_path or not Path(log_path).exists():
        return None
    txt = Path(log_path).read_text(errors="ignore")
    m = re.search(r"Pose estimation took (\d+)h(\d+)m(\d+)s", txt)
    if not m:
        return None
    sec = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    return {"seconds_2d": sec, "fps_per_camera": n_frames * n_cams / sec, "fps_multiview_frame": n_frames / sec}


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trial", default="Trial_1")
    ap.add_argument("--ref", required=True)
    ap.add_argument("--vision", nargs="*", default=[])
    ap.add_argument("--rig")
    ap.add_argument("--p2s-log")
    ap.add_argument("--out", default="benchmark/results")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    ref, fps = read_trc(a.ref)
    n = len(ref)
    refr = root_relative(ref)
    rows = []
    timing = pose2sim_fps(a.p2s_log, n)
    rows.append({"method": "Pose2Sim 6-cam (reference)", "detect_%": detection_rate(ref), "bone_cv_%": bone_cv(ref),
                 "jitter_m_s2": jitter(ref, fps), "pa_mpjpe_mm": 0.0, "r_mpjpe_mm": 0.0,
                 "fps": timing["fps_multiview_frame"] if timing else None})

    if a.rig:
        z = np.load(a.rig)
        R = np.stack([z[f"rig_{j}"] for j in JOINTS], 1)[:, :, [1, 2, 0]]  # Blender Z-up -> TRC Y-up
        R = R[:n]
        rows.append({"method": "Retargeted Y Bot (Blender)", "detect_%": detection_rate(R), "bone_cv_%": bone_cv(R),
                     "jitter_m_s2": jitter(R, fps), "pa_mpjpe_mm": mpjpe(root_relative(R), refr, True),
                     "r_mpjpe_mm": mpjpe(root_relative(R), refr, False), "fps": None})

    vis_all = []
    for vp in sorted(sum([glob.glob(p) for p in a.vision], [])):
        V, d, m = read_vision(vp, n)
        cam = re.search(r"cam_?(\d+)", Path(vp).stem)
        cam = cam[1] if cam else Path(vp).stem
        r = {"method": f"Apple Vision mono 3D (cam {cam})", "detect_%": detection_rate(V), "bone_cv_%": bone_cv(V),
             "jitter_m_s2": jitter(V, fps), "pa_mpjpe_mm": mpjpe(root_relative(V), refr, True),
             "r_mpjpe_mm": mpjpe(root_relative(V), refr, False), "fps": d.get("fps"),
             "joint_map": m}
        vis_all.append(r)
    vis_all.sort(key=lambda r: r["pa_mpjpe_mm"] if not np.isnan(r["pa_mpjpe_mm"]) else 1e9)
    rows += vis_all

    # ---------------- report
    json.dump({"trial": a.trial, "fps": fps, "n_frames": n, "pose2sim_timing": timing, "rows": rows},
              open(out / f"metrics_{a.trial}.json", "w"), indent=2, default=float)

    def f(x, p=1):
        return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{p}f}"

    md = [f"### {a.trial} — {n} frames @ {fps:.0f} fps\n",
          "| Method | Detected (%) | Bone-length CV (%) ↓ | Jitter (m/s²) ↓ | PA-MPJPE vs ref (mm) ↓ | R-MPJPE vs ref (mm) ↓ | Throughput (fps) |",
          "|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['method']} | {f(r['detect_%'], 0)} | {f(r['bone_cv_%']['mean'])} | {f(r['jitter_m_s2'])} | "
                  f"{f(r['pa_mpjpe_mm'], 0)} | {f(r['r_mpjpe_mm'], 0)} | {f(r['fps'])} |")
    md.append("\nBone-length CV per segment (%):\n")
    md.append("| Method | " + " | ".join(BONES) + " |")
    md.append("|---|" + "---|" * len(BONES))
    for r in rows:
        md.append(f"| {r['method']} | " + " | ".join(f(r["bone_cv_%"][b]) for b in BONES) + " |")
    (out / f"results_{a.trial}.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))

    # ---------------- figure
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(15, 4))
    labels = [r["method"].replace(" (reference)", "\n(reference)").replace(" mono 3D ", "\nmono 3D ") for r in rows]
    cols = ["#3b6fb6"] + (["#7a9a3a"] if a.rig else []) + ["#d08a2c"] * len(vis_all)
    for k, (key, title) in enumerate([("bone_cv_%", "Bone-length CV (%) ↓"), ("jitter_m_s2", "Jitter (m/s²) ↓"),
                                      ("pa_mpjpe_mm", "PA-MPJPE vs Pose2Sim (mm) ↓")]):
        vals = [r[key]["mean"] if key == "bone_cv_%" else r[key] for r in rows]
        ax[k].barh(range(len(rows)), [0 if v is None or np.isnan(v) else v for v in vals], color=cols)
        ax[k].set_yticks(range(len(rows)))
        ax[k].set_yticklabels(labels if k == 0 else [""] * len(rows), fontsize=8)
        ax[k].invert_yaxis()
        ax[k].set_title(title)
        ax[k].grid(axis="x", alpha=.3)
    fig.suptitle(f"Markerless mocap benchmark — {a.trial} (Apple M5, CPU)")
    fig.tight_layout()
    fig.savefig(out / f"benchmark_{a.trial}.png", dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
