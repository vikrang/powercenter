@echo off
echo Enter PowerCenter server IP e.g. 192.168.1.18
set /p IP=Server IP: 
mkdir %USERPROFILE%\PowerCenter 2>nul
cd /d %USERPROFILE%\PowerCenter
powershell -Command "Invoke-WebRequest http://%IP%:8766/download/agent.py -OutFile agent.py"
py agent.py --port 8766 --all-drives
pause
