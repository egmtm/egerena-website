#!/usr/bin/env python3
"""Builds the blog (/blog/) from the posts in tools/blog/posts/.
Usage:
    python3 tools/blog/build.py              build for the site (every post needs its date)
    python3 tools/blog/build.py --preview    a local look: a post dated "TBD" shows "Launch day" (never commit this)
Each post is one file, tools/blog/posts/<slug>.html: a JSON header in an HTML comment (slug, title, description,
date as YYYY-MM-DD, or "TBD" until the launch day, an optional "time" as HH:MM at UTC-05:00 (07:00 when left out,
which is noon UTC; it orders posts of the same day and dates the feed), and an optional short "cover" text for the cover on the list page,
the title when left out), then the post body as plain HTML. Writes:
    blog/index.html      the list of posts, newest first
    blog/<slug>.html     one page per post
    blog/feed.xml        the RSS feed (RSS 2.0), the same posts
A post's share picture is blog/covers/<slug>.jpg when it exists (drawn by tools/blog/cover.py); otherwise the app icon.
The site header and footer are copied from apps/egm-videos.html, so they stay the same as on the other pages.
The blog is English only: no language menu, no hreflang, and i18n/build.py does not build it.
blog/blog.css is written by hand. Run this after editing a post or the Videos page header or footer, then commit
the result. A second run changes nothing. This folder (tools/) is not deployed.
"""
import hashlib
import html
import json
import pathlib
import re
import sys
from datetime import date
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
SITE = HERE.parent.parent
OUT = SITE / 'blog'
SITE_URL = 'https://egerena.com'
PREVIEW = '--preview' in sys.argv[1:]
BLOG_TITLE = 'EGM Downloader Blog'
BLOG_DESC = 'Behind the scenes of EGM Downloader, the free and open source media downloader for Windows, macOS and Linux.'
TM = {'Electron': 'Electron is a trademark of the OpenJS Foundation.',
      'Tauri': 'TAURI is a trademark of The Tauri Programme within the Commons Conservancy. '
               '<a href="https://tauri.app/" target="_blank" rel="noopener noreferrer">https://tauri.app/</a>'}


def die(msg):
    sys.exit('blog/build.py: ' + msg)


def read(p):
    return p.read_text(encoding='utf-8')


def cut(src, start_pat, end_pat, what):
    m = re.search(start_pat + '.*?' + end_pat, src, re.S)
    if not m:
        die('could not find ' + what)
    return m.group(0)


def esc(s):
    # Text and double quoted attributes; apostrophes stay as they are
    return html.escape(s, quote=False).replace('"', '&quot;')


