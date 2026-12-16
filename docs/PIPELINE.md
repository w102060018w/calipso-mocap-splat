# Pipeline — step by step

All commands run from the repository root. Paths in `data/`, `tools/` and `assets/raw/` are
git-ignored working data. No step modifies the original dataset: everything is copied first, and every
script skips (or refuses) existing outputs instead of overwriting them.

## Inputs

| Input | Content |
|---|---|
| `../261210_Data_Exos/` | 2 trials × 6 Qualisys Miqus cameras, MJPEG AVI 1920×1088, 25 fps, 250 frames (10 s), hardware-synchronised; `calibration/calibration.qca.txt` (Qualisys) and the Pose2Sim `Config.toml` |
| `../Capitoline Museum Courtyard/scene.ply` | 3DGS scan by David Fletcher (CC BY 4.0), 5.0 M splats, SH degree 3, COLMAP-style axes (Y down), 1.18 GB |
| `assets/raw/ybot.fbx` | Mixamo *Y Bot*, FBX Binary, T-pose, 65 bones, ~1.8 m |

## 01 — Prepare the Pose2Sim project · `pipeline/01_prepare_project.py`

* Copies `Config.toml` and `calibration/` into `data/P2S/` and each trial's videos into
  `data/P2S/Trial_N/videos/`.
* **Renames videos `cam_<serial>.avi`.** Pose2Sim pairs videos and cameras by sorted order. The files
  are named `… Miqus_1_36562.avi` … but the calibration lists cameras by serial
  (36527, 36528, 36529, 36530, 36561, 36562); sorting the original names would mismatch intrinsics.
* Writes a trial-level `Config.toml` that only overrides what the run environment needs:
  `save_video='to_video'`, `device='CPU'`, `backend='onnxruntime'`, `run_pose_editor=false`,
  `overwrite_pose=false` (everything else is inherited from the provided project config).

## 02 — Pose2Sim · `pipeline/02_run_pose2sim.py`

Pose2Sim 0.10 with RTMLib (RTMPose-m HALPE-26 + YOLOX-m, ONNX runtime). Steps:

| Step | Setting (from the provided `Config.toml`) | Outcome |
|---|---|---|
| calibration | `convert` from Qualisys `.qca.txt` | RMS 0.15, 0.16, 0.13, 0.16, 0.14, 0.15 px; identical to the provided toml (Δ ≈ 1e-16) |
| synchronization | skipped — the Miqus cameras are hardware-synced | — |
| poseEstimation | `Body_with_feet` (HALPE-26), `balanced`, detection every frame | 6 × 250 JSON per trial; ~26 min per trial on CPU |
| personAssociation | single person, likelihood ≥ 0.3, reprojection ≤ 20 px | 0.9 (T1) / 0.5 (T2) cameras excluded on average |
| triangulation | reprojection ≤ 15 px, likelihood ≥ 0.3, ≥ 2 cameras, linear gap fill ≤ 10 frames | mean error **8.6 px ≈ 21.9 mm** (T1), **8.8 px ≈ 22.4 mm** (T2) |
| filtering | Butterworth, order 4, 6 Hz | `*_filt_butterworth.trc` |
| markerAugmentation | Stanford/OpenCap LSTM v0.3, height auto (1.61 m) | `*_filt_butterworth_LSTM.trc` |
| kinematics (OpenSim) | **not run** by design | — |

Notes
* Two cameras (36527, 36529) mostly see the legs only and are the ones most often excluded.
* Output TRC is **Y-up** (Pose2Sim converts Qualisys Z-up): `(X, Y, Z)_trc = (Y, Z, X)_qualisys`.
  The floor of the Qualisys lab is z = 0, so ground contact can be checked directly: in most frames the
  lowest keypoint (toe/heel) is 1–3 cm above the floor.
* The retarget uses `*_filt_butterworth.trc` (anatomical HALPE keypoints). The LSTM-augmented markers
  are kept as an output for biomechanics but are not needed to drive a game rig.

## 03 — Retarget onto Y Bot (headless Blender) · `pipeline/03_retarget_blender.py`

Method: **two-vector frame alignment** per bone (a TRIAD-style attitude solve), no IK solver, no
constraints, deterministic and scriptable.

1. Import the FBX (`automatic_bone_orientation=False`); bones are found by suffix (`mixamorig:Hips` …).
2. Scale the armature uniformly by subject leg length / rig leg length (0.713 / 0.827 → ×0.862).
3. For each driven bone build an orthonormal frame from a **primary** direction and a **secondary**
   (twist) direction, both on the rig rest pose and on each mocap frame:

   | Bones | Primary | Secondary (twist) |
   |---|---|---|
   | Hips, Spine | pelvis → neck | pelvis left axis (LHip − RHip) |
   | Spine1/2, Neck, Head | chest → neck, neck → head | shoulder axis |
   | Shoulder | neck → shoulder | body up |
   | Arm, ForeArm | shoulder → elbow, elbow → wrist | elbow bending normal, blended to a forward reference when the arm is straight |
   | UpLeg, Leg | hip → knee, knee → ankle | pelvis left axis |
   | Foot | ankle → toes (mid big/small toe) | medio-lateral toe axis |

   Bone rotation = `F_t · F_restᵀ` applied to the rest orientation; bone lengths stay the rig's, so
   the mesh never stretches. Hips translation = pelvis centre + the rest offset pelvis → Hips head.
