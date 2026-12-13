import sys
sys.path.insert(0,'.')
from poses import POSES, card_svg
html = '<html><body style="margin:0;display:grid;grid-template-columns:1fr 1fr;gap:6px;width:1200px;background:#fff">'
for k in POSES:
    html += f'<div style="border:1px solid #ccc"><div style="font:14px sans-serif">{k}</div>{card_svg(k)}</div>'
html += '</body></html>'
open('/tmp/prev.html','w').write(html)
