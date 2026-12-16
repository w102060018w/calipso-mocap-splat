#!/usr/bin/env python3
"""
Step 01 — Build the Pose2Sim working directory from the provided CALIPSO data.

Source (read-only, never modified): ../261210_Data_Exos/
Target (gitignored):               data/P2S/

    data/P2S/
      Config.toml                  verbatim copy of the provided session config
      calibration/calibration.qca.txt   Qualisys QTM calibration (Pose2Sim converts it)
      Trial_1/Config.toml          trial-level overrides (see TRIAL_CONFIG below)
      Trial_1/videos/cam_<serial>.avi
      Trial_2/...

Why rename the videos?
Pose2Sim sorts the cameras of the calibration file by name (here the Miqus serial
numbers 36527 < 36528 < ... < 36562) and sorts the videos by file name. The original
names ("VideoTrial 1_Miqus_1_36562.avi") would sort by Miqus index (1..6), which does
NOT match the serial order -> wrong camera/video pairing. Naming the copies
cam_<serial>.avi makes both orders identical.

Safety: files are only copied (shutil.copy2). An existing destination file is never
overwritten; it is skipped if it already has the same size, otherwise the script stops.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SRC = REPO.parent / "261210_Data_Exos"
DEFAULT_DST = REPO / "data" / "P2S"

VIDEO_RE = re.compile(r"VideoTrial[ _-]?(\d+)_Miqus_\d+_(\d+)\.avi$", re.IGNORECASE)

TRIAL_CONFIG = """\
# Trial-level overrides (merged on top of ../Config.toml by Pose2Sim).
# The session Config.toml is kept as a verbatim copy of the one provided with the data.
#
# Notes for this dataset (Qualisys Miqus, 6 cams, 25 fps, hardware-synchronised):
# - synchronization step is skipped in pipeline/02_run_pose2sim.py (cameras are genlocked).
# - kinematics (OpenSim) is not run: the pipeline stops after marker augmentation.

[pose]
save_video = 'to_video'   # annotated 2D videos, useful for visual QA / documentation
# 'auto' picks ONNXRuntime + CoreML on Apple Silicon. CoreML compiles the model into the
# system temp dir (/var/folders/...), which is blocked in sandboxed runs -> force CPU.
# Outside a sandbox, 'auto' works and is faster.
device = 'CPU'
backend = 'onnxruntime'
run_pose_editor = false   # Pose2Sim >= 0.10 opens a Tk GUI editor after 2D estimation -> crashes headless
overwrite_pose = false    # reuse existing 2D json (makes re-runs resumable)
"""


def copy_safe(src: Path, dst: Path) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        if dst.stat().st_size == src.stat().st_size:
            return "skip (exists)"
        sys.exit(f"Refusing to overwrite {dst} (different size). Inspect it manually.")
    shutil.copy2(src, dst)
    return "copied"


def write_safe(dst: Path, text: str) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        return "skip (exists)"
    dst.write_text(text)
    return "written"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--dst", type=Path, default=DEFAULT_DST)
    ap.add_argument("--trials", type=int, nargs="*", default=[1, 2])
    args = ap.parse_args()

    src, dst = args.src.resolve(), args.dst.resolve()
    if not src.is_dir():
        sys.exit(f"Source folder not found: {src}")

    print(f"Source: {src}\nTarget: {dst}\n")
    print("Config.toml           ->", copy_safe(src / "Config.toml", dst / "Config.toml"))
    print("calibration.qca.txt   ->", copy_safe(src / "calibration" / "calibration.qca.txt",
                                               dst / "calibration" / "calibration.qca.txt"))

    n = 0
    for f in sorted(src.glob("*.avi")):
        m = VIDEO_RE.search(f.name)
        if not m:
            print(f"  ignored: {f.name}")
            continue
        trial, serial = int(m.group(1)), m.group(2)
        if trial not in args.trials:
            continue
        tdir = dst / f"Trial_{trial}"
        write_safe(tdir / "Config.toml", TRIAL_CONFIG)
        status = copy_safe(f, tdir / "videos" / f"cam_{serial}.avi")
        print(f"  {f.name:40s} -> Trial_{trial}/videos/cam_{serial}.avi  [{status}]")
        n += 1

    expected = 6 * len(args.trials)
    if n != expected:
        sys.exit(f"Expected {expected} videos, found {n}.")
    print(f"\nOK: {n} videos ready in {dst}")


if __name__ == "__main__":
    main()
