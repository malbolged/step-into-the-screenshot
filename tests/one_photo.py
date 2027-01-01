"""photo of a fresh desk, several camera seeds: does the matcher find it? prints why not"""
import asyncio, aiohttp, cv2, numpy as np, sys
sys.path[:0] = ['/tests', '/app']; import phone, match
B = 'http://127.0.0.1:8080'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as h:
        await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); await h.post(B + '/api/begin'); m = await (await h.post(B + '/api/remember')).json(); im = cv2.imdecode(np.frombuffer(await (await h.get(B + m['image'])).read(), np.uint8), 1); await w.close(); await h.post(B + '/api/leave')
    S = [match.Saved('x', im)]; cv2.imwrite('/tmp/desk.png', im)
    for s in (4, 5, 6):
        p = phone.photo(im, s)[0]; cv2.imwrite('/tmp/ph%d.jpg' % s, p); r = match.find(p, S); print(s, p.shape, r['found'], r.get('same'), r.get('worst')); q = match._shrink(p); k, d = cv2.SIFT_create(5000).detectAndCompute(cv2.cvtColor(q, 6), None); print('   rough', match._rough(k, d, S[0])[0], 'points', len(k))
asyncio.run(main())
