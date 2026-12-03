#!/usr/bin/env python3
"""
Validate every live job page against Google Jobs requirements and house rules.
Run before any deploy:   python3 automation/validate-jobs.py
Exit code 1 if anything BLOCKING is found.

Each check here exists because it broke in production at least once.
"""
import os, re, json, glob, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
TODAY = datetime.date.today()
VALID_ET = {'FULL_TIME','PART_TIME','CONTRACTOR','TEMPORARY','INTERN','VOLUNTEER','PER_DIEM','OTHER'}
REFERRALS = [
    'referralCode=2319eeb3-5d4a-43c2-982c-db270278f3b9',   # Mercor
    'referralCode=fc150b31-aed4-4375-bffb-abecf1ea61ae',   # micro1
    'referralCode=15716C',                                  # Handshake
    'turing.com/r/', 'terac.com/refer/', 't.mercor.com',
]

def jobposting(h):
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        try:
            d = json.loads(m.group(1))
        except Exception:
            return 'PARSE_FAIL'
        if isinstance(d, dict) and d.get('@type') == 'JobPosting':
            return d
    return None

blocking, warn = [], []
sitemap = open('sitemap.xml', encoding='utf-8').read() if os.path.exists('sitemap.xml') else ''
pages = 0

for f in sorted(glob.glob('*.html')):
    h = open(f, encoding='utf-8', errors='ignore').read()
    if 'JobPosting' not in h or f == 'job-template.html':
        continue
    retired = 'noindex' in h
    jp = jobposting(h)
    if jp == 'PARSE_FAIL':
        blocking.append((f, 'JSON-LD does not parse')); continue
    if not jp:
        continue
    if retired:
        # a retired page must not still be advertised
        if f'<loc>https://neonlabshub.com/{f}</loc>' in sitemap:
            blocking.append((f, 'retired page still in sitemap'))
        continue
    pages += 1

    if not jp.get('title'):
        blocking.append((f, 'missing title'))
    if len(re.sub('<[^>]+>', '', jp.get('description') or '').split()) < 30:
        blocking.append((f, 'description under 30 words'))
    if not re.match(r'^\d{4}-\d{2}-\d{2}', str(jp.get('datePosted', ''))):
        blocking.append((f, 'datePosted missing/bad format'))
    if not (jp.get('hiringOrganization') or {}).get('name'):
        blocking.append((f, 'hiringOrganization missing'))
    if not (jp.get('jobLocation') or
            (jp.get('jobLocationType') == 'TELECOMMUTE' and jp.get('applicantLocationRequirements'))):
        blocking.append((f, 'no jobLocation and no TELECOMMUTE+applicantLocationRequirements'))
    vt = jp.get('validThrough')
    try:
        if datetime.date.fromisoformat(str(vt)[:10]) < TODAY:
            blocking.append((f, f'validThrough EXPIRED ({vt}) - Google drops this posting'))
    except Exception:
        blocking.append((f, f'validThrough missing/bad ({vt})'))

    et = jp.get('employmentType')
    ets = [et] if isinstance(et, str) else (et or [])
    if not ets:
        warn.append((f, 'employmentType missing'))
    elif any(str(x).upper() not in VALID_ET for x in ets):
        blocking.append((f, f'employmentType invalid: {ets}'))

    apply_links = re.findall(r'<a class="btn btn-apply"[^>]*href="([^"]+)"', h)
    if not apply_links:
        blocking.append((f, 'no apply button'))
    elif not any(r in apply_links[0] for r in REFERRALS):
        blocking.append((f, f'apply link carries no referral: {apply_links[0][:60]}'))

    if re.search('\u2014|\u2013|&mdash;|&ndash;', h):
        blocking.append((f, 'contains an em/en dash'))
    if h.count('<h1>') != 1:
        blocking.append((f, f'{h.count("<h1>")} <h1> tags (must be exactly 1)'))
    if not re.search(r'rel="canonical"', h):
        blocking.append((f, 'no canonical'))
    # a page that canonicals elsewhere is a deliberate duplicate; it should NOT be in the sitemap
    cm = re.search(r'<link[^>]*rel="canonical"[^>]*>', h)
    canon = re.search(r'href="([^"]+)"', cm.group(0)).group(1) if cm else ''
    self_canon = canon.endswith('/' + f)
    if self_canon and f'<loc>https://neonlabshub.com/{f}</loc>' not in sitemap:
        warn.append((f, 'self-canonical but missing from sitemap'))
    if (not self_canon) and f'<loc>https://neonlabshub.com/{f}</loc>' in sitemap:
        blocking.append((f, 'canonicals elsewhere but IS in sitemap (duplicate signal)'))

    t = re.search(r'<title>(.*?)</title>', h, re.S)
    if t:
        import html as _h
        title = t.group(1)
        rendered = _h.unescape(title)          # &amp; is 1 char on screen, not 5
        if len(rendered) > 60:
            warn.append((f, f'title {len(rendered)} chars rendered, Google truncates ~60'))
        role = title.split(' - ')[0]
        if role.count('(') != role.count(')') or role.rstrip().endswith((',', '/', '-', '&')):
            warn.append((f, 'title truncated raggedly'))
    d = re.search(r'name="description" content="([^"]*)"', h)
    if not d or not (70 <= len(d.group(1)) <= 160):
        warn.append((f, 'meta description missing or outside 70-160 chars'))

print(f"validated {pages} live job pages\n")
if blocking:
    print(f"BLOCKING ({len(blocking)}) - these will NOT show in Google Jobs:")
    for f, why in blocking[:40]:
        print(f"   {f}: {why}")
    if len(blocking) > 40:
        print(f"   ... and {len(blocking)-40} more")
else:
    print("BLOCKING: none")
print(f"\nWARNINGS ({len(warn)}):")
for f, why in warn[:15]:
    print(f"   {f}: {why}")
if len(warn) > 15:
    print(f"   ... and {len(warn)-15} more")
sys.exit(1 if blocking else 0)
