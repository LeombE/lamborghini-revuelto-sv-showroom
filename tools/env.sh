# Two locations used by the scripts in tools/. Set them beforehand or keep the defaults:
#   BPY   the Python that has the Blender module, default python3 (run pip install bpy==5.3.1 once)
#   WORK  folder for photos, screenshots and temporary files, default .work in the project
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$ROOT/tools/env.local.sh" ] && . "$ROOT/tools/env.local.sh"
# Messages in English, whatever language the system uses
export LC_ALL=C LANGUAGE=en
export BPY="${BPY:-python3}" WORK="${WORK:-$ROOT/.work}"
mkdir -p "$WORK"

# Let only one copy of the same build script run at a time
one_at_a_time() {
  command -v flock > /dev/null && { exec 9> "$WORK/$1.lock"; flock 9; }
  cd "$ROOT"
}
