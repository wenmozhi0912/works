Figurechange 2.9.0 quick start

This release still requires Python. It is not a standalone executable.

1. Extract the complete ZIP. Do not run a launcher from inside the ZIP preview.
2. Install a standard GIL-enabled 64-bit CPython 3.8-3.14 build from python.org. Homebrew Python is also supported on Apple Silicon macOS.
   Python 3.7 and older are not compatible; multiple supported versions may coexist.
3. Windows: double-click Start_Figurechange.cmd.
4. Apple Silicon macOS: double-click Start_Figurechange_macOS.command.

Supported platforms are Windows x64 and Apple Silicon macOS. macOS Intel
is intentionally not included.

The first start creates .figurechange-venv and installs the bundled
PyMuPDF wheel without using the internet. Keep the launcher window open
while editing. Startup output is shown in that window and also written
to figurechange_start.log. Press Ctrl+C or close the launcher window to
stop Figurechange.

The browser opens a localhost URL. Figurechange's own health checks bypass
HTTP/HTTPS proxy settings so a VPN or proxy cannot create duplicate local
servers. If the default browser still blocks loopback, Figurechange retries
in a temporary isolated Chromium window that connects directly only to the
local editor. The startup window reports any remaining failure.

HTTP access logging is asynchronous in 2.9.0, so a slow or corrupted console
cannot hold up the editor's health response. A failed self-check now reports
both raw TCP connectivity and the final HTTP probe result.

Free-threaded and debug Python builds are intentionally rejected because
the bundled PyMuPDF stable-ABI wheels do not support those ABIs. Gradient
or embedded-font PDF export needs Chrome, Edge, Brave, or Chromium. Set
FIGURECHANGE_CHROMIUM to a browser executable when automatic discovery
cannot find a portable or custom installation.

Full Chinese instructions are in README_使用说明.txt.

Version 2.9.0 canonicalizes known Arial PostScript aliases without changing
live text content and adds vector stroke-width editing with persistent line
groups, local scope splitting, undo/redo, and original-width restore.
