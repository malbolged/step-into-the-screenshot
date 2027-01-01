"""the shipped example: its computer-made phone photo must lead back into it. Also: a greedy desk is closed"""
import asyncio, aiohttp, time
B = 'http://127.0.0.1:8080'
async def main():
    async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True), timeout=aiohttp.ClientTimeout(total=90)) as h:
        await (await h.get(B + '/')).read(); w = await h.ws_connect(B + '/api/events'); await h.post(B + '/api/begin'); b = await (await h.get(B + '/api/sample.jpg')).read()
        f = await (await h.post(B + '/api/find', data=b)).json(); print('found', f['found'], 'same', f.get('same'), f.get('worst'), (f.get('moment') or {}).get('example')); r = await (await h.post(B + '/api/open/' + f['moment']['id'])).json(); print('opened', r['total'], 's', r['same'], '% missing', r['missing'])
        d = await (await h.get(B + '/test/dir')).text(); open('/tmp/shot.png', 'wb').write(await (await h.get(B + '/api/moment/%s.png' % (await (await h.post(B + '/api/remember')).json())['id'])).read())
        async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock')) as u: await u.post('http://d/do', json=dict(run=['sh', '-c', 'python3 -c "import time; x=b\'x\'*2600000000; time.sleep(60)" >/dev/null 2>&1 &']))
        t = time.time(); e = ''
        while e != 'heavy' and time.time() - t < 20: e = (await w.receive_json(timeout=20))['event']
        print('greedy desk:', e, 'after', round(time.time() - t, 1), 's'); print('opens again', (await h.post(B + '/api/begin')).status); await w.close(); await h.post(B + '/api/leave')
asyncio.run(main())
