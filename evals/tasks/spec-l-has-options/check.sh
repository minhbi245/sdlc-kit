#!/bin/sh
exec python3 "$(dirname "$0")/../../checks.py" spec-l-has-options --repo "$PWD"
