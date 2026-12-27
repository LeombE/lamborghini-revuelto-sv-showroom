#!/bin/bash
# Rebuilds the outside of the car: assets/exterior.glb first, then assets/details.glb (side marks, license plates,
# mirrors and exhaust are fitted to the new body), and finally checks triangle counts and part names.
. "$(dirname "$0")/env.sh"
one_at_a_time build_ext

run() {
  out=$("$BPY" "$1" 2>&1)
  if echo "$out" | grep -qE "^[A-Za-z]*Error|Traceback"; then
    echo "$out" | tail -15
    echo "$1 failed"
    exit 1
  fi
  echo "$out" | grep -E "WARN|!!" | head -5
}

run blender/exterior.py
python3 tools/check_glb.py assets/exterior.glb exterior | cut -c1-200
run blender/details.py
python3 tools/check_glb.py assets/details.glb details | cut -c1-200
