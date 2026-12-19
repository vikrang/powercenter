#!/bin/sh
cd "$(dirname "$0")"
git init
git config user.name "vikrang"
git branch -M main
git remote remove origin 2>/dev/null
git remote add origin https://github.com/vikrang/powercenter.git
git add agent.py start-windows.bat start-linux.sh install-other-device-windows.bat install-other-device-linux.sh install-android-termux.sh START-HERE.txt PROMPT-FOR-OTHER-AI-OR-DEV.txt push-to-github.bat push-to-github.sh
git commit -m "PowerCenter latest: open LAN no token 8766 all drives RustDesk QR PWA install scripts"
git push -u origin main
