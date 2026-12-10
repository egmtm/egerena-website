#!/usr/bin/env python3
"""Draws the share picture of a blog post: blog/covers/<slug>.jpg, 1200x630 (JPEG, quality 88: a smooth gradient is about ten times smaller than as PNG), the same design as the cover on the
list page (the site logo and the post's cover text on the site's default dark colors, Ghost).
Usage:
    python3 tools/blog/cover.py <slug>
Needs Python Playwright with Chromium. Run it once per post (or after its cover text changes), then
python3 tools/blog/build.py, which points the post's share tags at the file when it exists. The JPEG is committed;
a rerun may differ in a few pixels, so rerun only when the cover changes. This folder (tools/) is not deployed.
"""
import functools
import http.server
import json
import pathlib
import re
import sys
import threading

HERE = pathlib.Path(__file__).resolve().parent
SITE = HERE.parent.parent


def die(msg):
    sys.exit('blog/cover.py: ' + msg)


if len(sys.argv) != 2 or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', sys.argv[1]):
    die('give the post slug, for example: python3 tools/blog/cover.py we-tried-tauri')
slug = sys.argv[1]
src = HERE / 'posts' / (slug + '.html')
if not src.exists():
    die('no post tools/blog/posts/%s.html' % slug)
meta = json.loads(re.match(r'<!--(\{.*?\})-->\n', src.read_text(encoding='utf-8'), re.S).group(1))
text = meta.get('cover', meta['title'])
vid = (SITE / 'apps' / 'egm-videos.html').read_text(encoding='utf-8')
sprite = re.search(r'<svg class="sr".*?</defs></svg>', vid, re.S).group(0)
esc = text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
# Other projects' names on a picture carry the trademark notice, as on the Nov 2026 X image (same words as the post page)
tm = ''
if re.search(r'\b(Electron|Tauri)\b', text):
    tm = ('<div class="tm">Electron is a trademark of the OpenJS Foundation. TAURI is a trademark of The Tauri Programme '
          'within the Commons Conservancy. https://tauri.app/</div>')

# Ghost, the site's default dark theme (apps/egm-downloader.js)
page = f'''<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8">
<link rel="stylesheet" href="/fonts/fonts.css?v=1">
<style>
:root{{--bg:#0d1117;--surf:#161b22;--surf2:#1c2128;--fg:#e6edf3;--acc:#238636;--acc2:#3fb950;--yel:#d29922}}
html,body{{margin:0;width:1200px;height:630px;background:var(--bg)}}
.sr{{position:absolute;width:0;height:0}}
.c{{position:relative;width:1200px;height:630px;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;
  background:radial-gradient(circle at 30% 20%,var(--acc2),transparent 60%),linear-gradient(150deg,var(--acc) 0%,var(--surf2) 100%);
  font-family:'Bricolage Grotesque',system-ui,sans-serif;color:var(--fg)}}
.logo{{width:190px;height:190px}}
.t{{font-weight:800;font-size:76px;line-height:1.05;letter-spacing:-.015em;text-align:center;max-width:1000px;text-shadow:0 2px 18px var(--bg)}}
.u{{font-weight:600;font-size:28px;opacity:.85}}
.tm{{position:absolute;left:0;right:0;bottom:22px;text-align:center;font-size:15px;opacity:.75;padding:0 60px}}
.h-ray{{stroke:var(--acc)}}.h-ring{{fill:none;stroke:var(--yel)}}.h-core{{fill:var(--surf)}}.h-edge{{fill:none;stroke:var(--acc)}}
.h-txt{{fill:var(--fg);font-family:'Bricolage Grotesque',system-ui,sans-serif}}.h-arrow{{fill:none;stroke:var(--yel)}}
</style></head><body>{sprite}
<div class="c"><svg class="logo"><use href="#halo"/></svg><div class="t">{esc}</div><div class="u">EGM Downloader Blog</div>{tm}</div>
</body></html>'''

out_dir = SITE / 'blog' / 'covers'
out_dir.mkdir(exist_ok=True)
tmp = SITE / '.cover-tmp.html'
tmp.write_text(page, encoding='utf-8')
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=str(SITE))
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1200, 'height': 630})
        pg.goto('http://127.0.0.1:%d/.cover-tmp.html' % srv.server_port)
        pg.evaluate('document.fonts.ready')
        pg.wait_for_timeout(300)
        if not pg.evaluate("document.fonts.check('800 76px \"Bricolage Grotesque\"')"):
            die('the site font did not load')
        pg.screenshot(path=str(out_dir / (slug + '.jpg')), type='jpeg', quality=88)
        b.close()
finally:
    srv.shutdown()
    tmp.unlink()
print('wrote blog/covers/%s.jpg' % slug)
