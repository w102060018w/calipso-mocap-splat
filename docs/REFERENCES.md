# References

## Motion capture
- **Pose2Sim** — Pagnon D., Domalain M., Reveret L. (2021). *Pose2Sim: An end-to-end workflow for 3D markerless sports kinematics — Part 1: Robustness.* Sensors 21(19), 6530. https://doi.org/10.3390/s21196530
- Pagnon D., Domalain M., Reveret L. (2022). *Pose2Sim: An open-source Python package for multiview markerless kinematics.* Journal of Open Source Software 7(77), 4362. https://doi.org/10.21105/joss.04362
- **RTMPose** — Jiang T. et al. (2023). *RTMPose: Real-Time Multi-Person Pose Estimation based on MMPose.* arXiv:2303.07399. (used through **RTMLib**, ONNX runtime)
- **HALPE-26 keypoints** — Fang H.-S. et al. (2022). *AlphaPose: Whole-Body Regional Multi-Person Pose Estimation and Tracking in Real-Time.* IEEE TPAMI.
- **Marker augmentation (LSTM)** — Uhlrich S. D. et al. (2023). *OpenCap: Human movement dynamics from smartphone videos.* PLOS Computational Biology 19(10).
- **Butterworth filtering of kinematics** — Winter D. A. (2009). *Biomechanics and Motor Control of Human Movement*, 4th ed., Wiley.
- **Apple Vision 3D body pose** — Apple, *Explore 3D body pose and person segmentation in Vision*, WWDC23. `VNDetectHumanBodyPose3DRequest` documentation.

## Retargeting / evaluation
- Two-vector frame alignment (TRIAD) — Black H. D. (1964). *A passive system for determining the attitude of a satellite.* AIAA Journal 2(7).
- Procrustes alignment for PA-MPJPE — Gower J. C. (1975). *Generalized Procrustes analysis.* Psychometrika 40; metric usage as in Ionescu C. et al. (2014), *Human3.6M*, IEEE TPAMI.

## Gaussian splatting
- Kerbl B., Kopanas G., Leimkühler T., Drettakis G. (2023). *3D Gaussian Splatting for Real-Time Radiance Field Rendering.* ACM TOG (SIGGRAPH) 42(4).
- **Spark** (World Labs) — three.js Gaussian splat renderer. https://sparkjs.dev
- **SplatTransform / SOG** (PlayCanvas) — splat filtering, merge-based decimation, SOG compression. https://github.com/playcanvas/splat-transform
- **GDGS** (ReconWorldLab) — Gaussian splatting for Godot 4, Raster backend. https://github.com/ReconWorldLab/godot-gaussian-splatting

## Software
- Blender 5.3 (glTF 2.0 / FBX exporters, NLA) — https://www.blender.org
- Godot Engine 4.8 — https://godotengine.org
- three.js r181 — https://threejs.org · WebXR Device API (W3C)
- Vite 7 — https://vite.dev
- RTMLib — https://github.com/Tau-J/rtmlib · ONNX Runtime — https://onnxruntime.ai

## Assets
- Scene: *Capitoline Museum Courtyard* by David Fletcher — https://superspl.at/scene/5ab604fa — CC BY 4.0
- Mannequin: *Y Bot* — Mixamo (Adobe)
- Mocap data: CALIPSO / Université Paris 8 exercise dataset (Qualisys Miqus, 6 cameras)
