#!/usr/bin/python3
"""Optional Linux WebKitGTK replay. Offscreen display required. No Apple or app claims."""

import argparse
import base64
import http.server
import io
import json
import pathlib
import secrets
import sys
import threading
import time

import gi

gi.require_version("WebKit2", "4.1")
gi.require_version("Gtk", "3.0")
import runpy

from gi.repository import GLib, Gtk, WebKit2

chart = runpy.run_path(str(pathlib.Path(__file__).with_name("liveview-chart.py")))
wire = None
parser = argparse.ArgumentParser(description=__doc__)
source = parser.add_mutually_exclusive_group(required=True)
source.add_argument("--wire", type=pathlib.Path, help="recorded multipart response")
source.add_argument("cadence", nargs="?", choices=("v141", "v142", "15"))
parser.add_argument("--truncate-last-at", type=int, metavar="BYTES",
                    help="end the replay inside the final JPEG and observe the renderer")
args = parser.parse_args()
if args.wire:
    audit = runpy.run_path(str(pathlib.Path(__file__).with_name("liveview-wire-audit.py")))
    with args.wire.open("rb") as f:
        trace = f.read(8 * 1024 * 1024 + 1)
    if len(trace) > 8 * 1024 * 1024:
        raise SystemExit("Choose a bounded capture under 8 MiB")
    payloads = []
    report = audit["audit"](io.BytesIO(trace), payloads=payloads)
    wire, chunks = audit["unpack"](io.BytesIO(trace))
    times = [t for _, t in chunks]
    if not 2 <= len(payloads) <= 64 or times[-1] > 60:
        raise SystemExit("Choose 2 to 64 complete frames captured within 60 seconds")
    if any(frame["size"] != (720, 480) for frame in report["frames"]):
        raise SystemExit("The pixel comparison requires 720 by 480 previews")
    if args.truncate_last_at is not None:
        if not 0 < args.truncate_last_at < len(payloads[-1]):
            parser.error("cut must be inside the last complete JPEG")
        offset = wire.rindex(payloads[-1]) + args.truncate_last_at
        stop_time = next(t for end, t in chunks if end >= offset)
        chunks = [(end, t) for end, t in chunks if end < offset] + [(offset, stop_time)]
        times = [t for _, t in chunks]
else:
    if args.truncate_last_at is not None:
        parser.error("a cut requires --wire")
    times = chart["schedule"](args.cadence)
    payloads = [chart["fixture"](i)[0] for i in range(30)]
key = "/" + secrets.token_hex(16)
frames = [
    "data:image/jpeg;base64," + base64.b64encode(payload).decode()
    for payload in payloads
]
html = """<!doctype html><img id="live"><script>
let start=performance.now(),result={times:[],seen:[], unmatched:0, samples:0},c=document.createElement("canvas"),x=c.getContext('2d',{willReadFrequently:true});
c.width=720;c.height=480;
function pixels(im){
 x.drawImage(im,0,0); return new Uint32Array(x.getImageData(0,0,720,480).data.buffer);
}
(async()=>{
let refs=await Promise.all(FRAMES.map(async src=>{let im=new Image();im.src=src;await im.decode();return pixels(im)}));
let live=document.querySelector("#live");live.src=location.pathname+'/stream';
setInterval(()=>{
 if(live.naturalWidth!==720)return;
 let px=pixels(live), idx=refs.findIndex(r=>{for(let i=0;i<r.length;i++)if(px[i]!==r[i])return false;return true});
 if(result.seen.at(-1)!==idx){result.times.push(Math.round(performance.now()-start));result.seen.push(idx);}
 if(idx<0)result.unmatched++;
 result.samples++;
},25);
})().catch(e=>result.error=String(e))</script>""".replace(
    "FRAMES", json.dumps(frames)
).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == key:
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(html)
        elif self.path == key + "/stream":
            start = time.monotonic()
            if wire is not None:
                previous = 0
                for end, timestamp in chunks:
                    time.sleep(max(0, start + timestamp - time.monotonic()))
                    self.wfile.write(wire[previous:end])
                    previous = end
                if args.truncate_last_at is None:
                    time.sleep(4)
                return
            self.wfile.write(
                b"HTTP/1.0 200 OK\r\nContent-Type: multipart/x-mixed-replace;boundary=boundarydonotcross\r\n\r\n--boundarydonotcross\r\n"
            )
            for i, t in enumerate(times):
                time.sleep(max(0, start + t - time.monotonic()))
                data = payloads[i]
                part = (
                    b"Content-Type: image/jpeg\r\nContent-Length: %d\r\nX-Timestamp: 0.000000\r\n\r\n"
                    % len(data)
                    + data
                    + b"\r\n--boundarydonotcross\r\n"
                )
                for k in range(0, len(part), 997):
                    self.wfile.write(part[k : k + 997])
            time.sleep(4)
        else:
            self.send_error(404)


sv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=sv.serve_forever, daemon=True).start()
win = Gtk.OffscreenWindow()
view = WebKit2.WebView.new_with_context(WebKit2.WebContext.new_ephemeral())
view.set_size_request(750, 520)
win.add(view)
win.show_all()
view.load_uri("http://127.0.0.1:" + str(sv.server_port) + key)
result = {}


def finish(v, r):
    global result
    try:
        result = json.loads(v.evaluate_javascript_finish(r).to_string())
        print(json.dumps(result))
    finally:
        Gtk.main_quit()


def check():
    view.evaluate_javascript("JSON.stringify(result)", -1, None, None, None, finish)
    return False


print(
    "WebKitGTK",
    WebKit2.get_major_version(),
    WebKit2.get_minor_version(),
    WebKit2.get_micro_version(),
    flush=True,
)
GLib.timeout_add(int(1000 * times[-1]) + 2100, check)
GLib.timeout_add(int(1000 * times[-1]) + 6000, Gtk.main_quit)
Gtk.main()
sv.shutdown()

if not result.get("samples") or result.get("error") or result["unmatched"]:
    raise SystemExit(1)

if wire is not None:
    distinct = set(payloads)
    if len(distinct) > 1 and len(set(result["seen"])) < 2:
        raise SystemExit("No frame transition observed during replay")
