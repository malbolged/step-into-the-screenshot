"""6 visitors for 4 places, all at once; then a place is freed"""
import asyncio, aiohttp, sys
B = 'http://127.0.0.1:8080'
async def v():
    h = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=90)); await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); r = await h.post(B + '/api/begin'); return h, w, r.status, (await r.text())[:80]
async def main():
    if 'kept' in sys.argv: print('after restart:', await (await aiohttp.ClientSession().get(B + '/health')).json()); return
    V = await asyncio.gather(*(v() for _ in range(6))); print('answers', sorted(x[2] for x in V), next((x[3] for x in V if x[2] != 200), '')); print(await (await V[0][0].get(B + '/health')).json())
    g = [x for x in V if x[2] == 200]; n = next((x for x in V if x[2] != 200), None); L = await asyncio.gather(*(x[0].post(B + '/api/remember') for x in g)); print('all keep at once', [r.status for r in L])
    await g[0][1].close(); await g[0][0].post(B + '/api/leave')
    if n: print('place freed, the next visitor gets', (await n[0].post(B + '/api/begin')).status)
    for x in V: await x[1].close(); await x[0].post(B + '/api/leave'); await x[0].close()
    print(await (await aiohttp.ClientSession().get(B + '/health')).json())
if __name__ == "__main__": asyncio.run(main())
