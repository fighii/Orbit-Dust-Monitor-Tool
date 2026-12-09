#!/usr/bin/env bash
# =====================================================================
#  Orbit Dust Monitor Tool - Launcher Utama (Linux / macOS)
#  Cara pakai:  bash script/start.sh
# =====================================================================

cd "$(dirname "$0")/.." || exit 1

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1; then
    PY="$c"
    break
  fi
done

if [ -z "$PY" ]; then
  echo
  echo " Python 3.8 atau lebih baru belum terpasang."
  echo "   Ubuntu/Debian : sudo apt install python3 python3-venv python3-pip"
  echo "   Fedora        : sudo dnf install python3"
  echo "   Arch          : sudo pacman -S python"
  echo
  exit 1
fi

"$PY" "$(pwd)/script/automation_plot/launcher.py" "$@"
status=$?
if [ $status -ne 0 ]; then
  echo
  echo " Program berhenti dengan error. Periksa pesan di atas."
fi
exit $status
