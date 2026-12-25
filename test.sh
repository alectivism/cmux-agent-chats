#!/bin/sh
set -eu
CDPATH= cd -- "$(dirname -- "$0")"

/usr/bin/python3 -m unittest discover -s alfred/tests
/usr/bin/python3 -m unittest discover -s sidebars/tests
if command -v node >/dev/null; then
    node --test sidebars/tests/states.test.js
else
    echo "node is missing, skipping the sidebar state tests."
fi
