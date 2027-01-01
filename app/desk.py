"""Runs INSIDE one desk (own files, own processes, own network). Starts the screen and programs, writes everything
down when asked, and brings it all back. Talks to the outside only through /run/desk/desk.sock."""
import asyncio, base64, glob, json, os, re, shutil, subprocess, sys, time
import aiohttp
from aiohttp import web

HOME = '/home/sam'; KEEP = HOME + '/.desk.json'; RUN = '/run/desk'
os.environ.update(HOME=HOME, DISPLAY=':1', NO_AT_BRIDGE='1', XDG_RUNTIME_DIR='/tmp/run', USER='sam', LANG='C.UTF-8', SHELL='/bin/bash', GTK_CSD='0')
os.environ.pop('SUDO_USER', None)
KIND = {'libreoffice-calc': 'office', 'libreoffice-writer': 'office', 'libreoffice-impress': 'office', 'mousepad': 'notes', 'thunar': 'files', 'evince': 'pdf', 'xfce4-terminal': 'terminal', 'chromium': 'web'}
terms = {}      # window -> tmux session
quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)


async def sh(*a, timeout=15, inp=None):
    p = await asyncio.create_subprocess_exec(*a, stdin=-1 if inp else -3, stdout=-1, stderr=-3)
    try: return (await asyncio.wait_for(p.communicate(inp), timeout))[0].decode('utf8', 'replace')
    except asyncio.TimeoutError: p.kill(); return ''


# ------------------------------------------------------------------ windows
async def windows():
    """bottom to top: id, kind, title, box, state"""
    ids = re.findall(r'0x[0-9a-f]+', await sh('xprop', '-root', '_NET_CLIENT_LIST_STACKING'))

    async def one(i):
        x, g = await asyncio.gather(sh('xprop', '-id', i, 'WM_CLASS', '_NET_WM_NAME', 'WM_NAME', '_NET_WM_STATE', '_NET_WM_WINDOW_TYPE'), sh('xwininfo', '-id', i))
        c = re.search(r'WM_CLASS.*= "(.*?)", "(.*?)"', x); t = re.search(r'NAME\(\w+\) = "(.*)"', x); g = [int(v) for v in re.findall(r'(?:Absolute upper-left [XY]|Width|Height): +(-?\d+)', g)]
        if not c or len(g) != 4: return None
        cl = [v.lower() for v in c.groups()]; kind = next((k for n, k in KIND.items() if any(n in v for v in cl)), None)
        return dict(win=i, kind=kind, cls=cl[1], title=(t.group(1) if t else '').replace('\\"', '"'), box=g,
                    dialog='DIALOG' in x or 'UTILITY' in x, max='MAXIMIZED_VERT' in x and 'MAXIMIZED_HORZ' in x, hidden='STATE_HIDDEN' in x)
    return [w for w in await asyncio.gather(*map(one, ids)) if w]


async def place(jobs, limit=6):
    """keep nudging windows until every one sits exactly where it was: [(win, box)]"""
    add = {w: [0, 0] for w, _ in jobs}; calm = 0; end = time.time() + limit
    while time.time() < end and calm < 3:
        off = 0; now = {w['win']: w['box'] for w in await windows()}
        for w, b in jobs:
            a = now.get(w)
            if a and a != b:
                off += 1; add[w][0] += b[0] - a[0]; add[w][1] += b[1] - a[1]; n = str(int(w, 16))
                await sh('xdotool', 'windowsize', n, str(b[2]), str(b[3]), 'windowmove', n, str(b[0] + add[w][0]), str(b[1] + add[w][1]))
        calm = 0 if off else calm + 1; await asyncio.sleep(.08)
    return calm >= 3


async def fresh_window(before, kind, title=None, limit=40):
    end = time.time() + limit
    while time.time() < end:
        for w in await windows():
            if w['win'] not in before and w['kind'] == kind and not w['dialog'] and (not title or title in w['title']): return w['win']
        await asyncio.sleep(.08)
    return None


