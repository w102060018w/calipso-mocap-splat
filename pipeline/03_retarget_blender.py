"""
Step 03 — Retarget Pose2Sim 3D keypoints (TRC, HALPE_26) onto a Mixamo rig in Blender, headless.

    blender -b --factory-startup -P pipeline/03_retarget_blender.py -- \
        --rig assets/raw/ybot.fbx \
        --trc data/P2S/Trial_1/pose-3d/<...>_filt_butterworth.trc --name Trial_1 \
        --trc data/P2S/Trial_2/pose-3d/<...>_filt_butterworth.trc --name Trial_2 \
        --out web/public/assets/mocap.glb [--fbx out.fbx] [--blend out.blend] [--preview out.mp4]

Method ("two-vector frame alignment", no IK solver, no constraints):
  For every driven bone we build an orthonormal frame from a PRIMARY direction (the bone axis,
  e.g. knee->ankle) and a SECONDARY direction that fixes the twist (pelvis left axis, elbow/knee
  bending normal, shoulder axis, foot medio-lateral axis). The same two vectors are measured on
  the rig rest pose (T-pose) and on the mocap keypoints; the rotation between the two frames is
  applied to the bone rest orientation. Bones keep their rest length -> no stretching/deformation.
  Root (Hips) also receives the translation of the mocap pelvis.
  Grounding: the global vertical offset is chosen so that the evaluated skinned mesh touches the
  floor (Qualisys floor = z 0) during stance frames. Hand/finger vertices are ignored for this
  (wrists are not driven, see _ground_mask).

Coordinates: Pose2Sim TRC is Y-up obtained from Qualisys Z-up by (X,Y,Z)_trc = (Y,Z,X)_q.
We convert back to Qualisys Z-up, which is also Blender's convention; the glTF exporter then
converts to Y-up (x, z, -y).
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector, Quaternion

# --------------------------------------------------------------------------- args
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--rig", required=True)
ap.add_argument("--trc", action="append", required=True)
ap.add_argument("--name", action="append")
ap.add_argument("--out", required=True)
ap.add_argument("--fbx")
ap.add_argument("--blend")
ap.add_argument("--preview", help="optional mp4 preview (workbench) of the first take")
args = ap.parse_args(argv)
names = args.name or [Path(t).stem for t in args.trc]
assert len(names) == len(args.trc)


# --------------------------------------------------------------------------- TRC
def read_trc(path):
    lines = Path(path).read_text().splitlines()
    hdr = lines[2].split("\t")
    meta = dict(zip(lines[1].split("\t"), hdr))
    rate = float(meta.get("DataRate", 25))
    units = meta.get("Units", "m").strip()
    labels = [l for l in lines[3].split("\t")[2:] if l.strip()]
    data = []
    for ln in lines[5:]:
        if not ln.strip():
            continue
        vals = ln.split("\t")
        row = [float(v) if v.strip() not in ("", "nan", "NaN") else np.nan for v in vals[2:2 + 3 * len(labels)]]
        data.append(row)
    a = np.array(data, dtype=float).reshape(len(data), len(labels), 3)
    if units == "mm":
        a /= 1000.0
    a = a[:, :, [2, 0, 1]]  # TRC Y-up (Yq, Zq, Xq) -> Qualisys/Blender Z-up (Xq, Yq, Zq)
    # fill NaN gaps linearly per coordinate
    for j in range(a.shape[1]):
        for k in range(3):
            col = a[:, j, k]
            bad = np.isnan(col)
            if bad.all():
                continue
            if bad.any():
                col[bad] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), col[~bad])
    return {lab: a[:, i, :] for i, lab in enumerate(labels)}, rate


def nrm(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


# --------------------------------------------------------------------------- scene / rig
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(Path(args.rig).resolve()), automatic_bone_orientation=False)
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.objects.active = arm


def _ground_mask(m):
    """Vertices allowed to define ground contact: everything except hands/fingers.
    Wrists are not driven (Pose2Sim HALPE_26 has no hand keypoints), so the rig hand stays in line
    with the forearm; when the dancer leans on a flat palm the rig hand points ~15 cm into the floor,
    and using it for grounding would lift the whole take by that much."""
    names = [g.name for g in m.vertex_groups]
    keep = np.ones(len(m.data.vertices), bool)
    for v in m.data.vertices:
        if len(v.groups):
            g = max(v.groups, key=lambda g: g.weight)
            if "Hand" in names[g.group]:
                keep[v.index] = False
    return keep


GROUND_MASK = {m.name: _ground_mask(m) for m in meshes}

def bone_name(suffix):
    for b in arm.data.bones:
        if b.name.split(":")[-1] == suffix:
            return b.name
    raise KeyError(suffix)

B = {k: bone_name(k) for k in [
    "Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
    "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand",
    "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase",
    "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"]}

# Everything below is computed in ARMATURE space; mocap points are mapped into it.
takes = [read_trc(t) for t in args.trc]
fps = round(takes[0][1])
scene = bpy.context.scene
scene.render.fps = fps

def rest_head(k):  # armature space
    return np.array(arm.data.bones[B[k]].head_local)

def rest_tail(k):
    return np.array(arm.data.bones[B[k]].tail_local)

W = arm.matrix_world.copy()
Winv = W.inverted()
W3inv = np.array(Winv.to_3x3())

def to_arm(p):  # world points (N,3) -> armature space
    return (W3inv @ p.T).T + np.array(Winv.translation)

# ---- uniform scale of the rig to the subject (leg length drives ground contact)
def seg_len(P, a, b):
    return np.nanmedian(np.linalg.norm(P[a] - P[b], axis=1))

P0 = takes[0][0]
subj_leg = np.mean([seg_len(P0, s + "Hip", s + "Knee") + seg_len(P0, s + "Knee", s + "Ankle") for s in "RL"])
rig_leg_world = np.mean([
    (W @ Vector(rest_head(f"{s}UpLeg")) - W @ Vector(rest_head(f"{s}Leg"))).length +
    (W @ Vector(rest_head(f"{s}Leg")) - W @ Vector(rest_head(f"{s}Foot"))).length for s in ("Left", "Right")])
k_scale = subj_leg / rig_leg_world
arm.scale = arm.scale * k_scale
bpy.context.view_layer.update()
W = arm.matrix_world.copy(); Winv = W.inverted(); W3inv = np.array(Winv.to_3x3())
print(f"[retarget] subject leg {subj_leg:.3f} m, rig leg {rig_leg_world:.3f} m -> scale x{k_scale:.3f}")

# ---- rest frames (armature space)
r_left = nrm(rest_head("LeftUpLeg") - rest_head("RightUpLeg"))
r_up = nrm(rest_head("Neck") - rest_head("Hips"))
r_fwd = nrm(np.cross(r_up, r_left))          # left x up -> backward? fix sign below with the feet
toe_dir = nrm(rest_head("LeftToeBase") - rest_head("LeftFoot"))
if np.dot(r_fwd, toe_dir) < 0:
    r_fwd = -r_fwd
r_left_sh = nrm(rest_head("LeftArm") - rest_head("RightArm"))

def bone_dir(k):
    return nrm(rest_tail(k) - rest_head(k))

def frame(p, s):
    p = nrm(p)
    s = nrm(s - np.sum(s * p, axis=-1, keepdims=True) * p)
    return np.stack([p, s, np.cross(p, s)], axis=-1)  # columns

def limb_normal_rest(k_upper, bend_dir):
    return nrm(np.cross(bone_dir(k_upper), bend_dir))

REST = {}
REST["Hips"] = frame(r_up, r_left)
for k in ("Spine", "Spine1", "Spine2", "Neck", "Head"):
    REST[k] = frame(bone_dir(k), r_left_sh if k != "Spine" else r_left)
for side, S in (("Left", "L"), ("Right", "R")):
    REST[f"{side}Shoulder"] = frame(bone_dir(f"{side}Shoulder"), r_up)
    n_arm = limb_normal_rest(f"{side}Arm", r_fwd)            # elbow flexes forward from T-pose
    REST[f"{side}Arm"] = frame(bone_dir(f"{side}Arm"), n_arm)
    REST[f"{side}ForeArm"] = frame(bone_dir(f"{side}ForeArm"), n_arm)
    REST[f"{side}UpLeg"] = frame(bone_dir(f"{side}UpLeg"), r_left)
    REST[f"{side}Leg"] = frame(bone_dir(f"{side}Leg"), r_left)
    REST[f"{side}Foot"] = frame(bone_dir(f"{side}Foot"), r_left)
REST_ARM_N = {s: limb_normal_rest(f"{s}Arm", r_fwd) for s in ("Left", "Right")}

ORDER = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
         "LeftShoulder", "LeftArm", "LeftForeArm", "RightShoulder", "RightArm", "RightForeArm",
         "LeftUpLeg", "LeftLeg", "LeftFoot", "RightUpLeg", "RightLeg", "RightFoot"]

pbs = {k: arm.pose.bones[B[k]] for k in B}
for pb in pbs.values():
    pb.rotation_mode = "QUATERNION"
rest_mat = {k: Matrix(arm.data.bones[B[k]].matrix_local) for k in B}

# offset from mocap pelvis centre to the Mixamo Hips head, expressed in the pelvis frame
pelvis_c_rest = (rest_head("LeftUpLeg") + rest_head("RightUpLeg")) / 2
hips_off_local = REST["Hips"].T @ (rest_head("Hips") - pelvis_c_rest)


def targets(P):
    """Per-frame primary/secondary vectors in armature space from mocap points (world)."""
    A = {k: to_arm(v) for k, v in P.items()}
    pelvis = (A["LHip"] + A["RHip"]) / 2
    left = nrm(A["LHip"] - A["RHip"])
    left_sh = nrm(A["LShoulder"] - A["RShoulder"])
    up = nrm(A["Neck"] - pelvis)
    chest = (A["Neck"] + pelvis) / 2
    T = {"Hips": (up, left), "Spine": (up, left),
         "Spine1": (nrm(A["Neck"] - chest), left_sh), "Spine2": (nrm(A["Neck"] - chest), left_sh),
         "Neck": (nrm(A["Head"] - A["Neck"]), left_sh), "Head": (nrm(A["Head"] - A["Neck"]), left_sh)}
    for side, S in (("Left", "L"), ("Right", "R")):
        T[f"{side}Shoulder"] = (nrm(A[f"{S}Shoulder"] - A["Neck"]), up)
        upper = nrm(A[f"{S}Elbow"] - A[f"{S}Shoulder"])
        fore = nrm(A[f"{S}Wrist"] - A[f"{S}Elbow"])
        n = np.cross(upper, fore)
        mag = np.linalg.norm(n, axis=1)
        # straight arm -> bending normal undefined: fall back on the rest convention (forward)
        fwd = nrm(np.cross(up, left))
        if np.dot(r_fwd, nrm(np.cross(r_up, r_left))) < 0:
            fwd = -fwd
        n_fb = nrm(np.cross(upper, fwd))
        w = np.clip((mag - 0.10) / 0.25, 0, 1)[:, None]
        n = nrm(w * nrm(n) + (1 - w) * n_fb)
        T[f"{side}Arm"] = (upper, n)
        T[f"{side}ForeArm"] = (fore, n)
        T[f"{side}UpLeg"] = (nrm(A[f"{S}Knee"] - A[f"{S}Hip"]), left)
        T[f"{side}Leg"] = (nrm(A[f"{S}Ankle"] - A[f"{S}Knee"]), left)
        toes = (A[f"{S}BigToe"] + A[f"{S}SmallToe"]) / 2
        ml = A[f"{S}SmallToe"] - A[f"{S}BigToe"] if S == "L" else A[f"{S}BigToe"] - A[f"{S}SmallToe"]
        T[f"{side}Foot"] = (nrm(toes - A[f"{S}Ankle"]), nrm(ml))
    return T, pelvis, left, up


def apply_take(P, action_name):
    n = len(next(iter(P.values())))
    T, pelvis, left, up = targets(P)
    act = bpy.data.actions.new(action_name)
    arm.animation_data_create()
    arm.animation_data.action = act
    for f in range(n):
        for k in ORDER:
            p, s = T[k]
            F_t = frame(p[f], s[f])
            R = Matrix((F_t @ REST[k].T).tolist())
            rot = (R @ rest_mat[k].to_3x3()).to_4x4()
            pb = pbs[k]
            if k == "Hips":
                head = pelvis[f] + frame(up[f], left[f]) @ hips_off_local
                pb.matrix = Matrix.Translation(Vector(head)) @ rot
            else:
                pb.matrix = Matrix.Translation(pb.matrix.translation) @ rot
            bpy.context.view_layer.update()
        for k in ORDER:
            pbs[k].keyframe_insert("rotation_quaternion", frame=f + 1)
        pbs["Hips"].keyframe_insert("location", frame=f + 1)
    return act, n


def mesh_min_z(frames):
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for f in frames:
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        z = math.inf
        for m in meshes:
            ev = m.evaluated_get(dg)
            me = ev.to_mesh()
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            mask = GROUND_MASK[m.name]
            if len(mask) == len(co):
                co = co[mask]
            mw = np.array(ev.matrix_world)
            zz = (co @ mw[:3, :3].T + mw[:3, 3])[:, 2]
            z = min(z, zz.min())
            ev.to_mesh_clear()
        out.append(z)
    return np.array(out)


def ground_offset(n):
    frames = list(range(1, n + 1, 3))
    zmin = mesh_min_z(frames)
    stance = np.sort(zmin)[: max(3, len(zmin) // 3)]   # lowest third ~ stance frames
    return float(np.median(stance)), zmin


actions = []
for (P, rate), name in zip(takes, names):
    act, n = apply_take(P, name)
    off, zmin = ground_offset(n)
    # shift the Hips location fcurve so that stance soles sit on z=0 (armature space -> world z)
    dz_arm = np.array(Winv.to_3x3() @ Vector((0, 0, -off)))

    # fcurve access for legacy actions and for Blender 4.4+ layered (slotted) actions
    def hips_loc_fcurves(action):
        try:
            return [fc for fc in action.fcurves if fc.data_path.endswith('"].location') and B["Hips"] in fc.data_path]
        except AttributeError:
            cb = action.layers[0].strips[0].channelbags[0]
            return [fc for fc in cb.fcurves if fc.data_path.endswith('"].location') and B["Hips"] in fc.data_path]
    # Hips location is in the bone's parent-less local space: convert world dz into it
    hips_rest = arm.data.bones[B["Hips"]].matrix_local.to_3x3()
    d_local = hips_rest.inverted() @ Vector(dz_arm)
    for fc in hips_loc_fcurves(act):
        for kp in fc.keyframe_points:
            kp.co.y += d_local[fc.array_index]
            kp.handle_left.y += d_local[fc.array_index]
            kp.handle_right.y += d_local[fc.array_index]
    off2, _ = ground_offset(n)
    print(f"[retarget] {name}: {n} frames, ground offset {off:+.3f} m -> {off2:+.3f} m after correction")
    act.use_fake_user = True
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, act)
    arm.animation_data.action = None
    actions.append((act, n))

# --------------------------------------------------------------------------- export
scene.frame_start, scene.frame_end = 1, max(n for _, n in actions)
out = Path(args.out).resolve()
out.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_animations=True,
                          # NLA_TRACKS: one glTF animation per take; skips the default
                          # 'Armature|mixamo.com|Layer0' action that ships inside the Mixamo FBX
                          export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                          export_frame_range=False, export_yup=True, export_apply=False)
print(f"[retarget] wrote {out}")
if args.fbx:
    # one FBX take per NLA track (= per mocap take); "all actions" would also export the
    # Mixamo default clip that comes with the imported Y Bot
    bpy.ops.export_scene.fbx(filepath=str(Path(args.fbx).resolve()), bake_anim=True,
                             bake_anim_use_all_actions=False, bake_anim_use_nla_strips=True, add_leaf_bones=False)
    print(f"[retarget] wrote {args.fbx}")
if args.blend:
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend).resolve()))

if args.preview:
    act, n = actions[0]
    arm.animation_data.action = act
    for t in arm.animation_data.nla_tracks:
        t.mute = True
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (4.5, -4.5, 2.2)
    cam.rotation_euler = (math.radians(75), 0, math.radians(45))
    scene.camera = cam
    bpy.ops.mesh.primitive_plane_add(size=6)
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x, scene.render.resolution_y = 640, 480
    if hasattr(scene.render.image_settings, "media_type"):   # Blender 5.x
        scene.render.image_settings.media_type = "VIDEO"
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = str(Path(args.preview).resolve())
    scene.frame_end = n
    bpy.ops.render.render(animation=True)
    print(f"[retarget] preview {args.preview}")
