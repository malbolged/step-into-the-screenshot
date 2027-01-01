"""the whole email road, against tests/fake_gateway.py"""
import asyncio, aiohttp, cv2, numpy as np, sys, time
sys.path.insert(0, '/tests'); import phone
B, F = 'http://127.0.0.1:8080', 'http://127.0.0.1:9900'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=60)) as h:
        await (await h.get(B + '/')).read(); ws = await h.ws_connect(B + '/api/events'); await h.post(B + '/api/begin'); m = await (await h.post(B + '/api/remember')).json(); p = await (await h.post(B + '/api/phone')).json(); print('address', p['mail'], 'code ok', len(p['code']) == 6, p['url'][:28])
        im = cv2.imdecode(np.frombuffer(await (await h.get(B + m['image'])).read(), np.uint8), 1); pic = cv2.imencode('.jpg', phone.photo(im, 4)[0])[1].tobytes(); cat = cv2.imencode('.jpg', np.random.randint(0, 255, (700, 900, 3), np.uint8))[1].tobytes()
        for s, b, f in ((p['code'], pic, 'A <a@example.com>'), ('Re: ' + p['code'] + ' hi', cat, 'B <b@example.com>'), ('hello', pic, 'C <c@example.com>'), (p['code'], b'', 'D <d@example.com>'), (p['code'], pic, 'mailer-daemon@example.com'), (p['code'], pic, 'desk@agentmail.to')): await h.post(F + '/test/send', params=dict(subject=s, **{'from': f}), data=b)
        await h.post(B + '/hook/mail'); t = time.time(); out = []
        while time.time() - t < 45 and len(out) < 4: await asyncio.sleep(1); out = await (await h.get(F + '/test/out')).json()
        await asyncio.sleep(5); out = await (await h.get(F + '/test/out')).json(); print('answers', len(out), '(4 expected, none to a robot or to itself)'); [print('  ', o['to'], '|', o['text'].replace('\n', ' ')[:150]) for o in out]
        link = next(w for w in out[0]['text'].split() if '/m/' in w); print('link is the right moment', link.endswith(m['id']), (await h.get(B + '/m/' + m['id'])).status)
        r = await h.post(p['url'], data=pic); print('phone page answered:', r.status, await r.text()); got = []
        while 'photo' not in got: got.append((await ws.receive_json(timeout=10))['event'])
        print('the open page was told', got); await h.post(B + '/api/leave')
asyncio.run(main())