# ------------------------------------------------------------------ starting programs
OFFICE = ['soffice', '--norestore', '--nologo', '--nofirststartwizard', '--accept=pipe,name=desk;urp;']
CHROME = ['chromium', '--no-sandbox', '--test-type', '--no-first-run', '--no-default-browser-check', '--disable-gpu', '--password-store=basic', '--disable-features=Translate,MediaRouter,OptimizationHints', '--disable-component-update', '--disable-background-networking', '--disable-sync', '--hide-crash-restore-bubble', '--remote-debugging-port=9222', '--remote-allow-origins=*', '--disk-cache-dir=/tmp/webcache']


async def start_office(path): subprocess.Popen(OFFICE + [path], **quiet)
async def start_notes(path): subprocess.Popen(['mousepad', path], **quiet)
async def start_files(path): subprocess.Popen(['thunar', path], **quiet)
async def start_pdf(path): subprocess.Popen(['evince', path], **quiet)


async def start_terminal(st):
    """a terminal is a tmux session: its text, folder and half-typed line all come back"""
    name = 't%d' % (len(terms) + 1 + int(time.time() * 10) % 100000); past = '/tmp/%s.txt' % name
    open(past, 'w').write(st.get('text', ''))
    cwd = st.get('cwd') if os.path.isdir(st.get('cwd') or '') else HOME
    subprocess.Popen(['xfce4-terminal', '--disable-server', '--hide-menubar', '--working-directory', cwd, '-T', 'Terminal', '-x', 'tmux', '-L', 'desk', '-f', '/app/tmux.conf', 'new-session', '-s', name, '-c', cwd, 'cat %s; exec bash' % past], **quiet)
    return name


# ------------------------------------------------------------------ the web browser, through its own debugging door
class Tab:
    def __init__(s, ws): s.ws, s.n = ws, 0
    async def __call__(s, method, **p):
        s.n += 1; await s.ws.send_json(dict(id=s.n, method=method, params=p))
        while True:
            m = await s.ws.receive_json(timeout=8)
            if m.get('id') == s.n: return m.get('result', {})


async def tabs(http):
    try:
        async with http.get('http://127.0.0.1:9222/json', timeout=aiohttp.ClientTimeout(total=3)) as r: return [t for t in await r.json() if t['type'] == 'page']
    except (OSError, aiohttp.ClientError, asyncio.TimeoutError): return []

EMPTY = 'file:///app/empty.html'      # not about:blank, which would leave the address bar selected
READ = '''JSON.stringify({x:scrollX,y:scrollY,title:document.title,local:(()=>{try{return {...localStorage}}catch(e){return {}}})(),session:(()=>{try{return {...sessionStorage}}catch(e){return {}}})(),
f:[...document.querySelectorAll('input,textarea,select')].map(e=>e.type=='password'||e.type=='file'?null:[e.value,!!e.checked]),a:[...document.querySelectorAll('input,textarea,select,button,a')].indexOf(document.activeElement)})'''
WRITE = '''(s=>{const q=[...document.querySelectorAll('input,textarea,select')];q.forEach((e,i)=>{const v=(s.f||[])[i];if(!v)return;if((e.type=='checkbox'||e.type=='radio')){if(e.checked!=v[1])e.click()}
else if(e.value!=v[0]){e.value=v[0];e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}});const a=[...document.querySelectorAll('input,textarea,select,button,a')][s.a];if(a)a.focus({preventScroll:true});scrollTo(s.x,s.y)})(%s)'''


async def read_web():
    out = []
    async with aiohttp.ClientSession() as http:
        for t in await tabs(http):
            if t['url'].startswith('devtools'): continue
            try:
                async with http.ws_connect(t['webSocketDebuggerUrl'], max_msg_size=0) as ws:
                    c = Tab(ws); v = (await c('Runtime.evaluate', expression=READ)).get('result', {}).get('value'); w = await c('Browser.getWindowForTarget')
                    vis = (await c('Runtime.evaluate', expression='document.visibilityState')).get('result', {}).get('value')
                    out.append(dict(url=t['url'], win=w.get('windowId', 0), front=vis == 'visible', **json.loads(v or '{}')))
            except Exception as e: out.append(dict(url=t['url'], win=0, lost=repr(e)[:80]))
    return out[::-1]     # oldest first


