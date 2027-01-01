import RFB from '/novnc/core/rfb.js'
const $ = i => document.getElementById(i), linked = location.pathname.startsWith('/m/') ? location.pathname.slice(3) : null
let rfb, opening = false, tries = 0
const when = t => new Date(t * 1000).toLocaleString([], { weekday: 'long', hour: '2-digit', minute: '2-digit', second: '2-digit' })
const say = (t, act) => { $('status').textContent = t || ''; if (act) { const b = document.createElement('button'); b.textContent = act[0]; b.onclick = act[1]; $('status').append(b) } }
const wait = (a, b) => { $('wait').hidden = !a; if (a) { $('wait').children[0].textContent = a; $('wait').children[1].textContent = b || '' } }
const kept = n => { const k = $('keeps'); k.textContent = n ? `${n} ${n == 1 ? 'moment' : 'moments'} kept, the last just now` : ''; k.classList.remove('new'); void k.offsetWidth; k.classList.add('new') }
async function api(path, body) {
  const r = await fetch('/api/' + path, body === undefined ? {} : { method: 'POST', body })
  if (!r.ok) throw Error(r.status >= 500 && r.status != 503 ? 'Something went wrong on our side. Please try again.' : await r.text())
  return r.json()
}
const trouble = e => { wait(); say(e.message == 'Failed to fetch' ? 'The connection dropped. Please try again.' : e.message) }

function connect() {
  if (rfb) { rfb._gone = true; try { rfb.disconnect() } catch { } }
  const me = rfb = new RFB($('screen'), location.origin.replace(/^http/, 'ws') + '/vnc', { shared: true, wsProtocols: ['binary'] })
  me.scaleViewport = true; me.background = 'transparent'; me.showDotCursor = true; me.qualityLevel = 8
  me.addEventListener('connect', () => { tries = 0; wait(); setTimeout(() => { $('cover').style.opacity = 0; setTimeout(() => $('cover').hidden = true, 350) }, 250) })
  me.addEventListener('disconnect', () => { if (!me._gone && !opening && tries++ < 4) setTimeout(begin, 700 * tries) })
}
async function begin() {
  try { await api('begin', ''); connect() } catch (e) { trouble(e); say(e.message, ['Try again', () => { say(''); wait('Starting your own computer'); begin() }]) }
}
function events() {
  const w = new WebSocket(location.origin.replace(/^http/, 'ws') + '/api/events')
  w.onmessage = m => {
    const e = JSON.parse(m.data)
    if (e.event == 'moment') kept(e.count)
    if (e.event == 'photo') { $('qr').close(); ask(e.result) }
    if (e.event == 'gone') begin()
    if (e.event == 'parked') { if (rfb) rfb._gone = true; wait('This desk went to sleep', 'Nobody had used it for a while. It is kept.'); say('', ['Wake it up', () => { say(''); wait('Opening it again'); begin() }]) }
    if (e.event == 'heavy') { say('That desk used too much memory and was closed. This is the last moment I kept of it.'); begin() }
  }
  w.onclose = () => setTimeout(events, 2000)
}

