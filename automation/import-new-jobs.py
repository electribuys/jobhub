#!/usr/bin/env python3
"""Import new Mercor / micro1 / Turing listings and rebuild damaged pages.

Usage:
  python3 automation/import-new-jobs.py <feed_dir>            # dry run
  python3 automation/import-new-jobs.py <feed_dir> --write

<feed_dir> holds the raw pulls (mercor.json, micro1.json, turing.json,
new_*.json, turing_reflinks.json) taken from the logged-in browser.

Also regenerates, from source data, pages known to be damaged:
  * the 21 micro1 pages whose body was cloned from another job (wrong pay,
    FAQ, breadcrumb and countries survived the earlier text repair)
  * Turing pages whose job was renamed at the source
Existing slugs are kept for those, so URLs never change.
"""
import html
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, 'automation')
import jobgen as G

FEED = sys.argv[1]
WRITE = '--write' in sys.argv
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                    '(KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
SHELL = {'micro1': 'micro1-360-video-recorder-insta360-gopro-max.html',
         'mercor': 'health-plan-finance-leaders-paid-research-study-pbm-decisions.html',
         'turing': 'team-lead-legal-risk-compliance-lawyers-knowledge.html'}
CLONED_21 = """micro1-ai-facial-data-collection-associate-siblings micro1-attorney
micro1-cantonese-transcription-expert micro1-cfd-engineer micro1-circuit-design-expert
micro1-creative-design-specialist micro1-crm-operations-specialist micro1-customer-service-expert
micro1-dutch-transcription-expert micro1-financial-systems-expert micro1-humanities-evaluation-specialist
micro1-mandarin-transcription-expert micro1-materials-science-expert
micro1-physics-expert-statistical-physics-quantum-information-condensed-matte
micro1-research-evaluation-specialist-phd-researcher-professor micro1-senior-ai-trainer
micro1-software-engineer-data-platforms micro1-software-engineer-electron-js
micro1-software-engineer-internal-platforms micro1-video-data-collector-insta360-x-series
micro1-visual-creative-expert""".split()
TURING_RENAMED = {'senior-swe-python-typescript': '104644'}


def load(n):
    return json.load(open(os.path.join(FEED, n)))


# ---------------------------------------------------------------- micro1 source
def m1_posting(job_id):
    """micro1's embedded JobPosting for one job (description + locations)."""
    for k in range(3):
        try:
            body = urllib.request.urlopen(urllib.request.Request(
                f'https://jobs.micro1.ai/post/{job_id}', headers=UA), timeout=30).read().decode('utf-8', 'ignore')
            break
        except Exception:
            time.sleep(2 * (k + 1))
    else:
        return None
    buf = ''
    for c in re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)', body, re.S):
        try:
            buf += json.loads(c)
        except Exception:
            pass
    i = buf.find('"@type":"JobPosting"')
    if i < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(buf[buf.rfind('{', 0, i):])
    except Exception:
        return None
    st = re.search(r'"job_status":"([a-z]+)"', buf)
    obj['_status'] = st.group(1) if st else None
    return obj


MAX_SANE_HOURLY = 2000        # no contractor rate is five figures an hour


def m1_pay(j):
    h, y = j.get('ideal_hourly_rate') or {}, j.get('ideal_yearly_compensation') or {}
    # micro1 sometimes puts salary-scale numbers in the hourly field (one job
    # listed "250,000 to 400,000 hourly" next to a 300k to 650k yearly figure).
    # Treat an implausible hourly rate as bad data, not as a real rate.
    if (h.get('max') or h.get('min') or 0) > MAX_SANE_HOURLY:
        h = {}
        if not (y.get('min') or y.get('max')):
            y = {'min': (j.get('ideal_hourly_rate') or {}).get('min'),
                 'max': (j.get('ideal_hourly_rate') or {}).get('max')}
    if h.get('min') or h.get('max'):
        return G.pay_model(h.get('min'), h.get('max'), 'HOUR')
    if y.get('min') or y.get('max'):
        return G.pay_model(y.get('min'), y.get('max'), 'YEAR')
    if j.get('ideal_monthly_salary_min') or j.get('ideal_monthly_salary_max'):
        return G.pay_model(j.get('ideal_monthly_salary_min'), j.get('ideal_monthly_salary_max'), 'MONTH')
    return None


YEARLY_IN_TEXT = re.compile(r'\$(\d{2,3}),(\d{3})(?:\s*(?:to|,)\s*\$(\d{2,3}),(\d{3}))?')


