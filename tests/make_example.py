"""makes the example that ships with the app: one kept moment and a COMPUTER-MADE phone photo of it (tests/phone.py), into /tmp/example"""
import asyncio, aiohttp, cv2, json, numpy as np, shutil, sys
sys.path.insert(0, '/tests'); import phone
B = 'http://127.0.0.1:8080'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=60)) as h:
        await (await h.get(B + '/')).read(); ws = await h.ws_connect(B + '/api/events'); await h.post(B + '/api/begin'); d = await (await h.get(B + '/test/dir')).text()
        async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock')) as u:
            do = lambda *a: u.post('http://d/do', json=dict(run=list(a)))
            async def focus(kind, title=''):
                w = next(w for w in (await (await u.get('http://d/windows')).json())[::-1] if w['kind'] == kind and title in w['title']); await do('xdotool', 'windowactivate', '--sync', str(int(w['win'], 16))); await asyncio.sleep(.3); return w
            async def box(w, *b): await do('xdotool', 'windowsize', str(int(w['win'], 16)), str(b[2]), str(b[3]), 'windowmove', str(int(w['win'], 16)), str(b[0]), str(b[1])); await asyncio.sleep(.3)
            await focus('office', 'Orders'); await do('xdotool', 'key', 'Escape', 'ctrl+Home', *['Down'] * 6, *['Right'] * 2); await do('xdotool', 'type', '140'); await do('xdotool', 'key', 'Return')
            g = await focus('web')
            for y, n in ((181, 3), (259, 5)):
                for _ in range(n): await do('xdotool', 'mousemove', str(g['box'][0] + 512), str(y), 'click', '1')
            x, y = g['box'][0] + 300, g['box'][1] + 352; await do('xdotool', 'mousemove', str(x), str(y), 'click', '1'); await do('xdotool', 'type', 'Keep two rye loaves for Nadia')
            await focus('notes'); await do('xdotool', 'key', 'ctrl+End'); await do('xdotool', 'type', 'call the flour man before 9')
            await h.post(B + '/api/start/terminal'); await asyncio.sleep(1); w = await focus('terminal'); await box(w, 40, 560, 500, 210); await do('xdotool', 'type', 'ls -l'); await do('xdotool', 'key', 'Return'); await do('xdotool', 'type', 'echo half a thought, never fin'); await asyncio.sleep(1)
        m = await (await h.post(B + '/api/remember')).json(); shutil.rmtree('/tmp/example', True); shutil.copytree('/data/moments/' + m['id'], '/tmp/example/moment', symlinks=True)
        f = '/tmp/example/moment/meta.json'; j = json.load(open(f)); j.update(who='example', label='the example that comes with the app'); json.dump(j, open(f, 'w'))
        p = phone.photo(cv2.imread('/tmp/example/moment/screen.png'), 21)[0]; cv2.imwrite('/tmp/example/sample.jpg', cv2.resize(p, (2016, 1512), interpolation=cv2.INTER_AREA), [1, 86]); print(m['id'], m['programs'], m['cannot']); await ws.close(); await h.post(B + '/api/leave')
asyncio.run(main())
