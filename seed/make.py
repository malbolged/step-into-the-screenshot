"""Builds the example desk: a small bakery's computer. Runs once, while the image is built."""
import json, os, shutil, subprocess
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
H = '/seed/home'; os.makedirs(H, exist_ok=True); os.makedirs('/seed/blank', exist_ok=True)
wb = Workbook(); s = wb.active; s.title = 'Orders'
s.append(['Item', 'Price', 'Mon', 'Tue', 'Wed', 'Thu', 'Total'])
for i, (n, p, d) in enumerate([('Sourdough', 5.5, (18, 22, 19, 31)), ('Croissant', 2.2, (40, 38, 45, 52)), ('Rye loaf', 6, (7, 9, 8, 14)), ('Cinnamon bun', 3.1, (25, 21, 28, 36)), ('Baguette', 1.9, (55, 49, 61, 70)), ('Mince pie', 2.8, (30, 44, 58, 96))], 2):
    s.append([n, p, *d, '=B%d*SUM(C%d:F%d)' % (i, i, i)])
s.append(['Week', None, None, None, None, None, '=SUM(G2:G7)'])
for c in s[1]: c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='7A4B2A')
s['A8'].font = s['G8'].font = Font(bold=True)
for r in s['B2:B7'] + s['G2:G8']: r[0].number_format = '0.00'
s.column_dimensions['A'].width = 16
for row in s.iter_rows():       # a font that is really installed, or row heights change when the file is opened again
    for c in row: c.font = Font(name='Liberation Sans', size=10, bold=c.font.bold, color=c.font.color)
ch = BarChart(); ch.title = 'Takings by item'; ch.legend = None; ch.add_data(Reference(s, min_col=7, min_row=2, max_row=7)); ch.set_categories(Reference(s, min_col=1, min_row=2, max_row=7)); ch.width, ch.height = 14, 6.2; s.add_chart(ch, 'A10')
wb.save('/tmp/Orders.xlsx'); open('/tmp/blank.csv', 'w').write('\n'); open('/tmp/blank.txt', 'w').close()
for src, fmt, out in (('/tmp/Orders.xlsx', 'ods', H), ('/tmp/blank.csv', 'ods', '/seed/blank'), ('/tmp/blank.txt', 'odt', '/seed/blank')):
    subprocess.run(['soffice', '--headless', '--convert-to', fmt, '--outdir', out, src], check=True, stdout=-3)
open(H + '/To do.txt', 'w').write('Thursday\n\n- order more rye flour (2 bags left)\n- Mrs Okafor collects 40 mince pies at 3\n- fix the oven timer\n- ask Leo about Saturday\n')
shutil.copytree('/seed/shop', H + '/shop', dirs_exist_ok=True)
open(H + '/.bashrc', 'w').write("PS1='sam@desk:\\w$ '\nPROMPT_COMMAND='history -a'\nalias ls='ls --color=auto'\n")
x = H + '/.config/xfce4/xfconf/xfce-perchannel-xml'; os.makedirs(x)
open(x + '/thunar.xml', 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<channel name="thunar" version="1.0"><property name="misc-full-path-in-title" type="bool" value="true"/><property name="last-menubar-visible" type="bool" value="true"/></channel>\n')
sess = dict(programs=[
    dict(kind='office', path='/home/sam/Orders.ods', box=[8, 28, 700, 560], title='Orders.ods'),
    dict(kind='web', pages=[dict(url='file:///home/sam/shop/index.html', front=True)], box=[722, 28, 548, 430], title='Shop'),
    dict(kind='notes', path='/home/sam/To do.txt', box=[560, 488, 440, 290], title='To do')], cannot=[])
json.dump(sess, open(H + '/.desk.json', 'w'))
