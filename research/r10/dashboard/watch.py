"""Read-only progress view. Only typed, allowlisted fields leave the coordinator."""
import argparse
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import secrets
import threading
import time

NAMES = {"network4": "任务网", "blind2": "匹配族", "flow2": "八人组织",
         "scale": "跨规模", "roles2": "角色干预"}
STATES = {"passed": "验收通过", "running": "运行中", "failed": "验收失败",
          "paused": "已暂停", "auditing": "核验分片", "analyzing": "统计复算",
          "ready": "就绪", "idle": "空闲", "retry": "重试中", "offline": "离线"}


def count(n):
    if type(n) is not int or not 0 <= n < 10**10:
        raise ValueError("invalid count")
    return n


def collect(root):
    try:
        raw = json.loads((root / "status/fleet.json").read_bytes())
        tasks = [dict(name=NAMES[t["name"]], done=count(t["done"]), total=count(t["total"]),
                      retries=count(t["retries"]),
                      eta_s=None if t["eta_s"] is None else count(t["eta_s"]))
                 for t in raw["tasks"]]
        devices = [dict(state=STATES[d["state"]], done=count(d["done"])) for d in raw["devices"]]
        stamp = count(int(raw["updated"]))
        state = STATES[raw["state"]]
        if raw["state"] == "running" and time.time() - stamp > 45:
            state = "心跳过期"
        return dict(state=state, updated=stamp, elapsed_s=count(raw["elapsed_s"]),
                    smoke=raw["smoke"] is True, tasks=tasks, devices=devices)
    except (ValueError, TypeError, KeyError, OSError, OverflowError):
        return dict(state="等待有效状态", updated=0, elapsed_s=0, smoke=False, tasks=[], devices=[])


def render(data):
    h = Path(__file__).with_name("style.html").read_text("utf8")
    title = "模拟烟测" if data["smoke"] else "分片进度"
    stamp = datetime.fromtimestamp(data["updated"]).strftime("%m-%d %H:%M:%S") if data["updated"] else "—"
    h += f'<header>R10 / {title}　{stamp}<a href="snapshot.json" download>导出快照</a></header>'
    h += f'<h1>{data["state"]}　{timedelta(seconds=data["elapsed_s"])}</h1><section>'
    for i,d in enumerate(data["devices"]):
        h += f'<article>计算槽 {i+1}　{d["state"]}　已收 {d["done"]}</article>'
    h += '</section><h2>各组验收进度</h2>'
    for t in data["tasks"]:
        done, total = t["done"], t["total"]
        eta = "—" if t["eta_s"] is None else timedelta(seconds=t["eta_s"])
        cls = "ok" if done == total else "work"
        h += f'<article class="{cls}"><b>{t["name"]}</b><strong>{done}/{total}</strong>'
        h += f'<progress value="{done}" max="{total}"></progress><div>预计剩余 {eta}</div>'
        h += f'<small>重试 {t["retries"]}</small></article>'
    return h + "<footer>设备收片和重试仅统计本次启动。预计剩余按本次各组平均速度估算。</footer>"


class Monitor(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        prefix = self.server.prefix
        if not any(secrets.compare_digest(self.path.encode(), p.encode())
                   for p in (prefix, prefix + "snapshot.json")):
            return self.send_error(404)
        data = collect(self.server.root)
        body, mime = ((render(data), "text/html") if self.path == prefix
                      else (json.dumps(data), "application/json"))
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body.encode())


class Local(ThreadingHTTPServer):
    def verify_request(self, request, address):
        return ipaddress.ip_address(address[0]) in self.net


def private_interface(value):
    if "/" not in value:
        raise ValueError("supply the LAN interface and prefix length")
    addr = ipaddress.IPv4Interface(value)
    if not any(addr.network.subnet_of(ipaddress.ip_network(n))
               for n in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12")):
        raise ValueError("RFC 1918 subnet required")
    return addr


def serve(root, addr, port, prefix):
    service = Local((str(addr.ip), port), Monitor)
    service.root, service.net, service.prefix = root, addr.network, prefix
    return service


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--port", type=int, default=19880)
    parser.add_argument("--lan", type=private_interface, help="private interface IP/prefix")
    args = parser.parse_args()
    with serve(args.root, ipaddress.IPv4Interface("127.0.0.1/32"), args.port, "/") as loop:
        if args.lan:
            lan = serve(args.root, args.lan, args.port, "/" + secrets.token_urlsafe(24) + "/")
            threading.Thread(target=lan.serve_forever, daemon=True).start()
            print(f"Private link: http://{args.lan.ip}:{lan.server_port}{lan.prefix}", flush=True)
        print(f"Local: http://127.0.0.1:{loop.server_port}/", flush=True)
        loop.serve_forever()
