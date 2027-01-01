"""The outside of every desk: starts them, remembers moments by itself, finds the moment a picture shows, reopens it."""
import asyncio, io, json, os, re, secrets, shutil, subprocess, time
import aiohttp, cv2, numpy as np
from aiohttp import web
import mail, match

DATA = os.environ.get('DATA', '/data'); LIVE, MOM = DATA + '/live', DATA + '/moments'
MAX_DESKS = int(os.environ.get('MAX_DESKS', '4')); KEEP = int(os.environ.get('KEEP', '40')); SPARE, CLOSE = int(os.environ.get('SPARE', '120')), int(os.environ.get('CLOSE', '600'))      # seconds without change after which a desk may be taken for someone else / is closed
DESK_GB = float(os.environ.get('DESK_GB', '2')); KEEP_ALL = int(os.environ.get('KEEP_ALL', '800')); PORT = int(os.environ.get('PORT', '8080'))
QUIET = float(os.environ.get('QUIET', '2.5'))      # a screen that has not changed for this long is worth remembering
SKIP = shutil.ignore_patterns('Cache', 'Code Cache', 'GPUCache', 'GrShaderCache', 'GraphiteDawnCache', 'ShaderCache', 'DawnWebGPUCache', 'DawnGraphiteCache', 'component_crx_cache', 'Crashpad', 'Singleton*', '.~lock*', 'BrowserMetrics*', '.cache', 'optimization_guide*', 'Safe Browsing')
people, moments, tickets, codes = {}, {}, {}, {}      # codes: person -> the code they put in an email subject
GATE = asyncio.Semaphore(2)


def diff(a, b): return int((np.abs(a.astype(np.int16) - b).max(2) > 40).sum())


EDITING = cv2.imread('/app/editing.png')


def editing(a):
    """a spreadsheet cell is half typed (its cross and tick are showing): not a moment to keep, the file does not have it yet"""
    return float(cv2.matchTemplate(a, EDITING, cv2.TM_CCOEFF_NORMED).max()) > .97


class Desk:
    """one running computer"""
    def __init__(s, home):
        s.id = secrets.token_hex(6); s.dir = LIVE + '/' + s.id; os.makedirs(s.dir + '/run'); os.chmod(s.dir + '/run', 0o777)
        shutil.copytree(home, s.dir + '/home', symlinks=True, ignore=SKIP); subprocess.run(['chown', '-R', 'sam:sam', s.dir + '/home', s.dir + '/run'])
        s.p = subprocess.Popen(['unshare', '--mount', '--net', '--pid', '--ipc', '--uts', '--fork', '--kill-child', '--mount-proc', 'sh', '/app/ns.sh', s.dir], stdin=-3)
        s.http, s.vnc = None, s.dir + '/run/vnc.sock'

    async def ready(s):
        s.http = aiohttp.ClientSession(connector=aiohttp.UnixConnector(s.dir + '/run/desk.sock'), timeout=aiohttp.ClientTimeout(total=70))
        for _ in range(400):
            if os.path.exists(s.dir + '/run/desk.sock') and os.path.exists(s.vnc): return s
            if s.p.poll() is not None: raise RuntimeError('desk did not start')
            await asyncio.sleep(.05)
        raise RuntimeError('desk did not start')

    async def ask(s, path, **kw):
        async with s.http.post('http://desk' + path, json=kw) as r: return await r.json()

    async def look(s):
        async with s.http.get('http://desk/screen') as r: return cv2.imdecode(np.frombuffer(await r.read(), np.uint8), 1)

    async def end(s):
        try:                    # the desk's first process: when it goes, the kernel ends everything in the desk. Killing only `unshare` leaves it all running
            for c in open('/proc/%d/task/%d/children' % (s.p.pid, s.p.pid)).read().split(): os.kill(int(c), 9)
        except OSError: pass
        s.p.kill(); await s.http.close() if s.http else None; await asyncio.to_thread(s.p.wait); await asyncio.to_thread(shutil.rmtree, s.dir, True)


def weight(d):
    """GB of memory used by everything that runs in one desk"""
    kids, size = {}, {}
    for n in filter(str.isdigit, os.listdir('/proc')):
        try: t = dict(l.split(':', 1) for l in open('/proc/%s/status' % n) if ':' in l)
        except OSError: continue
        kids.setdefault(int(t['PPid']), []).append(int(n)); size[int(n)] = sum(int(t[k].split()[0]) for k in ('RssAnon', 'RssShmem') if k in t)
    todo, kb = [d.p.pid], 0         # orphans inside a desk are adopted by its first process, so this tree is complete
    while todo: n = todo.pop(); kb += size.get(n, 0); todo += kids.get(n, [])
    return kb / 1e6


