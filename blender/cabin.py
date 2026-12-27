"""Revuelto SV cabin: seats, door cards, headliner, pillar trim, rear bulkhead, carpet, sills, seat belts, rear-view
mirror → assets/cabin.glb
Run: python blender/cabin.py        (build only some parts: CABIN_ONLY=seat,door ...)
"""

import os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C
from cabin import seat, door, trim

OUT = os.path.join(HERE, '..', 'assets', 'cabin.glb')
SEAT_X = 0.37  # Seat centerline
PIVOT = (0.9163, 0.6845, 1.0396)  # A point on the door hinge axis (same as door.pivot in js/config.js)
ONLY = set(filter(None, os.environ.get('CABIN_ONLY', '').split(',')))
want = lambda k: not ONLY or k in ONLY

t0 = time.time()
C.reset()
if want('seat'):
    sl = C.empty('seat_L', (SEAT_X, 0, 0))
    objs = seat.build(sl, 'seat_L')
    sr = C.empty('seat_R', (-SEAT_X, 0, 0))
    for o in objs:
        C.mirrored(o, o.name.replace('seat_L', 'seat_R'), sr)
    print('seats', round(time.time() - t0, 1), 's', C.tris())
if want('door'):
    door.build(PIVOT)
    print('door cards', round(time.time() - t0, 1), 's', C.tris())
if want('trim'):
    trim.build(SEAT_X)
    print('trim', round(time.time() - t0, 1), 's', C.tris())
C.export(OUT)
