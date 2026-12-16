# Use of AI in this project

The project was built with **Claude Code** (Anthropic, model *Claude Opus 5.5*), running as a coding
agent inside a sandbox.

## How we collaborated

I worked with the agent as a pair: I set the direction and judged the result, and the agent did most of
the implementation in between. The main goal is to keep everything in one reproducible repository. The agent and I together proposed a pipeline and
compared possible desktop engines with their risks; I made the decisions (Godot + GDGS with an Electron
fallback, the Mixamo Y Bot, Apple Vision[TBD] as a benchmark) and iterate with agent before any architectural
change.

During the finalization stage, the feedback loop with agent is also useful. I watched every build and
reported what was wrong (the floating mannequin, the scene offset in Godot); the agent turned each
observation into measurements, explained the cause, and proposed options with their cost, and I chose
between a quick and a proper fix. Nothing was considered done until I had seen it working.

## How the AI's output was verified

Every stage has a numeric or visual check that I can reproduce:

* **Calibration**: the converted Qualisys calibration equals the provided toml (Δ ≈ 1e-16).
* **Pose2Sim**: reprojection error from Pose2Sim's own logs (8.6 / 8.8 px); bone-length CV and jitter
  from `benchmark/evaluate.py`.
* **Retarget**: joint-to-keypoint distances (`03b`), stick-figure overlays (`03c`), per-frame lowest
  mesh point vs. floor, and the list of glTF animation clips.
* **Scene**: RANSAC floor fit and plots (`04a`), local floor map (`04c`); in Godot, a headless check that
  the floor under the dancer lands at y = −0.002 m (`_check_floor.gd`).
* **Apps**: the web viewer was driven in a browser (take switching, scrubbing, console errors, narrow
  mobile viewport); the desktop app was launched and judged by me.

## Where the AI got it wrong, and how it was caught

* **Floating mannequin** (caught by me in the web preview). The agent's first grounding was
  "correct" by its own metric but looked wrong. Measurements showed two independent causes the agent had
  missed: the courtyard paving is dished (local floor 15.5 cm below the global plane), and the rigid,
  untracked hands were driving the ground offset of the floor-work take. Both were fixed; I
  chose the quick hand fix over a longer per-frame solve, and the remaining finger penetration is
  documented.
* **Desktop scene offset** (caught by me: mannequin ~3 m above the floor in Godot). The agent had
  assumed GDGS kept file coordinates; reading the importer showed it recentres splats on their centroid.
  The offset was measured point-by-point and compensated.
* **Stale import** (caught by me): Godot was still playing a cached copy of the
  previous animation; re-imported and checked by file hash.
* Smaller ones caught by the agent's own checks: video/camera ordering, a stray Mixamo clip in the GLB,
  GDGS claiming `.glb` files, HUD overflow on phones.

## References

* Literature references in `REFERENCES.md` were suggested by the agent and should be read as pointers;
  they were not used to generate results.
