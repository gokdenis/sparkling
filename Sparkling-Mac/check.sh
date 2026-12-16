#!/bin/bash
set -eu
cd "$(dirname "$0")"
/usr/bin/python3 -B -m unittest -v test_reader test_session_mac test_reliability test_student test_09 test_091 test_lab
bash build.sh test
testapp=".build/Sparkling Local Test.app/Contents/MacOS/Sparkling"
fixture=$(mktemp -d)
mkdir -p "$fixture/empty/Exports" "$fixture/keyboard" "$fixture/a11y/Exports"
/usr/bin/python3 -B - "$fixture" <<'PY'
import json
import sys
from pathlib import Path
from test_reader import make
root=Path(sys.argv[1])/'.labport'
payload={'cells':[{'outputs':[{'output_type':'stream','text':'<img src=x onerror=alert(1)>'}]}]}
make(root,files={'<demo>.ipynb':json.dumps(payload).encode()})
bad=make(root,stamp='20261215T163215789040Z')
(bad/'files/notes.py').write_text('changed')
make(root,'other')
PY
"$testapp" "$fixture/check.png" "$PWD/test.js" --fixture "$fixture" --compact
"$testapp" "$fixture/empty.png" "$PWD/empty.js" --fixture "$fixture/empty"
/usr/bin/python3 -B -c 'from test_session_mac import setup; from pathlib import Path; import sys; setup(Path(sys.argv[1]))' "$fixture/empty"
test -s "$fixture/empty/Exports/Wave-lab-20261215-141200/Waves.ipynb"
test ! -e "$fixture/empty/.labport"
touch "$fixture/empty/rotate"
echo 'print(42)' > "$fixture/empty/local-course.py"
"$testapp" "$fixture/session.png" "$PWD/tests/session.js" --fixture "$fixture/empty" --compact
"$testapp" "$fixture/sample.png" "$PWD/tests/sample.js" --fixture "$fixture" --sample
"$testapp" "$fixture/small.png" "$PWD/tests/sample.js" --fixture "$fixture" --sample --compact
"$testapp" "$fixture/focus.png" "$PWD/tests/focus.js" --fixture "$fixture/keyboard" --sample --compact
"$testapp" "$fixture/tools.png" "$PWD/tests/tools.js" --fixture "$fixture/empty" --no-tools
"$testapp" "$fixture/a11y.png" "$PWD/tests/a11y.js" --fixture "$fixture/a11y"
echo "Test captures in $fixture"
