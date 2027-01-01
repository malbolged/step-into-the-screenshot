"""the "Save a screenshot" button in a real (headless) browser: a file lands in the downloads, and that file opens its moment"""
import asyncio, aiohttp, glob, os, shutil, subprocess, time
B = os.environ.get('URL', 'http://127.0.0.1:8080'); D = '/tmp/down'; shutil.rmtree(D, True); os.makedirs(D)
async def main():
    c = subprocess.Popen(['chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=9335', '--remote-allow-origins=*', '--user-data-dir=/tmp/save-%d' % os.getpid(), 'about:blank'], stdout=-3, stderr=-3)
    try:
        async with aiohttp.ClientSession() as h:
            for _ in range(60):
                try: T = await (await h.get('http://127.0.0.1:9335/json')).json(); break
                except aiohttp.ClientError: await asyncio.sleep(.2)
            ws = await h.ws_connect(next(t for t in T if t['type'] == 'page')['webSocketDebuggerUrl'], max_msg_size=0); n = 0
            async def cdp(m, **p):
                nonlocal n; n += 1; await ws.send_json(dict(id=n, method=m, params=p))
                while (r := await ws.receive_json(timeout=40)).get('id') != n: pass
                return r.get('result', r)
            js = lambda x: cdp('Runtime.evaluate', expression=x, awaitPromise=True, returnByValue=True, userGesture=True)
            async def until(x):
                e = time.time() + 30
                while not (await js(x))['result'].get('value'):
                    if time.time() > e: raise SystemExit('NEVER: ' + x)
                    await asyncio.sleep(.2)
            await cdp('Browser.setDownloadBehavior', behavior='allow', downloadPath=D); await cdp('Page.navigate', url=B + '/'); await until("document.querySelector('#wait')?.hidden&&!!document.querySelector('#screen canvas')"); await asyncio.sleep(4)
            await js("document.querySelector('#shot').click()"); await until("document.querySelector('#status').textContent.startsWith('Saved')"); await asyncio.sleep(1.5); f = glob.glob(D + '/*'); print('downloaded:', f); assert f and f[0].endswith('my-desk.png')
            await js("document.querySelector('#sureYes').click()"); await until("document.querySelector('#status').textContent.startsWith('Gone')")
            o = (await cdp('Runtime.evaluate', expression="document.querySelector('#file')"))['result']['objectId']; await cdp('DOM.setFileInputFiles', files=f, objectId=o); await until("document.querySelector('#ask').open"); print('says:', (await js("document.querySelector('#askTitle').textContent"))['result']['value'])
            await js("document.querySelector('#yes').click()"); await until("document.querySelector('#status').textContent.startsWith('You are inside')"); print((await js("document.querySelector('#status').textContent"))['result']['value']); await js("fetch('/api/leave',{method:'POST'})")
    finally: c.kill()
asyncio.run(main())
