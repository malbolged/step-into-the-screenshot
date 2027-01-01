#!/bin/sh
# close every program and delete every file on this desk; prints how many files are left
for p in soffice.bin chromium mousepad thunar Thunar evince xfce4-terminal; do pkill -KILL "$p"; done
sleep .3
cd /home/sam && find . -mindepth 1 -delete 2>/dev/null
find /home/sam -mindepth 1 | wc -l