def ver(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()[:10]


# ---------------------------------------------------------------- illustrations
# A line <!--art:name--> in a post is replaced by tools/blog/art/<name>.svg, inline and decorative (hidden from
# screen readers, no motion). The drawings hold plain shapes only; their colors come from blog.css, so they follow
# the site's light, dark and themes. Nothing new is served: no image files, no other hosts.
ART_TAGS = {'svg', 'path', 'circle', 'rect'}
ART_ATTRS = {'viewBox', 'width', 'height', 'focusable', 'class', 'd', 'cx', 'cy', 'r', 'x', 'y', 'rx', 'stroke-dasharray'}


def art(name, fname):
    p = HERE / 'art' / (name + '.svg')
    if not p.is_file():
        die('%s: no illustration tools/blog/art/%s.svg' % (fname, name))
    s = read(p).strip()
    if not (s.startswith('<svg ') and s.endswith('</svg>')) or re.sub(r'<[^>]*>', '', s).strip():
        die('art/%s.svg: one <svg> of shapes, with no text' % name)
    for tag, attrs in re.findall(r'<(/?[a-zA-Z]+)([^>]*)>', s):
        if tag.lstrip('/') not in ART_TAGS:
            die('art/%s.svg: <%s> is not allowed (only %s)' % (name, tag.lstrip('/'), ', '.join(sorted(ART_TAGS))))
        if re.sub(r'\s*([a-zA-Z-]+)="[^"<>]*"|\s*/$', '', attrs).strip():
            die('art/%s.svg: unexpected markup in <%s>' % (name, tag))
        for a in re.findall(r'([a-zA-Z-]+)="', attrs):
            if a not in ART_ATTRS:
                die('art/%s.svg: the attribute %s is not allowed' % (name, a))
    return '<div class="bart" aria-hidden="true">%s</div>' % s


# ---------------------------------------------------------------- posts
TZ = timezone(timedelta(hours=-5))  # post times are written at UTC-05:00
posts = []
for f in sorted((HERE / 'posts').glob('*.html')):
    m = re.match(r'<!--(\{.*?\})-->\n', read(f), re.S)
    if not m:
        die('%s has no JSON header' % f.name)
    meta = json.loads(m.group(1))
    for k in ('slug', 'title', 'description', 'date'):
        if not isinstance(meta.get(k), str) or not meta[k].strip():
            die('%s: "%s" is missing' % (f.name, k))
    if meta['slug'] + '.html' != f.name or not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', meta['slug']):
        die('%s: the slug must be the file name, in lower case letters, digits and single hyphens' % f.name)
    if meta['date'] == 'TBD':
        if not PREVIEW:
            die('%s: the date is still TBD; set it on the launch day (or build with --preview for a local look)' % f.name)
        meta['when'], meta['d'] = 'Launch day', None
    else:
        d = date.fromisoformat(meta['date'])
        t = meta.get('time', '07:00')
        if not isinstance(t, str) or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', t):
            die('%s: "time" must be HH:MM (24 hours, UTC-05:00)' % f.name)
        meta['when'] = '%s %d, %d' % (d.strftime('%b'), d.day, d.year)
        meta['d'] = datetime(d.year, d.month, d.day, int(t[:2]), int(t[3:]), tzinfo=TZ)
    if 'cover' in meta and (not isinstance(meta['cover'], str) or not meta['cover'].strip()):
        die('%s: "cover" must be a short text when it is given' % f.name)
    meta['body'] = read(f)[m.end():].strip('\n')
    if re.search(r'<script|<iframe|<img|<video|<audio|<embed|<object|<form|style=|on\w+=', meta['body'], re.I):
        die('%s: a post holds text, links and tables only (no scripts, frames, media, forms or inline styles)' % f.name)
    for u in re.findall(r'href="([^"]+)"', meta['body']):
        if u.startswith('#'):  # a link to a place in the same post, such as a numbered source
            if not re.fullmatch(r'#[a-z0-9]+(-[a-z0-9]+)*', u) or ('id="%s"' % u[1:]) not in meta['body']:
                die('%s: %s points to no id in this post' % (f.name, u))
        elif not u.startswith(('https://', '/')):
            die('%s: links must be https:// or start with /: %s' % (f.name, u))
    meta['body'] = re.sub(r'^<!--art:([a-z0-9-]+)-->$', lambda a: art(a.group(1), f.name), meta['body'], flags=re.M)
    if '<!--art' in meta['body']:
        die('%s: an illustration marker must be a line of its own: <!--art:name-->' % f.name)
    posts.append(meta)
if not posts:
    die('no posts in tools/blog/posts/')
posts.sort(key=lambda p: (p['d'] is None, p['d'].timestamp() if p['d'] else 0, p['slug']), reverse=True)  # newest first, undated drafts on top

# ---------------------------------------------------------------- site chrome (the same header and footer as the Videos page)
vid = read(SITE / 'apps' / 'egm-videos.html')
SPRITE = cut(vid, r'<svg class="sr"', r'</defs></svg>', 'the logo sprite on the Videos page')
SKIP = cut(vid, r'<a class="skip"', r'</a>', 'the skip link on the Videos page')
HDR = cut(vid, r'<header class="wrap hdr">', r'</header>', 'the header on the Videos page')
FTR = cut(vid, r'<footer class="wrap foot">', r'</footer>', 'the footer on the Videos page')
TOP = cut(vid, r'<button type="button" id="egm-top"', r'</script>', 'the back to top button on the Videos page')


def site_paths(h):
    # The Videos page sits in /apps/; the blog is in /blog/
    h = re.sub(r'href="(egm-[\w-]+\.html[^"]*)"', r'href="/apps/\1"', h)
    return re.sub(r'src="(egm-[\w-]+\.js[^"]*)"', r'src="/apps/\1"', h)


HDR = site_paths(HDR).replace(' aria-current="page"', '')
# English only: no language menu (it would lead to pages that are not translated)
HDR, n_lang = re.subn(r'\s*<details class="lsel" id="langSel">.*?</details>', '', HDR, flags=re.S)
if n_lang != 1:
    die('could not take the language menu out of the header')
# The New label points to the blog from the other pages; the blog itself leaves it out
HDR = re.sub(r' <span class="newtag">[^<]*</span>', '', HDR)
HDR, n_cur = re.subn(r'<a class="navl" href="/blog/">', '<a class="navl" href="/blog/" aria-current="page">', HDR)
if n_cur != 1:
    die('could not find the Blog link in the Videos header')
FTR = site_paths(FTR)
# The footer leaves out this page's own link (as the Videos and Themes pages do) and links the Videos page instead
FTR, n_self = re.subn(r'\s*<a class="navl" href="/blog/">Blog(?: <span class="newtag">[^<]*</span>)?</a>', '', FTR)
if n_self != 1:
    die('could not find the Blog link in the Videos footer')
FTR, n_v = re.subn(r'(<nav class="foot-nav" aria-label="Elsewhere">)',
                   r'\1\n            <a class="navl" href="/apps/egm-videos.html">Videos</a>', FTR)
if n_v != 1:
    die('could not add the Videos link to the footer')
TOP = site_paths(TOP)
V_SITE_CSS = re.search(r'egm-downloader\.css\?v=(\w+)', vid).group(1)
V_SITE_JS = re.search(r'egm-downloader\.js\?v=(\w+)', vid).group(1)
V_BLOG_CSS = ver(OUT / 'blog.css')


def page(path, title, desc, og_type, body, cover=None):
    url = SITE_URL + path
    e = esc
    if cover:
        share = (f'<meta property="og:image" content="{SITE_URL}/blog/covers/{cover}.jpg?v={ver(OUT / "covers" / (cover + ".jpg"))}">\n'
                 '    <meta property="og:image:width" content="1200">\n'
                 '    <meta property="og:image:height" content="630">\n'
                 f'    <meta property="og:image:alt" content="{e(title)}">\n'
                 '    <meta name="twitter:card" content="summary_large_image">')
    else:
        share = ('<meta property="og:image" content="https://egerena.com/apps/egm-icon-512.png">\n'
                 '    <meta name="twitter:card" content="summary">')
    return f'''<!DOCTYPE html>
<html lang="en" data-mode="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{e(title)}</title>
    <meta name="description" content="{e(desc)}">
    <meta name="author" content="egerena.com">
    <link rel="canonical" href="{url}">
    <meta property="og:type" content="{og_type}">
    <meta property="og:title" content="{e(title)}">
    <meta property="og:description" content="{e(desc)}">
    <meta property="og:url" content="{url}">
    {share}
    <meta name="twitter:site" content="@EGMDownloader">
    <meta name="theme-color" content="#0d1117">
    <link rel="icon" type="image/png" sizes="16x16" href="/apps/egm-icon-16.png">
    <link rel="icon" type="image/png" sizes="32x32" href="/apps/egm-icon-32.png">
    <link rel="icon" type="image/png" sizes="192x192" href="/apps/egm-icon-192.png">
    <link rel="apple-touch-icon" href="/apps/egm-icon-180.png">
    <link rel="stylesheet" href="/fonts/fonts.css?v=1">
    <link rel="stylesheet" href="/apps/egm-downloader.css?v={V_SITE_CSS}">
    <link rel="stylesheet" href="/blog/blog.css?v={V_BLOG_CSS}">
    <link rel="alternate" type="application/rss+xml" title="{BLOG_TITLE}" href="/blog/feed.xml">
    <script src="/apps/egm-downloader.js?v={V_SITE_JS}"></script>
</head>
<body>
{SKIP}
{SPRITE}
<div class="page" id="top">

{HDR}

<main id="main">
{body}
</main>

{FTR}

</div>
{TOP}
</body>
</html>
'''


def when(p):
    if p['d'] is None:
        return p['when']
    return '<time datetime="%s">%s</time>' % (p['date'], p['when'])


# ---------------------------------------------------------------- a video on top of the list page
# Shown above the posts while it is set; set VIDEO = None to remove it. The files live in /apps/media/ with the
# Videos page's (uploaded there, not in this repo). Nothing loads until the reader presses play (preload none).
VIDEO = {
    'title': 'The blog',
    'date': '2026-12-11',
    'length': '0:38',
    'stem': '/apps/media/egm_downloader_blog_16x9_music',
    'description': 'A look behind the scenes of the blog: two signatures on every update, a nod to Tauri, '
                   'and more posts on the way.',
}


def video_block(v):
    if not v:
        return ''
    d = date.fromisoformat(v['date'])
    return f'''
<section class="wrap bvsec" aria-labelledby="bvideo-t">
    <article class="bvid">
        <video controls preload="none" playsinline poster="{v['stem']}.jpg" aria-labelledby="bvideo-t"><source src="{v['stem']}.mp4" type="video/mp4"></video>
        <div class="btext">
            <p class="bline mono"><time datetime="{v['date']}">{d.strftime('%b')} {d.day}, {d.year}</time> &middot; {esc(v['length'])}</p>
            <h2 id="bvideo-t">{esc(v['title'])}</h2>
            <p class="bdesc">{esc(v['description'])}</p>
        </div>
    </article>
</section>
'''


# ---------------------------------------------------------------- the list page
# Each card has a cover drawn from the site's own logo and colors (no image file); it repeats the card's link,
# so it is left out of the tab order and hidden from screen readers
cards = '\n'.join(f'''        <article class="bcard">
            <a class="bcover" href="/blog/{p['slug']}.html" tabindex="-1" aria-hidden="true"><svg class="logo" focusable="false"><use href="#halo"/></svg><span>{esc(p.get('cover', p['title']))}</span></a>
            <div class="btext">
                <p class="bline mono">{when(p)}</p>
                <h2><a href="/blog/{p['slug']}.html">{esc(p['title'])}</a></h2>
                <p class="bdesc">{esc(p['description'])}</p>
            </div>
        </article>''' for p in posts)
index_body = f'''
<section class="wrap bhero">
    <h1>Blog</h1>
    <p class="lead">Behind the scenes of EGM Downloader: what we try, what we measure, and why we decide what we decide.</p>
    <p class="bline"><a href="/blog/feed.xml">RSS feed</a></p>
</section>
{video_block(VIDEO)}
<section class="wrap sec" aria-label="Posts">
    <div class="blist">
{cards}
    </div>
</section>
'''
written = {'index.html': page('/blog/', BLOG_TITLE, BLOG_DESC, 'website', index_body)}

# ---------------------------------------------------------------- one page per post
for p in posts:
    body = re.sub(r'^', '    ', p['body'], flags=re.M).replace('\n    \n', '\n\n')
    names = [k for k in TM if re.search(r'\b%s\b' % k, p['title'] + p['body'])]  # only the marks the post names
    tm = '\n    <p class="tm">%s</p>' % ' '.join(TM[k] for k in names) if names else ''
    post_body = f'''
<article class="wrap sec post">
    <a class="back" href="/blog/">All posts</a>
    <p class="bline mono">{when(p)}</p>
    <h1>{esc(p['title'])}</h1>
{body}{tm}
</article>
'''
    cover = p['slug'] if (OUT / 'covers' / (p['slug'] + '.jpg')).exists() else None
    written[p['slug'] + '.html'] = page('/blog/%s.html' % p['slug'], p['title'], p['description'], 'article', post_body, cover)

# ---------------------------------------------------------------- the RSS feed (static; each post's date and time at UTC-05:00)
def rfc822(d):
    return format_datetime(d)


dated = [p for p in posts if p['d'] is not None]
items = '\n'.join(f'''    <item>
      <title>{esc(p['title'])}</title>
      <link>{SITE_URL}/blog/{p['slug']}.html</link>
      <guid isPermaLink="true">{SITE_URL}/blog/{p['slug']}.html</guid>
      <pubDate>{rfc822(p['d'])}</pubDate>
      <description>{esc(p['description'])}</description>
    </item>''' for p in dated)
newest = ('\n    <lastBuildDate>%s</lastBuildDate>' % rfc822(dated[0]['d'])) if dated else ''
written['feed.xml'] = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{BLOG_TITLE}</title>
    <link>{SITE_URL}/blog/</link>
    <atom:link href="{SITE_URL}/blog/feed.xml" rel="self" type="application/rss+xml"/>
    <description>{esc(BLOG_DESC)}</description>
    <language>en</language>{newest}
{items}
  </channel>
</rss>
'''

for name, text in written.items():
    (OUT / name).write_text(text, encoding='utf-8')
    print('wrote blog/%s (%d bytes)' % (name, (OUT / name).stat().st_size))
