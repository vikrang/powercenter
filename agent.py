import time
import threading
import base64
import io
#!/usr/bin/env python3
"""
Home LAN PowerCenter Agent - stdlib only, no pip install needed.
Run:  python3 agent.py --port 8766 --token CHANGE_ME --root /path/to/share
Then in PowerCenter connect to http://<this-device-ip>:8766 with same token.

SECURITY: Only run on your trusted home LAN. Never port-forward this to internet.
Change the token. --root limits file browsing/streaming to that folder (repeatable).
"""
import argparse, json, os, platform, socket, subprocess, threading, time, mimetypes, shutil, ipaddress, concurrent.futures
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

ARGS=None
def local_ip():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8",80)); return s.getsockname()[0]
    except: return "127.0.0.1"
    finally: s.close()

def is_tailscale(ip):
    try:
        import ipaddress; return ipaddress.ip_address(ip) in ipaddress.ip_network("100.64.0.0/10") or ip in ("127.0.0.1","::1")
    except: return False
def tailscale_ip():
    # find 100.x address on this device
    try:
        for info in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET):
            ip=info[4][0]
            if is_tailscale(ip) and ip!="127.0.0.1": return ip
    except: pass
    try:
        out=subprocess.check_output(["tailscale","ip","-4"],text=True,timeout=3).strip().splitlines()
        return out[0] if out else None
    except: return None
def rustdesk_id():
    # Read RustDesk ID from its config if installed (Windows/Linux/Mac)
    candidates=[]
    if os.name=='nt':
        candidates=[os.path.join(os.environ.get('APPDATA',''),'RustDesk','config','RustDesk.toml'),
                    os.path.join(os.environ.get('LOCALAPPDATA',''),'RustDesk','config','RustDesk.toml')]
    else:
        candidates=[os.path.expanduser('~/.config/rustdesk/RustDesk.toml'),
                    os.path.expanduser('~/.local/share/rustdesk/RustDesk.toml')]
    for c in candidates:
        try:
            txt=open(c,errors='ignore').read()
            import re; m=re.search(r"id\s*=\s*['\"](\d+)['\"]",txt) or re.search(r"id\s*=\s*(\d+)",txt)
            if m: return m.group(1)
        except: pass
    # CLI fallback
    try:
        exe='rustdesk.exe' if os.name=='nt' else 'rustdesk'
        outp=subprocess.check_output([exe,'--get-id'],text=True,timeout=3).strip()
        if outp.isdigit(): return outp
    except: pass
    return None
def ping(ip):
    cmd=["ping","-n","1","-w","400",ip] if os.name=="nt" else ["ping","-c","1","-W","1",ip]
    t=time.time()
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=2)
        return (r.returncode==0, round((time.time()-t)*1000))
    except: return (False,None)

def hostname(ip):
    try: return socket.gethostbyaddr(ip)[0]
    except: return ""

def scan(cidr=None):
    ip=local_ip()
    net=ipaddress.ip_network(cidr or (ip.rsplit('.',1)[0]+'.0/24'),strict=False)
    hosts=[str(h) for h in net.hosts()]
    def check(h):
        ok,ms=ping(h)
        return {"ip":h,"online":ok,"ping_ms":ms if ok else None,"hostname":hostname(h) if ok else ""} if ok else None
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        return [r for r in ex.map(check,hosts) if r]

def safe_path(p):
    p=os.path.abspath(unquote(p))
    roots=[os.path.abspath(r) for r in ARGS.root] or [os.path.expanduser("~")]
    if not any(p==r or p.startswith(r+os.sep) for r in roots): raise PermissionError("Outside shared roots")
    return p

