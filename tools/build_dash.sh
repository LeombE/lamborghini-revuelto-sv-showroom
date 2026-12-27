#!/bin/bash
# Rebuilds dashboard, steering wheel and center console: assets/dash.glb
. "$(dirname "$0")/env.sh"
one_at_a_time build_dash

out=$("$BPY" blender/dash.py 2>&1)
if echo "$out" | grep -qE "Error|Traceback"; then
  echo "$out" | tail -15
  echo "blender/dash.py failed"
  exit 1
fi
python3 tools/check_glb.py assets/dash.glb dash | cut -c1-200
