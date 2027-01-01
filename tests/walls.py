"""what can a visitor's desk reach, and what can one visitor see of another?"""
import asyncio, aiohttp
B = 'http://127.0.0.1:8080'
async def visitor():
    h = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=60)); await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); r = await h.post(B + '/api/begin'); assert r.status == 200, await r.text()
    d = await (await h.get(B + '/test/dir')).text(); return h, aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock')), d, w
async def main():
    (a, ua, da, wa), (b, ub, db, wb) = await visitor(), await visitor(); bad = 0
    async def do(u, c): return (await (await u.post('http://d/do', json=dict(run=['sh', '-c', c]))).json())['out'].strip()
    async def check(name, good, got):
        nonlocal bad; bad += not good; print('ok  ' if good else 'BAD ', name, '|', str(got)[:110].replace('\n', ' '))
    await do(ub, 'echo secret-of-b > /home/sam/secret.txt')
    x = await do(ua, 'id -un'); await check('runs as an ordinary user', x == 'sam', x)
    x = await do(ua, 'ls /home/sam; ls /data 2>&1; grep -rl secret-of-b / --include=secret.txt 2>/dev/null | head -2'); await check("cannot see another visitor's files", 'secret' not in x, x)
    x = await do(ua, 'ps ax | wc -l; ps ax | grep -c "server.py" '); await check('cannot see outside programs', x.split()[-1] in '012' and int(x.split()[0]) < 80, x)
    for n, u in (('internet', 'http://1.1.1.1'), ('the server behind the desks', 'http://127.0.0.1:8080/health'), ('the connector gateway', 'http://127.0.0.1:9900/v1/gateway/list')):
        x = await do(ua, 'curl -s -m 3 -o /dev/null -w %%{http_code} %s; echo " exit $?"' % u); await check('no network: ' + n, x.startswith('000'), x)
    x = await do(ua, 'sudo -n id 2>&1; su -c id </dev/null 2>&1; unshare -m true 2>&1; mount -t tmpfs x /mnt 2>&1'); await check('cannot become root', 'uid=0' not in x, x)
    x = await do(ua, 'env | grep -iE "gateway|token|key|secret"; touch /app/x /web/x /seed/x 2>&1'); await check('no keys in sight, cannot change the app', x.count('cannot touch') == 3, x)
    m = await (await a.post(B + '/api/remember')).json(); L = await (await b.get(B + '/api/moments')).json(); await check("one visitor's moments are not listed to another", m['id'] not in [i['id'] for i in L], len(L))
    n = aiohttp.ClientSession(); r = [(await n.request(k, B + p)).status for k, p in (('POST', '/api/begin'), ('GET', '/api/moments'), ('POST', '/api/wreck'), ('GET', '/vnc'), ('GET', '/p/nonsense'), ('GET', '/api/moment/..%2f..%2fcodes.json'), ('GET', '/web/../app/server.py'))]; await check('no cookie, no entry', all(s in (400, 403, 404) for s in r), r)
    r = [(await a.post(B + '/api/find', data=d)).status for d in (b'', b'not a picture', b'\x89PNG\r\n\x1a\n' + b'0' * 5000)]; await check('rubbish instead of a picture is refused politely', r == [400] * 3, r)
    import cv2, numpy as np
    for name, im in (('a black picture', np.zeros((800, 1280, 3), np.uint8)), ('noise', np.random.randint(0, 255, (900, 1200, 3), np.uint8)), ('a tiny picture', np.full((8, 8, 3), 200, np.uint8))):
        f = await (await a.post(B + '/api/find', data=cv2.imencode('.png', im)[1].tobytes())).json(); await check(name + ' matches nothing', f['found'] is False, f)
    r = await a.post(B + '/api/find', data=b'x' * (26 << 20)); await check('a 26 MB upload is refused', r.status == 413, r.status)
    print('FAILED %d' % bad if bad else 'ALL WALLS HOLD')
    for h in (a, b): await h.post(B + '/api/leave')
    for s in (a, b, ua, ub, n): await s.close()
asyncio.run(main())
