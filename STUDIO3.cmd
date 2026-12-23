@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv-qt\Scripts\python.exe"
if not exist "%PY%" py -3.12 -m venv .venv-qt
if not exist "%PY%" py -3.11 -m venv .venv-qt
if not exist "%PY%" goto error
if not exist ".venv-qt\studio3-332.ready" (
  "%PY%" -m pip install -r requirements-studio3.txt || goto error
  "%PY%" -m pip install -r requirements-gl.txt || echo OpenGL niedostepny - tryb CPU
  "%PY%" -m pip check || goto error
  echo 332 > ".venv-qt\studio3-332.ready"
)
if /I "%~1"=="--prepare" exit /b 0
"%PY%" -m studio3 %* || goto error
exit /b 0
:error
echo Sprawdz instalacje Python 3.12 x64 i docs\24_studio3.md
pause
exit /b 1
