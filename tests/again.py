"""stepping into the moment you are already on must work, and its link must go on working"""
import asyncio, aiohttp
B = 'http://127.0.0.1:8080'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=60)) as h:
        await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); await h.post(B + '/api/begin'); await asyncio.sleep(1)
        a = await (await h.post(B + '/api/remember')).json(); b = await (await h.post(B + '/api/remember')).json(); print('kept twice, same id:', a['id'] == b['id'])
        for i in range(3):
            r = await h.post(B + '/api/open/' + a['id']); j = await r.json() if r.status == 200 else {}; print('open', r.status, j.get('total'), j.get('same'), 'missing', j.get('missing'))
        L = await (await h.get(B + '/api/moments')).json(); print('moments', len(L), '| first still there', (await h.get(B + '/api/moment/' + a['id'])).status == 200); await w.close(); await h.post(B + '/api/leave')
asyncio.run(main())
