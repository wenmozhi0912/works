#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SETUP="$SCRIPT_DIR/runtime/figurechange_setup.py"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
SKIP_PAUSE=0
if [ "${1-}" = "--from-launcher" ] || [ "${FIGURECHANGE_NO_PAUSE-}" = "1" ]; then
  SKIP_PAUSE=1
fi

pause_for_user() {
  if [ "$SKIP_PAUSE" -eq 0 ]; then
    printf '\nPress Return to close this window...'
    IFS= read -r _answer
  fi
}

MACHINE=$(uname -m 2>/dev/null || printf '%s' unknown)
if [ "$MACHINE" != "arm64" ] && [ "$MACHINE" != "aarch64" ]; then
  printf '%s\n' '[ERROR] PLATFORM_UNSUPPORTED'
  printf '%s\n' 'Figurechange supports Apple Silicon macOS only. macOS Intel is not included.'
  pause_for_user
  exit 14
fi

if [ ! -f "$SETUP" ]; then
  printf '%s\n' '[ERROR] PACKAGE_INCOMPLETE: runtime/figurechange_setup.py is missing.'
  printf '%s\n' 'Extract the complete Figurechange ZIP before running this installer.'
  pause_for_user
  exit 11
fi

BASE_PY=""
probe_candidate() {
  candidate=$1
  if [ -x "$candidate" ]; then
    candidate_path=$candidate
  elif command -v "$candidate" >/dev/null 2>&1; then
    candidate_path=$(command -v "$candidate")
  else
    return
  fi
  detected=$("$candidate_path" "$SETUP" probe 2>/dev/null) || return
  if [ -n "$detected" ]; then
    BASE_PY=$detected
  fi
}

if [ -n "${FIGURECHANGE_PYTHON-}" ]; then
  probe_candidate "$FIGURECHANGE_PYTHON"
fi

for candidate in \
  python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python3.8 python3 \
  /opt/homebrew/bin/python3 /usr/local/bin/python3 /opt/local/bin/python3 \
  /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 \
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 \
  /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 \
  /Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 \
  /Library/Frameworks/Python.framework/Versions/3.10/bin/python3.10 \
  /Library/Frameworks/Python.framework/Versions/3.9/bin/python3.9 \
  /Library/Frameworks/Python.framework/Versions/3.8/bin/python3.8 \
  /opt/homebrew/opt/python@3.14/bin/python3.14 /usr/local/opt/python@3.14/bin/python3.14 \
  /opt/homebrew/opt/python@3.13/bin/python3.13 /usr/local/opt/python@3.13/bin/python3.13 \
  /opt/homebrew/opt/python@3.12/bin/python3.12 /usr/local/opt/python@3.12/bin/python3.12 \
  /opt/homebrew/opt/python@3.11/bin/python3.11 /usr/local/opt/python@3.11/bin/python3.11 \
  /opt/homebrew/opt/python@3.10/bin/python3.10 /usr/local/opt/python@3.10/bin/python3.10 \
  /opt/homebrew/opt/python@3.9/bin/python3.9 /usr/local/opt/python@3.9/bin/python3.9 \
  /opt/homebrew/opt/python@3.8/bin/python3.8 /usr/local/opt/python@3.8/bin/python3.8 \
  "$HOME/miniforge3/bin/python" "$HOME/miniconda3/bin/python" "$HOME/anaconda3/bin/python"
do
  if [ -z "$BASE_PY" ]; then
    probe_candidate "$candidate"
  fi
done

if [ -z "$BASE_PY" ]; then
  printf '%s\n' '[ERROR] PYTHON_NOT_FOUND_OR_UNSUPPORTED'
  printf '%s\n' 'Install standard GIL-enabled 64-bit CPython 3.8-3.14 from python.org or Homebrew.'
  printf '%s\n' 'Python copies without venv/ensurepip are intentionally rejected.'
  pause_for_user
  exit 10
fi

printf 'Selected Python: %s\n' "$BASE_PY"
"$BASE_PY" "$SETUP" install --root "$SCRIPT_DIR"
status=$?
if [ "$status" -eq 0 ]; then
  printf '%s\n' 'Figurechange 2.9.0 PDF support is ready.'
else
  printf 'Setup failed with status %s.\n' "$status"
  printf 'Details were written to %s/figurechange_install.log\n' "$SCRIPT_DIR"
fi
pause_for_user
exit "$status"
