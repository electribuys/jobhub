#!/usr/bin/env python3
"""Deep, source-aware verification of every live job page. Read-only.

  python3 automation/verify-jobs-deep.py <feed_dir> [--show N]

Each check reports a count and examples. <feed_dir> holds the raw platform
pulls; where a page's job is present there, pay / link / countries are
compared to the PLATFORM's value, not just checked for internal agreement.
"""
import json, os, re, sys, html, datetime
from collections import defaultdict
sys.path.insert(0, 'automation')
import jobgen as G

FEED = sys.argv[1]
SHOW = int(sys.argv[sys.argv.index('--show') + 1]) if '--show' in sys.argv else 4
TODAY = datetime.date.today().isoformat()
SITE = 'https://neonlabshub.com'
RC = {'micro1': 'fc150b31-aed4-4375-bffb-abecf1ea61ae', 'mercor': '2319eeb3-5d4a-43c2-982c-db270278f3b9'}

fail = defaultdict(list)
def bad(check, slug, detail=''):
    fail[check].append(f'{slug}: {detail}'[:220])

def L(n): return json.load(open(os.path.join(FEED, n)))
m1 = {j['job_id']: j for j in L('micro1.json')['jobs']}
mer = {x['listingId']: x for x in L('mercor.json')}
tu = {str(j['id']): j for j in L('turing.json')['jobs']}
tlink = L('turing_reflinks.json')
first = next(iter(m1), None)      # micro1 pull is optional (may be signed out)
G.M58 = None

def norm(s): return re.sub(r'[^a-z0-9]', '', html.unescape(s or '').lower())

AMT = r'\$([\d,]+(?:\.\d+)?)'
def parse_pay(s):
    """'$50 to $90/hr' | '$50-$90/hr' | '$30/hr' | '$5 per task' -> (lo, hi, unit)."""
    if not s: return None
    s = html.unescape(s)
    K = r'([KkMm])?'
    m = re.search(AMT + K + r'(?:\s*(?:to|-)\s*' + AMT + K + r')?\s*(/hr|/hour|/yr|/year|/mo|/month| per task| one-time)?', s)
    if not m: return None
    mult = lambda x: {'k': 1e3, 'm': 1e6}.get((x or '').lower(), 1)
    lo = float(m.group(1).replace(',', '')) * mult(m.group(2))
    hi = float((m.group(3) or m.group(1)).replace(',', '')) * mult(m.group(4) if m.group(3) else m.group(2))
    u = (m.group(5) or '').strip()
    unit = {'/hr': 'HOUR', '/hour': 'HOUR', '/yr': 'YEAR', '/year': 'YEAR', '/mo': 'MONTH', '/month': 'MONTH',
            'per task': 'TASK', 'one-time': 'ONETIME'}.get(u, '?')
    return (lo, hi, unit)

def src_pay(plat, jid):
    if plat == 'micro1' and jid in m1:
        j = m1[jid]; h, y = j.get('ideal_hourly_rate') or {}, j.get('ideal_yearly_compensation') or {}
        if h.get('min') or h.get('max'): p = G.pay_model(h.get('min'), h.get('max'), 'HOUR')
        elif y.get('min') or y.get('max'): p = G.pay_model(y.get('min'), y.get('max'), 'YEAR')
        elif j.get('ideal_monthly_salary_min'): p = G.pay_model(j['ideal_monthly_salary_min'], j.get('ideal_monthly_salary_max'), 'MONTH')
        else: return 'NONE'
        return (p['lo'], p['hi'], p['unit'])
    if plat == 'mercor' and jid in mer:
        x = mer[jid]; u = {'hourly': 'HOUR', 'per-task': 'TASK', 'one-time': 'ONETIME'}.get((x.get('payRateFrequency') or '').lower())
        p = G.pay_model(x.get('rateMin'), x.get('rateMax'), u) if u else None
        return (p['lo'], p['hi'], p['unit']) if p else 'NONE'
    return None

jobs = json.load(open('jobs.json'))['jobs']
jh = open('jobs.html', encoding='utf-8').read()
sm = open('sitemap.xml', encoding='utf-8').read() + open('sitemap-jobs.xml', encoding='utf-8').read()
closed = set(re.findall(r"'([^']+)'", re.search(r'var closedSlugs\s*=\s*\[(.*?)\]', jh, re.S).group(1)))
cards = defaultdict(int)
for mm in re.finditer(r'<a class="btn btn-job" href="/([^"]+)\.html">View Details</a>', jh):
    cards[mm.group(1)] += 1
