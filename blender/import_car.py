"""Car import tool: turns a downloaded full-car model into the five GLB parts this project uses. Needs Python 3.13 with
bpy==5.3.1, numpy, scipy and pillow; Node.js makes it faster but is optional.

  import_car.py auto MODEL_OR_ARCHIVE --out NEW_FOLDER [--fix overrides.json] [--parts exterior,wheels]
      Does everything in one command. The new folder will contain comparison.png, report.txt (what was not recognized),
      overrides.json (edit it and run again), assets/ (the split models) and web/ (ready to play)

Step by step, for fine-tuning:
  import_car.py inspect MODEL --out FOLDER
      Inspection: numbered overview sheets, report.txt and a draft map.json
  import_car.py pick FOLDER IMAGE.png x,y [x,y ...]
      Looks up the object, piece, material and coordinates at a pixel of an overview sheet
  import_car.py build MODEL --map map.json --out assets/ [--fix overrides.json] [--parts exterior,wheels]
                      [--interior assets/]

Common options:
  --inner FILE_NAME  which model to use when the archive holds several
  --hidden           include hidden objects
  --subsurf N        subdivision levels
  --quick            fewer images

Downloaded files are treated as untrusted data: scripts inside them are never run, archives with paths that escape the
target folder are rejected, and textures are read only from inside the package.
"""

import argparse, os, sys, time

# Restart in isolated mode: load no Python files from the current folder or the model's folder, and always use UTF-8
if not (sys.flags.isolated and sys.flags.utf8_mode):
    cmd = [sys.executable, '-I', '-X', 'utf8', '-u', os.path.abspath(__file__), *sys.argv[1:]]
    if os.name == 'nt':
        import subprocess

        sys.exit(subprocess.call(cmd))
    os.execv(sys.executable, cmd)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(HERE, 'import'), HERE, os.path.join(ROOT, 'tools')]


def ready():
    """Say clearly how to install whatever is missing. pip sometimes installs into the user's own folder, which isolated
    mode cannot see, so that folder is added here.
    """
    import importlib.util as u, site

    miss = lambda: [
        n
        for n, m in (('bpy==5.3.1', 'bpy'), ('numpy', 'numpy'), ('scipy', 'scipy'), ('pillow', 'PIL'))
        if u.find_spec(m) is None
    ]
    if miss():
        sys.path.append(site.getusersitepackages())
    if miss():
        sys.exit(
            f'Some packages are missing. Run this first:\n  {sys.executable} -m pip install {" ".join(miss())}\n(bpy is Blender as a Python module, it needs Python 3.13)'
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('inspect')
    a.add_argument('file')
    a.add_argument('--out', required=True)
    a.add_argument('--quick', action='store_true')
    b = sub.add_parser('build')
    b.add_argument('file')
    b.add_argument('--map', required=True)
    b.add_argument('--out', required=True)
    b.add_argument('--parts')
    b.add_argument('--keep', default='', help='GLBs to leave alone, for example details')
    b.add_argument(
        '--interior',
        help='folder with our own dash.glb and cabin.glb, used for the clipping check; default: the --out folder',
    )
    b.add_argument('--quick', action='store_true')
    b.add_argument('--report', help='where the pictures and the report go; default: import_report next to --out')
    b.add_argument('--fix', help='small JSON that is laid over map.json')
    g = sub.add_parser('auto')
    g.add_argument('file')
    g.add_argument('--out', required=True)
    g.add_argument('--fix', help='small JSON with your corrections')
    g.add_argument('--parts', help='replace only these, for example exterior,wheels')
    g.add_argument('--keep', default='')
    g.add_argument('--interior', help='where our own dash.glb and cabin.glb are; default: assets of the project')
    g.add_argument('--project', default=ROOT, help='project folder, the preview page uses its code')
    g.add_argument('--quick', action='store_true')
    for x in (a, b, g):
        x.add_argument('--inner')
        x.add_argument('--hidden', action='store_true')
        x.add_argument('--subsurf', type=int)
    p = sub.add_parser('pick')
    p.add_argument('dir')
    p.add_argument('image')
    p.add_argument('xy', nargs='+')
    o = ap.parse_args()
    t = time.time()
    for k in ('file', 'out', 'map', 'dir', 'interior', 'report', 'fix', 'project'):
        if getattr(o, k, None):
            setattr(o, k, os.path.abspath(getattr(o, k)))
    ready()
    os.chdir(os.path.abspath(os.sep))
    code = 0
    from ic_load import Refuse

    try:
        if o.cmd == 'inspect':
            import ic_inspect

            ic_inspect.run(o)
        elif o.cmd == 'pick':
            import ic_inspect

            ic_inspect.pick(o)
        elif o.cmd == 'auto':
            import ic_auto

            code = ic_auto.run(o)
        else:
            import ic_build

            code = ic_build.run(o)
    except Refuse as e:
        sys.exit(f'Stopped: {e}')
    print(f'Done in {time.time() - t:.0f} s')
    sys.exit(code)


if __name__ == '__main__':
    main()
