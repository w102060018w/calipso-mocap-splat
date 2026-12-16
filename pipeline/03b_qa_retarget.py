"""
Step 03b — QA of the retarget (headless Blender).

    blender -b --factory-startup <take>.blend -P pipeline/03b_qa_retarget.py -- \
        --trc <take>.trc --out data/retarget/qa_Trial_1

Outputs:
  <out>_joints.json   per-joint distance (m) between rig joints and mocap keypoints (mean / p95)
  <out>_traj.npz      rig joint + mocap keypoint trajectories (world, Z-up) for plots
  (no rendering: works without a GPU, e.g. in CI or a sandbox)
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
ap = argparse.ArgumentParser()
ap.add_argument("--trc", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--take", help="NLA track / action name (e.g. Trial_2); default: first track")
args = ap.parse_args(argv)

# same reader as 03_retarget_blender.py (TRC Y-up -> Z-up)
lines = Path(args.trc).read_text().splitlines()
labels = [l for l in lines[3].split("\t")[2:] if l.strip()]
rows = [[float(v) if v.strip() else np.nan for v in ln.split("\t")[2:2 + 3 * len(labels)]]
        for ln in lines[5:] if ln.strip()]
A = np.array(rows).reshape(len(rows), len(labels), 3)[:, :, [2, 0, 1]]
P = {lab: A[:, i] for i, lab in enumerate(labels)}

arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
if args.take:
    act = bpy.data.actions[args.take]
else:
    act = arm.animation_data.nla_tracks[0].strips[0].action if not arm.animation_data.action else arm.animation_data.action
arm.animation_data.action = act
if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
    arm.animation_data.action_slot = act.slots[0]   # Blender 4.4+ slotted actions
for t in arm.animation_data.nla_tracks:
    t.mute = True

def bn(suffix):
    return next(b.name for b in arm.pose.bones if b.name.split(":")[-1] == suffix)

PAIRS = {  # mocap keypoint -> rig bone head
    "RKnee": "RightLeg", "LKnee": "LeftLeg", "RAnkle": "RightFoot", "LAnkle": "LeftFoot",
    "RHip": "RightUpLeg", "LHip": "LeftUpLeg", "RShoulder": "RightArm", "LShoulder": "LeftArm",
    "RElbow": "RightForeArm", "LElbow": "LeftForeArm", "RWrist": "RightHand", "LWrist": "LeftHand",
}
sc = bpy.context.scene
n = len(A)
err = {k: [] for k in PAIRS}
for f in range(1, n + 1):
    sc.frame_set(f)
    for kp, b in PAIRS.items():
        w = arm.matrix_world @ arm.pose.bones[bn(b)].head
        err[kp].append(float(np.linalg.norm(np.array(w) - P[kp][f - 1])))
# rig joint trajectories (world) for plotting / benchmark
rig = {kp: [] for kp in PAIRS}
for f in range(1, n + 1):
    sc.frame_set(f)
    for kp, b in PAIRS.items():
        rig[kp].append(list(arm.matrix_world @ arm.pose.bones[bn(b)].head))
rig = {k: np.array(v) for k, v in rig.items()}
dz = float(np.median(np.concatenate([rig[k][:, 2] - P[k][:, 2] for k in PAIRS])))
err_c = {k: np.linalg.norm(rig[k] - P[k] - np.array([0, 0, dz]), axis=1) for k in PAIRS}
summary = {k: {"mean_m": round(float(np.mean(v)), 4), "p95_m": round(float(np.percentile(v, 95)), 4)} for k, v in err.items()}
for k in PAIRS:
    summary[k]["mean_m_after_ground_shift"] = round(float(err_c[k].mean()), 4)
summary["_ground_shift_m"] = round(dz, 4)
summary["_all_mean_after_ground_shift_m"] = round(float(np.mean([v.mean() for v in err_c.values()])), 4)
summary["_all_mean_m"] = round(float(np.mean([np.mean(v) for v in err.values()])), 4)
out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
json.dump(summary, open(f"{out}_joints.json", "w"), indent=2)
np.savez(f"{out}_traj.npz", **{f"rig_{k}": v for k, v in rig.items()}, **{f"mocap_{k}": P[k] for k in PAIRS})
print("[qa]", json.dumps(summary), flush=True)