ids_seen = defaultdict(list)

for J in jobs:
    slug = J['slug']; f = slug + '.html'; url = f'{SITE}/{f}'
    t = open(f, encoding='utf-8').read()
    blocks = {}
    for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try: d = json.loads(b)
        except Exception as e: bad('schema: JSON-LD does not parse', slug, str(e)[:60]); continue
        for x in (d if isinstance(d, list) else [d]):
            if isinstance(x, dict): blocks[x.get('@type')] = x
    jp = blocks.get('JobPosting')
    if not jp: bad('schema: no JobPosting', slug); continue
    ident = str((jp.get('identifier') or {}).get('value', ''))
    org = (jp.get('hiringOrganization') or {}).get('name', '')
    apply = [html.unescape(a) for a in re.findall(r'<a class="btn btn-apply"[^>]*?href="([^"]+)"', t)]
    plat = 'micro1' if any('micro1.ai' in a for a in apply) else 'turing' if any('turing.com' in a for a in apply) \
        else 'mercor' if any('mercor.com' in a for a in apply) else 'other'
    h1m = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
    h1 = html.unescape(re.sub(r'<[^>]+>', '', h1m.group(1))).strip() if h1m else ''

    # ---------- SEO / structure
    if not re.search(r'<link rel="canonical" href="%s"' % re.escape(url), t): bad('seo: canonical is not self', slug)
    ogu = re.search(r'property="og:url" content="([^"]+)"', t)
    if ogu and ogu.group(1) != url: bad('seo: og:url is not self', slug, ogu.group(1))
    md = re.search(r'<meta name="description" content="([^"]*)"', t)
    if not md or not 50 <= len(html.unescape(md.group(1))) <= 170: bad('seo: meta description missing/odd length', slug, str(len(md.group(1)) if md else 0))
    if re.search(r'name="robots" content="[^"]*noindex', t): bad('seo: live page is noindex', slug)
    ttl = html.unescape(re.search(r'<title>(.*?)</title>', t, re.S).group(1)) if '<title>' in t else ''
    role = norm(re.split(r'\s+[-|:]\s+|\s*\|', ttl)[0])
    tw = set(re.findall(r'[a-z0-9]+', re.split(r'\s+-\s+(?:\$|Remote|[A-Z][a-z]+ \|)|\s*\|', ttl)[0].lower()))
    hw = set(re.findall(r'[a-z0-9]+', (h1 + ' ' + slug.replace('-', ' ')).lower()))
    if not role or (not norm(h1).startswith(role[:max(8, len(role) - 3)]) and len(tw - hw) > 1):
        bad('seo: <title> names a different role', slug, ttl[:70])
    if '$' in ttl: places_title = parse_pay(ttl)
    else: places_title = None
    bc = blocks.get('BreadcrumbList')
    if not bc: bad('schema: no BreadcrumbList', slug)
    else:
        last = bc['itemListElement'][-1]
        if last.get('item') != url: bad('schema: breadcrumb points at another page', slug, last.get('item'))
    for k in ('title', 'description', 'datePosted', 'validThrough', 'hiringOrganization') + (() if jp.get('jobLocation') else ('jobLocationType',)):
        if not jp.get(k): bad(f'schema: JobPosting.{k} missing', slug)
    if jp.get('validThrough', '9') < TODAY: bad('schema: validThrough in the past', slug, jp.get('validThrough'))
    if jp.get('jobLocationType') == 'TELECOMMUTE' and not jp.get('applicantLocationRequirements'): bad('schema: TELECOMMUTE without countries', slug)
    if norm(jp.get('title'))[:25] != norm(h1)[:25]: bad('content: H1 differs from schema title', slug, f'{h1[:40]} | {jp.get("title","")[:40]}')
    if re.search(r'[\u2013\u2014]|&[mn]dash;', t): bad('content: em/en dash present', slug)
    faq_v = re.findall(r'<details><summary>(.*?)</summary>', t)
    fq = blocks.get('FAQPage')
    if fq and len(fq.get('mainEntity', [])) != len(faq_v): bad('schema: FAQ schema count != visible FAQ', slug, f'{len(fq.get("mainEntity",[]))} vs {len(faq_v)}')
    if fq and faq_v and norm(fq['mainEntity'][0]['name']) != norm(faq_v[0]): bad('schema: FAQ schema text != visible FAQ', slug)
    if faq_v and norm(h1)[:15] not in norm(' '.join(faq_v)): bad('content: FAQ is about a different role', slug, faq_v[0][:60])
    st = re.search(r'id="stickyRole">([^<]*)<', t)
    if st and norm(st.group(1))[:20] != norm(h1)[:20]: bad('content: sticky bar names a different role', slug, st.group(1)[:50])
    bcv = re.search(r'<nav class="breadcrumb".*?<span>([^<]*)</span>', t, re.S)
    if bcv and norm(bcv.group(1))[:20] != norm(h1)[:20]: bad('content: visible breadcrumb names a different role', slug, bcv.group(1)[:50])

    # ---------- apply links
    if len(apply) < 2: bad('link: missing main or sticky Apply', slug, str(len(apply)))
    if len(set(apply)) > 1: bad('link: main and sticky Apply differ', slug, ' | '.join(sorted(set(apply)))[:160])
    if plat in RC and apply and not all(RC[plat] in a for a in apply): bad('link: wrong/missing referral code', slug, apply[0][:120])
    if plat == 'micro1':
        pid = re.search(r'/post/([a-f0-9-]{36})', apply[0] if apply else '')
        if not pid or pid.group(1) != ident: bad('link: Apply goes to a different micro1 job', slug, f'{pid.group(1) if pid else None} vs {ident}')
    if plat == 'mercor' and apply:
        lid = re.search(r'(list_[A-Za-z0-9_-]+)', apply[0])
        if not lid or lid.group(1) != ident: bad('link: Apply goes to a different Mercor job', slug, f'{lid.group(1) if lid else apply[0][:60]} vs {ident}')
    if plat == 'turing' and ident in tlink:
        allr = set(re.findall(r'https://work\.turing\.com/r/[A-Za-z0-9_-]+', t))
        if allr != {tlink[ident]}: bad('link: Turing link is not the official one for this job', slug, f'{sorted(allr)} want {tlink[ident]}')
    if ident: ids_seen[(plat, ident)].append(slug)

    # ---------- pay: every place agrees, and equals the platform
    places = {}
    ch = re.search(r'<span class="fact"><strong>Pay:</strong>\s*([^<]*)', t)
    if ch: places['chip'] = parse_pay(ch.group(1))
    dt = re.search(r'<ul class="extra">.*?<strong>Pay:</strong>\s*([^<]*)', t, re.S)
    if dt and '$' in dt.group(1): places['details'] = parse_pay(dt.group(1))
    sk = re.search(r'id="stickyMeta">([^<]*)', t)
    if sk and '$' in sk.group(1): places['sticky'] = parse_pay(sk.group(1))
    if md and '$' in md.group(1): places['meta'] = parse_pay(md.group(1))
    fa = re.search(r'role pay\?</summary><p>([^<]*)', t)
    if fa and '$' in fa.group(1): places['faq'] = parse_pay(fa.group(1))
    if places_title: places['title'] = places_title
    bs = jp.get('baseSalary')
    if bs:
        v = bs.get('value', {})
        mx = float(v.get('maxValue') or v.get('value') or 0)
        places['schema'] = (float(v.get('minValue') if v.get('minValue') is not None else (v.get('value') or mx)), mx, v.get('unitText'))
    vals = {k: v for k, v in places.items() if v}
    amounts = {(v[0], v[1]) for v in vals.values()}
    if len(amounts) > 1: bad('pay: places disagree on this page', slug, str(vals))
    sp = src_pay(plat, ident)
    # micro1 ships an unusable hourly rate for some salaried roles; the page
    # deliberately carries the yearly figure printed in its own description
    # (automation/fix-pay-contradiction.py), so do not flag that as a mismatch
    if sp and sp != 'NONE' and sp[2] == 'HOUR' and places.get('schema', (0, 0, ''))[2] == 'YEAR':
        body = re.search(r'<h2>About this role</h2>(.*?)<h2>', t, re.S)
        txt = re.sub(r'<[^>]+>', ' ', body.group(1)) if body else ''
        yearly = places['schema'][0]
        # two ways micro1's hourly field is unusable: far too low for the
        # salary its own text quotes, or salary-scale numbers ($250,000) sitting
        # in the hourly field. Either way the page's own stated range wins.
        absurd = sp[1] > 2000
        if (absurd or sp[1] * 2080 < yearly * 0.5) and f'{int(yearly):,}' in txt:
            sp = None
    if sp == 'NONE' and vals: bad('pay: page shows pay the platform does not list', slug, str(vals))
    elif sp and sp != 'NONE':
        if not vals: bad('pay: platform lists pay but the page shows none', slug, str(sp))
        elif any((v[0], v[1]) != (sp[0], sp[1]) for v in vals.values()): bad('pay: differs from the platform', slug, f'page {vals} | platform {sp}')
        elif sp[2] in ('TASK', 'ONETIME') and 'schema' in vals: bad('pay: per-task/one-time sent to Google as salary', slug)

    # ---------- countries: schema = visible = FAQ, and matches the platform rule
    alr = jp.get('applicantLocationRequirements') or []
    alr = alr if isinstance(alr, list) else [alr]
    cs = [x.get('name') for x in alr if isinstance(x, dict)]
    if any(',' in (c or '') for c in cs): bad('location: several countries jammed into one name', slug, str(cs)[:100])
    if 'USA' in cs: bad('location: "USA" instead of "United States"', slug)
    vis = re.search(r'Eligible locations:</strong>\s*([^<]*)', t)
    if vis and cs:
        want = G.country_visible(cs)
        if html.unescape(vis.group(1)).strip() != want: bad('location: visible line != schema', slug, f'{vis.group(1)[:60]} | schema {len(cs)}')
    elif cs and not vis: bad('location: no visible Eligible locations line', slug)
    if jp.get('jobLocation') and jp.get('jobLocationType') != 'TELECOMMUTE' and 'on-site' not in t.lower(): bad('location: on-site job not labelled on-site', slug)
    if plat == 'micro1' and ident in m1:
        d = re.search(r'<h2>About this role</h2>(.*?)<h2>', t, re.S)
        if G.M58 is None: G.M58 = cs if len(cs) > 50 else None
        if G.M58 and not jp.get('jobLocation'):
            exp = G.m1_countries(d.group(1) if d else '')
            if exp != 'ONSITE' and exp and sorted(exp) != sorted(cs): bad('location: micro1 differs from its Location line', slug, f'page {len(cs)} want {len(exp)} ({G.location_line(d.group(1) if d else "")[:40]})')
    if plat == 'mercor' and ident in mer:
        try:
            exp = G.mercor_countries(mer[ident])
            if exp not in (None, 'ONSITE') and sorted(exp) != sorted(cs): bad('location: Mercor differs from the platform', slug, f'page {cs[:3]} want {exp[:3]} ({mer[ident].get("location")})')
        except ValueError as e: bad('location: Mercor code unmapped', slug, str(e))
    if plat == 'turing':
        src = tu.get(ident)
        d = re.search(r'<h2>About this role</h2>(.*?)<h2>', t, re.S)
        exp = G.turing_countries(h1, G.sanitize(src['description']) if src else (d.group(1) if d else ''))
        if exp != 'ONSITE' and sorted(exp) != sorted(cs): bad('location: Turing differs from its wording', slug, f'page {cs[:3]} want {exp[:3]}')

    # ---------- board + sitemaps
    if cards[slug] != 1: bad('board: live job has %s cards on jobs.html' % ('no' if not cards[slug] else 'duplicate'), slug, str(cards[slug]))
    if slug in closed: bad('board: live job is hidden by closedSlugs', slug)
    if f'/{f}</loc>' not in sm: bad('sitemap: live job missing from sitemaps', slug)

