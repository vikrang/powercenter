@echo off
title PowerCenter Agent 8766 Open LAN No Token
echo === PowerCenter - Open LAN, No Token Page ===
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4 Address"') do echo Open in browser: http:%%a:8766
echo Keep this window open. Ctrl+C to stop.
echo.
py agent.py --port 8766 --all-drives
pause
