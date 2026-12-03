#!/usr/bin/env python3
"""
Build sitemap-jobs.xml: ONLY live, indexable JobPosting pages.
A dedicated jobs sitemap gives clean per-job-page indexing stats in Search Console,
separate from blog/hub/tool pages.
Run:  python3 automation/build-jobs-sitemap.py
"""
import os, re, json, glob, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
today = datetime.date.today().isoformat()
urls = []
for f in sorted(glob.glob('*.html')):
    h = open(f, encoding='utf-8', errors='ignore').read()
    if 'JobPosting' not in h or 'noindex' in h or f == 'job-template.html':
        continue
    jp = None
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try: d = json.loads(m.group(1))
        except Exception: continue
        if isinstance(d, dict) and d.get('@type') == 'JobPosting':
            jp = d; break
    if not jp:
        continue
    cm = re.search(r'<link[^>]*rel="canonical"[^>]*>', h)
    canon = re.search(r'href="([^"]+)"', cm.group(0)).group(1) if cm else ''
    if not canon.endswith('/' + f):      # duplicates canonical elsewhere, keep them out
        continue
    # lastmod means "when this page last changed", not "when the job was
    # posted". Using datePosted told Google 458 pages had not changed since
    # August when they had been regenerated that morning, which is exactly the
    # signal that stops a recrawl. The file's own mtime is the honest answer.
    lastmod = min(datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat(), today)
    urls.append((f'https://neonlabshub.com/{f}', lastmod))
out = ['<?xml version="1.0" encoding="UTF-8"?>',
       '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for u, lm in urls:
    out.append(f'<url><loc>{u}</loc><lastmod>{lm}</lastmod>'
               f'<changefreq>daily</changefreq><priority>0.8</priority></url>')
out.append('</urlset>')
open('sitemap-jobs.xml', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print(f"Wrote sitemap-jobs.xml with {len(urls)} job pages.")