for (plat, ident), slugs in ids_seen.items():
    if len(slugs) > 1: bad('duplicate: several live pages for one job', ','.join(slugs), f'{plat} {ident}')

# retired pages: archived, hidden, not in sitemap
live = {j['slug'] for j in jobs}
for f in os.listdir('.'):
    if not f.endswith('.html') or f.startswith('._'): continue
    s = f[:-5]
    if s in live: continue
    t = open(f, encoding='utf-8', errors='ignore').read(4000)
    if 'noindex' not in t or '"JobPosting"' not in open(f, encoding='utf-8', errors='ignore').read(): continue
    if cards[s] and s not in closed: bad('retired: card still visible on jobs.html', s)
    if f'/{f}</loc>' in sm: bad('retired: still in a sitemap', s)
    if cards[s] and f'href="/{f}"' not in jh[jh.find('archived-roles'):]: bad('retired: missing from Archived list', s)

print(f'\n  live pages checked: {len(jobs)}')
total = 0
for k in sorted(fail):
    total += len(fail[k])
    print(f'  FAIL {len(fail[k]):4}  {k}')
    for x in fail[k][:SHOW]: print('           ', x)
print(f'\n  total failures: {total}')
json.dump(fail, open(os.path.join(FEED, 'verify.json'), 'w'), indent=1)
