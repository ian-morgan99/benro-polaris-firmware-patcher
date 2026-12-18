set -eu
PG=/src/bin/pgphoto
W=/work
XT=arm-linux-gnueabi
NEW_CORE=/built/libgphoto2.so.6
NEW_PORT=/built/libgphoto2_port.so.12
  python3 /opt/patcher/analyze_pgphoto.py "$PG" --apply "$W/pgphoto.base" >/dev/null
  python3 /opt/patcher/polaris_bulb_dispatch_patch.py "$W/pgphoto.base" --in-place
  python3 /opt/patcher/polaris_bulb_poll_budget_patch.py "$W/pgphoto.base" --in-place
  python3 /opt/patcher/polaris_cancel_writer_patch.py "$W/pgphoto.base" --in-place
  python3 /opt/patcher/stage2_patch.py \
    --pgphoto "$W/pgphoto.base" --core "$NEW_CORE" --port "$NEW_PORT" \
    --nm "$XT-nm" --readelf "$XT-readelf" \
    --reliability-base "$PG" \
    --outdir "$W/s2" --out "$W/s2/pgphoto.stage2ondisk"
  cp /opt/patcher/stage2_loader.c "$W/s2/stage2_ondisk_loader.c"
  cp /opt/patcher/stage2_policy.h /opt/patcher/stage2_policy.c "$W/s2/"
  ( cd "$W/s2" && $XT-gcc -shared -fPIC -O2 -std=gnu11 -mfloat-abi=soft -Wall -Wextra \
      -Wl,-soname,libpolaris_stage2.so -I. stage2_ondisk_loader.c stage2_policy.c \
      -o libpolaris_stage2.so -ldl )
for name in pgphoto.stage2ondisk libpolaris_stage2.so; do
 cmp /work/s2/$name /built/ondisk/$name
 sha256sum /work/s2/$name
done
