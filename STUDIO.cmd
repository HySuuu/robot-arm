@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv-studio\Scripts\python.exe"
if not exist "%PY%" py -3.12 -m venv .venv-studio
if not exist "%PY%" goto error
if /I "%~1"=="build" goto build
if not exist ".venv-studio\installed-r2-60" (
  "%PY%" -m pip install -r requirements.txt || goto error
  "%PY%" -m pip check || goto error
  echo R2-60 > ".venv-studio\installed-r2-60"
)
"%PY%" -m host.studio %* || goto error
exit /b 0
:build
"%PY%" -m pip install -r requirements-dev.txt "pyinstaller>=6.12,<7" || goto error
"%PY%" -m tools.build_windows || goto error
exit /b 0
:error
echo Blad Studio R2. Sprawdz Python 3.12 x64 i docs\23_windows.md
pause
exit /b 1
