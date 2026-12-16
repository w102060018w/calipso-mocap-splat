# CALIPSO — Markerless mocap in a Gaussian-splat set

A dancer recorded by 6 synchronised Qualisys Miqus video cameras is reconstructed in 3D with
**Pose2Sim**, retargeted onto a **Mixamo Y Bot** mannequin in **Blender**, and placed in a
**3D Gaussian Splatting** scan of the Capitoline Museum courtyard (Rome). The result ships in two versions:

| | Stack | Where |
|---|---|---|
| **Web** (desktop, mobile, WebXR) | three.js r181 + Spark 2 (splats) | <https://w102060018w.github.io/calipso-mocap-splat/> (GitHub Pages). You will be redirected automatically to <https://htart.fr/calipso-mocap-splat/>, because my github.io site has used a custom domain since 2019. |
| **Desktop** (macOS, universal) | Godot 4.8 + GDGS 3.3 (splats) | [GitHub Releases](https://github.com/w102060018w/calipso-mocap-splat/releases): `CALIPSO-Mocap-Splat-macOS.zip` |

Both versions share the same assets and the same placement/lighting file (`web/public/assets/scene.json`).

> *Résumé (FR)* — Capture sans marqueurs à 6 caméras traitée avec Pose2Sim (RTMPose, triangulation,
> filtre de Butterworth, augmentation de marqueurs), retargeting sur un mannequin Mixamo dans Blender
> (script headless reproductible), intégration dans une scène 3DGS avec contact au sol, ombre portée et
> lumière cohérente. Deux versions : web (three.js + Spark, WebXR) et application de bureau
> (Godot 4 + GDGS). Les choix techniques, contournements et limites sont documentés ci-dessous.

---

## How to use / check the deliverables

### 1. Web experience — nothing to install

1. Open <https://w102060018w.github.io/calipso-mocap-splat/> in a desktop or mobile browser (Chrome, Safari, Firefox,
   Edge). The scene is ~21 MB, so the first load takes a few seconds.
2. Press **▶ Play** (or <kbd>Space</kbd>) to start / pause the dance; drag the timeline to scrub.
3. Switch between the two recorded takes with the selector (**Trial 1**: standing, **Trial 2**: floor work).
4. Move around: drag = orbit · right/middle-drag or two fingers = pan · wheel/pinch = zoom ·
   **⟲** = back to the initial view · **ⓘ** = About panel with credits and links.
5. (Optional) **VR**: open the same address in the browser of a WebXR headset (e.g. Meta Quest). An **Enter VR**
   button appears; the controller trigger toggles playback. (The button only appears on devices that
   support WebXR VR.)

### 2. Desktop application (macOS) — the zip in the Release *is* the app

