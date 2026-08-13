@echo off
setlocal EnableExtensions
for %%I in ("%~dp0.") do set "ROOT=%%~fI"
set "SETUP=%ROOT%\runtime\figurechange_setup.py"
set "SKIP_PAUSE="
if /I "%~1"=="--from-launcher" set "SKIP_PAUSE=1"
if defined FIGURECHANGE_NO_PAUSE set "SKIP_PAUSE=1"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
title Figurechange 2.9.0 Offline Setup

if not exist "%SETUP%" (
  echo [ERROR] PACKAGE_INCOMPLETE: runtime\figurechange_setup.py is missing.
  echo Extract the complete Figurechange ZIP before running this installer.
  set "STATUS=11"
  goto finish
)

set "BASE_PY="
if defined FIGURECHANGE_PYTHON call :try_path "%FIGURECHANGE_PYTHON%"
call :try_py 3.14
call :try_py 3.13
call :try_py 3.12
call :try_py 3.11
call :try_py 3.10
call :try_py 3.9
call :try_py 3.8
call :try_registry 3.14
call :try_registry 3.13
call :try_registry 3.12
call :try_registry 3.11
call :try_registry 3.10
call :try_registry 3.9
call :try_registry 3.8
call :try_command python3.14
call :try_command python3.13
call :try_command python3.12
call :try_command python3.11
call :try_command python3.10
call :try_command python3.9
call :try_command python3.8
call :try_command python3
call :try_command python
call :try_path "%LocalAppData%\Programs\Python\Python314\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python313\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python312\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python311\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python310\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python39\python.exe"
call :try_path "%LocalAppData%\Programs\Python\Python38\python.exe"
call :try_path "%ProgramFiles%\Python314\python.exe"
call :try_path "%ProgramFiles%\Python313\python.exe"
call :try_path "%ProgramFiles%\Python312\python.exe"
call :try_path "%ProgramFiles%\Python311\python.exe"
call :try_path "%ProgramFiles%\Python310\python.exe"
call :try_path "%ProgramFiles%\Python39\python.exe"
call :try_path "%ProgramFiles%\Python38\python.exe"
call :try_path "C:\Python314\python.exe"
call :try_path "C:\Python313\python.exe"
call :try_path "C:\Python312\python.exe"
call :try_path "C:\Python311\python.exe"
call :try_path "C:\Python310\python.exe"
call :try_path "C:\Python39\python.exe"
call :try_path "C:\Python38\python.exe"
call :try_path "%UserProfile%\miniforge3\python.exe"
call :try_path "%UserProfile%\miniconda3\python.exe"
call :try_path "%UserProfile%\anaconda3\python.exe"

if not defined BASE_PY (
  echo [ERROR] PYTHON_NOT_FOUND_OR_UNSUPPORTED
  echo Install standard GIL-enabled 64-bit CPython 3.8-3.14 from python.org.
  echo Python 3.7 and older cannot use the bundled PyMuPDF runtime.
  echo Private or embedded Python copies without venv/ensurepip are intentionally rejected.
  set "STATUS=10"
  goto finish
)

echo Selected Python: "%BASE_PY%"
"%BASE_PY%" "%SETUP%" install --root "%ROOT%"
set "STATUS=%ERRORLEVEL%"
if not "%STATUS%"=="0" (
  echo.
  echo Setup failed with status %STATUS%.
  echo Details were written to "%ROOT%\figurechange_install.log".
) else (
  echo.
  echo Figurechange 2.9.0 PDF support is ready.
)

:finish
if not defined SKIP_PAUSE pause
exit /b %STATUS%

:try_py
if defined BASE_PY exit /b 0
set "CANDIDATE_PY="
for /f "delims=" %%P in ('py -%~1 "%SETUP%" probe 2^>nul') do if not defined CANDIDATE_PY set "CANDIDATE_PY=%%P"
if defined CANDIDATE_PY call :try_path "%CANDIDATE_PY%"
set "CANDIDATE_PY="
exit /b 0

:try_command
if defined BASE_PY exit /b 0
set "CANDIDATE_PY="
for /f "delims=" %%P in ('%~1 "%SETUP%" probe 2^>nul') do if not defined CANDIDATE_PY set "CANDIDATE_PY=%%P"
if defined CANDIDATE_PY call :try_path "%CANDIDATE_PY%"
set "CANDIDATE_PY="
exit /b 0

:try_registry
if defined BASE_PY exit /b 0
for /f "tokens=2,*" %%A in ('reg query "HKCU\Software\Python\PythonCore\%~1\InstallPath" /v ExecutablePath /reg:64 2^>nul ^| findstr /I "REG_SZ"') do call :try_path "%%B"
if defined BASE_PY exit /b 0
for /f "tokens=2,*" %%A in ('reg query "HKLM\Software\Python\PythonCore\%~1\InstallPath" /v ExecutablePath /reg:64 2^>nul ^| findstr /I "REG_SZ"') do call :try_path "%%B"
if defined BASE_PY exit /b 0
for /f "tokens=2,*" %%A in ('reg query "HKCU\Software\Python\PythonCore\%~1\InstallPath" /ve /reg:64 2^>nul ^| findstr /I "REG_SZ"') do call :try_path "%%B\python.exe"
if defined BASE_PY exit /b 0
for /f "tokens=2,*" %%A in ('reg query "HKLM\Software\Python\PythonCore\%~1\InstallPath" /ve /reg:64 2^>nul ^| findstr /I "REG_SZ"') do call :try_path "%%B\python.exe"
exit /b 0

:try_path
if defined BASE_PY exit /b 0
if not exist "%~1" exit /b 0
set "PROBED_PY="
for /f "delims=" %%P in ('""%~1" "%SETUP%" probe" 2^>nul') do if not defined PROBED_PY set "PROBED_PY=%%P"
if not defined PROBED_PY exit /b 0
if not exist "%PROBED_PY%" exit /b 0
for %%I in ("%PROBED_PY%") do set "BASE_PY=%%~fI"
set "PROBED_PY="
exit /b 0