class Moment:
    def __init__(s, id, meta, im): s.id, s.meta = id, meta; s.saved = match.Saved(id, im); s.home = '%s/%s/home' % (MOM, id)
    im = property(lambda s: s.saved.im)


def store(desk, im, info, who, **extra):
    id = secrets.token_urlsafe(9).replace('-', 'x').replace('_', 'y'); d = '%s/%s' % (MOM, id); os.makedirs(d)
    shutil.copytree(desk.dir + '/home', d + '/home', symlinks=True, ignore=SKIP); cv2.imwrite(d + '/screen.png', im)
    meta = dict(at=time.time(), who=who, cannot=info.get('cannot', []), programs=[r['title'] for r in info.get('programs', [])], **extra)
    json.dump(meta, open(d + '/meta.json', 'w')); return Moment(id, meta, im)


def forget(m):
    moments.pop(m.id, None); shutil.rmtree('%s/%s' % (MOM, m.id), True)


class Person:
    """a visitor, with a desk and the moments it has been through"""
    def __init__(s, id): s.id = id; s.code = codes.setdefault(id, ''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ23456789') for _ in range(6))); s.desk, s.lock, s.seen, s.links, s.last, s.settled, s.saving, s.moved, s.coming = None, asyncio.Lock(), time.time(), set(), None, 0, False, time.time(), False
    def mine(s): return sorted((m for m in moments.values() if m.meta['who'] == s.id), key=lambda m: m.meta['at'])
    def reach(s): return s.mine() + [m for m in moments.values() if m.meta['who'] == 'example']

    async def remember(s, force=False):
        """write the desk down, then photograph it. Returns the moment, or the one that already shows this screen"""
        async with s.lock: return await s._remember(force)

    async def _remember(s, force=False, spare=None):
        s.saving = True
        try:
            for _ in range(3):
                info = await s.desk.ask('/save', finish=force); await asyncio.sleep(.25); a = await s.desk.look()
                mine = s.mine()[::-1]; old = await asyncio.to_thread(lambda: next((m for m in mine if diff(m.im, a) < 12), None))
                m = await asyncio.to_thread(store, s.desk, a, info, s.id); b = await s.desk.look()
                if diff(a, b) > 60 and not force: forget(m); await asyncio.sleep(.5); continue      # someone was typing: the copy and the picture may disagree
                if old and old.id != spare:     # same picture: the newer copy takes its place, and its id, so links to it go on working
                    await asyncio.to_thread(shutil.rmtree, '%s/%s' % (MOM, old.id), True); os.rename('%s/%s' % (MOM, m.id), '%s/%s' % (MOM, old.id)); m = Moment(old.id, m.meta, a)
                moments[m.id] = m; s.last = b
                for x in s.mine()[:-KEEP]:
                    if x.id != spare: forget(x)
                if len(moments) > KEEP_ALL:     # the whole house is full: the oldest moments of people who are away go first
                    for x in sorted((x for x in moments.values() if x.meta['who'] != 'example' and not (x.meta['who'] in people and people[x.meta['who']].desk)), key=lambda x: x.meta['at'])[:len(moments) - KEEP_ALL]: forget(x)
                s.tell(event='moment', id=m.id, at=m.meta['at'], count=len(s.mine())); return m
        finally: s.saving = False

    def tell(s, **kw):
        for w in list(s.links): asyncio.ensure_future(w.send_json(kw)) if not w.closed else None

    async def step_into(s, home, picture=None, spare=None):
        """swap the running desk for a saved one; the one in use is remembered first"""
        async with s.lock:
            back = None
            if s.desk:
                try: back = await s._remember(True, spare)
                except Exception as e: print('could not remember before opening:', repr(e))
            t0 = time.time(); async_new = await asyncio.to_thread(Desk, home); new = None
            try:
                new = await async_new.ready(); r = await new.ask('/open'); await asyncio.sleep(.35); now = await new.look()
            except Exception:
                s.coming = False; await async_new.end(); raise
            old, s.desk = s.desk, new; s.last = now; s.settled = s.moved = time.time(); s.coming = False
            if old: asyncio.ensure_future(old.end())
            r['back'] = back.id if back else None; done = time.time()
            if picture is not None:     # programs go on painting after their window is there: wait until it looks right, or has come no closer for 1.5 s (a cursor may blink)
                best = diff(picture, now)
                while best >= 400 and time.time() - done < 1.5 and time.time() - t0 < 12:
                    await asyncio.sleep(.2); now = await new.look(); d = diff(picture, now)
                    if d < best - 30: best = d; done = time.time()
                n = diff(picture, now); r['same'] = round(100 * (1 - n / (now.shape[0] * now.shape[1])), 2); s.last = now
            r['total'] = round(done - t0, 1)
            s.tell(event='desk', **r); return r


async def park(p):
    """close a desk nobody is using. It was kept when it came to rest, so nothing is lost"""
    async with p.lock:
        d, p.desk = p.desk, None
        if d: p.tell(event='parked'); await asyncio.sleep(.3); await d.end()


async def watch():
    """the agent's own habit: whenever a screen has been changed and then left alone for a moment, keep it"""
    turn = 0
    while True:
        await asyncio.sleep(1); turn = (turn + 1) % 3
        for p in list(people.values()):
            try:
                if not p.desk or p.lock.locked(): continue
                if p.desk.p.poll() is not None: p.desk = None; p.tell(event='gone'); continue
                if turn == 0 and await asyncio.to_thread(weight, p.desk) > DESK_GB: d, p.desk = p.desk, None; p.tell(event='heavy'); await d.end(); continue
                if time.time() - (p.moved if p.links else p.seen) > CLOSE: await park(p); continue
                if not p.links: continue
                now = await p.desk.look()
                if p.last is not None and diff(now, p.last) > 30: p.last = now; p.settled = time.time(); continue
                if p.last is None: p.last = now; p.settled = time.time(); continue
                if p.settled and time.time() - p.settled >= QUIET:
                    if editing(now): continue
                    p.settled = 0; await p.remember()
            except Exception as e:
                if p.desk: print('watch:', repr(e))        # a desk that was just closed cannot be looked at: fine


# ------------------------------------------------------------------ web
R = web.RouteTableDef()


def who(q, make=False):
    p = people.get(q.cookies.get('desk', ''))
    if not p:
        if not make: raise web.HTTPForbidden(text='no desk')
        p = Person(secrets.token_urlsafe(16)); people[p.id] = p; json.dump(codes, open(DATA + '/codes.json', 'w'))
    p.seen = time.time()
    if q.method == 'POST': p.moved = p.seen
    return p


@R.get('/')
@R.get('/m/{id}')
async def page(q):
    p = who(q, True); r = web.FileResponse('/web/index.html'); r.headers['Cache-Control'] = 'no-store'
    r.set_cookie('desk', p.id, httponly=True, samesite='Lax', max_age=86400 * 30, secure=q.headers.get('X-Forwarded-Proto') == 'https'); return r


async def room(p):
    """free a place if every desk is taken: first a desk whose page is closed, then one that nobody has touched for a while"""
    if p.desk or p.coming: return True
    run = [x for x in people.values() if x.desk or x.coming]; free = int(re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read()).group(1)) / 1e6
    if len(run) >= MAX_DESKS or free < 1.2:     # a desk takes about 0.4 GB
        idle = sorted((x for x in run if x.desk and not x.lock.locked() and (not x.links or time.time() - x.moved > SPARE)), key=lambda x: (bool(x.links), x.moved))
        if not idle: return False
        p.coming = True; await park(idle[0])
    p.coming = True; return True


