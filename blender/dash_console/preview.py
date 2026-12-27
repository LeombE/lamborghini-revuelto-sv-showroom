"""Build only the center tunnel section, to view it and count its faces on its own.
Usage: bpy blender/dash_console/preview.py -> assets/_console_only.glb (not shipped)
"""

import sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
[sys.path.insert(0, p) for p in (B, os.path.join(B, 'dash'), HERE)]
import bpy, common as cm
from kit import *
from params import *
from console import tunnel, console

cm.reset()
OFF[:] = SHIFT
tunnel()
console()
build()
cm.export(os.path.join(B, '..', 'assets', '_console_only.glb'))
for o in bpy.context.scene.objects:
    if o.type == 'MESH':
        o.data.calc_loop_triangles()
        print(f'  {o.parent.name if o.parent else "-":<14}{o.name:<28}{len(o.data.loop_triangles)}')
