#!/usr/bin/env python3
"""Block the build on anything that would waste Google's crawl budget.

Written after the October 2026 traffic collapse. Impressions fell from ~1,105
a day to ~48 in one day and stayed there. Nothing was broken in any way the
existing validators could see: every page returned 200, every canonical was
correct, every sitemap parsed, no page was noindexed. What had happened was
invisible to a page-level check:

  Netlify Pretty URLs served every page at /slug AND /slug.html with no
  redirect between them, and the board linked to the extensionless copy. So
  Googlebot crawled the duplicates. Search Console, 2026-11-09: 920 URLs
  parked as "Alternate page with proper canonical tag" (validation FAILED)
  while 701 canonical pages sat in "Discovered, currently not indexed",
  never crawled once.

Three more crawl-level faults were found in the same audit, each also invisible
to a page-level check: the related-roles blocks pointed almost entirely at
retired (noindexed) pages, so internal link equity drained out of the indexable
set; the board's ItemList declared 1,131 of 1,428 jobs; and sitemap lastmod was
taken from datePosted, telling Google 458 pages had not changed since August on
the morning they were regenerated.

Every check here is site-level, about how the pages relate to each other, which
is the gap the page-level validators left. BLOCKING items abort the build.

  python3 automation/check-crawl-health.py
"""
import collections, datetime, glob, json, os, re, sys

TODAY = datetime.date.today().isoformat()
SITE = 'https://neonlabshub.com'
live = {j['slug'] for j in json.load(open('jobs.json'))['jobs']}
block, warn = [], []

# "JobPosting" as a substring also matches FAQ copy and the pay-report page, so
# every is-this-a-job-page test parses the JSON-LD and looks at @type.
_JOBCACHE = {}


def is_job_page(path):
    if path not in _JOBCACHE:
        ok = False
        if os.path.exists(path):
            body = open(path, encoding='utf-8').read()
            for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
                try:
                    o = json.loads(b)
                except Exception:
                    continue
                if isinstance(o, dict) and o.get('@type') == 'JobPosting':
                    ok = True
                    break
        _JOBCACHE[path] = ok
    return _JOBCACHE[path]


# ---------- 1. one crawlable URL per page
# An extensionless internal link points at a URL that only exists because of
# Pretty URLs. That is how the duplicate crawl surface got discovered.
EXT = re.compile(r'''href=["'](/[a-z0-9][a-z0-9-]{2,})["']''')
ext = collections.Counter()
for f in glob.glob('*.html') + glob.glob('blog/*.html'):
    for h in EXT.findall(open(f, encoding='utf-8').read()):
        if os.path.exists(h.lstrip('/') + '.html'):
            ext[f] += 1
if ext:
    block.append(f'{sum(ext.values())} extensionless internal links in {len(ext)} files '
                 f'(worst: {ext.most_common(1)[0][0]}). They point at Pretty-URL duplicates.')
cfg = open('netlify.toml', encoding='utf-8').read() if os.path.exists('netlify.toml') else ''
if 'pretty_urls = false' not in cfg:
    block.append('netlify.toml no longer disables pretty_urls: every page gets a duplicate URL again.')

# ---------- 2. internal links must land on indexable pages
# Links into retired pages drain link equity out of the set we want indexed.
dead_links = 0
pages_with_no_live_link = []
for s in live:
    t = open(s + '.html', encoding='utf-8').read()
    targets = set(re.findall(r'href="/([a-z0-9][a-z0-9-]*)\.html"', t)) - {s}
    job_targets = {x for x in targets if is_job_page(x + '.html')}
    dead_links += len(job_targets - live)
    if not (job_targets & live):
        pages_with_no_live_link.append(s)
if dead_links:
    warn.append(f'{dead_links} internal links point at retired job pages.')
if pages_with_no_live_link:
    block.append(f'{len(pages_with_no_live_link)} live pages link to no other live job '
                 f'(e.g. {pages_with_no_live_link[0]}): they are crawl dead ends.')

# ---------- 3. the four inventories must be the same set
jh = open('jobs.html', encoding='utf-8').read()
cards = set(re.findall(r'href="/([a-z0-9-]+)\.html">View Details', jh))
smj = set(re.findall(r'<loc>' + re.escape(SITE) + r'/([a-z0-9-]+)\.html</loc>',
                     open('sitemap-jobs.xml', encoding='utf-8').read()))
il = [o for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', jh, re.S)
      for o in [json.loads(b)] if isinstance(o, dict) and o.get('@type') == 'ItemList']
ils = {e['url'].rsplit('/', 1)[1][:-5] for e in il[0]['itemListElement']} if il else set()
for name, got in (('jobs.html cards', cards), ('sitemap-jobs.xml', smj), ('board ItemList', ils)):
    miss, extra = live - got, got - live
    # the board also carries hub cards, which are pages but not job postings
    extra = {x for x in extra if is_job_page(x + '.html')}
    if miss or extra:
        block.append(f'{name} disagrees with jobs.json: {len(miss)} missing, {len(extra)} extra.')

# ---------- 4. lastmod has to mean what Google thinks it means
# sitemap-blog.xml is deliberately excluded: its lastmod comes from each post's
# dateModified, and a build that only reruns the image/SEO passes touches the
# file without changing the content, so mtime there is the noisier signal.
for sm in ('sitemap.xml', 'sitemap-jobs.xml'):
    t = open(sm, encoding='utf-8').read()
    lied = 0
    for loc, lm in re.findall(r'<loc>' + re.escape(SITE) + r'/([^<]*)</loc><lastmod>([\d-]+)</lastmod>', t):
        f = loc or 'index.html'
        if os.path.exists(f):
            mt = datetime.date.fromtimestamp(os.path.getmtime(f)).isoformat()
            if lm < mt:
                lied += 1
    if lied:
        warn.append(f'{sm}: {lied} entries claim a lastmod older than the file itself.')

# ---------- 5. nothing live may be hidden, nothing retired may be exposed
hidden = [s for s in live if re.search(r'name="robots"[^>]*noindex',
                                       open(s + '.html', encoding='utf-8').read())]
if hidden:
    block.append(f'{len(hidden)} live job pages carry noindex (e.g. {hidden[0]}).')
exposed = []
for f in glob.glob('*.html'):
    s = f[:-5]
    if s in live:
        continue
    if is_job_page(f) and 'noindex' not in open(f, encoding='utf-8').read():
        exposed.append(s)
if exposed:
    block.append(f'{len(exposed)} retired job pages are still indexable (e.g. {exposed[0]}).')

print(f'  crawl health: {len(live)} live job pages')
print(f'  BLOCKING ({len(block)}):')
for b in block:
    print('    ' + b)
print(f'  WARNINGS ({len(warn)}):')
for w in warn:
    print('    ' + w)
sys.exit(1 if block else 0)
