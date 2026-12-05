#!/bin/sh
exec python3 "$(dirname "$0")/../../checks.py" spec-failure-modes --repo "$PWD"
