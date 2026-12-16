# Benchmark — multi-view Pose2Sim vs. monocular Apple Vision (+ the retargeted rig)

## Question

How much does a **6-camera, triangulated** markerless pipeline (Pose2Sim) buy over a **single-camera,
on-device** 3D pose model that ships with every Mac/iPhone (Apple Vision
`VNDetectHumanBodyPose3DRequest`, WWDC23)? And what does the retarget do to the motion?

Both methods run end-to-end on Apple silicon without an NVIDIA GPU — the constraint of this project.

## Protocol

There is no marker ground truth for this markerless dataset, so the 6-camera Pose2Sim result is the
**reference**, and every method is also scored with **intrinsic** metrics that need no ground truth:

| Metric | Meaning | Why it matters here |
|---|---|---|
| Detection rate (%) | frames with a valid pose | robustness |
| Bone-length CV (%) | coefficient of variation of thigh / shank / upper-arm / forearm lengths over time | a real skeleton is rigid: high CV = "deforming" skeleton |
| Jitter (m/s²) | mean root-relative joint acceleration | temporal noise visible on the mannequin |
| PA-MPJPE (mm) | per-frame similarity-Procrustes aligned joint error vs. reference (Human3.6M protocol) | pose shape agreement |
| R-MPJPE (mm) | rigid alignment only (no scale) | includes scale error |
| Throughput (fps) | processing speed on the M5 | practicality |

12 common joints: hips, knees, ankles, shoulders, elbows, wrists. Script: `benchmark/evaluate.py`
(writes `metrics_<trial>.json`, `results_<trial>.md`, `benchmark_<trial>.png`).

## Results so far (249 frames @ 25 fps per trial)

| Trial | Method | Detected (%) | Bone-length CV (%) ↓ | Jitter (m/s²) ↓ | PA-MPJPE (mm) ↓ | R-MPJPE (mm) ↓ | Throughput |
|---|---|---|---|---|---|---|---|
| 1 (standing) | Pose2Sim 6-cam, Butterworth 6 Hz (reference) | 100 | 9.5 | 9.5 | 0 | 0 | 0.16 fps* |
| 1 | Retargeted Y Bot (Blender) | 100 | **0.0** | **8.6** | 44 | 66 | – |
| 2 (floor work) | Pose2Sim 6-cam, Butterworth 6 Hz (reference) | 100 | 8.4 | 7.2 | 0 | 0 | 0.16 fps* |
| 2 | Retargeted Y Bot (Blender) | 100 | **0.0** | **6.0** | 34 | 48 | – |
| 1, 2 | Apple Vision 3D, single camera | *[TBD] pending* | | | | | |

\* one "frame" = 6 synchronised images; CPU ONNX runtime, ~26 min per 10 s trial.

Bone-length CV per segment (%), Pose2Sim: Trial 1 thigh 8.6 · shank 6.6 · upper arm 9.1 · forearm 13.7;
Trial 2 thigh 11.1 · shank 4.3 · upper arm 8.5 · forearm 9.8. Retargeted rig: 0.0 everywhere.
Source: [`benchmark/results/`](../benchmark/results/) (`results_Trial_*.md`, `metrics_Trial_*.json`, plots).

Reading
* Even with 6 cameras and filtering, the keypoint skeleton is not rigid (CV ≈ 10 %, forearms worst —
  wrists are small, fast and often self-occluded). This is the main reason to retarget onto a rig with
  fixed bone lengths rather than skinning a mesh directly to the keypoints.
* The retarget removes the deformation entirely and slightly lowers jitter, at the cost of a 44 mm
  (pose) / 66 mm (with scale) disagreement with the measured keypoints, which comes from the Y Bot's own
  proportions (uniform scaling to leg length cannot match arm/torso ratios).
* Pose2Sim triangulation quality: mean reprojection error 8.6 px ≈ 21.9 mm (T1) and 8.8 px ≈ 22.4 mm (T2);
  cost: ~26 min of CPU pose estimation per 10 s trial (6 × 250 frames).

## [TBD] Apple Vision column — status and how to complete it

`benchmark/vision3d/main.swift` is a small CLI around `VNDetectHumanBodyPose3DRequest` (macOS 14+).
It could not be run during development: inside the sandboxed agent session Vision failed to load its
Neural-Engine model (`EspressoPlanFailure`), and the `--cpu` fallback crashed too. Run it from a normal
terminal:

```bash
# frames of the best-placed camera (front view), one JPEG per frame
mkdir -p data/bench/Trial_1/frames/cam_36562
ffmpeg -i data/P2S/Trial_1/videos/cam_36562.avi -map 0:v:0 -q:v 2 data/bench/Trial_1/frames/cam_36562/%04d.jpg

# build + run Apple Vision
swiftc -O benchmark/vision3d/main.swift -o tools/vision3d
tools/vision3d data/bench/Trial_1/frames/cam_36562 data/bench/Trial_1/vision_cam_36562.json

# rig trajectories for the same take, then the comparison
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup data/retarget/mocap.blend \
  -P pipeline/03b_qa_retarget.py -- --trc data/P2S/Trial_1/pose-3d/Trial_1_0-249_filt_butterworth.trc \
  --take Trial_1 --out data/retarget/qa_Trial_1
.venv/bin/python benchmark/evaluate.py --trial Trial_1 \
  --ref data/P2S/Trial_1/pose-3d/Trial_1_0-249_filt_butterworth.trc \
  --vision data/bench/Trial_1/vision_cam_*.json --rig data/retarget/qa_Trial_1_traj.npz \
  --p2s-log data/P2S/run_02_t1.log --out benchmark/results
```

Vision returns root-relative joints in its own model space, so it is compared after per-frame
Procrustes alignment (PA-MPJPE); R-MPJPE additionally exposes its absolute-scale estimate. Expected
trade-off (to be confirmed by the numbers): real-time and single-camera, but no metric floor contact,
depth ambiguity, and failures in the floor-work section of Trial 2.
