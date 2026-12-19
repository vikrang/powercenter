
"""
PowerCenter - LAN Scanner (presentable table version)
Drop-in:  from lan_scanner import scan_lan, render_html_table, print_table
Run:      python lan_scanner.py            # terminal table
          python lan_scanner.py --html     # writes lan_scan.html
No extra dependencies. Works Windows / Linux / Termux (arp may need root on Android).
"""
import concurrent.futures, ipaddress, platform, re, socket, subprocess, sys, json, html
from datetime import datetime

# --- OUI lookup: common vendors offline, extend as needed ---
OUI = {
 "00:50:56":"VMware","00:0C:29":"VMware","08:00:27":"VirtualBox","52:54:00":"QEMU/KVM",
 "B8:27:EB":"Raspberry Pi","DC:A6:32":"Raspberry Pi","E4:5F:01":"Raspberry Pi",
 "F0:9F:C2":"Ubiquiti","24:A4:3C":"Ubiquiti","78:8A:20":"Ubiquiti",
 "00:1A:2B":"Cisco","00:25:9C":"Cisco","F4:CF:E2":"Cisco",
 "C0:56:27":"Belkin","94:10:3E":"Belkin/Linksys","C4:41:1E":"Linksys",
 "00:14:BF":"Linksys","00:18:39":"Linksys","58:6D:8F":"Linksys",
 "A0:40:A0":"Netgear","20:4E:7F":"Netgear","9C:3D:CF":"Netgear","84:1B:5E":"Netgear",
 "14:CC:20":"TP-Link","50:C7:BF":"TP-Link","EC:08:6B":"TP-Link","30:B5:C2":"TP-Link","54:AF:97":"TP-Link",
 "00:1D:0F":"TP-Link","F4:F2:6D":"TP-Link","98:DA:C4":"TP-Link",
 "00:26:5A":"D-Link","1C:7E:E5":"D-Link","C8:BE:19":"D-Link",
 "00:15:E9":"D-Link","5C:D9:98":"D-Link",
 "AC:84:C6":"TP-Link/Archer","60:32:B1":"TP-Link",
 "00:0F:66":"Cisco-Linksys","00:11:50":"Belkin",
 "3C:7A:9F":"Apple","AC:BC:32":"Apple","F0:18:98":"Apple","A4:83:E7":"Apple","DC:2B:2A":"Apple","70:CD:60":"Apple",
 "00:1B:63":"Apple","00:23:DF":"Apple","28:CF:DA":"Apple","84:38:35":"Apple",
 "5C:F9:38":"Samsung","8C:77:12":"Samsung","CC:07:AB":"Samsung","E8:50:8B":"Samsung","34:23:BA":"Samsung",
 "00:12:47":"Samsung","00:15:B9":"Samsung","00:16:6C":"Samsung",
 "64:B3:10":"Xiaomi","28:6C:07":"Xiaomi","F8:A4:5F":"Xiaomi","50:8F:4C":"Xiaomi","78:11:DC":"Xiaomi",
 "00:9E:C8":"Xiaomi","34:CE:00":"Xiaomi",
 "54:60:09":"Google","F4:F5:D8":"Google","DA:A1:19":"Google (randomised?)",
 "00:1A:11":"Google","3C:5A:B4":"Google",
 "18:B4:30":"Nest/Google","64:16:66":"Nest",
 "B0:BE:76":"TP-Link/Kasa","50:D4:F7":"Kasa",
 "44:65:0D":"Amazon","68:54:FD":"Amazon","FC:A1:83":"Amazon","00:FC:8B":"Amazon","74:C2:46":"Amazon",
 "00:17:88":"Philips Hue","EC:B5:FA":"Philips Hue",
 "00:04:20":"Slim Devices","00:0E:58":"Sonos","5C:AA:FD":"Sonos","94:9F:3E":"Sonos",
 "00:1C:B3":"Apple/AirPort","00:24:36":"Apple",
 "D8:50:E6":"ASUSTek","1C:87:2C":"ASUSTek","04:D4:C4":"ASUSTek","2C:FD:A1":"ASUSTek",
 "00:1F:C6":"ASUSTek","10:7B:44":"ASUSTek",
 "00:E0:4C":"Realtek","52:54:4C":"Realtek",
 "00:1B:21":"Intel","3C:97:0E":"Intel","A0:C5:89":"Intel","8C:8D:28":"Intel","F8:59:71":"Intel",
 "00:15:17":"Intel","00:16:EA":"Intel","00:13:E8":"Intel",
 "D8:CB:8A":"Micro-Star/MSI","00:24:1D":"Gigabyte","74:D4:35":"Gigabyte",
 "00:25:22":"ASRock","D0:50:99":"ASRock",
 "00:26:B9":"Dell","F8:BC:12":"Dell","18:03:73":"Dell","B0:83:FE":"Dell",
 "00:14:22":"Dell","00:1A:A0":"Dell","00:21:9B":"Dell",
 "3C:D9:2B":"HP","00:1E:0B":"HP","2C:44:FD":"HP","70:5A:0F":"HP",
 "00:1F:29":"HP","00:17:A4":"HP",
 "00:21:6A":"Intel","00:22:FB":"Intel",
 "E8:DE:27":"TP-Link","14:EB:B6":"TP-Link",
 "00:0A:E4":"Wistron","00:16:D4":"Compal",
 "FC:FB:FB":"Cisco","00:07:0D":"Cisco",
 "00:50:F2":"Microsoft","28:18:78":"Microsoft","7C:1E:52":"Microsoft",
 "00:15:5D":"Microsoft Hyper-V","00:03:FF":"Microsoft",
 "9C:93:4E":"Xiaomi","64:09:80":"Xiaomi",
 "C8:3A:35":"Tenda","00:B0:0C":"Tenda",
 "00:1E:58":"D-Link","00:22:B0":"D-Link",
 "A4:2B:B0":"TP-Link","C0:25:E9":"TP-Link",
 "00:09:5B":"Netgear","00:14:6C":"Netgear","00:18:4D":"Netgear","00:1B:2F":"Netgear","00:1E:2A":"Netgear","00:1F:33":"Netgear","00:22:3F":"Netgear","00:24:B2":"Netgear","00:26:F2":"Netgear",
 "20:E5:2A":"Netgear","28:C6:8E":"Netgear","2C:B0:5D":"Netgear","44:A5:6E":"Netgear","4C:60:DE":"Netgear","6C:B0:CE":"Netgear","80:37:73":"Netgear","9C:D3:6D":"Netgear","A0:63:91":"Netgear","B0:7F:B9":"Netgear","C0:3F:0E":"Netgear","C4:04:15":"Netgear","E0:46:9A":"Netgear","E0:91:F5":"Netgear","F0:7D:68":"Netgear",
}
# first-octet randomised / locally-administered check
def vendor(mac):
    if not mac or mac in ("-","00:00:00:00:00:00"): return "-"
    oui = mac.upper()[:8]
    if oui in OUI: return OUI[oui]
    try:
        if int(mac.split(":")[0],16) & 0b10: return "Randomised MAC (phone/private)"
    except: pass
    return "Unknown ("+oui+")"

