@echo off
REM Windows launcher for JamiesApp
REM Double-click this file, or run from command prompt.

setlocal
set SCRIPT_DIR=%~dp0
set PYTHONPATH=%SCRIPT_DIR%src

python -m jamiesapp %*
if errorlevel 1 (
    echo.
    echo Trying alternative launcher...
    python "%SCRIPT_DIR%run.py" %*
)

pause
endlocal