async def open_web(pages):
    """each group of tabs is one window. Storage is put back before the page's own code runs"""
    before = {w['win'] for w in await windows()}
    for f in glob.glob(HOME + '/.config/chromium/Singleton*'): os.remove(f)
    running = subprocess.run(['pgrep', '-f', 'remote-debugging-port=9222'], capture_output=True).returncode == 0
    subprocess.Popen(CHROME + (['--new-window'] if running else []) + [EMPTY], **quiet)
    win = await fresh_window(before, 'web')
    async with aiohttp.ClientSession() as http:
        for i, p in enumerate(pages):
            t = None; end = time.time() + 20
            while not t and time.time() < end:
                if i == 0: t = next((t for t in await tabs(http) if t['url'] == EMPTY), None)
                else:
                    async with http.put('http://127.0.0.1:9222/json/new?about:blank') as r: t = await r.json()
                if not t: await asyncio.sleep(.1)
            if not t: continue
            async with http.ws_connect(t['webSocketDebuggerUrl'], max_msg_size=0) as ws:
                c = Tab(ws); await c('Page.enable')
                fill = 'if(!window.__back){window.__back=1;try{const s=%s;for(const k in s.l)localStorage.setItem(k,s.l[k]);for(const k in s.s)sessionStorage.setItem(k,s.s[k])}catch(e){}}' % json.dumps(dict(l=p.get('local') or {}, s=p.get('session') or {}))
                sid = (await c('Page.addScriptToEvaluateOnNewDocument', source=fill)).get('identifier'); await c('Page.navigate', url=p['url'])
                for _ in range(80):
                    if (await c('Runtime.evaluate', expression='document.readyState+location.href')).get('result', {}).get('value', '').startswith('complete' + p['url'][:6]): break
                    await asyncio.sleep(.05)
                if sid: await c('Page.removeScriptToEvaluateOnNewDocument', identifier=sid)
                if 'x' in p: await c('Runtime.evaluate', expression=WRITE % json.dumps(dict(f=p.get('f'), a=p.get('a', -1), x=p['x'], y=p['y'])))
        front = next((i for i, p in enumerate(pages) if p.get('front')), 0)
        if len(pages) > 1:
            T = [t for t in await tabs(http)][:len(pages)][::-1]
            if front < len(T): await http.get('http://127.0.0.1:9222/json/activate/' + T[front]['id'])
    return win


# ------------------------------------------------------------------ write everything down
async def save_office(finish):
    """asks LibreOffice itself to store every open document (also keeps the cursor and scroll place)"""
    return json.loads(await sh('python3', '/app/office.py', 'finish' if finish else '', timeout=12) or '{}')


async def save_notes(ws):
    for w in ws:
        if w['title'].startswith('*'):     # unsaved: press Save for them, in that window only
            for n in re.findall(r'/org/xfce/mousepad/window/\d+', await sh('gdbus', 'introspect', '--session', '-r', '-d', 'org.xfce.mousepad', '-o', '/org/xfce/mousepad')) or []:
                await sh('gdbus', 'call', '--session', '-d', 'org.xfce.mousepad', '-o', n, '-m', 'org.gtk.Actions.Activate', 'file.save', '[]', '{}')
            await asyncio.sleep(.25); return


async def read_terminal(name):
    t = await sh('tmux', '-L', 'desk', 'capture-pane', '-e', '-p', '-S', '-1500', '-t', name); info = (await sh('tmux', '-L', 'desk', 'display-message', '-p', '-t', name, '#{pane_current_path}\t#{pane_current_command}')).rstrip('\n').split('\t')
    lines = t.rstrip('\n').rstrip().split('\n'); plain = re.sub(r'\x1b\[[0-9;]*m', '', lines[-1]); typed = ''
    m = re.match(r'^sam@desk:[^$]*\$ ?(.*)$', plain)
    if m and info[-1] == 'bash': typed = m.group(1); lines = lines[:-1]
    return dict(text='\n'.join(lines) + ('\n' if lines else '') + '\x1b[0m', cwd=info[0], typed=typed, was=info[-1])


def inside(p): return os.path.realpath(p).startswith(HOME)


