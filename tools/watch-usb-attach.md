# USB attach watchers — how to arm them so they actually survive

Used to catch a K-3 III / K-01 attach with its VID:PID (`25fb:0189`, `25fb:0183`) and the sysfs path,
which is what distinguishes a physical/topology failure from a firmware regression.

## The failure mode that bit us

A watcher armed as a long inline command through nested ssh quoting **died silently**. Its log contained
only the `watch start` line and no process matched — so for ~15 minutes we believed rig attach detection
was running when it was not. A missing camera looked like "nothing happened" rather than "nobody was
looking".

Two separate causes:
- `scp` to the device **failed silently** (no file, no error surfaced by the wrapper).
- `setsid nohup /tmp/script.sh` reported `can't execute: No such file or directory` because the copy had
  never landed, and the failure was buried behind the `&`.

## Working method

Transfer with ssh stdin, verify the byte count, then start with `setsid sh -c "... &"` and **confirm the
process exists in a brand-new ssh session** before trusting it.

```bash
# 1. write the script locally, then push via stdin (scp silently fails on this device)
ssh root@192.168.0.1 "cat > /tmp/rigwatch.sh" < /tmp/rigwatch.sh
ssh root@192.168.0.1 'ls -l /tmp/rigwatch.sh; head -2 /tmp/rigwatch.sh'   # verify size + content

# 2. start detached
ssh root@192.168.0.1 'chmod +x /tmp/rigwatch.sh; setsid sh -c "/tmp/rigwatch.sh > /tmp/watch-rig.log 2>&1 &"'

# 3. PROVE it survived, from a fresh session — do not skip this
sleep 45
ssh root@192.168.0.1 'ps w -o pid,etime,args | grep "[r]igwatch.sh"; wc -l < /tmp/watch-rig.log'
```

On the PC side the same pattern works with `nohup bash -c '...' &`, but still verify with
`pgrep -f "seq 1 360"` rather than assuming the background job started.

## What the watcher must print on a change

Not just "something changed" — record enough to attribute it:

```sh
for d in /sys/bus/usb/devices/*/idVendor; do
  [ -f "$d" ] || continue
  v=$(cat "$d"); p=$(cat "$(dirname "$d")/idProduct"); n=$(cat "$(dirname "$d")/product | tr -d '\n')
  echo "  $v:$p $n"
done
```

Also capture the sysfs path (e.g. `1-1.2`) — hub port **`1-1.2`** is the known-good K-3 III route, and
direct USB-C has never enumerated a body (`rig-identity-and-k3iii-port-20261127/FINDINGS.md` §2). Without
the path, an attach event cannot be tied to the correct port.

## Sanity-check the bus before concluding "no camera"

An empty `ls /sys/bus/usb/devices/` over ssh is usually a **quoting artifact**, not an empty bus. Re-run
with a simple command and check `cat /proc/uptime` to rule out a reboot before treating it as evidence.
Expected rig baseline: 6 entries (`1-0:1.0 1-1 1-1:1.0 2-0:1.0 usb1 usb2`).