1. Download `CALIPSO-Mocap-Splat-macOS.zip` from
   [Releases](https://github.com/w102060018w/calipso-mocap-splat/releases) (246 MB) and double-click it
   to unzip. You get **`CALIPSO-Mocap-Splat.app`** (Godot 4.8 + GDGS; runs natively on Apple silicon and
   Intel Macs, macOS 11 or later).
2. First launch: the app is not notarised, so **right-click → Open → Open** (or run
   `xattr -dr com.apple.quarantine CALIPSO-Mocap-Splat.app` in Terminal). Later launches: double-click.
3. Same controls as the web version: **Play/Pause** button or <kbd>Space</kbd>, timeline, take selector,
   **⟲ View**, mouse/trackpad orbit · pan · zoom.

### 3. Mannequin animation files

The same Release ships the animated mannequin on its own — `calipso_ybot_trial1_trial2.fbx` and
`calipso_ybot_trial1_trial2.glb` (Y Bot, two takes `Trial_1` / `Trial_2`, 249 frames @ 25 fps each) — for
use in any DCC tool or engine (Blender, Maya, Unity, Unreal…).

## Pipeline

```mermaid
flowchart LR
  A["6 × AVI 1920×1088 @25 fps<br/>+ Qualisys calibration (.qca.txt)"] --> B["01 prepare<br/>copy + rename cams"]
  B --> C["02 Pose2Sim<br/>calibration → RTMPose 2D → association<br/>→ triangulation → Butterworth 6 Hz<br/>→ LSTM marker augmentation"]
  C -->|TRC, HALPE-26| D["03 Blender headless<br/>two-vector retarget onto Y Bot<br/>scale · grounding · NLA takes"]
  D -->|mocap.glb / .fbx| W
  E["Capitoline courtyard<br/>3DGS .ply (5 M splats)"] --> F["04 analyse floor (RANSAC)<br/>+ splat-transform → SOG<br/>1.5 M splats, SH1, 21 MB"]
  F -->|scene.sog| W["web/public/assets<br/>+ scene.json"]
  W --> G["Web viewer<br/>three.js + Spark + WebXR"]
  W -->|05 symlinks| H["Godot 4 + GDGS<br/>→ macOS .app"]
  C --> I["benchmark/evaluate.py<br/>(+ Apple Vision 3D, pending)"]
  D --> I
```

Details for every step (inputs, outputs, parameters, why): **[docs/PIPELINE.md](docs/PIPELINE.md)**.
Benchmark: **[docs/BENCHMARK.md](docs/BENCHMARK.md)** · AI usage: **[docs/AI_USAGE.md](docs/AI_USAGE.md)** ·
References: **[docs/REFERENCES.md](docs/REFERENCES.md)**.

## Results at a glance

| Stage | Result |
|---|---|
| Calibration (Qualisys → Pose2Sim) | RMS 0.13–0.16 px per camera; identical to the provided `Calib_qualisys.toml` |
| Triangulation | mean reprojection error **8.6 px ≈ 21.9 mm** (Trial 1), **8.8 px ≈ 22.4 mm** (Trial 2) |
| Raw keypoint skeleton | bone-length CV 9.5 % / 8.4 % (T1 / T2), jitter 9.5 / 7.2 m/s² |
| Retargeted mannequin | bone-length CV **0 %** (rigid bones, no stretching), jitter 8.6 / 6.0 m/s², PA-MPJPE 44 / 34 mm vs. Pose2Sim, mean joint offset 7 cm (proportion mismatch) |
| Ground contact | Trial 2 floor-work frames: lowest point 2–5 cm above the floor (13–16 cm before the hand fix, see below) |
| Splat scene | 5 M → 1.5 M splats, SH3 → SH1, 1.18 GB PLY → 21 MB SOG |

![Retarget QA: mocap (red) vs rig (blue)](docs/img/qa_t1_plot.png)

## Repository layout

```
pipeline/            reproducible processing steps (01 … 05) + env/requirements.txt
benchmark/           evaluate.py, vision3d/main.swift (Apple Vision CLI), results/
web/                 Vite app (index.html, src/main.js, public/assets: scene.sog, mocap.glb, scene.json)
desktop/godot/       Godot 4.8 project (main.gd, orbit_camera.gd, addons/gdgs, export_presets.cfg)
docs/                PIPELINE, BENCHMARK, AI_USAGE, REFERENCES, img/
data/  tools/  assets/raw/   (git-ignored) working data, downloaded models, Y Bot FBX
```

`desktop/godot/assets/{scene.json,scene.sog,mocap.glb}` are symlinks to `web/public/assets/` — one
source of truth for both apps.

## Key technical decisions

- **Pose2Sim up to marker augmentation, no OpenSim.** Triangulated + filtered keypoints are enough to
  drive a game rig; OpenSim's IK would add a fragile dependency for no visible gain in this deliverable.
- **Camera order.** Video files are named `Miqus_1…6` but the calibration is sorted by serial number
  (36527 … 36562); the videos are copied as `cam_<serial>.avi` so Pose2Sim pairs each video with its own
  intrinsics/extrinsics.
- **Retarget = two-vector frame alignment per bone** (TRIAD-like), not IK: each bone's rotation comes from
  a primary direction (joint → child joint) and a twist reference (pelvis axis, elbow bending normal,
  foot medio-lateral axis). Bone lengths stay those of the rig → no mesh stretching; the rig is scaled
  uniformly to the subject's leg length (×0.862). One NLA track per take → one glTF animation per take.
- **Grounding.** A global vertical offset puts the skinned mesh on the floor (median of the lowest third
  of frames). Hand vertices are excluded because the wrists are not driven (HALPE-26 has no hand
  keypoints): with a flat palm on the floor the rigid rig hand pointed ~15 cm into the ground and lifted
  the whole floor-work take.
- **Splat floor is not flat.** The courtyard paving is dished towards the centre (drainage, up to
  −20 cm); the global RANSAC plane sits at the walls. The splat is placed from the *local* floor height
  under the dancer (`04c_floor_map.py`), which removed a 15 cm float.
- **Integration.** Shadow catcher (three.js `ShadowMaterial` / Godot `shadow_to_opacity`) on the floor
  plane + soft contact-shadow blob that follows the hips; sun direction and sky/ground ambient colours
  set in `scene.json` to match the warm, overcast-ish scan; no tone mapping on the splat colours.
- **Web splat format.** SOG (PlayCanvas splat-transform): merge-based decimation to 1.5 M splats, SH
  band 1, 21 MB — loads on mobile; Spark renders it with correct depth against the mannequin.
- **Desktop engine.** Unity/Unreal were ruled out by RAM (16 GB). Godot 4 + GDGS **Raster** backend
  draws splats in Godot's transparent pass with hardware depth test → the mannequin occludes and is
  occluded correctly, without custom compositing. Electron (wrapping the web app) was the fallback and
  was not needed.

## Workarounds worth knowing

| Problem | Workaround |
|---|---|
| CoreML execution provider could not compile its cache in the sandboxed run | `device='CPU'`, `backend='onnxruntime'` in the trial `Config.toml` (≈26 min of 2D pose per trial) |
| Pose2Sim opens a Tk pose editor by default (crashes headless) | `run_pose_editor = false` |
| AVI files carry an extra unknown stream (ffmpeg "no decoder") | `-map 0:v:0` when extracting frames |
| Blender 5 layered ("slotted") actions | fcurves reached via `action.layers[0].strips[0].channelbags[0]` |
| Mixamo's default clip leaked into the GLB | glTF export in `NLA_TRACKS` mode |
| GDGS claims `.glb` files (KHR_gaussian_splatting) | `assets/mocap.glb.import` forces Godot's scene importer |
| GDGS recentres splats on their centroid on import and drops the offset | measured centroid stored in `scene.json` (`gdgs_import_centre`) and added back in `main.gd`; checked with `_check_floor.gd` (floor under dancer y = −0.002 m) |
| GDGS adds a −180° Z correction to nodes entering the tree with identity rotation | transform set before `add_child` |
| No GPU in the sandbox → no Blender renders | QA via numeric joint distances + matplotlib stick figures (`03b`, `03c`) |

## Known limitations

- **Hands**: wrists/fingers are not tracked (HALPE-26). When the dancer leans on a flat palm (≈5 s and
  8 s in Trial 2) the mannequin's fingers go up to ~15 cm into the paving. A per-frame contact solve plus
  a wrist clamp would fix it; not done for lack of time.
- **Proportions**: the Y Bot keeps its own limb proportions, so rig joints sit ~7 cm (mean) from the
  measured keypoints; occasional foot float/penetration of a few cm remains with a single global offset.
- **Floor**: the scan's paving varies ±3 cm within the dance area; the shadow catcher is a flat plane.
- **Lighting** is matched by hand (sun direction/colour, ambient), not estimated from the splats; splats
  do not receive the mannequin's shadow — the shadow lives on the invisible catcher plane.
- **Desktop app** is ad-hoc signed, not notarised: on another Mac, right-click → *Open* the first time
  (or `xattr -dr com.apple.quarantine CALIPSO-Mocap-Splat.app`). It weighs ~860 MB because GDGS stores
  splats uncompressed. Only macOS was exported.
- **Benchmark**: the Apple Vision (monocular 3D) column is still pending — see docs/BENCHMARK.md.

## Credits

- Scene: *Capitoline Museum Courtyard* by David Fletcher — <https://superspl.at/scene/5ab604fa> — CC BY 4.0
  (decimated and re-encoded to SOG).
- Mannequin: Y Bot — Mixamo (Adobe).
- Motion capture data: CALIPSO / Université Paris 8 exercise dataset.
- Libraries: Pose2Sim, RTMLib, Blender, three.js, Spark, PlayCanvas splat-transform, Godot, GDGS (MIT,
  vendored in `desktop/godot/addons/gdgs`).
- Built with the help of Claude Code — what it did and how it was checked is in
  [docs/AI_USAGE.md](docs/AI_USAGE.md).

## Reproduce

Requirements: macOS (tested on Apple M5, 16 GB, no NVIDIA GPU), conda/miniconda, Blender ≥ 4.4
(tested 5.3.1), Godot 4.8 + macOS export templates, Node ≥ 20. The raw data is expected next to the repo:
`../261210_Data_Exos/` (videos + calibration) and `../Capitoline Museum Courtyard/scene.ply`.
Manual downloads: Y Bot from mixamo.com (FBX Binary, T-pose) → `assets/raw/ybot.fbx`; the scene PLY from
superspl.at; RTMLib downloads its ONNX models on first run.

```bash
# 0. isolated Python env (inside the repo)
conda create -y -p .venv python=3.11 && .venv/bin/pip install -r pipeline/env/requirements.txt

# 1. Pose2Sim project (copies the data, renames videos cam_<serial>.avi, writes Trial configs)
.venv/bin/python pipeline/01_prepare_project.py
# 2. Pose2Sim: calibration → pose → association → triangulation → filtering → marker augmentation
.venv/bin/python pipeline/02_run_pose2sim.py

# 3. retarget both takes onto Y Bot (headless Blender) → GLB (+FBX, +.blend)
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P pipeline/03_retarget_blender.py -- \
  --rig assets/raw/ybot.fbx \
  --trc data/P2S/Trial_1/pose-3d/Trial_1_0-249_filt_butterworth.trc --name Trial_1 \
  --trc data/P2S/Trial_2/pose-3d/Trial_2_0-249_filt_butterworth.trc --name Trial_2 \
  --out web/public/assets/mocap.glb --fbx data/retarget/mocap.fbx --blend data/retarget/mocap.blend

# 4. splat scene: floor analysis, web-ready SOG, local floor height under the dancer
.venv/bin/python pipeline/04a_analyze_splat.py "../Capitoline Museum Courtyard/scene.ply"
bash pipeline/04_prepare_splat.sh
.venv/bin/python pipeline/04c_floor_map.py      # -> value for scene.json splat.position[1]

# 5. share assets with Godot (symlinks)
bash pipeline/05_link_assets.sh

# web: dev server / production build
cd web && npm ci && npm run dev        # http://localhost:5173
npm run build                          # -> web/dist (deployed by .github/workflows/pages.yml)

# desktop: run, or export the macOS app
/Applications/Godot.app/Contents/MacOS/Godot --path desktop/godot
/Applications/Godot.app/Contents/MacOS/Godot --headless --path desktop/godot \
  --export-release "macOS" "$PWD/desktop/godot/build/CALIPSO-Mocap-Splat.app"
```

Scripts never overwrite existing outputs (they skip or stop), so re-running is safe.
