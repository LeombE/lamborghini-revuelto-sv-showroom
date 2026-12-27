"""Debug tool: project 3D points/polylines onto a reference photo to check how well they fit.
Usage: bpy overlay.py <photo number>[:<camera name>] [x0 y0 x1 y1 zoom] [--only <name prefix>,..] [options]
Draws every curve from lines.py. --hard adds the hard points, --names labels the curves, --nogrid hides the pixel grid.
--mirror negates x (for photos that show the right side), --both draws both sides.
"""

import os, sys, numpy as np
from PIL import Image, ImageDraw

# Folder for photos and screenshots, see tools/env.sh
WORK = os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.work')
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import cams

a = [x for x in sys.argv[1:] if not x.startswith('--')]
flags = sys.argv[1:]
n, _, cn = a[0].partition(':')
cam = cams.CAMS[cn or n]
box = list(map(float, a[1:5])) if len(a) >= 5 else [0, 0, 1920, 1080]
k = float(a[5]) if len(a) > 5 else 1
only = flags[flags.index('--only') + 1].split(',') if '--only' in flags else None
mir = '--mirror' in flags
both = '--both' in flags
import lines

curves = lines.all_curves()
im = Image.open(f'{WORK}/ref/p/{n}.jpg').convert('RGB').crop(tuple(map(int, box)))
im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
d = ImageDraw.Draw(im)
COL = [(0, 255, 0), (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 128, 0), (120, 160, 255)]


def P(X, s):
    X = np.array(X, float).reshape(-1, 3) * [s, 1, 1]
    return [((x - box[0]) * k, (y - box[1]) * k) for x, y in cams.project(cam, X)]


for i, (name, pts) in enumerate(curves.items()):
    if only and not any(name.startswith(o) for o in only):
        continue
    for s in ([-1] if mir else [1]) if not both else [1, -1]:
        q = P(pts, s)
        d.line(q, fill=COL[i % 6], width=1)
        for x, y in q:
            d.ellipse([x - 1.5, y - 1.5, x + 1.5, y + 1.5], outline=COL[i % 6])
        if '--names' in flags:
            d.text((q[0][0] + 3, q[0][1] - 10), name, fill=COL[i % 6])
if '--hard' in flags:
    for name, p in lines.HARD.items():
        for s in ([-1] if mir else [1]) if not both else [1, -1]:
            ((x, y),) = P(p, s)
            d.line([x - 5, y, x + 5, y], fill=(255, 0, 0))
            d.line([x, y - 5, x, y + 5], fill=(255, 0, 0))
            d.text((x + 4, y + 2), name, fill=(255, 60, 60))
g = 20 if k >= 2 else 50
if '--nogrid' not in flags:
    for x in range((int(box[0]) // g + 1) * g, int(box[2]), g):
        X = (x - box[0]) * k
        d.line([(X, 0), (X, im.height)], fill=(90, 90, 90) if x % 100 else (160, 160, 160), width=1)
        if x % (g * 2) == 0:
            for Y in (2, im.height // 2, im.height - 12):
                d.text((X + 2, Y), str(x), fill=(255, 255, 255))
    for y in range((int(box[1]) // g + 1) * g, int(box[3]), g):
        Y = (y - box[1]) * k
        d.line([(0, Y), (im.width, Y)], fill=(90, 90, 90) if y % 100 else (160, 160, 160), width=1)
        if y % (g * 2) == 0:
            for X in (2, im.width // 2, im.width - 26):
                d.text((X, Y + 1), str(y), fill=(255, 255, 255))
out = f'{WORK}/shots/body_a/ov_{a[0].replace(":", "_")}_{int(box[0])}.png'
im.save(out)
print(out)
