#!/bin/bash
# Rebuilds all five car models in assets/ from the scripts in blender/ and checks them. Needs a few seconds on 4 cores.
. "$(dirname "$0")/env.sh"
cd "$ROOT"

part() {
  "$BPY" "blender/$1.py" > "$WORK/$1.log" 2>&1 || { tail -15 "$WORK/$1.log"; echo "blender/$1.py failed"; return 1; }
  python3 tools/check_glb.py "assets/$1.glb" "$1" | cut -c1-200
}

bash tools/build_ext.sh & a=$!
bash tools/build_dash.sh & b=$!
part cabin & c=$!
part wheels & d=$!
bad=0
for job in $a $b $c $d; do wait $job || bad=1; done
exit $bad
