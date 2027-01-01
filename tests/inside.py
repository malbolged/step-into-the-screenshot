"""run a command inside the newest desk:  inside.py sh -c '...'"""
import asyncio, aiohttp, glob, os, sys
async def main():
    d = max(glob.glob('/data/live/*'), key=os.path.getmtime)
    async with aiohttp.ClientSession(connector=aiohttp.UnixConnector(d + '/run/desk.sock')) as u: print((await (await u.post('http://d/do', json=dict(run=sys.argv[1:]))).json())['out'], end='')
asyncio.run(main())
