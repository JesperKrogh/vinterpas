import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome')
    pg = b.new_page(viewport={'width':900,'height':1200}, device_scale_factor=1.6)
    pg.goto('file:///home/claude/sketches/index.html')
    pg.wait_for_timeout(300)
    for i, el in enumerate(pg.query_selector_all('section.page')):
        el.screenshot(path=f'/tmp/p{i+1}.png')
    # overflow check
    print(pg.evaluate('''() => [...document.querySelectorAll('section.page')].map((s,i)=>{
      const r=s.getBoundingClientRect(); let over=[];
      s.querySelectorAll('*').forEach(e=>{const q=e.getBoundingClientRect(); if(q.bottom>r.bottom+1 && q.height>0) over.push(e.className||e.tagName)});
      return i+1+':'+over.slice(0,5).join(',')})'''))
    pg.pdf(path='/tmp/out.pdf', format='A4', print_background=True, prefer_css_page_size=True)
    b.close()
