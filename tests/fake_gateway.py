"""stands in for the Sprites gateway + AgentMail, with the same paths and fields as AgentMail's published API"""
import base64, json, sys
from aiohttp import web
M, OUT, FILES = [], [], {}; R = web.RouteTableDef(); G = '/v1/gateway'; A = G + '/agentmail/conn_test/v0/inboxes'
@R.get(G + '/list')
async def a(q): return web.json_response(dict(connections=[dict(provider='agentmail', name='AgentMail', gateway_base_url='http://127.0.0.1:9900' + G + '/agentmail/conn_test')], restricted=[], available=[]))
@R.get(A)
async def b(q): return web.json_response(dict(count=1, inboxes=[dict(inbox_id='desk@agentmail.to')]))
@R.get(A + '/{i}/messages')
async def c(q): return web.json_response(dict(count=len(M), messages=M[::-1]))
@R.patch(A + '/{i}/messages/{m}')
async def d(q): m = next(m for m in M if m['message_id'] == q.match_info['m']); m['labels'] += (await q.json())['add_labels']; return web.json_response(dict(message_id=m['message_id'], labels=m['labels']))
@R.post(A + '/{i}/messages/{m}/reply')
async def e(q): OUT.append(dict(to=q.match_info['m'], **await q.json())); return web.json_response(dict(message_id='r', thread_id='t'))
@R.get(A + '/{i}/messages/{m}/attachments/{f}')
async def f(q): return web.json_response(dict(attachment_id='f', size=1, download_url='http://127.0.0.1:9900/cdn/' + q.match_info['f']))
@R.get('/cdn/{f}')
async def g(q): return web.Response(body=FILES[q.match_info['f']])
@R.post('/test/send')
async def h(q):
    n = len(M); b = await q.read(); FILES['f%d' % n] = b
    M.append(dict(message_id='<m%d@x>' % n, labels=['received', 'unread'], subject=q.query.get('subject', ''), **{'from': q.query.get('from', 'Someone <someone@example.com>')}, attachments=[dict(attachment_id='f%d' % n, size=len(b), content_type='image/jpeg', filename='photo.jpg')] if b else [])); return web.Response(text='ok')
@R.get('/test/out')
async def i(q): return web.json_response(OUT)
app = web.Application(client_max_size=30 << 20); app.add_routes(R); web.run_app(app, host='127.0.0.1', port=9900, print=None)
