# Use of AI in this project

The project was built with **Claude Code** (Anthropic, model *Claude Opus 5.5*), running as a coding
agent in the Claude desktop app on the development Mac, inside a sandbox (no network, no GPU, no writes
outside the project folder). This page states what the agent did, what stayed human, and how the
results were checked — so the work can be judged for what it is.

## Division of work

| Human (author) | AI agent (Claude Code) |
|---|---|
| Read the brief, set constraints (local-first, 16 GB Mac, no deletion of files, one monorepo, Pose2Sim stops before OpenSim) | Proposed the pipeline and the engine comparison (Godot+GDGS / Electron / native / Bevy) with risks |
| Chose engine (Godot + GDGS, Electron fallback), mannequin (Y Bot), benchmark (Apple Vision), quick-vs-proper fixes | Wrote all scripts and app code: `pipeline/*`, `benchmark/*`, `web/*`, `desktop/godot/*.gd`, configs, CI workflow, docs drafts |
| Downloads that needed an account or network: Mixamo Y Bot, the splat scene, RTMLib models, npm packages, GDGS clone, Godot export templates | Ran the processing it could run in the sandbox: Pose2Sim, Blender retarget, splat analysis and conversion, Godot headless import, browser checks of the web viewer |
| Created the conda env and `git init`; ran the Godot editor, the macOS export and GitHub operations in their own terminal | Diagnosed failures from logs and measurements and proposed fixes; asked before any overwrite |
| Visual acceptance: watched the web and desktop builds, reported the floating mannequin and confirmed fixes | Measured what the eye reported (mesh height per frame, local floor height, decoded splat positions) |

## How the AI's output was verified

The agent was not trusted on its word; every stage has a numeric or visual check that is reproducible:

* **Calibration**: the converted Qualisys calibration equals the provided toml (Δ ≈ 1e-16).
* **Pose2Sim**: reprojection error from Pose2Sim's own logs (8.6 / 8.8 px); bone-length CV and jitter
  from `benchmark/evaluate.py`.
* **Retarget**: joint-to-keypoint distances (`03b`), stick-figure overlays (`03c`), per-frame lowest
  mesh point vs. floor, and the list of glTF animation clips.
* **Scene**: RANSAC floor fit and plots (`04a`), local floor map (`04c`); in Godot, a headless check that
  the floor under the dancer lands at y = −0.002 m (`_check_floor.gd`).
* **Apps**: the web viewer was driven in a browser (take switching, scrubbing, console errors, narrow
  mobile viewport); the desktop app was launched and judged by the author.

## Where the AI got it wrong, and how it was caught

* **Floating mannequin** (caught by the author in the web preview). The agent's first grounding was
  "correct" by its own metric but looked wrong. Measurements showed two independent causes the agent had
  missed: the courtyard paving is dished (local floor 15.5 cm below the global plane), and the rigid,
  untracked hands were driving the ground offset of the floor-work take. Both were fixed; the author
  chose the quick hand fix over a longer per-frame solve, and the remaining finger penetration is
  documented.
* **Desktop scene offset** (caught by the author: mannequin ~3 m above the floor in Godot). The agent had
  assumed GDGS kept file coordinates; reading the importer showed it recentres splats on their centroid.
  The offset was measured point-by-point and compensated.
* **Stale import** (caught by the author's question): Godot was still playing a cached copy of the
  previous animation; re-imported and checked by file hash.
* Smaller ones caught by the agent's own checks: video/camera ordering, a stray Mixamo clip in the GLB,
  GDGS claiming `.glb` files, HUD overflow on phones.

## Limits of this use

* The agent could not see GPU-rendered output inside its sandbox (no Metal): Blender renders were
  replaced by numeric QA, and Godot rendering was judged by the author.
* The Apple Vision benchmark could not run in the sandbox (Neural Engine unavailable) and is pending.
* Literature references in `REFERENCES.md` were suggested by the agent and should be read as pointers;
  they were not used to generate results.