async def write_down(finish=False):
    t0 = time.time(); ws = await windows()
    off, _ = await asyncio.gather(save_office(finish), save_notes([w for w in ws if w['kind'] == 'notes'])); pages = await read_web(); ws = await windows(); out, cannot = [], []
    groups = {}
    for p in pages: groups.setdefault(p['win'], []).append(p)
    for w in ws:
        if w['dialog'] or w['cls'] in ('desktop_window',): cannot.append(w['title'] or w['cls']) if w['dialog'] else None; continue
        r = dict(kind=w['kind'], box=w['box'], max=w['max'], hidden=w['hidden'], title=w['title'])
        if w['kind'] == 'office':
            url = next((u for t, u in off.items() if t and w['title'].startswith(t)), None)
            if not url: cannot.append(w['title']); continue
            r['path'] = url
        elif w['kind'] == 'notes':
            m = re.match(r'^\*?([~/].*?)(?: \[.*\])? - Mousepad$', w['title'])
            if not m or not os.path.exists(os.path.expanduser(m.group(1))): cannot.append(w['title']); continue
            r['path'] = os.path.expanduser(m.group(1))
        elif w['kind'] == 'files':
            m = re.match(r'^(/.*?) - Thunar$', w['title']); r['path'] = m.group(1) if m else HOME
        elif w['kind'] == 'pdf':
            hit = [f for f in glob.glob(HOME + '/**/*.pdf', recursive=True) if os.path.basename(f) in w['title']]
            if not hit: cannot.append(w['title']); continue
            r['path'] = hit[0]
        elif w['kind'] == 'terminal':
            if w['win'] not in terms: cannot.append('Terminal'); continue
            r.update(await read_terminal(terms[w['win']]))
        elif w['kind'] == 'web':
            g = next((k for k, v in groups.items() if any(p.get('front') and (p.get('title') or p['url'].split('//')[-1])[:40] in w['title'] for p in v)), next(iter(groups), None))
            if g is None: cannot.append(w['title']); continue
            r['pages'] = groups.pop(g)
        else: cannot.append(w['title'] or w['cls']); continue
        out.append(r)
    d = dict(programs=out, cannot=cannot, seconds=round(time.time() - t0, 2)); open(KEEP, 'w').write(json.dumps(d)); return d


# ------------------------------------------------------------------ and bring it back
START = dict(office=start_office, notes=start_notes, files=start_files, pdf=start_pdf)


async def begin(r):
    k = r['kind']; before = {w['win'] for w in await windows()}
    if k == 'web': return await open_web(r['pages'])
    if k == 'terminal':
        name = await start_terminal(r); w = await fresh_window(before, k)
        if w: terms[w] = name
        if r.get('typed'):
            await asyncio.sleep(.4); await sh('tmux', '-L', 'desk', 'send-keys', '-l', '-t', name, r['typed'])
        return w
    if not inside(r['path']) or not os.path.exists(r['path']): return None
    await START[k](r['path']); return await fresh_window(before, k, os.path.basename(r['path']).rsplit('.', 1)[0] if k != 'files' else None)


async def bring_back(d):
    t0 = time.time(); rows = d['programs']; got = [None] * len(rows); by = {}
    for i, r in enumerate(rows): by.setdefault(r['kind'], []).append(i)

    async def line(ix):             # different programs start side by side, windows of one program one by one
        for i in ix: got[i] = await begin(rows[i])
    await asyncio.gather(*(line(ix) for ix in by.values()))
    for w, r in zip(got, rows):
        if w: await sh('wmctrl', '-i', '-r', w, '-b', ('add' if r.get('max') else 'remove') + ',maximized_vert,maximized_horz')
    ok = await place([(w, r['box']) for w, r in zip(got, rows) if w and r.get('box') and not r.get('max') and not r.get('hidden')])
    for w, r in zip(got, rows):
        if w and r.get('hidden'): await sh('xdotool', 'windowminimize', str(int(w, 16)))
        elif w: await sh('xdotool', 'windowraise', str(int(w, 16)))
    top = [w for w, r in zip(got, rows) if w and not r.get('hidden')]
    if top: await sh('xdotool', 'windowactivate', '--sync', str(int(top[-1], 16)), timeout=3)
    return dict(seconds=round(time.time() - t0, 2), placed=ok, missing=[r['title'] for w, r in zip(got, rows) if not w])


