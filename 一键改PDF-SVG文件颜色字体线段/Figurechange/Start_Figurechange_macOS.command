#!/bin/sh
set -u

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SETUP="$SCRIPT_DIR/runtime/figurechange_setup.py"
SERVER="$SCRIPT_DIR/figure_palette_mapper_server.py"
INSTALLER="$SCRIPT_DIR/Install_Figurechange_macOS.command"
export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8
VENV_PY="$SCRIPT_DIR/.figurechange-venv/bin/python3"
if [ ! -x "$VENV_PY" ]; then
  VENV_PY="$SCRIPT_DIR/.figurechange-venv/bin/python"
fi

pause_for_user() {
  if [ "${FIGURECHANGE_NO_PAUSE-}" != "1" ]; then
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

if [ ! -f "$SETUP" ] || [ ! -f "$SERVER" ] || [ ! -f "$SCRIPT_DIR/figure_palette_mapper.html" ]; then
  printf '%s\n' '[ERROR] PACKAGE_INCOMPLETE'
  printf '%s\n' 'Extract the complete Figurechange ZIP before running the launcher.'
  pause_for_user
  exit 11
fi

if [ ! -x "$VENV_PY" ] || ! "$VENV_PY" "$SETUP" verify --root "$SCRIPT_DIR" >/dev/null 2>&1; then
  printf '%s\n' 'Preparing the private Figurechange Python environment...'
  /bin/sh "$INSTALLER" --from-launcher || {
    printf '%s\n' '[ERROR] RUNTIME_SETUP_FAILED'
    printf 'See %s/figurechange_install.log for the exact cause.\n' "$SCRIPT_DIR"
    pause_for_user
    exit 1
  }
  if [ -x "$SCRIPT_DIR/.figurechange-venv/bin/python3" ]; then
    VENV_PY="$SCRIPT_DIR/.figurechange-venv/bin/python3"
  else
    VENV_PY="$SCRIPT_DIR/.figurechange-venv/bin/python"
  fi
fi

printf '%s\n' 'Starting Figurechange 2.9.0...'
printf '%s\n' 'Keep this window open while editing.'
cd "$SCRIPT_DIR" || exit 1
exec "$VENV_PY" "$SERVER" --log-file "$SCRIPT_DIR/figurechange_start.log" "$@"
