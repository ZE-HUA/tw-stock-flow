@echo off
rem Start the Taiwan stock money-flow dashboard (http://localhost:8765)
cd /d "%~dp0"
call :findpy
if not defined PYEXE (
  echo Python not found. Please install Anaconda or Python 3.9+.
  pause
  exit /b 1
)
"%PYEXE%" app.py %*
if errorlevel 1 pause
exit /b 0

:findpy
if exist "%USERPROFILE%\anaconda3\python.exe" set "PYEXE=%USERPROFILE%\anaconda3\python.exe" & exit /b 0
if exist "%USERPROFILE%\miniconda3\python.exe" set "PYEXE=%USERPROFILE%\miniconda3\python.exe" & exit /b 0
if exist "%ProgramData%\anaconda3\python.exe" set "PYEXE=%ProgramData%\anaconda3\python.exe" & exit /b 0
for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PYEXE set "PYEXE=%%i"
exit /b 0