def drives():
    out=[]
    if os.name=="nt":
        import string
        paths=[f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    else:
        paths=ARGS.root or ["/","/home","/mnt","/media"]
        paths=[p for p in paths if os.path.exists(p)]
    for p in paths:
        try:
            u=shutil.disk_usage(p); out.append({"path":p,"total":u.total,"used":u.used,"free":u.free})
        except: pass
    return out

def wol(mac):
    mac=mac.replace(":","").replace("-","")
    data=bytes.fromhex("FF"*6+mac*16)
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
    s.sendto(data,("255.255.255.255",9)); s.close()




UI_HTML = """<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><link rel=manifest href=/manifest.json><meta name=theme-color content='#0f172a'><script>if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js')</script><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'><h1>Home LAN PowerCenter</h1><form action='/ui' method='get'><p>Token:</p><input name='token' value='MyHomeLAN-8766' style='padding:12px;font-size:18px'><br><br><input type='submit' value='Connect' style='padding:12px 24px;font-size:18px;background:#22c55e;border:0;border-radius:8px;font-weight:bold'></form><p>If Connect does nothing, token is wrong or server stopped.</p></body>"""



class H(BaseHTTPRequestHandler):
    def log_message(self,*a): print(self.address_string(),self.path)
    def auth(self):
        return (not ARGS.token) or self.headers.get("X-Token")==ARGS.token or parse_qs(urlparse(self.path).query).get("token",[""])[0]==ARGS.token
    def send_json(self,obj,code=200):
        b=json.dumps(obj).encode(); self.send_response(code)
        self.send_header("Content-Type","application/json"); self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Headers","X-Token,Content-Type,Range"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_OPTIONS(self):
        self.send_response(204); self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Headers","X-Token,Content-Type,Range"); self.send_header("Access-Control-Allow-Methods","GET,POST,OPTIONS"); self.end_headers()
    def do_GET(self):
        if getattr(ARGS,"tailscale_only",False) and not is_tailscale(self.client_address[0]): return self.send_json({"error":"Tailscale users only"},403)
        u=urlparse(self.path); q=parse_qs(u.query)
        if u.path in ("/","/index.html"):
            self.send_response(302); self.send_header("Location","/ui"); self.end_headers(); return
        if u.path=="/api/health": return self.send_json({"name":"Home LAN PowerCenter Agent","status":"ok","ip":local_ip(),"os":platform.platform(),"hostname":socket.gethostname()})
        if u.path=="/manifest.json":
            body=json.dumps({"name":"Home LAN PowerCenter","short_name":"PowerCenter","start_url":"/ui","display":"standalone","background_color":"#0f172a","theme_color":"#0f172a","icons":[{"src":"/icon-192.png","sizes":"192x192","type":"image/png"},{"src":"/icon-512.png","sizes":"512x512","type":"image/png"}]}).encode()
            self.send_response(200); self.send_header("Content-Type","application/manifest+json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/sw.js":
            body=b"self.addEventListener('install',e=>self.skipWaiting());self.addEventListener('fetch',e=>{});"
            self.send_response(200); self.send_header("Content-Type","application/javascript"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path in ("/icon-192.png","/icon-512.png"):
            size=192 if "192" in u.path else 512
            try:
                from PIL import Image, ImageDraw
                img=Image.new("RGB",(size,size),(15,23,42)); d=ImageDraw.Draw(img)
                d.ellipse([size*0.15,size*0.15,size*0.85,size*0.85],fill=(34,197,94))
                d.text((size*0.42,size*0.38),"P",fill=(255,255,255))
                buf=io.BytesIO(); img.save(buf,format="PNG"); body=buf.getvalue()
            except Exception:
                body=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")
            self.send_response(200); self.send_header("Content-Type","image/png"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/pair":
            url=f"http://{local_ip()}:{ARGS.port}/ui"
            qr=""
            try:
                import qrcode
                img=qrcode.make(url); buf=io.BytesIO(); img.save(buf,format="PNG")
                qr="data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()
            except Exception as e:
                qr=""
            body=f"""<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><link rel=manifest href=/manifest.json>
            <body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px;text-align:center'>
            <p><a style='color:#7dd3fc' href='/ui'>← Back</a></p><h1>📱 Mobile Pairing</h1>
            <p>Scan with phone camera (same Wi-Fi):</p>
            {'<img src="'+qr+'" style="width:280px;background:#fff;padding:12px;border-radius:12px">' if qr else '<p>QR library missing, type URL below</p>'}
            <h2>{url}</h2>
            <div style='text-align:left;max-width:600px;margin:auto;background:#1e293b;padding:16px;border-radius:12px'>
            <h3>Install as app (PWA)</h3><p>Android Chrome: ⋮ menu → <b>Install app / Add to Home screen</b><br>
            iPhone Safari: Share → <b>Add to Home Screen</b><br>Then PowerCenter icon opens fullscreen like an APK.</p>
            <h3>Install agent on other device</h3>
            <p>Windows: <a style='color:#7dd3fc' href='/install/windows'>Download install-windows.bat</a><br>
            Linux: <a style='color:#7dd3fc' href='/install/linux'>Download install-linux.sh</a><br>
            Android (Termux): <a style='color:#7dd3fc' href='/install/android'>Download install-android.sh</a></p></div></body>""".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path.startswith("/install/"):
            kind=u.path.split("/")[-1]; base=f"http://{local_ip()}:{ARGS.port}"
            if kind=="windows":
                body=f"@echo off\r\nmkdir %USERPROFILE%\\PowerCenter 2>nul\r\ncd /d %USERPROFILE%\\PowerCenter\r\npowershell -Command \"Invoke-WebRequest {base}/download/agent.py -OutFile agent.py\"\r\npy agent.py --port 8766 --all-drives\r\npause\r\n".encode(); fn="install-windows.bat"
            elif kind=="android":
                body=f"#!/data/data/com.termux/files/usr/bin/sh\npkg install -y python\nmkdir -p ~/PowerCenter && cd ~/PowerCenter\ncurl -o agent.py {base}/download/agent.py\npython agent.py --port 8766 --root /sdcard\n".encode(); fn="install-android.sh"
            else:
                body=f"#!/bin/sh\nmkdir -p ~/PowerCenter && cd ~/PowerCenter\ncurl -o agent.py {base}/download/agent.py\npython3 agent.py --port 8766 --all-drives\n".encode(); fn="install-linux.sh"
            self.send_response(200); self.send_header("Content-Type","application/octet-stream"); self.send_header("Content-Disposition",f"attachment; filename={fn}"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/download/agent.py":
            body=open(__file__,'rb').read()
            self.send_response(200); self.send_header("Content-Type","text/x-python"); self.send_header("Content-Disposition","attachment; filename=agent.py"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/update":
            # Self-update from GitHub vikrang/powercenter, then restart
            import urllib.request as _ur
            url="https://raw.githubusercontent.com/vikrang/powercenter/main/agent.py"
            try:
                data=_ur.urlopen(url,timeout=15).read()
                if b"PowerCenter" not in data or len(data)<5000: raise ValueError("Downloaded file does not look like PowerCenter agent")
                compile(data.decode(), "agent.py", "exec")  # syntax check before replacing
                with open(__file__+".bak","wb") as f: f.write(open(__file__,"rb").read())
                with open(__file__,"wb") as f: f.write(data)
                body=b"<!doctype html><body style='font-family:system-ui;background:#070b10;color:#e8f2f8;padding:30px'><h1>Updated from GitHub</h1><p>Restarting server... wait 3 seconds, then press Ctrl+Shift+R</p><script>setTimeout(()=>location.href='/ui',3000)</script></body>"
                self.send_response(200); self.send_header("Content-Type","text/html"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
                threading.Thread(target=lambda:(time.sleep(1),os.execv(sys.executable,[sys.executable]+sys.argv)),daemon=True).start()
                return
            except Exception as e:
                body=f"<!doctype html><body style='font-family:system-ui;background:#070b10;color:#e8f2f8;padding:30px'><h1>Update failed</h1><p>{e}</p><p>Repo must be public and contain agent.py on main branch:<br>github.com/vikrang/powercenter</p><p><a style='color:#2fe07a' href='/ui'>Back</a></p></body>".encode()
                self.send_response(200); self.send_header("Content-Type","text/html"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/delete":
            fp=safe_path(q.get("path",[""])[0]); parent=os.path.dirname(fp)
            if os.path.isdir(fp): shutil.rmtree(fp)
            elif os.path.exists(fp): os.remove(fp)
            self.send_response(302); self.send_header("Location",f"/ui?path={urllib.parse.quote(parent)}"); self.end_headers(); return
        if u.path=="/mkdir":
            parent=safe_path(q.get("path",[""])[0]); name=os.path.basename(q.get("name",["NewFolder"])[0])
            os.makedirs(os.path.join(parent,name),exist_ok=True)
            self.send_response(302); self.send_header("Location",f"/ui?path={urllib.parse.quote(parent)}"); self.end_headers(); return
        if u.path=="/rename":
            fp=safe_path(q.get("path",[""])[0]); new=os.path.join(os.path.dirname(fp),os.path.basename(q.get("name",[""])[0]))
            os.rename(fp,new)
            self.send_response(302); self.send_header("Location",f"/ui?path={urllib.parse.quote(os.path.dirname(fp))}"); self.end_headers(); return
        if u.path=="/remote":
            import html as _h
            msg=q.get("msg",[""])[0]
            body=f"""<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'>
            <p><a style='color:#7dd3fc' href='/ui'>← Back to Drives</a> | <a style='color:#7dd3fc' href='/scan-ui'>Scan LAN</a></p>
            <h1>Remote Clients</h1><p style='color:#86efac'>{_h.escape(msg)}</p>
            <div style='background:#1e293b;padding:16px;border-radius:12px;margin:12px 0'><h3>Ping a device</h3>
            <form action='/remote/ping' method='get'><input name='ip' placeholder='192.168.1.50' style='padding:10px'> <input type='submit' value='Ping' style='padding:10px 18px'></form></div>
            <div style='background:#1e293b;padding:16px;border-radius:12px;margin:12px 0'><h3>Wake-on-LAN</h3>
            <form action='/remote/wol' method='get'><input name='mac' placeholder='AA:BB:CC:DD:EE:FF' style='padding:10px'> <input type='submit' value='Wake' style='padding:10px 18px'></form></div>
            <div style='background:#1e293b;padding:16px;border-radius:12px;margin:12px 0'><h3>Remote Desktop / SSH</h3>
            <p>Windows RDP: open <b>Remote Desktop Connection</b> app, enter device IP.<br>
            Mac/Linux VNC: open VNC viewer, enter IP:5900<br>
            SSH: <code>ssh user@192.168.1.50</code><br>
            Other PowerCenter devices: use Scan LAN, click Open PowerCenter next to device.</p></div>
            <div style='background:#1e293b;padding:16px;border-radius:12px;margin:12px 0'><h3>🦀 Remote Access via RustDesk</h3>
            <p>This PC RustDesk ID: <b>{rustdesk_id() or 'Not detected - install/open RustDesk once'}</b></p>
            <form action='/remote/rustdesk' method='get'><input name='id' placeholder='Remote RustDesk ID e.g. 123456789' style='padding:10px;width:260px'> <input type='submit' value='Connect via RustDesk' style='padding:10px 18px;background:#22c55e;border:0;border-radius:8px;font-weight:bold'></form>
            <p>Direct link format: <code>rustdesk://123456789</code><br>
            Install RustDesk: <a style='color:#7dd3fc' href='https://rustdesk.com/download' target='_blank'>rustdesk.com/download</a> (Windows / Linux / Android / iOS / Mac)<br>
            On remote device: open RustDesk, note its ID + one-time password, enter ID here.<br>
            LAN only option in RustDesk: Settings &gt; Security &gt; Enable direct IP access, then connect to device IP.</p></div>
            <div style='background:#1e293b;padding:16px;border-radius:12px;margin:12px 0'><h3>This PC</h3>
            <p>{socket.gethostname()} {local_ip()}</p>
            <form action='/remote/power' method='get' onsubmit="return confirm('Are you sure?')">
            <button name='action' value='sleep' style='padding:10px 18px'>Sleep</button>
            <button name='action' value='restart' style='padding:10px 18px'>Restart</button>
            <button name='action' value='shutdown' style='padding:10px 18px;background:#ef4444;color:#fff'>Shutdown</button></form></div>
            </body>""".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/remote/rustdesk":
            rid=''.join(ch for ch in q.get("id",[""])[0] if ch.isdigit())
            if not rid:
                self.send_response(302); self.send_header("Location","/remote?msg=Enter+RustDesk+ID"); self.end_headers(); return
            body=f"<!doctype html><meta http-equiv='refresh' content='0;url=rustdesk://{rid}'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'><h2>Opening RustDesk {rid}...</h2><p>If nothing happens, RustDesk is not installed on this device, or browser blocked it.</p><p><a style='color:#7dd3fc;font-size:20px' href='rustdesk://{rid}'>Click to open RustDesk {rid}</a></p><p><a style='color:#7dd3fc' href='https://rustdesk.com/download'>Install RustDesk</a> | <a style='color:#7dd3fc' href='/remote'>Back</a></p></body>".encode()
            self.send_response(200); self.send_header("Content-Type","text/html"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/remote/ping":
            ip=q.get("ip",[""])[0]; ok,ms=ping(ip)
            self.send_response(302); self.send_header("Location",f"/remote?msg={urllib.parse.quote(ip+' online '+str(ms)+'ms' if ok else ip+' offline')}"); self.end_headers(); return
        if u.path=="/remote/wol":
            try: wol(q.get("mac",[""])[0]); m="Wake packet sent"
            except Exception as e: m=str(e)
            self.send_response(302); self.send_header("Location",f"/remote?msg={urllib.parse.quote(m)}"); self.end_headers(); return
        if u.path=="/remote/power":
            # Only act if explicitly confirmed via action; in tests we never call this
            act=q.get("action",[""])[0]
            cmds={'sleep':['rundll32.exe','powrprof.dll,SetSuspendState','0,1,0'] if os.name=='nt' else ['systemctl','suspend'],
                  'restart':['shutdown','/r','/t','5'] if os.name=='nt' else ['systemctl','reboot'],
                  'shutdown':['shutdown','/s','/t','5'] if os.name=='nt' else ['systemctl','poweroff']}
            if act in cmds: subprocess.Popen(cmds[act])
            self.send_response(302); self.send_header("Location","/remote?msg="+urllib.parse.quote(act+" sent")); self.end_headers(); return
        if u.path=="/search":
            import html as _h
            from urllib.parse import quote
            qterm=q.get("q",[""])[0].strip().lower()
            roots=ARGS.root or [os.path.expanduser("~")]
            results=[]; start=time.time()
            for root in roots:
                for dirpath,dirnames,filenames in os.walk(root):
                    if time.time()-start>20 or len(results)>=200: break
                    # skip huge system dirs on Windows root search speed
                    dirnames[:]=[d for d in dirnames if d.lower() not in ('windows','program files','program files (x86)','$recycle.bin','system volume information')]
                    for n in dirnames+filenames:
                        if qterm and qterm in n.lower():
                            fp=os.path.join(dirpath,n); results.append((n,fp,os.path.isdir(fp)))
                            if len(results)>=200: break
            rows=""
            for n,fp,isdir in results:
                href=f"/ui?path={quote(fp)}" if isdir else (f"/play?path={quote(fp)}" if n.lower().endswith(('.mp4','.webm','.mp3','.wav','.ogg','.jpg','.jpeg','.png','.gif')) else f"/api/stream?path={quote(fp)}")
                rows+=f"<li style='margin:10px 0'>{'📁' if isdir else '📄'} <a style='color:#7dd3fc;font-size:18px' href='{href}'>{_h.escape(n)}</a><br><span style='color:#94a3b8'>{_h.escape(fp)}</span></li>"
            body=f"<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'><p><a style='color:#7dd3fc' href='/ui'>← Back to Drives</a></p><h1>Search: {_h.escape(qterm)} ({len(results)} results)</h1><form action='/search' method='get'><input name='q' value='{_h.escape(qterm)}' style='padding:10px;font-size:16px;width:60%'> <input type='submit' value='Search' style='padding:10px 18px'></form><ul>{rows or '<li>No matches</li>'}</ul></body>".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/play":
            import html as _h
            from urllib.parse import quote
            fp=safe_path(q.get("path",[""])[0]); name=os.path.basename(fp)
            stream=f"/api/stream?path={quote(fp)}"
            if name.lower().endswith(('.mp4','.webm')): media=f"<video controls autoplay style='width:100%;max-width:1000px' src='{stream}'></video>"
            elif name.lower().endswith(('.mp3','.wav','.ogg')): media=f"<audio controls autoplay style='width:100%' src='{stream}'></audio>"
            elif name.lower().endswith(('.jpg','.jpeg','.png','.gif')): media=f"<img style='max-width:100%' src='{stream}'>"
            else: media=f"<a href='{stream}'>Download</a>"
            body=f"<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'><p><a style='color:#7dd3fc' href='javascript:history.back()'>← Back</a></p><h2>{_h.escape(name)}</h2>{media}</body>".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/scan-ui":
            devs=scan()
            rows="".join([f"<li style='margin:10px 0;font-size:18px'>🟢 {d['ip']} &nbsp; {d.get('hostname','')} &nbsp; {d.get('ping_ms','')}ms &nbsp; <a style='color:#7dd3fc' href='http://{d['ip']}:8766'>Open PowerCenter</a></li>" for d in devs]) or "<li>No devices found</li>"
            body=f"<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;padding:20px'><h1>LAN Devices ({len(devs)})</h1><p><a style='color:#7dd3fc' href='/ui'>← Back to Drives</a></p><ul>{rows}</ul></body>".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        if u.path=="/ui":
            import html as _h, datetime
            from urllib.parse import quote
            roots=ARGS.root or [os.path.expanduser("~")]
            cur=q.get("path",[None])[0] or roots[0]
            try: cur=safe_path(cur)
            except Exception: cur=roots[0]
            def fmt(n):
                for u_ in ['B','KB','MB','GB','TB']:
                    if n<1024: return f"{n:.0f} {u_}"
                    n/=1024
                return f"{n:.1f} PB"
            def icon(n,isdir):
                if isdir: return "📁"
                e=n.lower().rsplit('.',1)[-1] if '.' in n else ''
                return {'mp4':'🎬','webm':'🎬','mkv':'🎬','mp3':'🎵','wav':'🎵','ogg':'🎵','jpg':'🖼️','jpeg':'🖼️','png':'🖼️','gif':'🖼️','pdf':'📕','zip':'🗜️','txt':'📄'}.get(e,'📄')
            items=[]
            try:
                for n in sorted(os.listdir(cur),key=lambda x:(not os.path.isdir(os.path.join(cur,x)),x.lower())):
                    fp=os.path.join(cur,n); items.append((n,fp,os.path.isdir(fp)))
            except Exception: items=[]
            rows=""
            for n,fp,isdir in items:
                try: sz="—" if isdir else fmt(os.path.getsize(fp))
                except: sz="—"
                try: mod=datetime.datetime.fromtimestamp(os.path.getmtime(fp)).strftime('%d %b %Y %H:%M')
                except: mod=""
                is_media=n.lower().endswith(('.mp4','.webm','.mp3','.wav','.ogg','.jpg','.jpeg','.png','.gif'))
                href=f"/ui?path={quote(fp)}" if isdir else (f"/play?path={quote(fp)}" if is_media else f"/api/stream?path={quote(fp)}")
                action="Open" if isdir else ("▶ Play" if is_media else "⬇ Download")
                rows+=f"<tr><td><a class=name href='{href}'><span class=ic>{icon(n,isdir)}</span>{_h.escape(n)}</a></td><td class=mut>{'Folder' if isdir else (n.rsplit('.',1)[-1].upper() if '.' in n else 'File')}</td><td class=mut>{sz}</td><td class=mut>{mod}</td><td><a class=btn href='{href}'>{action}</a> <a class='btn danger' href='/delete?path={quote(fp)}' onclick=\"return confirm('Delete?')\">Delete</a></td></tr>"
            if not rows: rows="<tr><td colspan=5 class=mut style='padding:32px;text-align:center'>Empty folder</td></tr>"
            drives=""
            for r in roots:
                try:
                    du=shutil.disk_usage(r); pct=int(du.used*100/du.total) if du.total else 0
                    drives+=f"<a class=drive href='/ui?path={quote(r)}'><div class=dtop><span>💾 {_h.escape(r)}</span><b>{pct}%</b></div><div class=bar><i style='width:{pct}%'></i></div><small>{fmt(du.free)} free of {fmt(du.total)}</small></a>"
                except: drives+=f"<a class=drive href='/ui?path={quote(r)}'><div class=dtop><span>💾 {_h.escape(r)}</span></div><small>Drive</small></a>"
            parent=os.path.dirname(cur.rstrip('\\/'))
            up=f"<a class=btn href='/ui?path={quote(parent)}'>⬆ Up</a>" if parent and parent!=cur else ""
            css="*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,Segoe UI,sans-serif;background:#070b10;color:#e8f2f8}a{color:inherit;text-decoration:none}.layout{display:flex;min-height:100vh}aside{width:240px;background:#0a1119;border-right:1px solid #1d2c3c;padding:22px 16px;position:sticky;top:0;height:100vh}.logo{font-size:22px;font-weight:800}.logo span{color:#2fe07a}.sub{color:#8da6ba;font-size:13px;margin:8px 0 24px}nav a{display:block;padding:12px 14px;border-radius:10px;margin:4px 0;color:#c7d7e4}nav a:hover,nav a.on{background:#123524;color:#fff}main{flex:1;padding:26px;max-width:1280px;margin:auto;width:100%}header{display:flex;gap:14px;flex-wrap:wrap;align-items:center;justify-content:space-between}h1{margin:0;font-size:28px}.online{color:#2fe07a;font-weight:700}.search{display:flex;gap:8px;flex:1;max-width:520px}.search input{flex:1;background:#0e1822;border:1px solid #2a3f55;color:#fff;border-radius:12px;padding:13px 16px}.btn,button{display:inline-block;background:#162636;border:1px solid #2a3f55;color:#e8f2f8;padding:9px 14px;border-radius:10px;cursor:pointer;font:inherit}.danger{color:#fda4af}.primary{background:#2fe07a;color:#04150a;font-weight:800;border:0}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin:22px 0}.drive{background:linear-gradient(145deg,#0e1822,#0a1119);border:1px solid #1d2c3c;border-radius:16px;padding:18px}.drive:hover{border-color:#2fe07a}.dtop{display:flex;justify-content:space-between;font-weight:800;font-size:18px}.bar{height:9px;background:#1d2c3c;border-radius:99px;margin:14px 0 8px;overflow:hidden}.bar i{display:block;height:100%;background:#2fe07a}small,.mut{color:#8da6ba}.panel{background:#0c131b;border:1px solid #1d2c3c;border-radius:16px;overflow:hidden}.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:16px;border-bottom:1px solid #1d2c3c}.path{font-weight:800;word-break:break-all;flex:1}table{width:100%;border-collapse:collapse}th{text-align:left;color:#8da6ba;font-size:12px;letter-spacing:.08em;text-transform:uppercase;padding:12px 16px}td{padding:13px 16px;border-top:1px solid #142232}tr:hover td{background:#0e1822}.name{font-weight:650}.ic{font-size:22px;margin-right:10px}form.inline{display:inline-flex;gap:8px;flex-wrap:wrap}form.inline input{background:#0e1822;border:1px solid #2a3f55;color:#fff;border-radius:10px;padding:9px}@media(max-width:760px){aside{display:none}main{padding:16px}th:nth-child(3),td:nth-child(3),th:nth-child(4),td:nth-child(4){display:none}}"
            body=f"""<!doctype html><html><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><link rel=manifest href=/manifest.json><title>Home LAN PowerCenter</title><script>if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js')</script><style>{css}</style></head>
            <body><div class=layout><aside><div class=logo>⚡ Home LAN<br><span>PowerCenter</span></div><div class=sub>{socket.gethostname()}<br>{local_ip()}:{ARGS.port}</div>
            <nav><a class=on href='/ui'>💾 Drives & Files</a><a href='/scan-ui'>📡 Scan LAN Devices</a><a href='/remote'>🦀 Remote / RustDesk</a><a href='/pair'>📱 Pair Mobile</a><a href='/update' onclick=\"return confirm('Update from GitHub and restart?')\">⬆ Update from GitHub</a><a href='/search?q=mp4'>🎬 Media</a></nav>
            <p class=sub><span class=online>● Online</span><br>Open LAN · No token</p></aside>
            <main><header><div><h1>Drives & Files</h1><div class=mut><span class=online>●</span> {socket.gethostname()} · {local_ip()}</div></div>
            <form class=search action='/search'><input name=q placeholder='Search files across all drives…'><button class=primary>Search</button></form></header>
            <section class=cards>{drives}</section>
            <section class=panel><div class=toolbar>{up}<div class=path>{_h.escape(cur)}</div>
            <form class=inline action='/upload?path={quote(cur)}' method=post enctype='multipart/form-data'><input type=file name=file required><button class=primary>⬆ Upload</button></form>
            <form class=inline action='/mkdir'><input type=hidden name=path value='{_h.escape(cur)}'><input name=name placeholder='New folder' required><button>+ Folder</button></form></div>
            <table><tr><th>Name</th><th>Type</th><th>Size</th><th>Modified</th><th>Actions</th></tr>{rows}</table></section>
            <p class=mut>{len(items)} items</p></main></div></body></html>""".encode()
            self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body); return
        try:
            if u.path=="/api/info": return self.send_json({"hostname":socket.gethostname(),"ip":local_ip(),"os":platform.platform(),"drives":drives(),"roots":ARGS.root})
            if u.path=="/api/scan": return self.send_json({"devices":scan(q.get("cidr",[None])[0])})
            if u.path=="/api/drives": return self.send_json({"drives":drives()})
            if u.path=="/api/list":
                p=safe_path(q.get("path",[ARGS.root[0] if ARGS.root else os.path.expanduser("~")])[0])
                items=[]
                for n in sorted(os.listdir(p)):
                    fp=os.path.join(p,n)
                    try: items.append({"name":n,"path":fp,"dir":os.path.isdir(fp),"size":os.path.getsize(fp) if os.path.isfile(fp) else None})
                    except: pass
                return self.send_json({"path":p,"items":items})
            if u.path=="/api/stream":  # media streaming with Range support
                p=safe_path(q["path"][0]); size=os.path.getsize(p); rng=self.headers.get("Range","")
                start,end=0,size-1
                if rng.startswith("bytes="):
                    a,b=rng[6:].split("-",1); start=int(a or 0); end=int(b) if b else size-1
                self.send_response(206 if rng else 200)
                self.send_header("Content-Type",mimetypes.guess_type(p)[0] or "application/octet-stream")
                self.send_header("Accept-Ranges","bytes"); self.send_header("Access-Control-Allow-Origin","*")
                self.send_header("Content-Range",f"bytes {start}-{end}/{size}"); self.send_header("Content-Length",str(end-start+1)); self.end_headers()
                with open(p,"rb") as f:
                    f.seek(start); left=end-start+1
                    while left>0:
                        chunk=f.read(min(65536,left))
                        if not chunk: break
                        self.wfile.write(chunk); left-=len(chunk)
                return
            return self.send_json({"error":"not found"},404)
        except Exception as e: return self.send_json({"error":str(e)},400)
    def do_POST(self):
        if urlparse(self.path).path=="/upload":
            # multipart/form-data manual parse
            from urllib.parse import parse_qs as _pq
            qs=_pq(urlparse(self.path).query); dest=safe_path(qs.get("path",[ARGS.root[0] if ARGS.root else "."])[0])
            length=int(self.headers.get("Content-Length",0)); data=self.rfile.read(length)
            # find filename
            import re as _re
            m=_re.search(rb'filename="([^"]+)"',data)
            if m:
                fname=os.path.basename(m.group(1).decode())
                header_end=data.find(b"\r\n\r\n",m.start())
                start=header_end+4
                # boundary is first line
                boundary=data.split(b"\r\n")[0]
                end=data.rfind(boundary)
                content=data[start:end-2] if end>start else b""
                with open(os.path.join(dest,fname),"wb") as f: f.write(content)
            self.send_response(302); self.send_header("Location",f"/ui?path={urllib.parse.quote(dest)}"); self.end_headers(); return
        if getattr(ARGS,"tailscale_only",False) and not is_tailscale(self.client_address[0]): return self.send_json({"error":"Tailscale users only"},403)
        if not self.auth(): return self.send_json({"error":"bad token"},401)
        body=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))) or b"{}")
        try:
            if self.path=="/api/wol": wol(body["mac"]); return self.send_json({"ok":True})
            if self.path=="/api/ping": ok,ms=ping(body["ip"]); return self.send_json({"online":ok,"ping_ms":ms})
            # Remote: intentionally NO arbitrary shell. Add your own allow-listed actions here.
            return self.send_json({"error":"not found"},404)
        except Exception as e: return self.send_json({"error":str(e)},400)

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--port",type=int,default=8766); ap.add_argument("--token",default="",help="Optional. Empty = no token, open LAN")
    ap.add_argument("--root",action="append",default=[],help="Folder to share, repeatable"); ap.add_argument("--tailscale-only",action="store_true",help="Only allow Tailscale IPs 100.64.0.0/10 + localhost"); ap.add_argument("--all-drives",action="store_true",help="Share ALL drives (Windows C:\\ D:\\... / Linux /)")
    ARGS=ap.parse_args()
    if ARGS.all_drives:
        if os.name=='nt':
            import string; ARGS.root=[f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
        else:
            ARGS.root=['/']
        print('ALL DRIVES SHARED:', ARGS.root)
    print(f"PowerCenter Agent: http://{local_ip()}:{ARGS.port}  roots={ARGS.root or ['~']}")
    print("Keep this on LAN only. Do NOT port-forward.")
    bind="0.0.0.0"
    if ARGS.tailscale_only:
        tip=tailscale_ip()
        if tip: bind=tip; print(f"Open LAN: binding to {tip}:{ARGS.port} - LAN/Wi-Fi rejected")
        else: print("WARNING: No Tailscale IP found. Is Tailscale running/logged in? Filtering by source IP only.")
    ThreadingHTTPServer((bind,ARGS.port),H).serve_forever()