async function show(file) {
  if (!file || opening) return
  if (file.type && !file.type.startsWith('image/')) return say('That is not a picture.')
  if (file.size > 24e6) return say('That picture is too big. Under 24 MB, please.')
  say('Looking through every moment I kept…')
  try { ask(await api('find', file)) } catch (e) { trouble(e) }
}
const marks = (img, spots) => { img.parentNode.querySelectorAll('i').forEach(i => i.remove()); for (const [x, y, w, h] of spots || []) { const i = document.createElement('i'); i.style.cssText = `left:${x / 12.8}%;top:${y / 8}%;width:${w / 12.8}%;height:${h / 8}%`; img.parentNode.append(i) } }
function ask(r) {
  if (!r.found) return say('I never kept a screen like this one. I only know pictures of this desk, after it rested for a few seconds.')
  const m = r.moment, n = (r.spots || []).length, part = r.seen < .9
  say(''); $('askTitle').textContent = r.link ? 'Your link opens this moment.' : r.same ? 'Found it.' : 'Close, but not the same.'
  $('askText').textContent = r.link ? `It was kept on ${when(m.at)}.` : r.same ? `This is ${when(m.at)}. I see no difference${part ? ' in the part your picture shows' : ''}.` : `The nearest moment is ${when(m.at)}. ${n == 1 ? 'One place differs' : n + ' places differ'}, marked below.`
  $('yours').src = r.view; $('yours').parentNode.parentNode.hidden = !r.view; $('kept').src = m.image; $('keptWhen').textContent = `The moment I kept${m.label ? ': ' + m.label : ''}`
  marks($('yours'), r.spots); marks($('kept'), r.spots)
  $('askMore').textContent = [part && !r.link ? `Your picture shows ${Math.round(r.seen * 100)}% of the screen. I cannot check the rest.` : '', m.cannot.length ? 'This will not come back: ' + m.cannot.join(', ') + '.' : '', 'Where you are now is kept first.'].filter(Boolean).join(' ')
  $('yes').textContent = r.same ? 'Step into it' : 'Open it anyway'; $('yes').onclick = () => { $('ask').close(); step(m) }
  if (!$('ask').open) $('ask').showModal(); $('yes').focus()
}
async function step(m) {
  opening = true; say(''); const c = $('cover'); c.src = m.image; c.style.opacity = 1; c.hidden = false; c.classList.remove('in'); void c.offsetWidth; c.classList.add('in')
  try {
    const r = await api('open/' + m.id, ''); opening = false; connect(); if (linked) history.replaceState(0, '', '/')
    const lost = r.missing.length ? ` Not back: ${r.missing.join(', ')}.` : ''
    say(`You are inside. Rebuilt in ${r.total} seconds, ${r.same >= 99.995 ? '100' : r.same}% of the screen identical.${lost}`, r.back ? ['Go back to where I was', async () => { try { step(await api('moment/' + r.back)) } catch (e) { trouble(e) } }] : null)
  } catch (e) { opening = false; c.hidden = true; trouble(e) }
}

$('apps').onclick = async e => { const b = e.target.closest('button'); if (!b?.dataset.app) return; b.disabled = true; try { await api('start/' + b.dataset.app, '') } catch (x) { trouble(x) } b.disabled = false; rfb?.focus() }
$('shot').onclick = async () => {
  $('shot').disabled = true
  try { const m = await api('remember', ''), a = document.createElement('a'); a.href = m.image; a.download = 'my-desk.png'; a.click(); say('Saved to your downloads. Now wreck the desk.') } catch (e) { trouble(e) }
  $('shot').disabled = false
}
$('phone').onclick = async () => { try { const r = await api('phone', ''); $('qrImg').src = r.qr; $('qrLink').textContent = $('qrLink').href = r.url; $('mailLine').hidden = !r.mail; if (r.mail) { $('mailTo').textContent = r.mail; $('mailTo').href = `mailto:${r.mail}?subject=${r.code}`; $('mailCode').textContent = r.code } $('qr').showModal() } catch (e) { trouble(e) } }
$('fresh').onclick = async () => { opening = true; say(''); wait('Setting up a fresh desk', 'The one you had is kept.'); try { await api('fresh', ''); opening = false; connect() } catch (e) { opening = false; trouble(e) } }
$('wreck').onclick = () => $('sure').showModal()
$('sureYes').onclick = async () => { $('sure').close(); try { const r = await api('wreck', ''); say(!r.ok ? `Some files would not go (${r.left} left).` : 'Gone. Every file on the desk is deleted. Now show me your picture.') } catch (e) { trouble(e) } }
$('no').onclick = () => { $('ask').close(); say('Nothing was opened.') }
document.querySelectorAll('[data-close]').forEach(b => b.onclick = () => b.closest('dialog').close())
$('file').onchange = e => { show(e.target.files[0]); e.target.value = '' }
$('sample').onclick = async () => show(await (await fetch('/api/sample.jpg')).blob())
let depth = 0
addEventListener('dragenter', e => { if (e.dataTransfer?.types.includes('Files')) { depth++; $('drop').hidden = false } })
addEventListener('dragleave', () => { if (--depth <= 0) { depth = 0; $('drop').hidden = true } })
addEventListener('dragover', e => e.preventDefault())
addEventListener('drop', e => { e.preventDefault(); depth = 0; $('drop').hidden = true; show(e.dataTransfer.files[0]) })
addEventListener('paste', e => { const f = [...e.clipboardData?.files || []][0]; if (f) { e.preventDefault(); show(f) } })

await begin(); events()
fetch('/api/sample.jpg', { method: 'HEAD' }).then(r => $('sample').hidden = $('sampleNote').hidden = !r.ok)
if (linked) try { const m = await api('moment/' + linked); ask({ found: true, same: true, seen: 1, link: true, view: null, spots: [], moment: m }) } catch (e) { say(e.message) }