def local_subnet():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8",80)); ip=s.getsockname()[0]
    finally: s.close()
    return ip, ipaddress.ip_network(ip+"/24", strict=False)

def ping(ip):
    cmd = ["ping","-n","1","-w","300",str(ip)] if platform.system()=="Windows" else ["ping","-c","1","-W","1",str(ip)]
    try: subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2)
    except: pass

def arp_table():
    out=""
    for cmd in (["arp","-a"],["ip","neigh"]):
        try: out+=subprocess.check_output(cmd, text=True, timeout=5, stderr=subprocess.DEVNULL)
        except: pass
    table={}
    for ip,mac in re.findall(r"(\d+\.\d+\.\d+\.\d+).*?([0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5})", out):
        mac=mac.replace("-",":").upper()
        if mac not in ("FF:FF:FF:FF:FF:FF",) and not ip.endswith(".255"):
            table[ip]=mac
    return table

def hostname(ip):
    try: return socket.gethostbyaddr(ip)[0]
    except: return "-"

def guess_type(v, host, ip, gateway):
    h=(host or "").lower()
    if ip==gateway: return "Router / Gateway"
    if any(k in h for k in ("iphone","ipad","macbook","imac")) or v=="Apple": return "Apple device"
    if any(k in h for k in ("android","galaxy","pixel","redmi","mi-","xiaomi")): return "Phone / Tablet"
    if any(k in h for k in ("tv","bravia","chromecast","firetv","roku")): return "TV / Streaming"
    if any(k in h for k in ("printer","epson","canon","hp-","brother")): return "Printer"
    if "raspberry" in v.lower(): return "Raspberry Pi"
    if v in ("Amazon",): return "Echo / Fire device"
    if "hue" in v.lower() or "kasa" in v.lower(): return "Smart home"
    if any(k in v for k in ("TP-Link","Netgear","D-Link","Linksys","Ubiquiti","Tenda","Cisco")): return "Network gear / AP"
    return "-"

