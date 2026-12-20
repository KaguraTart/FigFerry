#!/usr/bin/env bash
# Run from the repository root, in a private virtual display.
set -euo pipefail
if [[ $# -ne 1 || -e "$1" ]]; then
  echo "Pass a new test directory" >&2
  exit 2
fi
mkdir -m 700 "$1"
out=$(cd "$1" && pwd)
export FIGFERRY_HOME="$out/state"
python3 -m figferry create examples/uav.json --format pptx -o "$out/demo" >"$out/create.json"
export FF_TEST_DIR="$out"
xvfb-run -a -s "-screen 0 1440x900x24" bash <<'VIRTUAL'
set -euo pipefail
out="$FF_TEST_DIR"
pipe="figferry_$$_$RANDOM"
profile=$(python3 -c 'from pathlib import Path;import os;print((Path(os.environ["FF_TEST_DIR"])/"profile").as_uri())')
soffice "-env:UserInstallation=$profile" "--accept=pipe,name=$pipe;urp;StarOffice.ComponentContext" --impress --norestore --nologo "$out/demo.pptx" >"$out/app.log" 2>&1 &
office=$!
trap 'kill "$office" 2>/dev/null || true' EXIT
probe=(python3 -m figferry impress --pipe "$pipe" --document "$out/demo.pptx")
for i in {1..15}; do
    if "${probe[@]}" >"$out/before.json" 2>"$out/connect.log"; then break; fi
    sleep 1
done
if [[ ! -s "$out/before.json" ]]; then cat "$out/connect.log"; exit 1; fi
revision=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["revision"])' "$out/before.json")
sleep 1
import -window root "$out/before.png"
"${probe[@]}" --id assignment --text 任务匹配 --revision "$revision" | tee "$out/edit.json"
sleep 1
import -window root "$out/after.png"
if "${probe[@]}" --id assignment --text stale --revision "$revision" >"$out/retry.json" 2>"$out/retry.log"; then
    echo "Unexpected success on stale version" >&2
    exit 1
fi
grep -q 'Inspect again' "$out/retry.log"
"${probe[@]}" >"$out/after.json"
python3 - <<'PY'
import json, os
from pathlib import Path
d = Path(os.environ["FF_TEST_DIR"])
before, after = (json.loads((d/(name+".json")).read_text()) for name in ("before","after"))
assert before["visible"] and after["visible"] and before["instance"] == after["instance"]
assert len(before["objects"]) == len(after["objects"]) == 66
changed=[(a["id"],a["text"],b["text"]) for a,b in zip(before["objects"],after["objects"]) if a!=b]
assert changed==[("assignment","任务指派","任务匹配")],changed
assert (d/"before.png").read_bytes() != (d/"after.png").read_bytes()
print("Verified one in-memory change and a rejected stale write",changed)
PY
VIRTUAL