def sanity_pay(pay, desc):
    """micro1's hourly field is unreliable for salaried roles.

    Several listings carry an hourly rate that cannot be the real pay: an
    Enterprise Client Partner at "$2 to $3 an hour" whose own description says
    $140,000 a year. Published as-is that makes a six figure job look like a
    scam and contradicts the page text, which is also a structured-data policy
    problem. When the description states a yearly figure and the hourly rate
    implies less than half of it, trust the description.
    """
    if not pay or pay['unit'] != 'HOUR':
        return pay
    m = YEARLY_IN_TEXT.search(G.plain(desc))
    if not m:
        return pay
    lo = float(m.group(1) + m.group(2))
    hi = float(m.group(3) + m.group(4)) if m.group(3) else lo
    if pay['hi'] * 2080 < lo * 0.5:
        return G.pay_model(lo, hi, 'YEAR')
    return pay


def norm_micro1(j, post, slug=None):
    desc = G.sanitize(post.get('description', '')) if post else ''
    cs = G.m1_countries(desc)
    onsite = None
    if cs == 'ONSITE':
        onsite = G.onsite_address(G.location_line(desc))
        if not onsite:
            return None, 'on-site, city not mapped: ' + G.location_line(desc)[:40]
        cs = []
    if not desc:
        return None, 'no description'
    full = re.search(r'\bfull[- ]time\b', G.plain(desc), re.I) and not re.search(r'part[- ]time', G.plain(desc), re.I)
    title = G.nod(html.unescape(j['job_name'])).strip()
    return dict(platform='micro1', id=j['job_id'], title=title, desc=desc,
                skills=list(j.get('skills') or []), pay=sanity_pay(m1_pay(j), desc),
                etype='FULL_TIME' if full else 'CONTRACTOR', posted=G.TODAY,
                apply=html.escape(j['apply_url'], quote=True), countries=cs,
                company='micro1', field=G.classify(title), onsite=onsite,
                slug=slug or 'micro1-' + G.slugify(title)), None


# ---------------------------------------------------------------- mercor source
def norm_mercor(x):
    if x.get('status') != 'active' or x.get('disableApplications') or x.get('deletedAt'):
        return None, 'not accepting'
    cs = G.mercor_countries(x)
    if cs == 'ONSITE':
        return None, 'on-site'
    if cs is None:
        return None, 'unmappable location: %s' % x.get('location')
    freq = (x.get('payRateFrequency') or '').lower()
    unit = {'hourly': 'HOUR', 'per-task': 'TASK', 'one-time': 'ONETIME'}.get(freq)
    pay = G.pay_model(x.get('rateMin'), x.get('rateMax'), unit) if unit else None
    com = (x.get('commitment') or '').lower()
    etype = {'full-time': 'FULL_TIME', 'part-time': 'PART_TIME'}.get(com, 'CONTRACTOR')
    lid = x['listingId']
    apply = (f'https://work.mercor.com/jobs/{lid}?referralCode={G.MERCOR_RC}&amp;utm_campaign=job'
             f'&amp;utm_content={lid}&amp;utm_medium=direct&amp;utm_source=referral')
    title = G.nod(x['title']).strip()
    company = x['companyName'] if (x.get('companyBrandVisible') and x.get('companyName')) else 'Mercor'
    return dict(platform='mercor', id=lid, title=title, desc=G.md_to_html(x.get('description')),
                skills=[], pay=pay, etype=etype, posted=G.TODAY, apply=apply, countries=cs,
                company=company, field=G.classify(title), slug=G.slugify(title)), None


# ---------------------------------------------------------------- turing source
def norm_turing(x, link, slug=None):
    if not link or not link.startswith('https://work.turing.com/r/'):
        return None, 'no referral link'
    if (x.get('locationType') or 'remote').lower() != 'remote':
        return None, 'on-site'
    desc = G.sanitize(x.get('description', ''))
    title = G.nod(html.unescape(x['title'])).strip()
    cs = G.turing_countries(title, desc)
    if cs == 'ONSITE':
        return None, 'on-site'
    skills = [s.get('skillName') for s in (x.get('skills') or []) if isinstance(s, dict)]
    return dict(platform='turing', id=str(x['id']), title=title, desc=desc, skills=skills, pay=None,
                etype='CONTRACTOR', posted=G.TODAY, apply=link, countries=cs, company='Turing',
                field=G.classify(title), slug=slug or G.slugify(title)), None


