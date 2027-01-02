#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Eastar Motors blog builder (idempotent).

Reads article sources from blog/content/*.json and regenerates:
  blog/<slug>.html      standalone article pages
  blog/index.html       article index
  index.html            "Latest Insights" section + nav/footer links
  sitemap.xml           homepage (with image extension) + every article
  feed.xml              RSS 2.0 feed
  llms.txt              Articles section
  llms-full.txt         article index section

Usage:
  python3 scripts/build_blog.py                 # rebuild everything
  python3 scripts/build_blog.py --next-topic    # print next unpublished topic as JSON
  python3 scripts/build_blog.py --check         # validate article sources only

Article source schema (blog/content/YYYY-MM-DD-<slug>.json):
{
  "date": "2026-12-13",
  "slug": "how-to-import-used-cars-from-china",
  "title": "...",
  "category": "Import Guide",
  "description": "...",
  "keywords": ["..."],
  "reading_time": "8 min",
  "intro": "<p>...</p>",
  "sections": [
    {"h2": "...", "paras": ["..."], "bullets": ["..."],
     "table": {"caption": "...", "head": ["A","B"], "rows": [["x","y"]]}}
  ],
  "takeaways": ["..."],
  "faq": [{"q": "...", "a": "..."}],
  "cta": "..."
}
"""
import argparse
import glob
import html
import json
import os
import re
import sys
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLOG = os.path.join(ROOT, 'blog')
CONTENT = os.path.join(BLOG, 'content')
BASE = 'https://used-car.cn'
ORG = BASE + '/#organization'

# Inline HTML allowed inside article body fields.
ALLOWED = re.compile(r'</?(?:p|strong|em|b|i|a|code|br|ul|ol|li|span)(?:\s[^>]*)?>', re.I)


def esc(t):
    return html.escape(str(t), quote=True)


def inline(t):
    """Keep a small whitelist of inline tags, escape everything else."""
    # Decode entities first so authored &ndash; / &amp; do not get double-escaped.
    s = html.unescape(str(t))
    parts = []
    last = 0
    for m in ALLOWED.finditer(s):
        parts.append(esc(s[last:m.start()]))
        parts.append(m.group(0))
        last = m.end()
    parts.append(esc(s[last:]))
    return ''.join(parts)


def load_articles():
    out = []
    for f in sorted(glob.glob(os.path.join(CONTENT, '*.json'))):
        with open(f, encoding='utf-8') as fh:
            a = json.load(fh)
        a['_file'] = f
        for k in ('date', 'slug', 'title', 'category', 'description', 'intro'):
            if not a.get(k):
                raise ValueError(f'{f}: missing required field {k}')
        if not re.fullmatch(r'[a-z0-9-]+', a['slug']):
            raise ValueError(f'{f}: slug must be lowercase letters, digits and hyphens')
        a.setdefault('keywords', [])
        a.setdefault('reading_time', '6 min')
        a.setdefault('sections', [])
        a.setdefault('takeaways', [])
        a.setdefault('faq', [])
        a.setdefault('cta', 'Need a quotation or the full catalog? Contact Eastar Motors for FOB/CIF pricing and model availability.')
        out.append(a)
    out.sort(key=lambda a: (a['date'], a['slug']), reverse=True)
    slugs = [a['slug'] for a in out]
    if len(slugs) != len(set(slugs)):
        raise ValueError('duplicate article slug')
    return out


def clip(text, limit):
    """Truncate on a word boundary so card excerpts never cut a word."""
    t = html.unescape(str(text))
    if len(t) <= limit:
        return t
    cut = t[:limit].rsplit(' ', 1)[0]
    return cut.rstrip(' ,;:') + '…'


def pretty_date(iso):
    d = datetime.strptime(iso, '%Y-%m-%d').date()
    return d.strftime('%B %d, %Y')


def word_count(a):
    txt = re.sub(r'<[^>]+>', ' ', a['intro'])
    for s in a['sections']:
        txt += ' ' + s.get('h2', '') + ' ' + ' '.join(s.get('paras', []))
        txt += ' ' + ' '.join(s.get('bullets', []))
        for row in s.get('table', {}).get('rows', []):
            txt += ' ' + ' '.join(row)
    txt += ' ' + ' '.join(a['takeaways'])
    txt += ' ' + ' '.join(f['q'] + ' ' + f['a'] for f in a['faq'])
    return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", txt))


# ---------------------------------------------------------------- CSS
PAGE_CSS = """
        :root {
            --primary: #e11d48; --primary-dark: #be123c; --primary-light: #fb7185;
            --dark: #0b1426; --dark-2: #111d33; --dark-3: #1a2942;
            --gray: #64748b; --gray-light: #e2e8f0; --white: #ffffff;
            --gold: #f59e0b; --green: #10b981; --blue: #3b82f6;
            --max-width: 1200px;
        }
        * { margin:0; padding:0; box-sizing:border-box; }
        html { scroll-behavior: smooth; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
               color: var(--dark); background: #fff; line-height: 1.7; -webkit-font-smoothing: antialiased; }
        a { color: var(--primary-dark); text-decoration: none; }
        a:hover { text-decoration: underline; }
        .container { max-width: var(--max-width); margin: 0 auto; padding: 0 24px; }
        header { position: sticky; top: 0; z-index: 100; background: rgba(11,20,38,0.97); backdrop-filter: blur(12px); }
        .nav-inner { display:flex; align-items:center; justify-content:space-between; height:70px; }
        .logo { display:flex; align-items:center; gap:12px; color:#fff; }
        .logo-icon { width:36px; height:36px; background:var(--primary); border-radius:9px; display:flex;
                     align-items:center; justify-content:center; font-weight:900; font-size:1.15rem; }
        .logo-text { font-size:1.2rem; font-weight:800; letter-spacing:0.3px; }
        .logo-text span { color:var(--primary-light); }
        nav ul { display:flex; gap:24px; list-style:none; align-items:center; }
        nav ul a { color:rgba(255,255,255,0.8); font-size:0.9rem; font-weight:500; }
        nav ul a:hover, nav ul a.active { color:#fff; text-decoration:none; }
        .nav-cta { background:var(--primary)!important; color:#fff!important; padding:9px 18px; border-radius:7px; font-weight:700!important; }
        .btn-primary { display:inline-flex; align-items:center; gap:8px; background:var(--primary); color:#fff;
                      padding:13px 26px; border-radius:8px; font-weight:700; font-size:0.94rem; }
        .btn-primary:hover { background:var(--primary-dark); color:#fff; text-decoration:none; transform:translateY(-2px); }
        .hero-band { background:linear-gradient(135deg,var(--dark) 0%,var(--dark-3) 100%); color:#fff; padding:52px 0 46px; }
        .hero-band h1 { font-size:2.5rem; line-height:1.25; font-weight:800; letter-spacing:-0.6px; max-width:900px; }
        .hero-band .lead { color:rgba(255,255,255,0.72); font-size:1.05rem; margin-top:16px; max-width:820px; }
        .crumbs { font-size:0.82rem; color:rgba(255,255,255,0.55); margin-bottom:20px; }
        .crumbs a { color:rgba(255,255,255,0.8); }
        .post-meta { display:flex; flex-wrap:wrap; gap:14px; align-items:center; margin-top:22px; font-size:0.84rem;
                     color:rgba(255,255,255,0.7); }
        .post-meta .cat { background:var(--primary); color:#fff; padding:4px 11px; border-radius:20px; font-weight:700; }
        .layout { display:grid; grid-template-columns:minmax(0,1fr) 280px; gap:56px; padding:56px 0 80px; align-items:start; }
        article { max-width:760px; }
        article h2 { font-size:1.65rem; font-weight:800; letter-spacing:-0.4px; margin:44px 0 14px;
                     padding-top:8px; border-top:1px solid #eef2f7; line-height:1.3; }
        article h2:first-of-type { border-top:none; margin-top:0; }
        article h3 { font-size:1.2rem; font-weight:700; margin:28px 0 10px; }
        article p { color:#334155; font-size:1.02rem; margin-bottom:16px; }
        article ul, article ol { margin:0 0 18px 22px; color:#334155; }
        article li { margin-bottom:8px; }
        article strong { color:var(--dark); }
        .intro { font-size:1.12rem!important; color:#475569!important; border-left:4px solid var(--primary);
                 padding:4px 0 4px 20px; margin-bottom:32px!important; }
        .toc { background:#f8fafc; border:1px solid #eef2f7; border-radius:12px; padding:20px 24px; margin:0 0 34px; }
        .toc strong { display:block; font-size:0.82rem; text-transform:uppercase; letter-spacing:1px;
                      color:var(--gray); margin-bottom:10px; }
        .toc ol { margin:0 0 0 18px; font-size:0.9rem; }
        .toc li { margin-bottom:5px; }
        .toc a { color:#334155; }
        .spec-table { width:100%; border-collapse:collapse; margin:18px 0 24px; font-size:0.9rem; }
        .spec-table caption { text-align:left; font-weight:700; color:var(--gray); font-size:0.82rem; padding-bottom:8px; }
        .spec-table th, .spec-table td { border-bottom:1px solid #eef2f7; padding:10px 12px; text-align:left; vertical-align:top; }
        .spec-table th { background:#f8fafc; color:var(--dark); font-weight:700; }
        .spec-table td { color:#475569; }
        .takeaways { background:linear-gradient(135deg,#fff1f2,#fff); border:1px solid #fecdd3;
                     border-radius:14px; padding:24px 26px; margin:38px 0; }
        .takeaways h2 { border:none; margin:0 0 12px; font-size:1.25rem; padding:0; }
        .takeaways ul { margin:0 0 0 20px; }
        .takeaways li { color:#334155; }
        .faq-list { margin:26px 0 20px; }
        .faq-item { border-bottom:1px solid #eef2f7; padding:14px 0; }
        .faq-item h3 { margin:0 0 6px; font-size:1.02rem; }
        .faq-item p { margin:0; font-size:0.94rem; color:var(--gray); }
        .cta-box { background:var(--dark); color:#fff; border-radius:16px; padding:32px; margin-top:46px; text-align:center; }
        .cta-box h2 { border:none; color:#fff; margin:0 0 10px; font-size:1.5rem; padding:0; }
        .cta-box p { color:rgba(255,255,255,0.72); margin-bottom:20px; }
        .cta-box .btn-primary { margin:0 6px; }
        aside { position:sticky; top:96px; }
        .side-box { background:#f8fafc; border:1px solid #eef2f7; border-radius:12px; padding:20px; margin-bottom:22px; }
        .side-box h4 { font-size:0.8rem; text-transform:uppercase; letter-spacing:1px; color:var(--gray); margin-bottom:12px; }
        .side-box ul { list-style:none; margin:0; }
        .side-box li { margin-bottom:12px; font-size:0.88rem; line-height:1.45; }
        .side-box a { color:var(--dark); font-weight:600; }
        .side-box a:hover { color:var(--primary); }
        .side-box .date { display:block; color:var(--gray); font-size:0.76rem; font-weight:400; }
        .side-facts { font-size:0.86rem; color:#475569; }
        .side-facts div { padding:7px 0; border-bottom:1px solid #eef2f7; }
        .side-facts div:last-child { border:none; }
        .related { background:#f8fafc; padding:56px 0; }
        .related h2 { text-align:center; font-size:1.8rem; font-weight:800; margin-bottom:26px; }
        .related-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:20px; }
        .related-card { background:#fff; border:1px solid #eef2f7; border-radius:12px; padding:20px; display:flex; flex-direction:column; }
        .related-card .cat { color:var(--primary); font-size:0.72rem; font-weight:800; text-transform:uppercase; letter-spacing:1px; }
        .related-card h3 { font-size:1rem; margin:8px 0; line-height:1.4; }
        .related-card h3 a { color:var(--dark); }
        .related-card p { color:var(--gray); font-size:0.84rem; flex:1; }
        footer { background:var(--dark); color:rgba(255,255,255,0.6); padding:36px 0; font-size:0.86rem; }
        footer a { color:rgba(255,255,255,0.8); }
        .footer-inner { display:flex; justify-content:space-between; flex-wrap:wrap; gap:14px; }
        /* Index page */
        .index-hero { background:linear-gradient(135deg,var(--dark) 0%,var(--dark-3) 100%); color:#fff; padding:64px 0 56px; }
        .index-hero h1 { font-size:2.6rem; font-weight:800; letter-spacing:-0.6px; }
        .index-hero p { color:rgba(255,255,255,0.7); font-size:1.08rem; margin-top:12px; max-width:700px; }
        .filter-bar { display:flex; flex-wrap:wrap; gap:8px; justify-content:center; margin:36px 0 8px; }
        .filter-btn { border:1px solid #e2e8f0; background:#fff; color:#475569; border-radius:20px;
                     padding:8px 16px; font-size:0.85rem; font-weight:600; cursor:pointer; font-family:inherit; }
        .filter-btn.active, .filter-btn:hover { background:var(--primary); border-color:var(--primary); color:#fff; }
        .post-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:24px; padding:36px 0 80px; }
        .post-card { border:1px solid #eef2f7; border-radius:14px; overflow:hidden; background:#fff;
                    display:flex; flex-direction:column; transition:all .25s; }
        .post-card:hover { transform:translateY(-5px); box-shadow:0 16px 40px rgba(11,20,38,0.1); text-decoration:none; }
        .post-card-top { background:linear-gradient(135deg,var(--dark),var(--dark-3)); color:#fff; padding:22px; min-height:112px; }
        .post-card-top .cat { color:var(--primary-light); font-size:0.7rem; font-weight:800; text-transform:uppercase; letter-spacing:1.2px; }
        .post-card-top h2 { font-size:1.12rem; line-height:1.4; margin-top:9px; font-weight:700; }
        .post-card-body { padding:20px; display:flex; flex-direction:column; flex:1; }
        .post-card-body p { color:var(--gray); font-size:0.88rem; line-height:1.55; flex:1; }
        .post-card-foot { display:flex; justify-content:space-between; color:#94a3b8; font-size:0.76rem; margin-top:16px; }
        /* Homepage blog strip */
        .blog-strip { padding:90px 0; background:#fff; }
        .blog-strip .section-title { text-align:center; margin-bottom:16px; }
        .blog-strip .section-title h2 { font-size:2.4rem; font-weight:800; letter-spacing:-0.5px; }
        .blog-strip .section-title p { color:var(--gray); font-size:1.1rem; margin-top:10px; }
        .blog-strip .section-tag { display:inline-block; background:rgba(225,29,72,0.1); color:var(--primary);
            font-size:0.75rem; font-weight:800; letter-spacing:2px; text-transform:uppercase; padding:7px 16px; border-radius:20px; margin-bottom:14px; }
        .blog-strip-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:22px; margin-top:40px; }
        .blog-strip-card { border:1px solid #eef2f7; border-radius:14px; padding:22px; display:flex; flex-direction:column; transition:all .25s; }
        .blog-strip-card:hover { transform:translateY(-5px); box-shadow:0 16px 40px rgba(11,20,38,0.1); border-color:transparent; }
        .blog-strip-card .cat { color:var(--primary); font-size:0.7rem; font-weight:800; text-transform:uppercase; letter-spacing:1.2px; }
        .blog-strip-card h3 { font-size:1.06rem; line-height:1.4; margin:10px 0; }
        .blog-strip-card h3 a { color:var(--dark); }
        .blog-strip-card h3 a:hover { color:var(--primary); }
        .blog-strip-card p { color:var(--gray); font-size:0.86rem; line-height:1.55; flex:1; }
        .blog-strip-card .meta { color:#94a3b8; font-size:0.76rem; margin-top:14px; }
        @media (max-width:1000px) {
            .layout { grid-template-columns:1fr; gap:0; } aside { position:static; display:none; }
            .post-grid, .related-grid, .blog-strip-grid { grid-template-columns:repeat(2,1fr); }
        }
        @media (max-width:640px) {
            nav ul { gap:14px; } nav ul li:not(.nav-cta-li) { display:none; }
            .hero-band h1, .index-hero h1 { font-size:1.9rem; }
            .post-grid, .related-grid, .blog-strip-grid { grid-template-columns:1fr; }
            .spec-table { font-size:0.82rem; }
        }
"""


def head_meta(a=None):
    """Shared head tags. For article pages pass the article dict."""
    if a:
        url = f'{BASE}/blog/{a["slug"]}.html'
        title = f'{a["title"]} | Eastar Motors'
        desc = a['description']
        og_title = a['title']
    else:
        url = f'{BASE}/blog/'
        title = 'Export Insights & Buying Guides | Eastar Motors Blog'
        desc = 'Practical guides on importing Chinese vehicles, construction machinery and electric trucks: FOB vs CIF, compliance, model comparisons and market regulations.'
        og_title = title
    return f'''    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{esc(title)}</title>
    <meta name="description" content="{esc(desc)}">
    {('<meta name="keywords" content="' + esc(', '.join(a['keywords'])) + '">') if a and a.get('keywords') else ''}
    <meta name="author" content="Eastar Motors">
    <meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">
    <link rel="canonical" href="{url}">
    <link rel="alternate" hreflang="x-default" href="{url}">
    <link rel="alternate" type="application/rss+xml" title="Eastar Motors Blog" href="{BASE}/feed.xml">
    <link rel="icon" type="image/x-icon" href="../assets/favicon.ico">
    <meta name="theme-color" content="#dc2626">
    <meta property="og:type" content="{'article' if a else 'website'}">
    <meta property="og:site_name" content="Eastar Motors">
    <meta property="og:locale" content="en_US">
    <meta property="og:title" content="{esc(og_title)}">
    <meta property="og:description" content="{esc(desc)}">
    <meta property="og:url" content="{url}">
    <meta property="og:image" content="{BASE}/assets/hero-port.jpg">
    <meta name="twitter:card" content="summary_large_image">
    <meta name="twitter:title" content="{esc(og_title)}">
    <meta name="twitter:description" content="{esc(desc)}">
    <meta name="twitter:image" content="{BASE}/assets/hero-port.jpg">
    {('<meta property="article:published_time" content="' + a['date'] + '">') if a else ''}
    <style>{PAGE_CSS}</style>'''


def shared_header(active=''):
    return f'''<header>
    <div class="container nav-inner">
        <a href="../index.html" class="logo"><span class="logo-icon">E</span><span class="logo-text">Eastar <span>Motors</span></span></a>
        <nav><ul>
            <li><a href="../index.html">Home</a></li>
            <li><a href="../index.html#models">Models</a></li>
            <li><a href="../index.html#machinery">Machinery</a></li>
            <li><a href="index.html" class="{'active' if active == 'blog' else ''}">Blog</a></li>
            <li><a href="../index.html#contact" class="nav-cta">Get a Quote</a></li>
        </ul></nav>
    </div>
</header>'''


def shared_footer():
    return f'''<footer>
    <div class="container footer-inner">
        <span>&copy; 2026 Eastar Motors. All rights reserved. | Hangzhou, Zhejiang, China</span>
        <span><a href="../index.html">Home</a> &middot; <a href="index.html">Blog</a> &middot;
        <a href="../llms.txt">AI-readable summary</a> &middot;
        <a href="https://wa.me/8613067890063">WhatsApp +86 130 6789 0063</a></span>
    </div>
</footer>'''


def jsonld_block(data):
    return '<script type="application/ld+json">\n' + json.dumps(data, ensure_ascii=False, indent=2) + '\n    </script>'


def article_jsonld(a):
    url = f'{BASE}/blog/{a["slug"]}.html'
    graph = [
        {'@type': 'BlogPosting', '@id': url + '#article',
         'headline': a['title'], 'description': a['description'],
         'datePublished': a['date'], 'dateModified': a['date'],
         'inLanguage': 'en', 'articleSection': a['category'],
         'keywords': ', '.join(a['keywords']), 'wordCount': word_count(a),
         'author': {'@type': 'Organization', '@id': ORG, 'name': 'Eastar Motors', 'url': BASE + '/'},
         'publisher': {'@id': ORG},
         'mainEntityOfPage': {'@type': 'WebPage', '@id': url},
         'image': {'@type': 'ImageObject', 'url': BASE + '/assets/hero-port.jpg'},
         'url': url},
        {'@type': 'BreadcrumbList', '@id': url + '#breadcrumb',
         'itemListElement': [
             {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': BASE + '/'},
             {'@type': 'ListItem', 'position': 2, 'name': 'Blog', 'item': BASE + '/blog/'},
             {'@type': 'ListItem', 'position': 3, 'name': a['title'], 'item': url}]},
    ]
    if a['faq']:
        graph.append({'@type': 'FAQPage', '@id': url + '#faq',
                      'mainEntity': [{'@type': 'Question', 'name': f['q'],
                                      'acceptedAnswer': {'@type': 'Answer', 'text': f['a']}} for f in a['faq']]})
    return {'@context': 'https://schema.org', '@graph': graph}


def render_article(a, articles):
    url = f'{BASE}/blog/{a["slug"]}.html'
    # TOC
    toc = ''
    if a['sections']:
        toc = '<div class="toc"><strong>On this page</strong><ol>' + ''.join(
            f'<li><a href="#s{i+1}">{esc(s["h2"])}</a></li>' for i, s in enumerate(a['sections'])) + '</ol></div>'
    # body
    body = ''
    for i, s in enumerate(a['sections']):
        body += f'        <h2 id="s{i+1}">{esc(s["h2"])}</h2>\n'
        for p in s.get('paras', []):
            body += f'        <p>{inline(p)}</p>\n'
        if s.get('table'):
            t = s['table']
            body += '        <table class="spec-table">\n'
            if t.get('caption'):
                body += f'          <caption>{esc(t["caption"])}</caption>\n'
            if t.get('head'):
                body += '          <thead><tr>' + ''.join(f'<th>{esc(x)}</th>' for x in t['head']) + '</tr></thead>\n'
            body += '          <tbody>' + ''.join(
                '<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in row) + '</tr>' for row in t.get('rows', [])) + '</tbody>\n'
            body += '        </table>\n'
        if s.get('bullets'):
            body += '        <ul>' + ''.join(f'<li>{inline(b)}</li>' for b in s['bullets']) + '</ul>\n'
    # takeaways
    if a['takeaways']:
        body += '        <div class="takeaways"><h2>Key Takeaways</h2><ul>' + ''.join(
            f'<li>{inline(t)}</li>' for t in a['takeaways']) + '</ul></div>\n'
    # faq
    faq_html = ''
    if a['faq']:
        faq_html = '<div class="faq-list">' + ''.join(
            f'<div class="faq-item"><h3>{esc(f["q"])}</h3><p>{inline(f["a"])}</p></div>' for f in a['faq']) + '</div>'
        body += f'        <h2 id="faq">Frequently Asked Questions</h2>\n        {faq_html}\n'
    # CTA
    body += f'''        <div class="cta-box">
            <h2>Ready to source from China?</h2>
            <p>{inline(a['cta'])}</p>
            <a href="../index.html#contact" class="btn-primary">Request a Quote &#8594;</a>
            <a href="https://wa.me/8613067890063" class="btn-primary" style="background:#25D366;">WhatsApp Us</a>
        </div>\n'''
    # sidebar: recent + facts
    recent = articles[:5]
    side = '''        <aside>
            <div class="side-box"><h4>Recent Articles</h4><ul>''' + ''.join(
        f'<li><a href="{x["slug"]}.html">{esc(x["title"])}</a><span class="date">{pretty_date(x["date"])}</span></li>'
        for x in recent) + '</ul></div>'
    side += '''            <div class="side-box"><h4>Eastar Motors at a Glance</h4><div class="side-facts">
                <div>40+ Chinese brands</div><div>1000+ vehicles ready to ship</div>
                <div>30+ countries served</div><div>FOB &amp; CIF, export license included</div>
                <div>15&ndash;20 working days lead time</div>
                <div>WhatsApp +86 130 6789 0063</div>
            </div></div>
            <div class="side-box"><h4>Explore the catalog</h4><ul>
                <li><a href="../index.html#models">Hot Selling Models</a></li>
                <li><a href="../index.html#body-types">Shop by Body Type</a></li>
                <li><a href="../index.html#machinery">Machinery &amp; Electric Trucks</a></li>
                <li><a href="../index.html#facts">Company Facts &amp; Glossary</a></li>
            </ul></div>
        </aside>\n'''
    # related
    related = [x for x in articles if x['slug'] != a['slug']][:3]
    rel = ''
    if related:
        rel = '''<section class="related"><div class="container"><h2>Continue Reading</h2><div class="related-grid">''' + ''.join(
            f'''<div class="related-card"><span class="cat">{esc(x['category'])}</span>
            <h3><a href="{x['slug']}.html">{esc(x['title'])}</a></h3>
            <p>{esc(clip(x['description'], 150))}</p>
            <span class="date" style="color:#94a3b8;font-size:0.76rem;">{pretty_date(x['date'])} &middot; {esc(x['reading_time'])} read</span></div>'''
            for x in related) + '</div></div></section>\n'
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
{head_meta(a)}
{jsonld_block(article_jsonld(a))}
</head>
<body>
{shared_header('blog')}
<div class="hero-band">
  <div class="container">
    <div class="crumbs"><a href="../index.html">Home</a> &rsaquo; <a href="index.html">Blog</a> &rsaquo; {esc(a['category'])}</div>
    <h1>{esc(a['title'])}</h1>
    <p class="lead">{esc(a['description'])}</p>
    <div class="post-meta"><span class="cat">{esc(a['category'])}</span>
      <span>Published {pretty_date(a['date'])}</span><span>&middot;</span>
      <span>{esc(a['reading_time'])} read</span><span>&middot;</span>
      <span>By Eastar Motors</span></div>
  </div>
</div>
<div class="container layout">
    <article>
        <p class="intro">{inline(a['intro'])}</p>
        {toc}
{body}    </article>
{side}</div>
{rel}{shared_footer()}
</body>
</html>
'''


def render_index(articles):
    cats = []
    for a in articles:
        if a['category'] not in cats:
            cats.append(a['category'])
    filters = '<button class="filter-btn active" data-cat="all">All</button>' + ''.join(
        f'<button class="filter-btn" data-cat="{esc(c)}">{esc(c)}</button>' for c in cats)
    cards = ''
    for a in articles:
        cards += f'''        <a class="post-card" href="{a['slug']}.html" data-cat="{esc(a['category'])}">
            <div class="post-card-top"><span class="cat">{esc(a['category'])}</span><h2>{esc(a['title'])}</h2></div>
            <div class="post-card-body"><p>{esc(a['description'])}</p>
              <div class="post-card-foot"><span>{pretty_date(a['date'])}</span><span>{esc(a['reading_time'])} read</span></div>
            </div>
        </a>\n'''
    ld = {'@context': 'https://schema.org', '@graph': [
        {'@type': 'Blog', '@id': BASE + '/blog/#blog', 'name': 'Eastar Motors Export Insights',
         'description': 'Guides on importing Chinese vehicles, construction machinery and electric trucks.',
         'url': BASE + '/blog/', 'inLanguage': 'en', 'publisher': {'@id': ORG},
         'blogPost': [{'@type': 'BlogPosting', 'headline': a['title'], 'url': f'{BASE}/blog/{a["slug"]}.html',
                       'datePublished': a['date']} for a in articles]},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': BASE + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': 'Blog', 'item': BASE + '/blog/'}]},
        {'@type': 'ItemList', 'name': 'Eastar Motors articles', 'numberOfItems': len(articles),
         'itemListElement': [{'@type': 'ListItem', 'position': i + 1, 'name': a['title'],
                              'url': f'{BASE}/blog/{a["slug"]}.html'} for i, a in enumerate(articles)]},
    ]}
    js = '''<script>
document.querySelectorAll('.filter-btn').forEach(function(btn){
  btn.addEventListener('click', function(){
    document.querySelectorAll('.filter-btn').forEach(function(b){b.classList.remove('active');});
    btn.classList.add('active');
    var c = btn.getAttribute('data-cat');
    document.querySelectorAll('.post-card').forEach(function(card){
      card.style.display = (c === 'all' || card.getAttribute('data-cat') === c) ? '' : 'none';
    });
  });
});
</script>'''
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
{head_meta()}
{jsonld_block(ld)}
</head>
<body>
{shared_header('blog')}
<div class="index-hero"><div class="container">
  <div class="crumbs"><a href="../index.html">Home</a> &rsaquo; Blog</div>
  <h1>Export Insights &amp; Buying Guides</h1>
  <p>Practical, fact-based guides on sourcing Chinese vehicles, construction machinery and electric heavy trucks &mdash; written for importers, dealers and fleet buyers.</p>
  <div style="margin-top:22px;color:rgba(255,255,255,0.7);font-size:0.9rem;">{len(articles)} articles &middot; Updated daily</div>
</div></div>
<div class="container">
  <div class="filter-bar">{filters}</div>
  <div class="post-grid">
{cards}  </div>
</div>
{shared_footer()}
{js}
</body>
</html>
'''


def render_home_strip(articles):
    cards = ''
    for a in articles[:3]:
        cards += f'''            <div class="blog-strip-card">
                <span class="cat">{esc(a['category'])}</span>
                <h3><a href="blog/{a['slug']}.html">{esc(a['title'])}</a></h3>
                <p>{esc(clip(a['description'], 155))}</p>
                <span class="meta">{pretty_date(a['date'])} &middot; {esc(a['reading_time'])} read</span>
            </div>\n'''
    return f'''<!-- BLOG:START -->
<!-- ========== Latest Insights ========== -->
<section class="blog-strip" id="insights" aria-label="Latest export insights from the Eastar Motors blog">
    <div class="container">
        <div class="section-title">
            <div class="section-tag">Export Insights</div>
            <h2>Latest from the Eastar Motors Blog</h2>
            <p>Import guides, model comparisons and market regulations &mdash; updated daily</p>
        </div>
        <div class="blog-strip-grid">
{cards}        </div>
        <div class="more-models" style="text-align:center;margin-top:36px;">
            <a href="blog/" class="btn-primary">Read All Articles &#8594;</a>
        </div>
    </div>
</section>
<!-- BLOG:END -->'''


def patch_homepage(articles):
    p = os.path.join(ROOT, 'index.html')
    s = open(p, encoding='utf-8').read()
    # stylesheet for the strip (only once)
    if '/* ========== Blog strip ========== */' not in s:
        css = '''        /* ========== Blog strip ========== */
        .blog-strip { padding:90px 0; background:#fff; }
        .blog-strip .section-tag { display:inline-block; background:rgba(225,29,72,0.1); color:var(--primary);
            font-size:0.75rem; font-weight:800; letter-spacing:2px; text-transform:uppercase; padding:7px 16px; border-radius:20px; margin-bottom:14px; }
        .blog-strip-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:22px; margin-top:40px; }
        .blog-strip-card { border:1px solid #eef2f7; border-radius:14px; padding:22px; display:flex; flex-direction:column; transition:all .25s; }
        .blog-strip-card:hover { transform:translateY(-5px); box-shadow:0 16px 40px rgba(11,20,38,0.1); border-color:transparent; }
        .blog-strip-card .cat { color:var(--primary); font-size:0.7rem; font-weight:800; text-transform:uppercase; letter-spacing:1.2px; }
        .blog-strip-card h3 { font-size:1.06rem; line-height:1.4; margin:10px 0; }
        .blog-strip-card h3 a { color:var(--dark); }
        .blog-strip-card h3 a:hover { color:var(--primary); }
        .blog-strip-card p { color:var(--gray); font-size:0.86rem; line-height:1.55; flex:1; }
        .blog-strip-card .meta { color:#94a3b8; font-size:0.76rem; margin-top:14px; }

'''
        assert '        /* ========== Responsive ========== */' in s
        s = s.replace('        /* ========== Responsive ========== */', css + '        /* ========== Responsive ========== */', 1)
        s = s.replace('            .footer-grid { grid-template-columns: 1fr 1fr; }',
                      '            .footer-grid { grid-template-columns: 1fr 1fr; }\n            .blog-strip-grid { grid-template-columns: repeat(2, 1fr); }', 1)
        s = s.replace('            .facts-grid, .spec-tables { grid-template-columns: 1fr; }',
                      '            .facts-grid, .spec-tables { grid-template-columns: 1fr; }\n            .blog-strip-grid { grid-template-columns: 1fr; }', 1)
    # nav link
    nav_anchor = '                <li><a href="#faq">FAQ</a></li>\n                <li><a href="#contact">Contact</a></li>'
    if 'href="blog/"' not in s:
        assert nav_anchor in s, 'nav anchor not found'
        s = s.replace(nav_anchor,
                       '                <li><a href="#faq">FAQ</a></li>\n                <li><a href="blog/">Blog</a></li>\n                <li><a href="#contact">Contact</a></li>', 1)
        foot_anchor = '                    <li><a href="#faq">FAQ</a></li>\n                    <li><a href="#contact">Contact</a></li>'
        assert foot_anchor in s, 'footer anchor not found'
        s = s.replace(foot_anchor,
                      '                    <li><a href="#faq">FAQ</a></li>\n                    <li><a href="blog/">Export Insights Blog</a></li>\n                    <li><a href="#contact">Contact</a></li>', 1)
    # fix duplicated aria-label left by earlier build
    s = s.replace(' id="facts" aria-label="Eastar Motors company facts and export glossary"', '', 1)
    # strip section (idempotent)
    block = render_home_strip(articles)
    if '<!-- BLOG:START -->' in s:
        s = re.sub(r'<!-- BLOG:START -->.*?<!-- BLOG:END -->', lambda m: block, s, flags=re.S)
    else:
        anchor = '<!-- ========== Contact ========== -->'
        assert anchor in s
        s = s.replace(anchor, block + '\n\n' + anchor, 1)
    # dateModified / lastmod freshness
    s = re.sub(r'"dateModified": "\d{4}-\d\d-\d\d"', '"dateModified": "' + date.today().isoformat() + '"', s)
    s = re.sub(r'<meta name="date" content="\d{4}-\d\d-\d\d">', '<meta name="date" content="' + date.today().isoformat() + '">', s)
    open(p, 'w', encoding='utf-8').write(s)
    return len(s)


def build_sitemap(articles):
    imgs = sorted(f for f in os.listdir(os.path.join(ROOT, 'images', 'machinery')) if f.endswith('.webp'))
    img_tags = ''.join(
        f'    <image:image>\n      <image:loc>{BASE}/images/machinery/{f}</image:loc>\n'
        f'      <image:title>{esc(os.path.splitext(f)[0].replace("-", " "))} — Eastar Motors product spec sheet</image:title>\n'
        f'    </image:image>\n' for f in imgs)
    urls = [f'''  <url>
    <loc>{BASE}/</loc>
    <lastmod>{date.today().isoformat()}</lastmod>
    <changefreq>daily</changefreq>
    <priority>1.0</priority>
{img_tags}  </url>
  <url>
    <loc>{BASE}/blog/</loc>
    <lastmod>{date.today().isoformat()}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.9</priority>
  </url>''']
    for a in articles:
        urls.append(f'''  <url>
    <loc>{BASE}/blog/{a['slug']}.html</loc>
    <lastmod>{a['date']}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.8</priority>
  </url>''')
    out = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
           '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
           + '\n'.join(urls) + '\n</urlset>\n')
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(out)
    return out.count('<loc>')


def build_feed(articles):
    items = ''
    for a in articles[:20]:
        url = f'{BASE}/blog/{a["slug"]}.html'
        pub = datetime.strptime(a['date'], '%Y-%m-%d').strftime('%a, %d %b %Y 08:00:00 +0800')
        items += f'''    <item>
      <title>{esc(a['title'])}</title>
      <link>{url}</link>
      <guid isPermaLink="true">{url}</guid>
      <pubDate>{pub}</pubDate>
      <category>{esc(a['category'])}</category>
      <description>{esc(a['description'])}</description>
    </item>\n'''
    out = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>Eastar Motors Blog — Export Insights &amp; Buying Guides</title>
    <link>{BASE}/blog/</link>
    <description>Daily guides on importing Chinese vehicles, construction machinery and electric heavy trucks.</description>
    <language>en</language>
    <lastBuildDate>{datetime.now().strftime('%a, %d %b %Y %H:%M:%S +0800')}</lastBuildDate>
    <atom:link href="{BASE}/feed.xml" rel="self" type="application/rss+xml"/>
{items}  </channel>
</rss>
'''
    open(os.path.join(ROOT, 'feed.xml'), 'w', encoding='utf-8').write(out)


def build_llms(articles):
    p = os.path.join(ROOT, 'llms.txt')
    s = open(p, encoding='utf-8').read()
    lines = '\n'.join(f'- [{a["title"]}]({BASE}/blog/{a["slug"]}.html): {a["description"]}'
                      for a in articles[:30])
    section = f'## Articles\n- [Blog index]({BASE}/blog/): {len(articles)} export guides, updated daily\n{lines}\n'
    if '## Articles' in s:
        s = re.sub(r'## Articles\n.*?(?=\n## )', section.rstrip() + '\n', s, flags=re.S)
    else:
        s = s.replace('\n## Machine-readable', '\n' + section + '\n## Machine-readable', 1)
    s = s.replace('- [Sitemap](https://used-car.cn/sitemap.xml)',
                  '- [Sitemap](https://used-car.cn/sitemap.xml)\n- [RSS feed](https://used-car.cn/feed.xml)', 1) if 'RSS feed' not in s else s
    open(p, 'w', encoding='utf-8').write(s)

    p2 = os.path.join(ROOT, 'llms-full.txt')
    t = open(p2, encoding='utf-8').read()
    idx = '\n'.join(f'- {a["title"]} ({a["date"]}, {a["category"]}): {BASE}/blog/{a["slug"]}.html'
                    for a in articles[:40])
    art = f'\n## 8. Published articles\nEastar Motors publishes a daily export guide. Full article index: {BASE}/blog/\n{idx}\n'
    if '## 8. Published articles' in t:
        t = re.sub(r'\n## 8\. Published articles\n.*?(?=\n\*Specification data)', art + '\n', t, flags=re.S)
    else:
        t = t.replace('\n*Specification data above', art + '\n*Specification data above', 1)
    open(p2, 'w', encoding='utf-8').write(t)


def next_topic(articles):
    p = os.path.join(BLOG, 'topics.json')
    topics = json.load(open(p, encoding='utf-8'))
    used = {a['slug'] for a in articles}
    for t in topics:
        if t['slug'] not in used:
            print(json.dumps(t, ensure_ascii=False, indent=2))
            return 0
    print('NO_UNPUBLISHED_TOPIC', file=sys.stderr)
    return 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--next-topic', action='store_true')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    articles = load_articles()
    if args.next_topic:
        return next_topic(articles)
    if args.check:
        print(f'OK: {len(articles)} articles, slugs unique, required fields present')
        return 0
    for a in articles:
        open(os.path.join(BLOG, a['slug'] + '.html'), 'w', encoding='utf-8').write(render_article(a, articles))
    open(os.path.join(BLOG, 'index.html'), 'w', encoding='utf-8').write(render_index(articles))
    home_len = patch_homepage(articles)
    n_urls = build_sitemap(articles)
    build_feed(articles)
    build_llms(articles)
    print(f'Built {len(articles)} article pages + blog/index.html')
    print(f'Homepage patched ({home_len} chars), sitemap {n_urls} urls, feed.xml, llms.txt, llms-full.txt updated')
    for a in articles[:5]:
        print(f'  {a["date"]}  {a["slug"]}  ({word_count(a)} words)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