def scan_lan():
    my_ip, net = local_subnet()
    gateway = str(list(net.hosts())[0])
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        list(ex.map(ping, [str(h) for h in net.hosts()]))
    arp = arp_table(); arp.setdefault(my_ip,"-")
    rows=[]
    for ip in sorted(arp, key=lambda x: tuple(map(int,x.split(".")))):
        mac=arp[ip]; v=vendor(mac); host=hostname(ip)
        rows.append({"ip":ip,"mac":mac,"vendor":v,"hostname":host,
                     "type":guess_type(v,host,ip,gateway),
                     "note":"This device" if ip==my_ip else ("Gateway" if ip==gateway else "")})
    return rows

def print_table(rows):
    cols=[("#",4),("IP Address",16),("MAC Address",19),("Vendor (OUI)",28),("Hostname",26),("Type",22)]
    line="+"+"+".join("-"*(w+2) for _,w in cols)+"+"
    print(line); print("| "+" | ".join(t.ljust(w) for t,w in cols)+" |"); print(line)
    for i,r in enumerate(rows,1):
        vals=[str(i),r["ip"],r["mac"],r["vendor"],r["hostname"],r["type"]+(f' ({r["note"]})' if r["note"] else "")]
        print("| "+" | ".join(str(v)[:w].ljust(w) for v,(_,w) in zip(vals,cols))+" |")
    print(line); print(f'{len(rows)} device(s)  |  {datetime.now():%d %b %Y, %I:%M %p}')

def render_html_table(rows, title="LAN Scanner"):
    trs="".join(
      f"<tr><td>{i}</td><td class=mono>{html.escape(r['ip'])}</td><td class=mono>{html.escape(r['mac'])}</td>"
      f"<td>{html.escape(r['vendor'])}</td><td>{html.escape(r['hostname'])}</td><td>{html.escape(r['type'])}</td>"
      f"<td>{html.escape(r['note'])}</td></tr>" for i,r in enumerate(rows,1))
    return f"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:20px}}
h2{{margin:0 0 4px}} .sub{{color:#94a3b8;margin-bottom:16px;font-size:14px}}
.wrap{{overflow-x:auto;background:#1e293b;border-radius:12px}}
table{{border-collapse:collapse;width:100%;min-width:760px;font-size:14px}}
th{{text-align:left;background:#334155;padding:12px;position:sticky;top:0}}
td{{padding:10px 12px;border-top:1px solid #334155}} tr:hover td{{background:#273449}}
.mono{{font-family:ui-monospace,Consolas,monospace;white-space:nowrap}}
input{{width:100%;box-sizing:border-box;padding:11px 14px;margin-bottom:14px;border-radius:10px;border:1px solid #334155;background:#1e293b;color:#fff}}
</style><h2>📡 {title}</h2><div class=sub>{len(rows)} device(s) found · {datetime.now():%d %b %Y, %I:%M %p}</div>
<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px">
<button onclick="location.reload()" style="padding:11px 18px;border:0;border-radius:10px;background:#2563eb;color:#fff;font-weight:600;cursor:pointer">↻ Rescan / Refresh</button>
<label style="align-self:center;color:#94a3b8;font-size:14px"><input type=checkbox id=auto checked onchange="toggleAuto()"> Auto-refresh every 30s <span id=cd></span></label>
</div>
<script>
let t=30,timer;
function tick(){document.getElementById('cd').textContent='('+t+'s)'; if(--t<0) location.reload();}
function toggleAuto(){clearInterval(timer); t=30; document.getElementById('cd').textContent='';
 if(document.getElementById('auto').checked) timer=setInterval(tick,1000);}
toggleAuto();
</script>
<input placeholder="Search IP, MAC, vendor, hostname..." oninput="document.querySelectorAll('tbody tr').forEach(r=>r.style.display=r.innerText.toLowerCase().includes(this.value.toLowerCase())?'':'none')">
<div class=wrap><table><thead><tr><th>#</th><th>IP Address</th><th>MAC Address</th><th>Vendor (OUI)</th><th>Hostname</th><th>Type</th><th>Note</th></tr></thead>
<tbody>{trs}</tbody></table></div>"""

if __name__=="__main__":
    rows=scan_lan()
    if "--html" in sys.argv:
        open("lan_scan.html","w",encoding="utf-8").write(render_html_table(rows)); print("Wrote lan_scan.html")
    elif "--json" in sys.argv: print(json.dumps(rows,indent=2))
    else: print_table(rows)
