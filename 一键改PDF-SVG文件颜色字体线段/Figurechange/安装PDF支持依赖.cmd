@echo off
if not exist "%~dp0Install_Figurechange.cmd" (
  echo [ERROR] PACKAGE_INCOMPLETE
  echo Extract the complete Figurechange ZIP before running the installer.
  pause
  exit /b 11
)
call "%~dp0Install_Figurechange.cmd" %*
exit /b %ERRORLEVEL%
