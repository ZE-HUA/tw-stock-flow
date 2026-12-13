@echo off
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || (if exist "%USERPROFILE%\anaconda3\python.exe" (set PY="%USERPROFILE%\anaconda3\python.exe") else (set PY=py))
%PY% run.py %*
if errorlevel 1 pause