@R.post('/api/begin')
async def begin(q):
    p = who(q)
    async with GATE:
        if not p.desk:
            if not await room(p): raise web.HTTPServiceUnavailable(text='All desks are in use. Please try again in a few minutes.')
            last = p.mine(); await p.step_into(last[-1].home if last else '/seed/home')
    return web.json_response(dict(ok=True, count=len(p.mine())))


@R.post('/api/fresh')
async def fresh(q):
    """the bakery desk as it was on day one; the present desk is kept first"""
    p = who(q)
    if not await room(p): raise web.HTTPServiceUnavailable(text='All desks are in use. Please try again in a few minutes.')
    async with GATE: r = await p.step_into('/seed/home')
    return web.json_response(r)


def card(m): return dict(id=m.id, at=m.meta['at'], image='/api/moment/%s.png' % m.id, programs=m.meta['programs'], cannot=m.meta['cannot'], example=m.meta['who'] == 'example', label=m.meta.get('label'))


@R.get('/api/moments')
async def listing(q): return web.json_response([card(m) for m in who(q).reach()])


@R.get('/api/moment/{id}.png')
async def image(q):     # the id is a long random key: whoever has the link may look
    m = moments.get(q.match_info['id'])
    if not m: raise web.HTTPNotFound()
    return web.FileResponse('%s/%s/screen.png' % (MOM, m.id), headers={'Cache-Control': 'private, max-age=3600'})


