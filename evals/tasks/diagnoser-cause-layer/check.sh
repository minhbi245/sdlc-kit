#!/bin/sh
exec python3 "$(dirname "$0")/../../checks.py" diagnoser-cause-layer --repo "$PWD"
