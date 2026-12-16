@echo off
rem Daily BullsAi publish, run by the "BullsAi daily publish" scheduled task at 05:30.
rem Rebuilds every webapp document as at today, so archer ages and the 12-month / 2-year windows move on,
rem then copies the finished publish to the Neon site project the live site reads.
rem Without that second step the deployed site's ages freeze while local ones move, which is the
rem exact failure this task exists to prevent.
rem Run from the checkout this file lives in; the venv is the project's, three levels above a worktree.
set PYTHONUTF8=1
cd /d "%~dp0.."
set PY=.venv\Scripts\python.exe
if not exist "%PY%" set PY=..\..\..\.venv\Scripts\python.exe
if not exist Logs mkdir Logs
echo ==== %date% %time% >> Logs\daily_publish.log

"%PY%" -m webapp_publisher >> Logs\daily_publish.log 2>&1
set PUBLISH=%errorlevel%
echo publish exit %PUBLISH% >> Logs\daily_publish.log

rem A refused or failed publish must not reach the site: pushing then would either
rem copy yesterday's run again or overwrite a good site with a bad one.
if not "%PUBLISH%"=="0" (
  echo publish did not succeed, so nothing was pushed >> Logs\daily_publish.log
  exit /b %PUBLISH%
)

"%PY%" -m webapp_publisher push >> Logs\daily_publish.log 2>&1
set PUSHED=%errorlevel%
echo push exit %PUSHED% >> Logs\daily_publish.log

rem Keep the testing site's data in step too, so staging never shows stale ages.
rem Best effort: a missing STAGING_SITE_DATABASE_URL or a staging failure never fails the live run.
"%PY%" -m webapp_publisher push --to staging >> Logs\daily_publish.log 2>&1
echo staging push exit %errorlevel% >> Logs\daily_publish.log
exit /b %PUSHED%
