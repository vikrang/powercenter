#!/bin/sh
read -p "Server IP: " IP
mkdir -p ~/PowerCenter && cd ~/PowerCenter
curl -o agent.py http://$IP:8766/download/agent.py
python3 agent.py --port 8766 --all-drives
