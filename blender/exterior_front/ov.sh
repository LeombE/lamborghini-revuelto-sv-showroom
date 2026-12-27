#!/bin/bash
# Lays the current exterior.glb over a photo: ov.sh <photo number> "x:y:w:h crop" [mode] [blend]
# Writes to shots/front/ov: <number>_{overlay,compare,model}.png and the crops <number>c.jpg (overlay),
# <number>m.jpg (model) and <number>s.jpg (photo above, model below)
. "$(dirname "$0")/../../tools/env.sh"
cd "$ROOT"
n=${1%%:*}   # photo
cn=${1##*:}  # camera, when it differs from the photo: ov.sh <photo>:<camera>
O=$WORK/shots/front/ov
cam=$(python3 -c "import json; print(json.dumps(json.load(open('blender/exterior_front/cams.json'))['$cn']))")
tools/heavy.sh node tools/glbview.cjs --glb assets/exterior.glb --photo "$WORK/ref/p/$n.jpg" --cam "$cam" \
  --mode "${3:-shaded}" --blend "${4:-0.5}" --floor false --prefix "${n}_" --out "$O" > /dev/null
cd "$O"
IFS=: read -r x y w h <<< "$2"
ffmpeg -v error -y -i "${n}_overlay.png" -vf "crop=$w:$h:$x:$y" "${n}c.jpg"
ffmpeg -v error -y -i "${n}_model.png" -vf "crop=$w:$h:$x:$y" "${n}m.jpg"
ffmpeg -v error -y -i "$WORK/ref/p/$n.jpg" -i "${n}m.jpg" \
  -filter_complex "[0]crop=$w:$h:$x:$y[a];[a][1]vstack" "${n}s.jpg"