@R.get('/api/moment/{id}')
async def one(q):
    m = moments.get(q.match_info['id'])
    if not m: raise web.HTTPNotFound(text='This moment is no longer kept.')
    return web.json_response(card(m))


def decode(b):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = 60_000_000
    try:
        i = Image.open(io.BytesIO(b)); i.draft('RGB', (4200, 4200)); i = ImageOps.exif_transpose(i)
        if i.mode in ('RGBA', 'LA', 'P'): i = i.convert('RGBA'); bg = Image.new('RGBA', i.size, 'white'); bg.alpha_composite(i); i = bg
        return cv2.cvtColor(np.asarray(i.convert('RGB')), cv2.COLOR_RGB2BGR)
    except Exception: return None


async def look_up(b, reach):
    im = await asyncio.to_thread(decode, b)
    if im is None: return None
    t = time.time()
    async with GATE: r = await asyncio.to_thread(match.find, im, [m.saved for m in reach])
    r['took'] = round(time.time() - t, 1); return r


async def answer(p, b):
    r = await look_up(b, p.reach())
    if r is None: raise web.HTTPBadRequest(text='That file is not a picture I can read.')
    out = {k: r.get(k) for k in ('found', 'same', 'spots', 'seen', 'took', 'worst')}
    if r['found'] and r['key'] in moments:
        t = secrets.token_urlsafe(12); tickets[t] = cv2.imencode('.jpg', r['view'], [1, 88])[1].tobytes(); out['view'] = '/api/view/%s.jpg' % t; out['moment'] = card(moments[r['key']])
        while len(tickets) > 60: tickets.pop(next(iter(tickets)))
    else: out['found'] = False
    return out


@R.post('/api/find')
async def find(q): p = who(q); return web.json_response(await answer(p, await q.read()))


phones = {}         # code -> (person, until)


@R.post('/api/phone')
async def phone_link(q):
    import base64, qrcode
    p = who(q); code = secrets.token_urlsafe(8); phones[code] = (p, time.time() + 1800)
    base = os.environ.get('PUBLIC_URL') or '%s://%s' % (q.headers.get('X-Forwarded-Proto', q.scheme), q.host); url = '%s/p/%s' % (base.rstrip('/'), code); f = io.BytesIO(); qrcode.make(url, box_size=8, border=2).save(f, 'PNG')
    return web.json_response(dict(url=url, code=p.code, mail=mail.state['address'], qr='data:image/png;base64,' + base64.b64encode(f.getvalue()).decode()))


def phone_of(q):
    p, until = phones.get(q.match_info['code'], (None, 0))
    if time.time() > until: raise web.HTTPNotFound(text='This link has expired. Ask the desk for a new one.')
    p.seen = time.time(); return p


@R.get('/p/{code}')
async def phone_page(q): phone_of(q); return web.FileResponse('/web/phone.html')


@R.post('/p/{code}')
async def phone_photo(q):
    p = phone_of(q); r = await answer(p, await q.read()); p.tell(event='photo', result=r)
    return web.Response(text='I never kept a screen like that one. Try again, a little closer.' if not r['found'] else 'Found it. Look at the computer.' if r['same'] else 'Close, but something differs. Look at the computer.')


@R.get('/api/view/{t}.jpg')
async def view(q):
    b = tickets.get(q.match_info['t'])
    if not b: raise web.HTTPNotFound()
    return web.Response(body=b, content_type='image/jpeg')


@R.post('/api/open/{id}')
async def open_moment(q):
    p = who(q); m = moments.get(q.match_info['id'])
    if not m: raise web.HTTPNotFound(text='This moment is no longer kept.')
    if not await room(p): raise web.HTTPServiceUnavailable(text='All desks are in use. Please try again in a few minutes.')
    async with GATE: r = await p.step_into(m.home, m.im, m.id)
    return web.json_response(dict(r, moment=card(m)))


@R.get('/api/sample.jpg')
async def sample(q):
    f = '/seed/example/sample.jpg'
    if not os.path.exists(f): raise web.HTTPNotFound()
    return web.FileResponse(f)


@R.post('/api/remember')
async def remember(q):
    p = who(q)
    if not p.desk: raise web.HTTPConflict(text='no desk is open')
    m = await p.remember(True); return web.json_response(card(m))


