"""Email a photo of the screen, get a link back into it.

Uses the Sprites AgentMail connector: the key stays with Fly.io, this computer only knows the gateway address.
The narrowest key is enough: one inbox, read and send.
Only two things in an email are ever used: a desk code in the subject, and the first picture. The text is not read."""
import asyncio, os, re, time
from urllib.parse import quote
import aiohttp

GATEWAY = os.environ.get('GATEWAY', 'http://sprite.internal/v1/gateway')
EVERY = float(os.environ.get('MAIL_EVERY', '20')); PER_HOUR = 40
DONE = os.environ.get('DATA', '/data') + '/answered'      # ids of emails already handled; a read-and-send key cannot label them
state = dict(address=None, base=None); nudge = asyncio.Event()


async def find_inbox(h):
    """which AgentMail connector may this Sprite use, and what is the agent's own address?"""
    async with h.get(GATEWAY + '/list') as r: d = await r.json()
    for c in d.get('connections', []):
        if 'agentmail' not in (str(c.get('provider')) + str(c.get('name')) + str(c.get('gateway_base_url'))).lower(): continue
        root = c['gateway_base_url'].rstrip('/')
        for base in (root + '/v0', root):
            async with h.get(base + '/auth/me') as r: own = (await r.json()).get('inbox_id') if r.status == 200 else None
            if own: state.update(base='%s/inboxes/%s' % (base, quote(own, safe='')), address=own); return True
            async with h.get(base + '/inboxes') as r:
                if r.status != 200: continue
                boxes = (await r.json()).get('inboxes') or []
            want = os.environ.get('AGENTMAIL_INBOX'); box = next((b for b in boxes if b['inbox_id'] == want), None if want else (boxes[0] if boxes else None))
            if box: state.update(base='%s/inboxes/%s' % (base, quote(box['inbox_id'], safe='')), address=box.get('email') or box['inbox_id']); return True
    return False


async def photo(h, m):
    a = next((a for a in m.get('attachments') or [] if str(a.get('content_type', '')).startswith('image/') and 2000 < a.get('size', 0) < 24e6), None)
    if not a: return None
    async with h.get('%s/messages/%s/attachments/%s' % (state['base'], quote(m['message_id'], safe=''), quote(a['attachment_id'], safe=''))) as r: d = await r.json()
    async with h.get(d['download_url']) as r:
        b = bytearray()
        async for part in r.content.iter_chunked(1 << 16):
            b += part
            if len(b) > 24e6: return None
        return bytes(b) if r.status == 200 else None


async def answer(h, m, by_code, look, link):
    code = re.search(r'\b([A-HJ-NP-Z2-9]{6})\b', m.get('subject') or ''); person = by_code(code.group(1)) if code else None
    if not person: return 'I could not find a desk code in your subject line. It is six letters and numbers, shown under "Use my phone" on the page.'
    b = await photo(h, m)
    if not b: return 'There was no picture attached that I can read. Please send the photo of the screen as an attachment.'
    r = await look(person, b)
    if r is None: return 'I could not open that picture. Please send it as a JPEG or PNG attachment.'
    if not r['found']: return 'I never kept a screen like the one in your photo. Try again a little closer, with the whole screen in the picture.'
    when = time.strftime('%A %d %B, %H:%M:%S UTC', time.gmtime(r['moment']['at']))
    return ('Found it: %s.\nI see no difference between your photo and that moment.\n\nStep into it: %s' if r['same'] else 'The nearest moment I kept is %s, but something in your photo is different.\nThe page asks before it opens anything.\n\nHave a look: %s') % (when, link(r['moment']['id']))


async def run(by_code, look, link):
    sent = []; done = set(open(DONE).read().split('\n')) if os.path.exists(DONE) else set()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as h:
        while True:
            try:
                if state['base'] or await find_inbox(h):
                    async with h.get(state['base'] + '/messages', params=dict(limit='20')) as r: r.raise_for_status(); box = (await r.json()).get('messages', [])
                    for m in reversed(box):
                        L = [x.lower() for x in m.get('labels') or []]
                        if 'received' not in L or m['message_id'] in done or 'spam' in L or state['address'].lower() in m['from'].lower(): continue
                        if re.search(r'no-?reply|mailer-daemon|postmaster', m['from'], re.I): text = None
                        else:
                            sent[:] = [t for t in sent if time.time() - t < 3600]
                            if len(sent) >= PER_HOUR: break
                            text = await answer(h, m, by_code, look, link)
                        one = '%s/messages/%s' % (state['base'], quote(m['message_id'], safe=''))
                        # marked first: a crash may lose one answer, but can never send the same one again and again
                        done.add(m['message_id'])
                        with open(DONE, 'a') as f: f.write(m['message_id'].replace('\n', ' ') + '\n')
                        if text:
                            async with h.post(one + '/reply', json=dict(text=text)) as r: r.raise_for_status()
                            sent.append(time.time())
            except asyncio.CancelledError: raise
            except Exception as e:
                if state['base']: print('mail:', repr(e)[:200], flush=True)
            nudge.clear()
            try: await asyncio.wait_for(nudge.wait(), EVERY if state['base'] else 60)
            except asyncio.TimeoutError: pass
