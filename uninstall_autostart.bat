@echo off
rem Remove autostart and stop the background dashboard
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\tw-stock-flow.vbs" 2>nul
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "127.0.0.1:8765" ^| findstr LISTENING') do taskkill /PID %%p /F >nul 2>nul
echo Autostart removed and background dashboard stopped.
pause
