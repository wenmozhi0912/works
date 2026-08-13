@echo off
if not exist "%~dp0Start_Figurechange.cmd" (
  echo [ERROR] PACKAGE_INCOMPLETE
  echo Extract the complete Figurechange ZIP before running the launcher.
  pause
  exit /b 11
)
call "%~dp0Start_Figurechange.cmd" %*
exit /b %ERRORLEVEL%
