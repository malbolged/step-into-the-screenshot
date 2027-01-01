import asyncio, aiohttp, cv2, fcntl, glob, json, os, random, sys, time
import numpy as np
sys.path.insert(0, '/tests'); B = 'http://127.0.0.1:8080'
WORDS = 'pear lamp river stone maple cloud brick piano salt rope candle otter window garden ticket silver market bridge'.split()


async def journey(n, seed):
    R = random.Random(seed * 1000 + n); out = dict(n=n); word = lambda: R.choice(WORDS) + str(R.randint(10, 99))
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=120)) as h:
        async def post(p, **k):
            r = await h.post(B + '/api/' + p, **k)
            if r.status != 200: raise RuntimeError(p + ' ' + str(r.status) + ' ' + (await r.text())[:100])
            return await r.json()
        await (await h.get(B + '/')).read(); old = set(glob.glob('/data/live/*'))
        ws = await h.ws_connect(B + '/api/events'); await post('begin')
        pass

        async def live():
            r = await (await h.get(B + '/test/dir')).text(); return r
        u = {}
        async def do(*a):
            d = await live()
            if d not in u: u[d] = aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock'))
            return (await (await u[d].post('http://d/do', json=dict(run=list(a)))).json())['out']
        async def wins():
            await do('true'); return await (await u[await live()].get('http://d/windows')).json()
        async def focus(kind, title=''):
            w = next(w for w in (await wins())[::-1] if w['kind'] == kind and title in w['title']); await do('xdotool', 'windowactivate', '--sync', str(int(w['win'], 16))); await asyncio.sleep(.25); return w
        extra = R.sample(['terminal', 'letter', 'files', 'sheet'], R.randint(1, 3)); out['extra'] = extra; states = []; have = dict(sheet=[], notes=[], web=None, terminal=[], letter=[], sheet2=[])
        for step in range(3):
            if step < len(extra): await post('start/' + extra[step]); await asyncio.sleep(1)
            w = word(); await focus('office', 'Orders'); await do('xdotool', 'key', 'Escape', 'ctrl+Home', *['Down'] * R.randint(1, 6), *['Right'] * 2); v = str(R.randint(100, 999)); await do('xdotool', 'type', v); await do('xdotool', 'key', 'Return'); have['sheet'] = [v]
            w = word(); await focus('notes', 'To do'); await do('xdotool', 'key', 'ctrl+End'); await do('xdotool', 'type', w + ' '); have['notes'] = have['notes'] + [w]
            if R.random() < .7:
                w = word(); g = await focus('web'); x, y = g['box'][0] + 300, g['box'][1] + 352; await do('xdotool', 'mousemove', str(x), str(y), 'click', '3'); await do('xdotool', 'key', 'Escape'); await do('xdotool', 'mousemove', str(x), str(y), 'click', '1'); await do('xdotool', 'key', 'ctrl+a'); await do('xdotool', 'type', w); have['web'] = w
            if 'terminal' in extra[:step + 1]:
                w = word(); await focus('terminal'); await do('xdotool', 'key', 'ctrl+u'); await do('xdotool', 'type', 'echo ' + w); have['terminal'] = [w]
                if R.random() < .5: await do('xdotool', 'key', 'Return')
            if 'letter' in extra[:step + 1]: w = word(); await focus('office', 'odt'); await do('xdotool', 'key', 'ctrl+End'); await do('xdotool', 'type', w + ' '); have['letter'] = have['letter'] + [w]
            if 'sheet' in extra[:step + 1]: w = word(); await focus('office', 'New'); await do('xdotool', 'type', w); await do('xdotool', 'key', 'Return'); have['sheet2'] = have['sheet2'] + [w]
            await asyncio.sleep(.5); m = await post('remember'); states.append((m, json.loads(json.dumps(have)), len(await wins())))
        await post('wreck'); out['wrecked'] = (await do('sh', '-c', 'find /home/sam -name "*.ods" -o -name "*.txt" -o -name "*.html" | wc -l')).strip() == '0'
        m, want, nw = R.choice(states); im = cv2.imdecode(np.frombuffer(await (await h.get(B + m['image'])).read(), np.uint8), 1); kind = ['photo', 'photo', 'shot', 'crop'][n % 4]; out['picture'] = kind
        if kind == 'photo':
            import phone
            with open('/tmp/lock', 'w') as l:
                await asyncio.to_thread(fcntl.flock, l, fcntl.LOCK_EX); im = (await asyncio.to_thread(phone.photo, im, seed * 77 + n))[0]
        elif kind == 'shot': s = R.uniform(.6, 1.4); im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        else: a, b = R.randint(700, 1000), R.randint(450, 640); x, y = R.randint(0, 1280 - a), R.randint(0, 800 - b); im = im[y:y + b, x:x + a]
        t = time.time(); f = await post('find', data=cv2.imencode('.jpg', im, [1, 85])[1].tobytes()); out['find_s'] = round(time.time() - t, 1); out['said_same'] = f['found'] and f['same']; out['worst'] = f.get('worst')
        if not f['found']: out['why'] = 'nothing found'; return out
        got = next((s for s in states if s[0]['id'] == f['moment']['id']), None); out['right'] = f['moment']['id'] == m['id']; out['shown'] = [i for i, s in enumerate(states) if s[0]['id'] == f['moment']['id']]
        r = await post('open/' + f['moment']['id']); out['open_s'], out['same_px'] = r['total'], r['same']; now = await wins(); out['windows'] = [len(now), nw]
        await wins(); b = cv2.imdecode(np.frombuffer(await (await u[await live()].get('http://d/screen')).read(), np.uint8), 1); a = cv2.imdecode(np.frombuffer(await (await h.get(B + f['moment']['image'])).read(), np.uint8), 1); cv2.imwrite('/tmp/j%d.png' % n, np.hstack([a, b]))
        await post('remember'); d = json.loads(await do('cat', '/home/sam/.desk.json')); P = d['programs']
        office = await do('python3', '-c', 'import zipfile,glob\nfor f in glob.glob("/home/sam/*.od[st]"): print(zipfile.ZipFile(f).read("content.xml").decode())'); notes = await do('sh', '-c', 'cat "/home/sam/To do.txt"'); web_ = json.dumps([p for p in P if p['kind'] == 'web']); term = json.dumps([p for p in P if p['kind'] == 'terminal'])
        out['lost'] = [w for w in want['sheet'] + want['letter'] + want['sheet2'] if w.lower() not in office.lower()] + [w for w in want['notes'] if w not in notes] + ([want['web']] if want['web'] and want['web'] not in web_ else []) + [w for w in want['terminal'] if w not in term]
        w = word(); await focus('notes', 'To do'); await do('xdotool', 'key', 'ctrl+End'); await do('xdotool', 'type', w); await asyncio.sleep(.4); await post('remember'); out['editable'] = w in await do('sh', '-c', 'cat "/home/sam/To do.txt"')
        out['PASS'] = bool(out['right'] and out['wrecked'] and not out['lost'] and now and len(now) == nw and r['same'] >= 99 and out['editable'] and r['total'] <= 10)
        await ws.close(); [await x.close() for x in u.values()]; await post('leave'); return out


async def main():
    seed, first, last, wide = map(int, sys.argv[1:5]); gate = asyncio.Semaphore(wide)
    async def one(n):
        async with gate:
            try: r = await journey(n, seed)
            except Exception as e: r = dict(n=n, error=repr(e)[:300])
            print(json.dumps(r), flush=True); return r
    A = await asyncio.gather(*(one(n) for n in range(first, last))); print('PASSED', sum(bool(r.get('PASS')) for r in A), 'of', len(A), '| opened wrong while saying the same:', sum(bool(r.get('said_same')) and r.get('right') is False for r in A))
asyncio.run(main())
