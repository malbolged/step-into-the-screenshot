#!/bin/sh
# starts the server and starts it again if it ever stops. On a Sprite the image's own start command always runs, so settings come from /data/env (one NAME=value per line)
mkdir -p /dev/shm /data; mountpoint -q /dev/shm || mount -t tmpfs -o mode=1777,size=1g tmpfs /dev/shm     # browsers need it, a Sprite has none
while :; do
  set -a; [ -f /data/env ] && . /data/env; set +a
  python3 /app/server.py; echo "server stopped ($?), starting again"; sleep 1
done