# ---------------------------------------------------------------- main
def main():
    live = load_live()
    m1_all = {j['job_id']: j for j in load('micro1.json')['jobs']}
    if m1_all:
        first = m1_posting(next(iter(m1_all)))
        G.M58 = [c['name'] for c in first['applicantLocationRequirements']]
    else:
        # no micro1 pull this run (signed out): reuse the cached onboarding list
        G.M58 = json.load(open(os.path.join(FEED, 'm58.json')))
    assert len(G.M58) > 10, 'micro1 onboarding list not found'

    todo, skipped = [], []

    # micro1: new + the 21 cloned pages
    regen = {}
    for s in CLONED_21:
        t = open(s + '.html', encoding='utf-8').read()
        if re.search(r'<meta[^>]+robots[^>]*noindex', t):
            skipped.append(('micro1', s, 'retired, left alone')); continue
        m = re.search(r'"value":\s*"([a-f0-9-]{36})"', t)
        regen[m.group(1)] = s
    ids = [j['job_id'] for j in load('new_micro1.json')] + list(regen)
    for jid in ids:
        j = m1_all.get(jid)
        post = m1_posting(jid)
        if not j or not post:
            skipped.append(('micro1', jid, 'source fetch failed')); continue
        if post.get('_status') not in (None, 'open'):
            skipped.append(('micro1', jid, 'status ' + str(post.get('_status')))); continue
        job, why = norm_micro1(j, post, regen.get(jid))
        (todo.append(job) if job else skipped.append(('micro1', jid, why)))

    for x in load('new_mercor.json'):
        job, why = norm_mercor(x)
        (todo.append(job) if job else skipped.append(('mercor', x['listingId'], why)))

    links = load('turing_reflinks.json')
    feed_t = {str(j['id']): j for j in load('turing.json')['jobs']}
    for x in load('new_turing.json'):
        job, why = norm_turing(x, links.get(str(x['id'])))
        (todo.append(job) if job else skipped.append(('turing', x['id'], why)))
    for slug, tid in TURING_RENAMED.items():
        job, why = norm_turing(feed_t[tid], links.get(tid), slug)
        (todo.append(job) if job else skipped.append(('turing', tid, why)))

    # A title with no Latin characters (one Japanese micro1 listing) slugifies to
    # nothing and produced a "micro1-.html" page that no validator could pass.
    # Drop those rather than publish an unnamed URL on an English-language site.
    todo, dropped = [j for j in todo if G.slugify(j['title'])], [j for j in todo if not G.slugify(j['title'])]
    for j in dropped:
        skipped.append((j['platform'], j['id'], 'title has no Latin characters: ' + j['title'][:30]))

    # unique slugs for NEW pages: never overwrite an existing file
    taken = {f[:-5] for f in os.listdir('.') if f.endswith('.html')}
    keep = set(regen.values()) | set(TURING_RENAMED)
    for job in todo:
        if job['slug'] in keep:
            continue
        base, n = job['slug'], 2
        while job['slug'] in taken:
            job['slug'] = f'{base}-{n}'; n += 1
        taken.add(job['slug'])

    shells = {k: open(v, encoding='utf-8').read() for k, v in SHELL.items()}
    cards, new_slugs = [], []
    for job in todo:
        rel = [(r['slug'], r['title'], r['platform']) for r in live
               if r['field'] == job['field'] and r['slug'] != job['slug']][:5]
        page = G.build_page(job, shells[job['platform']], rel)
        if WRITE:
            open(job['slug'] + '.html', 'w', encoding='utf-8').write(page)
        if job['slug'] not in keep:
            cards.append(G.build_card(job)); new_slugs.append(job['slug'])

    if WRITE and cards:
        jh = open('jobs.html', encoding='utf-8').read()
        jh = jh.replace('<!-- JOB_CARDS_START -->', '<!-- JOB_CARDS_START -->\n' + ''.join(cards), 1)
        open('jobs.html', 'w', encoding='utf-8').write(jh)
        sm = open('sitemap.xml', encoding='utf-8').read()
        add = ''.join(f'  <url>\n    <loc>{G.SITE}/{s}.html</loc><lastmod>{G.TODAY}</lastmod>\n'
                      '    <changefreq>weekly</changefreq>\n    <priority>0.6</priority>\n  </url>\n'
                      for s in new_slugs)
        sm = sm.replace('</urlset>', add + '</urlset>', 1)
        open('sitemap.xml', 'w', encoding='utf-8').write(sm)

    json.dump([{k: v for k, v in j.items() if k != 'desc'} for j in todo],
              open(os.path.join(FEED, 'built.json'), 'w'), indent=1)
    json.dump(skipped, open(os.path.join(FEED, 'skipped.json'), 'w'), indent=1)
    from collections import Counter
    print('  built  :', dict(Counter(j['platform'] for j in todo)),
          f'({len(new_slugs)} new, {len(todo) - len(new_slugs)} regenerated)')
    print('  skipped:', len(skipped), dict(Counter((p, w.split(':')[0]) for p, _, w in skipped)))
    print('  mode   :', 'WRITE' if WRITE else 'DRY RUN')


def load_live():
    rows = json.load(open('jobs.json'))['jobs']
    return [r for r in rows if os.path.exists(r['slug'] + '.html')]


if __name__ == '__main__':
    main()
