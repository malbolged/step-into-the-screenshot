"""first drive: change things in every program, keep the moment, wreck the desk, return through the picture"""
import asyncio, aiohttp, cv2, numpy as np, sys, time, glob, os, json
B = 'http://127.0.0.1:8080'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=90)) as h:
        await (await h.get(B + '/')).read(); t = time.time(); r = await h.post(B + '/api/begin'); print('begin', r.status, (await r.text())[:200], round(time.time() - t, 1), 's')
        d = max(glob.glob('/data/live/*'), key=os.path.getmtime); u = aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock'))
        async def do(*a): r = await u.post('http://d/do', json=dict(run=a)); return (await r.json())['out']
        async def shot(n): r = await u.get('http://d/screen'); im = cv2.imdecode(np.frombuffer(await r.read(), np.uint8), 1); cv2.imwrite('/tmp/%s.png' % n, im); return im
        await asyncio.sleep(1); await shot('1-start'); print([(w['kind'], w['title'], w['box']) for w in await (await u.get('http://d/windows')).json()])
        W = {w['kind']: w['win'] for w in await (await u.get('http://d/windows')).json()}
        async def at(k, *keys): await do('xdotool', 'windowactivate', '--sync', str(int(W[k], 16))); await asyncio.sleep(.2); await do('xdotool', *keys)
        print('terminal', await (await h.post(B + '/api/start/terminal')).text()); await asyncio.sleep(1); await do('xdotool', 'type', '--delay', '10', 'ls -la shop\n'); await asyncio.sleep(.3); await do('xdotool', 'type', 'echo half typed')
        await at('office', 'mousemove', '300', '400', 'key', 'Escape', 'ctrl+Home', 'Down', 'Right', 'Right'); await do('xdotool', 'type', '99\n'); 
        await at('notes', 'key', 'ctrl+End'); await do('xdotool', 'type', '- buy candles')
        await at('web', 'key', 'Tab'); await do('xdotool', 'mousemove', '1238', '172', 'click', '1', 'click', '1'); await asyncio.sleep(1)
        t = time.time(); r = await h.post(B + '/api/remember'); m = await r.json(); print('remember', round(time.time() - t, 1), 's', m); a = await shot('2-saved')
        print('desk notes', json.dumps(json.load(open(d + '/home/.desk.json')))[:1500])
        await h.post(B + '/api/wreck'); await asyncio.sleep(1); await shot('3-wrecked')
        ok, png = cv2.imencode('.png', a); t = time.time(); f = await (await h.post(B + '/api/find', data=png.tobytes())).json(); print('find', round(time.time() - t, 1), 's', {k: f[k] for k in ('found', 'same', 'worst', 'took', 'seen', 'spots')}, 'right:', f['moment']['id'] == m['id'])
        t = time.time(); r = await (await h.post(B + '/api/open/' + f['moment']['id'])).json(); print('open', round(time.time() - t, 1), 's', {k: v for k, v in r.items() if k != 'moment'})
        await u.close(); d = max(glob.glob('/data/live/*'), key=os.path.getmtime); u = aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock')); await asyncio.sleep(1)
        r = await u.get('http://d/screen'); b = cv2.imdecode(np.frombuffer(await r.read(), np.uint8), 1); cv2.imwrite('/tmp/4-back.png', b); x = np.abs(a.astype(int) - b).max(2) > 40; print('pixels different after coming back', int(x.sum())); await u.close()
        cv2.imwrite('/tmp/all.png', cv2.resize(np.vstack([np.hstack([cv2.imread('/tmp/1-start.png'), a]), np.hstack([cv2.imread('/tmp/3-wrecked.png'), b])]), None, fx=.75, fy=.75, interpolation=3))
asyncio.run(main())
