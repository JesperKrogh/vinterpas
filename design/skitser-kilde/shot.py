import sys
from playwright.sync_api import sync_playwright
src, out = sys.argv[1], sys.argv[2]
w = int(sys.argv[3]) if len(sys.argv)>3 else 1200
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg = b.new_page(viewport={'width':w,'height':800}, device_scale_factor=1)
    pg.goto('file://'+src); pg.screenshot(path=out, full_page=True); b.close()
