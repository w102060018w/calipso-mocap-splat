#!/usr/bin/env bash
# Step 05 — Share the web assets with the Godot project (single source of truth).
# Creates relative symlinks desktop/godot/assets/<f> -> web/public/assets/<f>.
# Godot imports through the link; an exported .app embeds the imported data.
# Existing files/links are left untouched.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO/desktop/godot/assets"
for f in scene.json scene.sog mocap.glb; do
  if [ -e "$f" ] || [ -L "$f" ]; then
    echo "keep  $f -> $(readlink "$f" || echo '(regular file)')"
  else
    ln -s "../../../web/public/assets/$f" "$f"
    echo "link  $f -> ../../../web/public/assets/$f"
  fi
done
