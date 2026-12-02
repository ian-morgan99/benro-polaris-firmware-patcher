#!/usr/bin/env python3
"""Turn Polaris live view off using the repo's own wire client.

Reuses scripts/canary-probe.py's Polaris class rather than reimplementing the
9090 framing, so the frame format cannot drift from what the probe and the
qualification round already send.

Code 292 (preview state) is not answered on request -- it only arrives in the
device's periodic push stream -- so the state is read by draining frames until a
292 turns up, rather than sending 292 and waiting for a reply that never comes.
The stop itself is an explicit 291 state:0; whose ack IS answered.
"""
import importlib.util
import sys
import time

spec = importlib.util.spec_from_file_location(
    "canary_probe", "/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher/scripts/canary-probe.py"
)
cp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cp)

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.0.1"
bind = sys.argv[2] if len(sys.argv) > 2 else "192.168.0.4"


def read_preview_state(client, seconds):
    """Drain the push stream until a 292 shows up. Returns payload or None."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            code, payload = client.frame(deadline)
        except TimeoutError:
            return None
        if code == 292:
            return payload


p = cp.Polaris(host, 9090, bind, 15)
try:
    p.send(284)
    p.wait_code(284, 5)
    p.send(820)
    auth = p.wait_code(820, 12)
    if cp.field(auth, "needed") == "1":
        print("ABORT: device requires a password", flush=True)
        sys.exit(1)
    p.send(823, payload="app:openpolaris-liveview-off;ver:1;")

    before = read_preview_state(p, 20)
    print(f"PREVIEW before={before}", flush=True)

    p.send(291, payload="state:0;")
    ack = p.wait_code(291, 15)
    print(f"PREVIEW stop_ack={ack}", flush=True)

    # Confirm from the push stream, not from the ack.
    confirmed = read_preview_state(p, 25)
    print(f"PREVIEW confirmed={confirmed}", flush=True)

    ok = cp.field(confirmed, "state") == "0"
    print(f"RESULT liveview={'OFF' if ok else 'NOT CONFIRMED OFF'}", flush=True)
    sys.exit(0 if ok else 1)
finally:
    p.close()
