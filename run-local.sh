#!/bin/sh
# builds and starts everything on http://localhost:8080 . A desk needs to make its own private network and mounts, hence the two extra rights
docker build -t step . && docker rm -f step 2>/dev/null; docker run -d --name step --shm-size 1g -p 127.0.0.1:8080:8080 --cap-add SYS_ADMIN --cap-add NET_ADMIN --security-opt seccomp=unconfined --security-opt apparmor=unconfined -v step-data:/data step
