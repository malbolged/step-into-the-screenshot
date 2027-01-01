"""records the demo film from the real page: real clicks and keys, nothing sped up. The phone photo is COMPUTER-MADE (tests/phone.py) and the film says so.
Frames and frames.txt go to /tmp/film; then: ffmpeg -f concat -safe 0 -i frames.txt -vf "fps=30,pad=1920:1200:240:0:0xd3dde1,format=yuv420p" demo.mp4"""
import asyncio, aiohttp, base64, cv2, json, os, shutil, subprocess, sys, time
sys.path.insert(0, '/tests'); import phone
B = os.environ.get('URL', 'http://127.0.0.1:8080'); O = '/tmp/film'; shutil.rmtree(O, True); os.makedirs(O)
STYLE = """.monitor{width:1072px!important}#cap{position:fixed;left:0;right:0;bottom:0;height:92px;display:grid;place-content:center;text-align:center;background:#14232b;color:#fff;font:700 27px system-ui;z-index:99999;padding:0 30px;pointer-events:none}
#cur{position:fixed;z-index:99999;width:26px;height:26px;border-radius:50%;background:#ff5a1f99;border:3px solid #fff;box-shadow:0 0 0 2px #14232b;margin:-13px;pointer-events:none;left:720px;top:600px}#big{position:fixed;inset:0 0 92px;background:#14232b;display:grid;place-content:center;z-index:9999}#big img{max-height:1060px;max-width:1380px}"""
async def main():
    c = subprocess.Popen(['chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars', '--remote-debugging-port=9334', '--remote-allow-origins=*', '--user-data-dir=/tmp/film-%d' % os.getpid(), 'about:blank'], stdout=-3, stderr=-3)
    try:
        async with aiohttp.ClientSession() as h:
            for _ in range(60):
                try: T = await (await h.get('http://127.0.0.1:9334/json')).json(); break
                except aiohttp.ClientError: await asyncio.sleep(.2)
            ws = await h.ws_connect(next(t for t in T if t['type'] == 'page')['webSocketDebuggerUrl'], max_msg_size=0); n = 0; waiting = {}; F = []; cut = 0.; on = False
            async def reader():
                async for m in ws:
                    r = json.loads(m.data)
                    if r.get('method') == 'Page.screencastFrame':
                        if on: f = 'f%05d.jpg' % len(F); open(O + '/' + f, 'wb').write(base64.b64decode(r['params']['data'])); F.append((f, time.time() - cut))
                        await ws.send_json(dict(id=10 ** 6, method='Page.screencastFrameAck', params=dict(sessionId=r['params']['sessionId'])))
                    elif r.get('id') in waiting: waiting.pop(r['id']).set_result(r.get('result', {'error': r.get('error')}))
            asyncio.create_task(reader())
            async def cdp(m, **p):
                nonlocal n; n += 1; f = waiting[n] = asyncio.get_running_loop().create_future(); await ws.send_json(dict(id=n, method=m, params=p)); return await asyncio.wait_for(f, 40)
            async def js(x): return (await cdp('Runtime.evaluate', expression=x, awaitPromise=True, returnByValue=True, userGesture=True))['result'].get('value')
            async def until(x, t=30):
                e = time.time() + t
                while not await js(x):
                    if time.time() > e: raise SystemExit('NEVER: ' + x)
                    await asyncio.sleep(.1)
            async def cap(t, s=0): await js("(document.querySelector('dialog[open]')||document.body).append(cap);cap.textContent=%s" % json.dumps(t)); await asyncio.sleep(s)
            pos = [720, 600]
            async def go(x, y):
                a, b = pos
                for i in range(1, 19):
                    k = i / 18; k = k * k * (3 - 2 * k); u, v = a + (x - a) * k, b + (y - b) * k; await js("(document.querySelector('dialog[open]')||document.body).append(cur);cur.style.left='%fpx';cur.style.top='%fpx'" % (u, v)); await cdp('Input.dispatchMouseEvent', type='mouseMoved', x=u, y=v); await asyncio.sleep(.02)
                pos[:] = x, y
            async def press():
                for t in ('mousePressed', 'mouseReleased'): await cdp('Input.dispatchMouseEvent', type=t, x=pos[0], y=pos[1], button='left', buttons=1 if t == 'mousePressed' else 0, clickCount=1); await asyncio.sleep(.07)
            async def on_page(q): r = await js("(r=>[r.x+r.width/2,r.y+r.height/2])(document.querySelector('%s').getBoundingClientRect())" % q); await go(*r); await asyncio.sleep(.25); await press()
            async def on_desk(x, y): r = await js("(r=>[r.x,r.y,r.width])(document.querySelector('#screen canvas').getBoundingClientRect())"); await go(r[0] + x * r[2] / 1280, r[1] + y * r[2] / 1280); await press(); await asyncio.sleep(.3)
            async def key(k, code, mod=0):
                for t in ('keyDown', 'keyUp'): await cdp('Input.dispatchKeyEvent', type=t, key=k, code=code, modifiers=mod)
            async def write(s, d=.055):
                for ch in s: await key(ch, 'Key' + ch.upper() if ch.isalpha() else 'Digit' + ch if ch.isdigit() else 'Space' if ch == ' ' else {',': 'Comma', '-': 'Minus'}[ch]); await asyncio.sleep(d)
            for d in ('Page', 'Runtime', 'DOM'): await cdp(d + '.enable')
            await cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1200, deviceScaleFactor=1, mobile=False)
            await cdp('Page.navigate', url=B + '/'); await until("document.querySelector('#wait')?.hidden&&!!document.querySelector('#screen canvas')"); await asyncio.sleep(4)
            await js("{const s=document.createElement('style');s.textContent=%s;document.head.append(s);for(const i of ['cap','cur']){const d=document.createElement('div');d.id=i;document.body.append(d)}}" % json.dumps(STYLE))
            await js("window.cap=document.getElementById('cap');window.cur=document.getElementById('cur')"); await js("dispatchEvent(new Event('resize'))"); await asyncio.sleep(1)
            on = True; await cdp('Page.startScreencast', format='jpeg', quality=92, maxWidth=1440, maxHeight=1200, everyNthFrame=1)
            await cap('This is a real computer on a Fly.io Sprite, inside a web page.', 3); await cap('Let me make a mess of it that is mine.')
            await on_desk(330, 302); await write('140'); await key('Enter', 'Enter'); await asyncio.sleep(1)
            for _ in range(3): await on_desk(1236, 181)
            await on_desk(1067, 381); await write('Keep two rye loaves for Nadia')
            await on_desk(855, 721); await js("document.querySelector('#screen canvas').focus()")
            await cdp('Input.dispatchKeyEvent', type='keyDown', key='Control', code='ControlLeft'); await key('End', 'End', 2); await cdp('Input.dispatchKeyEvent', type='keyUp', key='Control', code='ControlLeft'); await write('call the flour man before 9')
            await on_page('[data-app=terminal]'); await asyncio.sleep(.5); await until("!document.querySelector('[data-app=terminal]').disabled"); await asyncio.sleep(1.5); await js("document.querySelector('#screen canvas').focus()"); await asyncio.sleep(.3); await write('echo half a thought, never fin'); await cap('I never pressed save. The agent keeps each moment by itself.', 5)
            m = await js("fetch('/api/remember',{method:'POST'}).then(r=>r.json())"); png = base64.b64decode(await js("fetch('%s').then(r=>r.arrayBuffer()).then(b=>{let s='';for(const x of new Uint8Array(b))s+=String.fromCharCode(x);return btoa(s)})" % m['image'])); open('/tmp/film.png', 'wb').write(png)
            on = False; t = time.time(); p = await asyncio.to_thread(lambda: phone.photo(cv2.imread('/tmp/film.png'), 21)[0]); cv2.imwrite('/tmp/film.jpg', p, [1, 90]); small = base64.b64encode(cv2.imencode('.jpg', cv2.resize(p, (1380, 1035), interpolation=3), [1, 88])[1]).decode(); cut += time.time() - t; on = True
            await js("{const d=document.createElement('div');d.id='big';const i=new Image;i.src='data:image/jpeg;base64,%s';d.append(i);document.body.append(d)}" % small); await cap('My only key: a phone photo of the screen. (This one is computer-made.)', 5); await js("document.getElementById('big').remove()")
            await cap('Now I delete everything.', .8); await on_page('#wreck'); await asyncio.sleep(1); await cap('Now I delete everything.'); await on_page('#sureYes'); await cap('Now I delete everything.'); await until("document.querySelector('#status').textContent.startsWith('Gone')"); await asyncio.sleep(1); await cap('Every program is closed. Every file is gone.', 3.5)
            await cap('I show it the photo.', .5); r = await js("(r=>[r.x+r.width/2,r.y+r.height/2])(document.querySelector('label.main').getBoundingClientRect())"); await go(*r); await asyncio.sleep(.4)
            o = (await cdp('Runtime.evaluate', expression="document.querySelector('#file')"))['result']['objectId']; print('file picker:', await cdp('DOM.setFileInputFiles', files=['/tmp/film.jpg'], objectId=o))
            await until("document.querySelector('#ask').open"); await cap('It straightens the photo, finds the moment, and asks me before opening it.', 6); print(await js("document.querySelector('#ask').innerText.replace(/\\n+/g,' | ')")); await on_page('#yes'); await cap('Watch. This part is in real time.')
            await until("document.querySelector('#status').textContent.startsWith('You are inside')"); print(await js("document.querySelector('#status').textContent")); await cap('I am back inside the picture. Files, windows, even the half-typed line.', 4.5)
            await js("document.querySelector('#screen canvas').focus()"); await cap('And it is not a picture any more: I finish the thought.'); await write('ished', .16); await key('Enter', 'Enter'); await asyncio.sleep(3)
            await cap('Step Into the Screenshot   ·   github.com/malbolged/step-into-the-screenshot', 4); end = time.time() - cut; on = False; await cdp('Page.captureScreenshot'); await js("fetch('/api/leave',{method:'POST'})")
            with open(O + '/frames.txt', 'w') as f:
                for (a, t), u in zip(F, [x[1] for x in F[1:]] + [end]): f.write("file '%s'\nduration %.4f\n" % (a, max(.001, u - t)))
                f.write("file '%s'\n" % F[-1][0])
            print(len(F), 'frames', round(end - F[0][1], 1), 's')
    finally: c.kill()
asyncio.run(main())
