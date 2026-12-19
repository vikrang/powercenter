# Termux on Android: pkg install python, then run this
pkg install -y python
read -p "Server IP: " IP
mkdir -p ~/PowerCenter && cd ~/PowerCenter
curl -o agent.py http://$IP:8766/download/agent.py
python agent.py --port 8766 --root /sdcard
