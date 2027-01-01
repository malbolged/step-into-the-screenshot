#!/bin/sh
# one desk = its own files, processes and network. $1 = its folder
set -e
echo 600 > /proc/self/oom_score_adj     # if memory runs out, a desk goes, never the server
mount --make-rprivate /
mount --bind "$1/home" /home/sam
mkdir -p /run/desk; mount --bind "$1/run" /run/desk
mount -t tmpfs -o mode=1777,size=512m tmpfs /tmp
mount -t tmpfs -o mode=0755,size=1m tmpfs /data
ip link set lo up
mkdir -p /tmp/.X11-unix; chmod 1777 /tmp/.X11-unix
cd /home/sam
unset GATEWAY PUBLIC_URL AGENTMAIL_INBOX TESTING DATA      # nothing about the outside is told to a desk
exec setpriv --reuid sam --regid sam --init-groups --no-new-privs --inh-caps=-all --bounding-set=-all prlimit --nproc=3000 --fsize=300000000 --core=0 python3 /app/desk.py
