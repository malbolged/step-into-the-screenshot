#!/bin/sh
# test server with the source folders mounted, so no rebuild is needed
export MSYS_NO_PATHCONV=1; P=$(pwd -W 2>/dev/null || pwd); docker rm -f step >/dev/null 2>&1
docker run -d --name step --shm-size 1g --memory 6g --memory-swap 6g -p 127.0.0.1:8080:8080 --cap-add SYS_ADMIN --cap-add NET_ADMIN --security-opt seccomp=unconfined --security-opt apparmor=unconfined -v "$P/app:/app:ro" -v "$P/web:/web:ro" -v "$P/tests:/tests:ro" -e MALLOC_ARENA_MAX=2 -e MALLOC_TRIM_THRESHOLD_=67108864 -e SPARE=${SPARE:-120} -e CLOSE=${CLOSE:-600} -e TESTING=1 -e GATEWAY=http://127.0.0.1:9900/v1/gateway -e MAIL_EVERY=2 step >/dev/null; for i in 1 2 3 4 5 6 7 8 9 10; do curl -sf localhost:8080/health && break; sleep 1; done; echo
