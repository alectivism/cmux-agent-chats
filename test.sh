#!/bin/sh
set -eu
CDPATH= cd -- "$(dirname -- "$0")"

/usr/bin/python3 -m unittest discover -s alfred/tests
/usr/bin/python3 -m unittest discover -s sidebars/tests
