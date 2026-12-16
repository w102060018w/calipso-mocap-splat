#!/usr/bin/env python3
"""Step 03c — plot rig joints vs mocap keypoints (from 03b *_traj.npz) at a few frames."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

npz = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else npz.with_suffix(".png")
d = np.load(npz)
EDGES = [("RHip", "RKnee"), ("RKnee", "RAnkle"), ("LHip", "LKnee"), ("LKnee", "LAnkle"), ("RHip", "LHip"),
         ("RShoulder", "RElbow"), ("RElbow", "RWrist"), ("LShoulder", "LElbow"), ("LElbow", "LWrist"),
         ("RShoulder", "LShoulder"), ("RHip", "RShoulder"), ("LHip", "LShoulder")]
n = d["rig_RHip"].shape[0]
frames = np.linspace(0, n - 1, 6).astype(int)
fig = plt.figure(figsize=(18, 4))
for i, f in enumerate(frames):
    ax = fig.add_subplot(1, 6, i + 1, projection="3d")
    for src, col in (("mocap", "tab:red"), ("rig", "tab:blue")):
        for a, b in EDGES:
            p, q = d[f"{src}_{a}"][f], d[f"{src}_{b}"][f]
            ax.plot(*zip(p, q), color=col, lw=2 if src == "rig" else 1.2)
    c = d["mocap_RHip"][f]
    ax.set_xlim(c[0] - 1, c[0] + 1); ax.set_ylim(c[1] - 1, c[1] + 1); ax.set_zlim(0, 2)
    ax.set_box_aspect((1, 1, 1)); ax.view_init(elev=10, azim=-60)
    ax.set_title(f"frame {f}", fontsize=9); ax.set_xticks([]); ax.set_yticks([]); ax.set_zticks([])
from matplotlib.lines import Line2D
fig.legend([Line2D([], [], color="tab:red"), Line2D([], [], color="tab:blue", lw=2)],
           ["mocap (Pose2Sim)", "rig (Y Bot)"], loc="lower center", ncol=2)
fig.tight_layout()
fig.savefig(out, dpi=80)
print("wrote", out)
