"""Draw fpts.CURVES on a photo to check them: bpy chk.py <photo number> x0 y0 x1 y1 <zoom factor>. Photo 33 shows the
right side, so x is negated automatically. Output: shots/front/g/chk_<number>.jpg
"""

import sys, json, numpy as np, os
from PIL import Image, ImageDraw

# Folder for photos and screenshots, see tools/env.sh
WORK = os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.work')
H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
import fpts
from tri import Cam

n, _, cn = sys.argv[1].partition(':')
cn = cn or n
x0, y0, x1, y1 = map(int, sys.argv[2:6])
k = float(sys.argv[6]) if len(sys.argv) > 6 else 3
cam = Cam(json.load(open(H + '/cams.json'))[cn])
s = -1 if n in ('33', '14') else 1
im = Image.open(f'{WORK}/ref/p/{n}.jpg').convert('RGB').crop((x0, y0, x1, y1))
im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
d = ImageDraw.Draw(im)
COL = [(0, 255, 0), (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 128, 0), (120, 160, 255)]
for i, (name, pts) in enumerate(fpts.CURVES.items()):
    q = [tuple((cam.proj(np.array(p, float) * [s, 1, 1]) - [x0, y0]) * k) for p in pts]
    d.line(q, fill=COL[i % 6], width=1)
    d.text((q[0][0] + 3, q[0][1] - 10), name, fill=COL[i % 6])
out = f'{WORK}/shots/front/g/chk_{n}.jpg'
im.save(out, quality=90)
print(out)
