#!/usr/bin/env bash
# Step 04 — Reduce the source 3DGS scene for real-time use (shared by web + desktop).
#
# Source: "Capitoline Museum Courtyard" by David Fletcher, CC BY 4.0
#         https://superspl.at/scene/5ab604fa  (5.0 M splats, SH degree 3, 1.18 GB)
#
# The geometry is NOT re-oriented here: the Y-down -> Y-up rotation and the floor offset found
# by pipeline/04a_analyze_splat.py are applied as an object transform in the viewers
# (web/public/assets/scene.json), which keeps the SH coefficients exact.
#
# NaN filter -> opacity > 0.05 -> SH <= 1 -> merge-based decimation to 1.5 M -> SOG (~21 MB).
# The same scene.sog is used by three.js/Spark (web) and by Godot/GDGS (desktop, via symlink,
# see pipeline/05_link_assets.sh). ~25 min on an M5 CPU (KD-tree merge of 5 M splats).
# Existing outputs are never overwritten (no -w): splat-transform refuses and the script stops.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC="${1:-$REPO/../Capitoline Museum Courtyard/scene.ply}"
ST="$REPO/web/node_modules/.bin/splat-transform"
GPU="${GPU:-cpu}"   # SOG compression device: GPU adapter index or cpu (no GPU in sandbox/CI)
WEB_N="${WEB_N:-1500000}"

[ -x "$ST" ] || { echo "splat-transform not found: run 'npm install' in web/"; exit 1; }
mkdir -p "$REPO/web/public/assets"

echo "== $SRC -> web/public/assets/scene.sog ($WEB_N splats, SH1)"
"$ST" -g "$GPU" "$SRC" --filter-nan --filter-value opacity,gt,0.05 --filter-harmonics 1 --decimate "$WEB_N" \
      "$REPO/web/public/assets/scene.sog"
ls -lh "$REPO/web/public/assets/scene.sog"
