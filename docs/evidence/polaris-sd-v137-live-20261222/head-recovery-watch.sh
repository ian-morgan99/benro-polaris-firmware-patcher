#!/usr/bin/env bash
# Single durable watcher: replaces repeated manual probes. Logs only on state
# change (sshd :22 or astro :8090 returning), then exits when the head recovers.
LOG=/home/ian/Documents/VSCodeProjects/BenroPolarisPatcher/docs/evidence/polaris-sd-v137-live-20261222/recovery-watch.log
prev=""
while true; do
  s22=down; s8090=down
  timeout 4 bash -c "echo > /dev/tcp/192.168.0.1/22" 2>/dev/null && s22=OPEN
  timeout 4 bash -c "echo > /dev/tcp/192.168.0.1/8090" 2>/dev/null && s8090=OPEN
  cur="22=$s22 8090=$s8090"
  if [ "$cur" != "$prev" ]; then
    echo "=== recovery-watch $(date -u +%FT%TZ) $cur ===" >> "$LOG"
    prev="$cur"
  fi
  if [ "$s22" = OPEN ] && [ "$s8090" = OPEN ]; then
    echo "RECOVERED $(date -u +%FT%TZ): sshd + astro both up. Ready for install-astro-kit.sh." >> "$LOG"
    exit 0
  fi
  sleep 60
done
