#!/usr/bin/env python3
"""
Step 02 — Run Pose2Sim on data/P2S (all trials, batch mode).

Steps run:   calibration (convert Qualisys .qca.txt) -> poseEstimation (RTMLib, HALPE_26)
             -> personAssociation -> triangulation -> filtering (Butterworth 6 Hz)
             -> markerAugmentation (LSTM, onnxruntime)
Skipped:     synchronization (Qualisys Miqus cameras are hardware-synchronised)
             kinematics      (OpenSim not installed, by design)

Outputs per trial (Pose2Sim defaults):
  Trial_N/pose/              2D keypoints (OpenPose json) + annotated videos
  Trial_N/pose-3d/*.trc      3D keypoints: raw, filtered, filtered + augmented markers
"""
import argparse
import os
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT = REPO / "data" / "P2S"

STEPS = ["calibration", "poseEstimation", "personAssociation",
         "triangulation", "filtering", "markerAugmentation"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    ap.add_argument("--steps", nargs="*", default=STEPS, choices=STEPS,
                    help="subset of steps to run (default: all)")
    ap.add_argument("--trial", help="run a single trial folder (e.g. Trial_1) instead of the whole batch")
    args = ap.parse_args()
    if args.trial and "calibration" in args.steps:
        ap.error("calibration is a session-level step: run it without --trial")

    # Keep every cache inside the repo (tools/ is gitignored) so nothing is written to $HOME,
    # and run headless (no Qt windows / plots).
    cache = REPO / "tools" / "cache"
    os.environ.setdefault("XDG_CACHE_HOME", str(cache))            # rtmlib ONNX models
    os.environ.setdefault("MPLCONFIGDIR", str(cache / "matplotlib"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MPLBACKEND", "Agg")

    from Pose2Sim import Pose2Sim  # imported late so --help works without the env

    project = args.project.resolve()
    # Pose2Sim resolves the session/trials from the cwd (root = batch, trial folder = single trial)
    os.chdir(project / args.trial if args.trial else project)
    t0 = time.time()
    for step in args.steps:
        print(f"\n===== {step} =====", flush=True)
        ts = time.time()
        getattr(Pose2Sim, step)()
        print(f"===== {step} done in {time.time() - ts:.1f}s =====", flush=True)
    print(f"\nAll steps done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
