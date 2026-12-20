@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call STUDIO3.cmd --prepare || exit /b 1
set "PY=.venv-qt\Scripts\python.exe"
"%PY%" -c "import pybullet, pybullet_utils.bullet_client" 2>nul && goto start
"%PY%" -m pip install -r requirements-physics.txt || goto error
"%PY%" -c "import pybullet, pybullet_utils.bullet_client" || goto error
:start
call STUDIO3.cmd %*
exit /b %errorlevel%
:error
echo Nie udalo sie zainstalowac PyBullet. Sprawdz docs\26_fizyka.md oraz narzedzia MSVC C++.
echo Studio bez fizyki uruchomisz przez STUDIO3.cmd.
pause
exit /b 1
