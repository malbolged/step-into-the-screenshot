"""how much memory does a desk take, does a closed one give it back, and how high is the peak while stepping in?"""
import asyncio, aiohttp, json, time
B = 'http://127.0.0.1:8080'; G = '/sys/fs/cgroup/'
def used():
    s = dict(l.split() for l in open(G + 'memory.stat')); return round((int(s['anon']) + int(s['shmem'])) / 1e6)
peak = 0
async def sampler():
    global peak
    while True: peak = max(peak, used()); await asyncio.sleep(.1)
async def main():
    global peak
    asyncio.ensure_future(sampler()); print('no desk', used(), 'MB'); H = []
    for i in range(3):
        h = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=60)); await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); t = time.time(); r = await h.post(B + '/api/begin'); assert r.status == 200, await r.text(); await asyncio.sleep(4); H.append((h, w)); print(i + 1, 'desks', used(), 'MB, opened in', round(time.time() - t - 4, 1), 's')
    h = H[0][0]; m = await (await h.post(B + '/api/remember')).json()
    for i in range(4):
        peak = 0; r = await (await h.post(B + '/api/open/' + m['id'])).json(); await asyncio.sleep(3); print('step in', i + 1, r['total'], 's, same', r['same'], 'peak', peak, 'then', used(), 'MB')
    for h, w in H: await h.post(B + '/api/leave'); await w.close(); await h.close()
    await asyncio.sleep(2); print('all closed', used(), 'MB'); print(open(G + 'memory.events').read().replace('\n', ' '))
asyncio.run(main())
