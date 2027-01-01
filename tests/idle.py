"""started with SPARE=6 CLOSE=25: untouched open pages give way to newcomers, and sleep on their own; typing keeps a desk"""
import asyncio, aiohttp, time
from crowd import v, B
async def main():
    V = [await v() for _ in range(4)]; print('four desks', [x[2] for x in V]); x = await v(); print('a fifth at once', x[2])
    async def listen():
        async for _ in x[1]: pass
    asyncio.ensure_future(listen()); w = await V[0][0].ws_connect(B + '/vnc', protocols=('binary',))
    for say in (b'RFB 003.008\n', b'\1', b'\1'): await w.receive_bytes(); await w.send_bytes(say)
    async def typing():     # a mouse that moves a little every second
        for i in range(90): await w.send_bytes(b'\5\0' + (600 + i).to_bytes(2, 'big') + (700).to_bytes(2, 'big')); await asyncio.sleep(1)
    t = asyncio.ensure_future(typing()); await asyncio.sleep(13); print('a fifth after a rest', (await x[0].post(B + '/api/begin')).status); g = []
    for i, y in enumerate(V):
        try:
            while True:
                e = (await y[1].receive_json(timeout=.5))['event']
                if e == 'parked': g.append(i)
        except (asyncio.TimeoutError, TypeError): pass
    print('asleep:', g, '(one of 1-3, never 0, who is typing)'); await asyncio.sleep(29); print('after 25 quiet seconds', (await (await x[0].get(B + '/health')).json())['desks'], '(1 expected: the one typing)'); [print('   visitor', i, 'quiet for', (r := await y[0].get(B + '/test/dir')).headers['X-Quiet'], 's', 'asleep' if await r.text() == 'asleep' else 'awake') for i, y in enumerate(V + [x])]; t.cancel(); await w.close()
    for y in V + [x]: await y[1].close(); await y[0].post(B + '/api/leave'); await y[0].close()
asyncio.run(main())
