"""Debug tool: enlarge a region of a photo and draw a pixel coordinate grid over it, so points are easy to read off.
Usage: bpy zoom.py <photo number> x0 y0 x1 y1 [zoom factor] [grid spacing]
"""

import os, sys
from PIL import Image, ImageDraw

# Folder for photos and screenshots, see tools/env.sh
WORK = os.environ.get('WORK') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '.work')
n, x0, y0, x1, y1 = sys.argv[1], *map(int, sys.argv[2:6])
k = float(sys.argv[6]) if len(sys.argv) > 6 else 2
g = int(sys.argv[7]) if len(sys.argv) > 7 else 50
im = Image.open(n if '/' in n else f'{WORK}/ref/p/{n}.jpg').convert('RGB').crop((x0, y0, x1, y1))
im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
d = ImageDraw.Draw(im)
for x in range((x0 // g + 1) * g, x1, g):
    X = (x - x0) * k
    d.line([(X, 0), (X, im.height)], fill=(255, 255, 0) if x % (g * 2) == 0 else (0, 255, 255), width=1)
    [d.text((X + 2, yy), str(x), fill=(255, 255, 0)) for yy in (2, im.height // 3, 2 * im.height // 3, im.height - 12)]
for y in range((y0 // g + 1) * g, y1, g):
    Y = (y - y0) * k
    d.line([(0, Y), (im.width, Y)], fill=(255, 255, 0) if y % (g * 2) == 0 else (0, 255, 255), width=1)
    [d.text((xx, Y + 2), str(y), fill=(255, 255, 0)) for xx in (2, im.width // 3, 2 * im.width // 3, im.width - 30)]
out = f'{WORK}/shots/body_a/zoom_{n.split("/")[-1].split(".")[0]}_{x0}_{y0}.png'
im.save(out)
print(out)
