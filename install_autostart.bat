@echo off
rem Make the dashboard start automatically (hidden) every time you log in to Windows,
rem then start it now and open http://localhost:8765
cd /d "%~dp0"
call :findpy
if not defined PYEXE (
  echo Python not found. Please install Anaconda or Python 3.9+.
  pause
  exit /b 1
)
set "PYW=%PYEXE:python.exe=pythonw.exe%"
if not exist "%PYW%" set "PYW=%PYEXE%"
set "VBS=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\tw-stock-flow.vbs"
> "%VBS%" echo Set sh = CreateObject("WScript.Shell")
>> "%VBS%" echo sh.CurrentDirectory = "%~dp0"
>> "%VBS%" echo sh.Run """%PYW%"" ""%~dp0app.py"" --no-open", 0, False
echo Autostart installed: %VBS%
wscript "%VBS%"
timeout /t 4 >nul
start "" http://localhost:8765
echo Done. The dashboard runs in the background: http://localhost:8765
pause
exit /b 0

:findpy
if exist "%USERPROFILE%\anaconda3\python.exe" set "PYEXE=%USERPROFILE%\anaconda3\python.exe" & exit /b 0
if exist "%USERPROFILE%\miniconda3\python.exe" set "PYEXE=%USERPROFILE%\miniconda3\python.exe" & exit /b 0
if exist "%ProgramData%\anaconda3\python.exe" set "PYEXE=%ProgramData%\anaconda3\python.exe" & exit /b 0
for /f "delims=" %%i in ('where python 2^>nul ^| findstr /v /i "WindowsApps"') do if not defined PYEXE set "PYEXE=%%i"
exit /b 0
