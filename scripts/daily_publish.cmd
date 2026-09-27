@echo off
rem Daily BullsAi publish, run by the "BullsAi daily publish" scheduled task at 05:30.
rem Rebuilds every webapp document as at today, so archer ages and the 12-month / 2-year windows move on.
rem Run from the checkout this file lives in; the venv is the project's, three levels above a worktree.
set PYTHONUTF8=1
cd /d "%~dp0.."
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=..\..\..\.venv\Scripts\python.exe
if not exist Logs mkdir Logs
echo ==== %date% %time% >> Logs\daily_publish.log
"%PY%" -m webapp_publisher >> Logs\daily_publish.log 2>&1
echo exit %errorlevel% >> Logs\daily_publish.log
