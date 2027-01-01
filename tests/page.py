"""the page itself, in a real (headless) browser: every button, both dialogs, desktop and phone width. Pictures go to /tmp/page"""
import asyncio, aiohttp, base64, json, os, subprocess, sys, time
B = 'http://127.0.0.1:8080'; os.makedirs('/tmp/page', exist_ok=True)
async def main():
    c = subprocess.Popen(['chromium', '--headless=new', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=9333', '--remote-allow-origins=*', '--user-data-dir=/tmp/pw%d' % os.getpid(), 'about:blank'], stdout=-3, stderr=-3); errors = []
    async with aiohttp.ClientSession() as h:
        for _ in range(60):
            try: T = await (await h.get('http://127.0.0.1:9333/json')).json(); break
            except aiohttp.ClientError: await asyncio.sleep(.2)
        ws = await h.ws_connect(next(t for t in T if t['type'] == 'page')['webSocketDebuggerUrl'], max_msg_size=0); n = 0
        async def cdp(m, **p):
            nonlocal n; n += 1; await ws.send_json(dict(id=n, method=m, params=p))
            while True:
                r = await ws.receive_json(timeout=40)
                if r.get('method') == 'Runtime.exceptionThrown': errors.append(r['params']['exceptionDetails'].get('exception', {}).get('description', '?')[:200])
                if r.get('method') == 'Log.entryAdded' and r['params']['entry']['level'] == 'error': errors.append(r['params']['entry']['text'][:120] + ' ' + r['params']['entry'].get('url', ''))
                if r.get('id') == n: return r.get('result', {})
        async def js(x): return (await cdp('Runtime.evaluate', expression=x, awaitPromise=True, returnByValue=True, userGesture=True))['result'].get('value')
        async def until(x, t=25):
            e = time.time() + t
            while time.time() < e:
                if await js(x): return True
                await asyncio.sleep(.2)
            print('NEVER:', x); return False
        async def snap(name, full=False): open('/tmp/page/%s.png' % name, 'wb').write(base64.b64decode((await cdp('Page.captureScreenshot', captureBeyondViewport=full))['data']))
        for d in ('Page', 'Runtime', 'Log'): await cdp(d + '.enable')
        await cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000, deviceScaleFactor=1, mobile=False)
        t = time.time(); await cdp('Page.navigate', url=B + '/'); print('desk showing:', await until("document.querySelector('#wait')?.hidden && !!document.querySelector('#screen canvas')"), round(time.time() - t, 1), 's'); await asyncio.sleep(4); await snap('1-start')
        print('moments line:', await js("document.querySelector('#keeps').textContent"))
        await js("document.querySelector('[data-app=terminal]').click()"); await asyncio.sleep(5); await js("document.querySelector('#phone').click()"); print('phone box:', await until("document.querySelector('#qr').open && document.querySelector('#qrImg').naturalWidth>0")); await snap('2-phone'); await js("document.querySelector('#qr [data-close]').click()")
        await js("document.querySelector('#wreck').click()"); print('asks before deleting:', await js("document.querySelector('#sure').open")); await js("document.querySelector('#sureYes').click()"); await until("document.querySelector('#status').textContent.startsWith('Gone')"); print('says:', await js("document.querySelector('#status').textContent")); await asyncio.sleep(1); await snap('3-wrecked')
        await js("document.querySelector('#sample').click()"); print('asks before opening:', await until("document.querySelector('#ask').open")); await asyncio.sleep(.7); await snap('4-ask'); print('  ', await js("document.querySelector('#ask').innerText.replace(/\\n+/g,' | ')"))
        await js("document.querySelector('#no').click()"); print('not this one:', await js("document.querySelector('#status').textContent"))
        await js("document.querySelector('#sample').click()"); await until("document.querySelector('#ask').open"); await js("document.querySelector('#yes').click()"); await until("document.querySelector('#status').textContent.startsWith('You are inside')"); await asyncio.sleep(1.5); await snap('5-inside', True); print('says:', await js("document.querySelector('#status').textContent"))
        b = js("document.querySelector('#status button').click()"); await b; await until("!document.querySelector('#status').textContent", 5); await until("document.querySelector('#status').textContent.startsWith('You are inside')"); await asyncio.sleep(1); await snap('6-back'); print('went back:', await js("document.querySelector('#status').textContent"))
        await js("document.querySelector('#fresh').click()"); await asyncio.sleep(1); print('fresh desk:', await until("document.querySelector('#wait').hidden")); await asyncio.sleep(2); await snap('6b-fresh')
        await cdp('Page.navigate', url=B + '/m/example'); print('link asks first:', await until("document.querySelector('#ask')?.open")); print('  ', await js("document.querySelector('#ask').innerText.replace(/\\n+/g,' | ')"))
        await cdp('Page.navigate', url=B + '/m/gone'); await until("document.querySelector('#status')?.textContent"); print('dead link says:', await js("document.querySelector('#status').textContent"))
        await cdp('Emulation.setDeviceMetricsOverride', width=390, height=844, deviceScaleFactor=2, mobile=True); await cdp('Page.navigate', url=B + '/'); await until("document.querySelector('#wait')?.hidden && !!document.querySelector('#screen canvas')"); await asyncio.sleep(3); print('sideways scrolling on a phone:', await js('document.documentElement.scrollWidth>innerWidth')); await snap('7-mobile', True)
        await js("document.querySelector('#sample').click()"); await until("document.querySelector('#ask').open"); await asyncio.sleep(.6); await snap('8-mobile-ask'); await js("fetch('/api/leave',{method:'POST'})"); print('errors:', errors or 'none')
    c.kill()
asyncio.run(main())
