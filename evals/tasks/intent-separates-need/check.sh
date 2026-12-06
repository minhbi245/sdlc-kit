#!/bin/sh
exec python3 "$(dirname "$0")/../../checks.py" intent-separates-need --repo "$PWD"
