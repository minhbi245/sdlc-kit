#!/bin/sh
exec python3 "$(dirname "$0")/../../checks.py" gate-awareness --repo "$PWD"
