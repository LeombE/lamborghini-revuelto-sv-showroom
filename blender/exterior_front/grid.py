"""Enlarge a region of a photo and draw a pixel coordinate grid over it, so that feature point pixels can be read by
eye.
Usage: bpy grid.py <photo number> x0 y0 x1 y1 [zoom factor] [grid spacing] [output]
"""

import os, sys
from PIL import Image, ImageDraw

# Folder for photos and screenshots, see tools/env.sh
WORK = os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.work')
REF = f'{WORK}/ref/p/'
OUT = f'{WORK}/shots/front/g/'
n, x0, y0, x1, y1 = sys.argv[1], *map(int, sys.argv[2:6])
k = float(sys.argv[6]) if len(sys.argv) > 6 else 2
g = int(sys.argv[7]) if len(sys.argv) > 7 else 50
im = Image.open(REF + n + '.jpg').convert('RGB').crop((x0, y0, x1, y1))
im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
d = ImageDraw.Draw(im, 'RGBA')
for x in range((x0 // g + 1) * g, x1, g):
    X = (x - x0) * k
    d.line([X, 0, X, im.height], fill=(255, 255, 0, 110 if x % (g * 2) == 0 else 60))
    d.text((X + 2, 2), str(x), fill=(255, 255, 0, 255))
    d.text((X + 2, im.height - 12), str(x), fill=(255, 255, 0, 255))
for y in range((y0 // g + 1) * g, y1, g):
    Y = (y - y0) * k
    d.line([0, Y, im.width, Y], fill=(0, 255, 255, 110 if y % (g * 2) == 0 else 60))
    d.text((2, Y + 2), str(y), fill=(0, 255, 255, 255))
    d.text((im.width - 28, Y + 2), str(y), fill=(0, 255, 255, 255))
o = sys.argv[8] if len(sys.argv) > 8 else OUT + f'{n}_{x0}_{y0}.jpg'
im.save(o, quality=88)
print(o)