4. **Grounding**: evaluate the skinned mesh, take its lowest point on every 3rd frame, use the median of
   the lowest third of frames as one global vertical offset per take (added to the Hips location curve).
   Hand/finger vertices are ignored (wrists are not tracked; a flat palm would otherwise push the rigid
   hand into the floor and lift the whole take). Result: Trial 1 offset −6.4 cm, Trial 2 −4.6 cm
   (was −15.2 cm before excluding the hands).
5. One action per take, pushed to an NLA track; glTF export with `export_animation_mode="NLA_TRACKS"`
   (one clip per take, no stray Mixamo clip), `export_force_sampling=True`, Y-up. Optional FBX/.blend.

QA (`03b_qa_retarget.py`, `03c_plot_qa.py`): distance between rig joints and mocap keypoints for 12
joints — mean 7.0 cm (proportion mismatch between the Y Bot and the dancer; motion timing and
directions match, including the final crouch). See `docs/img/qa_t1_plot.png`.

## 04 — Splat scene · `04a_analyze_splat.py`, `04_prepare_splat.sh`, `04c_floor_map.py`

* **Orientation & floor** (`04a`): sample 400 k splats with opacity > 0.5, RANSAC + SVD plane →
  normal ≈ (−0.004, 1, −0.003), floor at y = −0.895 in source (Y-down) coordinates. The scene is turned
  upright by a 180° rotation about X, applied as an object transform in the viewers (keeps SH exact).
* **Reduction** (`04`, PlayCanvas splat-transform 2.7): drop NaNs → opacity > 0.05 → SH band 1 →
  merge-based decimation to 1.5 M splats → **SOG** (WebP-packed, 21 MB). ~25 min on CPU.
* **Local floor** (`04c`): the paved courtyard is dished towards the centre (drainage), from ~0 at the
  walls down to −20 cm in the middle. The median floor height within 1.5 m of the dancer is −0.156 m with
  the global plane, so `scene.json` uses `position.y = −0.895 + 0.156 = −0.739`. Residual within the
  dance area: ±3 cm.

## 05 — Viewers

`scene.json` (shared) holds the splat transform, character placement, sun direction/colour, ambient
sky/ground colours, shadow opacity, the initial camera, and the credits.

**Web** (`web/`, Vite + three.js r181 + Spark 2.4)
* `SparkRenderer` + `SplatMesh` for the scene; `GLTFLoader` + `AnimationMixer` for the mannequin.
* Invisible `ShadowMaterial` plane on y = 0 receives the sun's shadow (PCF soft, 2048² map), plus a
  radial contact-shadow blob that follows the hips; hemisphere light with sky/ground colours from the
  scan.
* UI: Play/Pause, timeline scrubbing, take selector, reset view, About panel; `OrbitControls` (touch
  friendly, cannot go below the floor); `VRButton` for WebXR (trigger = play/pause, rig placed 2.5 m
  from the dancer).
* `base: './'` so the build works under any sub-path (GitHub Pages project site).

**Desktop** (`desktop/godot/`, Godot 4.8 Forward+ + GDGS 3.3 Raster backend)
* `main.gd` builds everything from `scene.json`: environment (linear tonemap to keep splat colours),
  shadowed `DirectionalLight3D`, `GaussianSplatNode`, `shadow_to_opacity` catcher plane, `Decal`
  contact shadow, the animated GLB, an orbit camera (`orbit_camera.gd`) and the UI.
* GDGS-specific fixes: transform set before `add_child` (avoids its default −180° Z correction);
  `gdgs_import_centre` added back because the importer recentres the splats; `mocap.glb.import`
  forces the scene importer because GDGS also registers `.glb`.
* `export_presets.cfg`: macOS universal (arm64 + x86_64), ad-hoc signature, `scene.json` included,
  probe scripts excluded. Requires `rendering/textures/vram_compression/import_etc2_astc=true`.

## Timings (Apple M5, CPU only)

| Step | Time |
|---|---|
| Pose estimation (6 cams × 250 frames) | ~26 min per trial |
| Association + triangulation + filtering + augmentation | < 10 s per trial |
| Retarget (2 takes, export GLB+FBX+blend) | ~10 s |
| Splat reduction to SOG | ~25 min |
| Godot import of the SOG / macOS export | ~1 min / ~2 min |
