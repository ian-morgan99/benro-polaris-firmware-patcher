#!/usr/bin/env bash
# Run from the patcher root. Supply the harness bundle and a fresh output path.
# Logic tests only. This guest uses the production adapter with a fake camera.
set -euo pipefail
umask 077
bundle=$(realpath "$1")
mkdir "$2"
out=$(realpath "$2")
echo "1d893a99f14b7c5865de6449ffeae490cfe4e1694d8ffb2f5d925e72ac956d94  $bundle/lock.json" | sha256sum -c --status
image=$(jq -r .image "$bundle/lock.json")
[[ $(docker image inspect --format '{{.Id}}' "$image") == "$image" ]]
for member in initramfs.gz kernel; do
    echo "$(jq -r --arg name "$member" '.sha256[$name]' "$bundle/lock.json")  $bundle/$member" | sha256sum -c --status
done
arm-linux-gnueabi-gcc -O2 -std=gnu11 -Wall -Wextra -Werror \
    -Wno-unused-variable -Wno-unused-function -Icontainer/testdata \
    container/test_stage2_native_admission.c container/stage2_policy.c \
    -static -o "$out/check" -pthread -ldl -latomic
sha256sum container/stage2_loader.c container/test_stage2_native_admission.c
(
    cd "$out"
    sha256sum check
    cat >init <<'INIT'
#!/bin/busybox sh
B=/bin/busybox
$B mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
$B mount -t proc proc /proc
$B mkdir -p /tmp /run
/check
echo "ADMISSION_RC=$?"
$B poweroff -f
INIT
    chmod 755 init
    # Append only to a new private archive. Keep the locked bootstrap untouched.
    cp "$bundle/initramfs.gz" guest.gz
    printf 'init\ncheck\n' | cpio -o --quiet -H newc --owner=0:0 | gzip -n >>guest.gz
    chmod 444 guest.gz
)
docker run --pull=never --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges \
    --pids-limit 32 --user 65534:65534 --cpus 1 --memory 384m \
    --mount "type=bind,src=$bundle/kernel,dst=/kernel,readonly" --mount "type=bind,src=$out/guest.gz,dst=/guest,readonly" \
    --entrypoint /usr/bin/timeout "$image" -k 2 45 /usr/bin/qemu-system-arm \
    -accel tcg -machine virt,highmem=off -cpu cortex-a7 -smp 1 -m 192 -nodefaults -display none \
    -monitor none -serial stdio -nic none -no-reboot -kernel /kernel -initrd /guest \
    -append 'console=ttyAMA0 rdinit=/init quiet panic=1' >"$out/console.log" 2>&1
tr -d '\r' <"$out/console.log" | grep -E '^(PASS:|ADMISSION_RC=)'
tr -d '\r' <"$out/console.log" | grep -x 'ADMISSION_RC=0' >/dev/null