# ------------------------------------------------------------------ outside asks, we answer
busy = asyncio.Lock()


async def h_save(q):
    async with busy: return web.json_response(await write_down((await q.json()).get('finish')))


async def h_open(q):
    async with busy:
        d = json.load(open(KEEP)) if os.path.exists(KEEP) else dict(programs=[]); return web.json_response(await bring_back(d))


async def h_start(q):
    r = await q.json(); k = r['kind']; n = 1
    if k in ('office', 'notes') and not r.get('path'):
        ext, src = {'office': ('.ods', '/seed/blank/blank.ods'), 'notes': ('.txt', None)}[k]
        if r.get('doc') == 'writer': ext, src = '.odt', '/seed/blank/blank.odt'
        while os.path.exists(HOME + '/New %d%s' % (n, ext)): n += 1
        r['path'] = HOME + '/New %d%s' % (n, ext); shutil.copy(src, r['path']) if src else open(r['path'], 'w').close()
    if k == 'files': r.setdefault('path', HOME)
    if k == 'web': r.setdefault('pages', [dict(url=r.get('url', 'file:///home/sam/shop/index.html'))])
    async with busy:
        w = await begin(r)
        if w:           # not full screen: the rest of the desk should stay in sight
            i = len(await windows()) % 5; size = dict(office=(720, 520), terminal=(620, 330), files=(620, 400)).get(k, (560, 420))
            await sh('wmctrl', '-i', '-r', w, '-b', 'remove,maximized_vert,maximized_horz'); await place([(w, [60 + 70 * i, 60 + 45 * i, *size])], 3)
    if w: await sh('xdotool', 'windowactivate', str(int(w, 16)))
    return web.json_response(dict(ok=bool(w)))


async def h_screen(q):
    p = await asyncio.create_subprocess_exec('import', '-window', 'root', '-depth', '8', 'bmp:-', stdout=-1, stderr=-3); return web.Response(body=(await p.communicate())[0], content_type='image/bmp')


async def h_windows(q): return web.json_response(await windows())


async def h_do(q):
    """test and 'wreck it' helper: keys, typing or a command, inside this desk only"""
    a = await q.json(); return web.json_response(dict(out=await sh(*a['run'], timeout=a.get('timeout', 20))))


async def main():
    os.makedirs('/tmp/run', 0o700, exist_ok=True); os.makedirs(HOME + '/.config', exist_ok=True)
    for f in glob.glob(HOME + '/**/.~lock.*', recursive=True) + glob.glob(HOME + '/.config/libreoffice/*/.lock') + glob.glob(HOME + '/.config/chromium/Singleton*'):
        try: os.remove(f)
        except OSError: pass
    bus = (await sh('dbus-daemon', '--session', '--fork', '--print-address=1')).strip().split('\n')[0]; os.environ['DBUS_SESSION_BUS_ADDRESS'] = bus
    subprocess.Popen(['Xtigervnc', ':1', '-geometry', '1280x800', '-depth', '24', '-SecurityTypes', 'None', '-rfbunixpath', RUN + '/vnc.sock', '-rfbunixmode', '0666', '-rfbport', '-1', '-nolisten', 'tcp', '-AlwaysShared', '-AcceptSetDesktopSize=0', '-MaxCutText', '100000'], stdout=open('/tmp/x.log', 'w'), stderr=subprocess.STDOUT)
    while not (await sh('xdotool', 'getdisplaygeometry')).strip(): await asyncio.sleep(.05)
    await sh('xsetroot', '-solid', '#35566b', '-cursor_name', 'left_ptr'); subprocess.Popen(['openbox', '--config-file', '/app/openbox.xml'], **quiet)
    app = web.Application(client_max_size=1 << 20)
    app.add_routes([web.post('/save', h_save), web.post('/open', h_open), web.post('/start', h_start), web.get('/screen', h_screen), web.get('/windows', h_windows), web.post('/do', h_do)])
    r = web.AppRunner(app); await r.setup(); await web.UnixSite(r, RUN + '/desk.sock').start(); os.chmod(RUN + '/desk.sock', 0o666)
    await asyncio.Event().wait()

asyncio.run(main())
