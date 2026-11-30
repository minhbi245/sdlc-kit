#!/usr/bin/env bash
# sdlc-kit: uninstall — xem README.md
set -euo pipefail
KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
command -v python3 >/dev/null || { echo "[err] Cần python3 (3.8+)"; exit 1; }
exec python3 "$KIT_DIR/lib/sdlc_kit.py" uninstall "$@"
