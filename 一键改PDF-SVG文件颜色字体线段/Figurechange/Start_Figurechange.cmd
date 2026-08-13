@echo off
setlocal EnableExtensions
for %%I in ("%~dp0.") do set "ROOT=%%~fI"
set "SETUP=%ROOT%\runtime\figurechange_setup.py"
set "SERVER=%ROOT%\figure_palette_mapper_server.py"
set "EDITOR=%ROOT%\figure_palette_mapper.html"
set "VENV_PY=%ROOT%\.figurechange-venv\Scripts\python.exe"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title Figurechange 2.9.0

if not exist "%SETUP%" goto package_incomplete
if not exist "%SERVER%" goto package_incomplete
if not exist "%EDITOR%" goto package_incomplete

if not exist "%VENV_PY%" goto install_runtime
"%VENV_PY%" "%SETUP%" verify --root "%ROOT%" >nul 2>&1
if errorlevel 1 goto install_runtime
goto start_server

:install_runtime
echo Preparing the private Figurechange Python environment...
call "%ROOT%\Install_Figurechange.cmd" --from-launcher
if errorlevel 1 goto setup_failed
"%VENV_PY%" "%SETUP%" verify --root "%ROOT%" >nul 2>&1
if errorlevel 1 goto setup_failed

:start_server
echo Starting Figurechange 2.9.0...
echo Keep this window open while editing.
cd /d "%ROOT%"
"%VENV_PY%" "%SERVER%" --log-file "%ROOT%\figurechange_start.log" %*
set "STATUS=%ERRORLEVEL%"
if not "%STATUS%"=="0" (
  echo.
  echo [ERROR] SERVER_START_FAILED: Figurechange exited with status %STATUS%.
  >>"%ROOT%\figurechange_start.log" echo [%date% %time%] SERVER_START_FAILED status=%STATUS%
  if not defined FIGURECHANGE_NO_PAUSE pause
)
exit /b %STATUS%

:package_incomplete
echo [ERROR] PACKAGE_INCOMPLETE
echo Extract the complete Figurechange ZIP before running the launcher.
if not defined FIGURECHANGE_NO_PAUSE pause
exit /b 11

:setup_failed
echo.
echo [ERROR] RUNTIME_SETUP_FAILED
echo See "%ROOT%\figurechange_install.log" for the exact cause.
if not defined FIGURECHANGE_NO_PAUSE pause
exit /b 1
