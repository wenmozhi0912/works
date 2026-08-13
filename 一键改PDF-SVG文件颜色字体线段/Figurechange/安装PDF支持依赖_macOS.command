#!/bin/sh
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ ! -f "$SCRIPT_DIR/Install_Figurechange_macOS.command" ]; then
  printf '%s\n' '[ERROR] PACKAGE_INCOMPLETE'
  printf '%s\n' 'Extract the complete Figurechange ZIP before running the installer.'
  exit 11
fi
exec /bin/sh "$SCRIPT_DIR/Install_Figurechange_macOS.command" "$@"