@R.post('/api/start/{kind}')
async def start(q):
    p = who(q); k = q.match_info['kind']; what = dict(sheet=dict(kind='office'), letter=dict(kind='office', doc='writer'), notes=dict(kind='notes'), terminal=dict(kind='terminal'), files=dict(kind='files'), web=dict(kind='web')).get(k)
    if not what or not p.desk: raise web.HTTPBadRequest()
    return web.json_response(await p.desk.ask('/start', **what))


@R.post('/api/wreck')
async def wreck(q):
    """close everything and delete every file on the desk"""
    p = who(q)
    if not p.desk: raise web.HTTPConflict(text='no desk is open')
    async with p.lock:
        left = (await p.desk.ask('/do', run=['sh', '/app/wreck.sh']))['out'].strip(); await asyncio.sleep(.3)
        p.last = await p.desk.look(); p.settled = 0
    return web.json_response(dict(ok=left == '0', left=left))


@R.get('/api/events')
async def events(q):
    p = who(q); w = web.WebSocketResponse(heartbeat=20); await w.prepare(q); p.links.add(w)
    try:
        async for _ in w: p.seen = time.time()
    finally: p.links.discard(w); p.seen = time.time()
    return w


@R.get('/vnc')
async def vnc(q):
    p = who(q)
    if not p.desk: raise web.HTTPConflict()
    w = web.WebSocketResponse(protocols=('binary',), max_msg_size=1 << 22, compress=False); await w.prepare(q); r, o = await asyncio.open_unix_connection(p.desk.vnc)

    async def down():
        while b := await r.read(65536): await w.send_bytes(b)
        await w.close()
    t = asyncio.ensure_future(down())
    try:
        async for m in w:
            if m.type == aiohttp.WSMsgType.BINARY:
                if m.data[:1] in (b'\4', b'\5'): p.moved = time.time()       # a key or the mouse: someone is here
                o.write(m.data); await o.drain()
    except (ConnectionError, OSError): pass
    finally: t.cancel(); o.close()
    return w


@R.post('/api/leave')
async def leave(q):
    """close the desk now and free its place; its moments stay"""
    p = who(q)
    async with p.lock:
        d, p.desk = p.desk, None
        if d: await d.end()
    return web.json_response(dict(ok=True))


if os.environ.get('TESTING'):
    @R.get('/test/dir')
    async def where(q): p = who(q); return web.Response(text=p.desk.dir if p.desk else 'asleep', headers={'X-Quiet': '%.1f' % (time.time() - p.moved)})


@R.post('/hook/mail')
async def hook(q):
    """AgentMail may call this when a message arrives, which also wakes a sleeping Sprite. Its content is ignored"""
    mail.nudge.set(); return web.Response(text='ok')


@R.get('/health')
async def health(q): return web.json_response(dict(ok=True, desks=sum(bool(p.desk) for p in people.values()), moments=len(moments)))


async def up(app):
    shutil.rmtree(LIVE, True); os.makedirs(LIVE); os.makedirs(MOM, exist_ok=True); os.chmod(DATA, 0o700)
    if os.path.exists(DATA + '/codes.json'): codes.update(json.load(open(DATA + '/codes.json')))
    if os.path.isdir('/seed/example/moment') and not os.path.exists(MOM + '/example'): shutil.copytree('/seed/example/moment', MOM + '/example', symlinks=True)
    for id in os.listdir(MOM):
        try: m = Moment(id, json.load(open('%s/%s/meta.json' % (MOM, id))), cv2.imread('%s/%s/screen.png' % (MOM, id)))
        except Exception: shutil.rmtree('%s/%s' % (MOM, id), True); continue
        moments[id] = m; people.setdefault(m.meta['who'], Person(m.meta['who'])) if m.meta['who'] != 'example' else None
    app['watch'] = asyncio.ensure_future(watch())
    
    async def mailed(p, b):
        try: r = await answer(p, b)
        except web.HTTPBadRequest: return None
        p.tell(event='photo', result=r); return r
    app['mail'] = asyncio.ensure_future(mail.run(lambda c: next((people[i] for i, k in codes.items() if k == c and i in people), None), mailed, lambda id: (os.environ.get('PUBLIC_URL') or 'http://localhost:%d' % PORT).rstrip('/') + '/m/' + id))


async def down(app):
    for p in people.values():
        if p.desk: await p.desk.end()

if __name__ == '__main__':
    app = web.Application(client_max_size=25 << 20); app.add_routes(R); app.router.add_static('/novnc/', '/usr/share/novnc/'); app.router.add_static('/web/', '/web/'); app.on_startup.append(up); app.on_cleanup.append(down)
    web.run_app(app, port=PORT, print=lambda *_: print('ready on', PORT, flush=True))
