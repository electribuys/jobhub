#!/usr/bin/env python3
"""Build job pages for new Mercor / micro1 / Turing listings from source data.

Every page is produced by cloning a CURRENT live page (so it inherits the
shell: CSS, nav, forms.js, sticky bar, alerts block, footer) and rebuilding
every job-specific region from the platform's own data:

  head      <title>, meta description, canonical, og:*, twitter:*, robots
  schema    JobPosting, BreadcrumbList, FAQPage (all three rebuilt)
  body      breadcrumb, H1, fact chips, meta line, description, skills,
            details list, Apply row, related roles, sticky bar, FAQ

Rules that past imports got wrong and this module enforces:
  * pay comes only from the listing, and every place it appears is derived
    from ONE value, so chip / details / schema / meta / FAQ / sticky / card
    can never disagree
  * eligible countries come from the listing's own location wording, never a
    hardcoded default (micro1's 58-country list is its onboarding list, not a
    per-role answer; Turing and Mercor state restrictions in the text)
  * the Apply link is the platform's referral URL for THIS job id
  * no em or en dashes anywhere, including inside JSON-LD
  * per-task / one-time pay is shown as such and never sent to Google as an
    hourly baseSalary
"""
import html
import importlib.util
import json
import re
import datetime

SITE = 'https://neonlabshub.com'
TODAY = datetime.date.today().isoformat()
VALID = (datetime.date.today() + datetime.timedelta(days=180)).isoformat()

M1_RC = 'fc150b31-aed4-4375-bffb-abecf1ea61ae'
MERCOR_RC = '2319eeb3-5d4a-43c2-982c-db270278f3b9'
M1_EXPLORE = ('https://www.micro1.ai/experts/opportunities?referralCode=' + M1_RC +
              '&amp;utm_source=referral&amp;utm_medium=share&amp;utm_campaign=job_referral')

LOGO = {'micro1': 'micro1-logo.png', 'mercor': 'mercor-logo.svg', 'turing': 'turing-logo.png'}
ORG_URL = {'micro1': 'https://micro1.ai', 'mercor': 'https://mercor.com', 'turing': 'https://turing.com'}

# field (from build-jobs-json.classify) -> hub page, hub label, card class
HUB = {
    'engineering': ('software-ai-jobs', 'engineering & software', 'engineering', 'Engineering &amp; Software'),
    'data':        ('ai-training-jobs', 'AI training', 'ai-training', 'AI Training &amp; Evaluation'),
    'general':     ('ai-training-jobs', 'AI training', 'ai-training', 'AI Training &amp; Evaluation'),
    'safety':      ('ai-training-jobs', 'AI training', 'ai-training', 'AI Training &amp; Evaluation'),
    'writing':     ('ai-training-jobs', 'AI training', 'content', 'Writing &amp; Content'),
    'design':      ('business-ai-jobs', 'business', 'content', 'Design &amp; Creative'),
    'business':    ('business-ai-jobs', 'business', 'business', 'Business &amp; Operations'),
    'finance':     ('finance-ai-jobs', 'finance & accounting', 'finance', 'Finance &amp; Accounting'),
    'legal':       ('legal-ai-jobs', 'legal AI', 'legal', 'Legal'),
    'medical':     ('healthcare-ai-jobs', 'healthcare', 'healthcare', 'Healthcare'),
    'science':     ('science-ai-jobs', 'science & research', 'science', 'Science &amp; Research'),
    'language':    ('language-ai-jobs', 'language & audio', 'language', 'Language &amp; Audio'),
}

_spec = importlib.util.spec_from_file_location('bjj', 'automation/build-jobs-json.py')
_bjj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bjj)
classify = _bjj.classify

ISO3 = {'USA': 'United States', 'GBR': 'United Kingdom', 'CAN': 'Canada', 'FRA': 'France',
        'DEU': 'Germany', 'NLD': 'Netherlands', 'ESP': 'Spain', 'ITA': 'Italy', 'BEL': 'Belgium',
        'LUX': 'Luxembourg', 'IRL': 'Ireland', 'CHE': 'Switzerland', 'AUS': 'Australia',
        'NZL': 'New Zealand', 'IND': 'India', 'PRT': 'Portugal', 'AUT': 'Austria', 'SWE': 'Sweden',
        'DNK': 'Denmark', 'NOR': 'Norway', 'FIN': 'Finland', 'POL': 'Poland', 'MEX': 'Mexico',
        'BRA': 'Brazil', 'JPN': 'Japan', 'KOR': 'South Korea', 'SGP': 'Singapore', 'ISR': 'Israel',
        'ARE': 'United Arab Emirates', 'ZAF': 'South Africa', 'PHL': 'Philippines', 'CHN': 'China',
        'HKG': 'Hong Kong', 'TWN': 'Taiwan', 'ARG': 'Argentina', 'COL': 'Colombia', 'CHL': 'Chile',
        'GRC': 'Greece', 'CZE': 'Czechia', 'ROU': 'Romania', 'HUN': 'Hungary', 'TUR': 'Turkey',
        'NGA': 'Nigeria', 'KEN': 'Kenya', 'EGY': 'Egypt', 'PAK': 'Pakistan', 'VNM': 'Vietnam',
        'IDN': 'Indonesia', 'THA': 'Thailand', 'MYS': 'Malaysia', 'UKR': 'Ukraine',
        'ALB': 'Albania', 'BGR': 'Bulgaria', 'BIH': 'Bosnia and Herzegovina', 'BOL': 'Bolivia',
        'CRI': 'Costa Rica', 'CUB': 'Cuba', 'DOM': 'Dominican Republic', 'ECU': 'Ecuador',
        'EST': 'Estonia', 'GTM': 'Guatemala', 'GUY': 'Guyana', 'HND': 'Honduras', 'HRV': 'Croatia',
        'ISL': 'Iceland', 'LIE': 'Liechtenstein', 'LTU': 'Lithuania', 'LVA': 'Latvia', 'MCO': 'Monaco',
        'MDA': 'Moldova', 'MKD': 'North Macedonia', 'MLT': 'Malta', 'NIC': 'Nicaragua', 'PAN': 'Panama',
        'PER': 'Peru', 'PRY': 'Paraguay', 'SLV': 'El Salvador', 'SMR': 'San Marino', 'SRB': 'Serbia',
        'SVK': 'Slovakia', 'SVN': 'Slovenia', 'URY': 'Uruguay', 'VEN': 'Venezuela', 'XKX': 'Kosovo',
        'JOR': 'Jordan'}


# ---------------------------------------------------------------- text helpers
def nod(s):
    """Remove em/en dashes: numeric ranges become 'to', everything else a comma."""
    if not s:
        return s
    s = s.replace('&mdash;', '\u2014').replace('&ndash;', '\u2013')
    s = re.sub(r'(\d)\s*[\u2013\u2014]\s*(\d)', r'\1 to \2', s)
    s = re.sub(r'\s*[\u2013\u2014]+\s*', ', ', s)
    s = re.sub(r',\s*,', ',', s)
    s = re.sub(r'[ \t]+,', ',', s)            # "Engineer ,  Rust" -> "Engineer, Rust"
    s = re.sub(r',[ \t]{2,}', ', ', s)
    s = re.sub(r'^\s*,\s*', '', s)
    return s


def esc(s):
    return html.escape(s or '', quote=True)


def plain(h, n=None):
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h or ''))).strip()
    if n and len(t) > n:
        t = t[:n].rsplit(' ', 1)[0].rstrip(',.;:') + '...'
    return t


def slugify(s):
    s = html.unescape(s).lower().replace('&', ' and ').replace('+', ' plus ')
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return re.sub(r'-{2,}', '-', s)[:80].strip('-')


ALLOWED = {'p', 'br', 'strong', 'b', 'em', 'i', 'ul', 'ol', 'li', 'h2', 'h3', 'h4', 'a'}


def sanitize(h):
    """Keep a small safe subset of tags; drop attributes except href on links."""
    h = h or ''
    h = re.sub(r'<span class="ql-ui"[^>]*>.*?</span>', '', h, flags=re.S)
    h = re.sub(r'<(script|style|iframe)[^>]*>.*?</\1>', '', h, flags=re.S | re.I)

    def tag(m):
        close, name, attrs = m.group(1), m.group(2).lower(), m.group(3) or ''
        if name not in ALLOWED:
            return ''
        if name == 'ol':
            name = 'ul'
        if name == 'b':
            name = 'strong'
        if name == 'i':
            name = 'em'
        if close:
            return f'</{name}>'
        if name == 'a':
            hm = re.search(r'href="(https?://[^"]+)"', attrs)
            return f'<a href="{hm.group(1)}" rel="nofollow noopener" target="_blank">' if hm else ''
        return f'<{name}>'
    h = re.sub(r'<(/?)([a-zA-Z0-9]+)([^>]*)>', tag, h)
    h = re.sub(r'<p>\s*(<br>\s*)*</p>', '', h)
    h = re.sub(r'(<br>\s*){3,}', '<br><br>', h)
    h = re.sub(r'</?h1>', '', h)
    return nod(h.strip())


def md_to_html(md):
    """Mercor descriptions are light markdown: ## headings, - / 1. lists, **bold**."""
    out, lst = [], None
    for raw in (md or '').replace('\r', '').split('\n'):
        line = raw.strip()
        m_ul = re.match(r'^[-*•]\s+(.*)', line)
        m_ol = re.match(r'^\d+[.)]\s+(.*)', line)
        if m_ul or m_ol:
            if lst is None:
                out.append('<ul>')
                lst = True
            out.append('<li>' + inline(m_ul.group(1) if m_ul else m_ol.group(1)) + '</li>')
            continue
        if lst:
            out.append('</ul>')
            lst = None
        if not line:
            continue
        h = re.match(r'^(#{1,4})\s+(.*)', line)
        if h:
            out.append(f'<h3>{inline(h.group(2))}</h3>')
        else:
            out.append(f'<p>{inline(line)}</p>')
    if lst:
        out.append('</ul>')
    return nod('\n'.join(out))


def inline(s):
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)', r'<em>\1</em>', s)
    s = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'<a href="\2" rel="nofollow noopener" target="_blank">\1</a>', s)
    return s


# ---------------------------------------------------------------- pay
def money(v):
    v = float(v)
    return f'${v:,.0f}' if v == int(v) else f'${v:,.2f}'


def pay_model(lo, hi, unit):
    """unit: HOUR | YEAR | MONTH | TASK | ONETIME. Returns None when no pay."""
    try:
        lo = float(lo) if lo not in (None, '', 'None') else None
        hi = float(hi) if hi not in (None, '', 'None') else None
    except ValueError:
        return None
    if lo is None and hi is None:
        return None
    lo = lo if lo is not None else hi
    hi = hi if hi is not None else lo
    if lo <= 0 and hi <= 0:
        return None
    if lo > hi:
        lo, hi = hi, lo
    suf = {'HOUR': '/hr', 'YEAR': '/yr', 'MONTH': '/mo', 'TASK': ' per task', 'ONETIME': ' one-time'}[unit]
    words = (money(lo) + suf) if lo == hi else f'{money(lo)} to {money(hi)}{suf}'
    chip = (money(lo) + suf) if lo == hi else f'{money(lo)}-{money(hi)}{suf}'
    return {'lo': lo, 'hi': hi, 'unit': unit, 'text': words, 'chip': chip,
            'schema': unit in ('HOUR', 'YEAR', 'MONTH')}


# ---------------------------------------------------------------- locations
M58 = None      # micro1 onboarding list, loaded from the source feed at runtime
WEU = ['Austria', 'Belgium', 'Denmark', 'France', 'Germany', 'Italy', 'Netherlands',
       'Portugal', 'Spain', 'Switzerland', 'United Kingdom']
LATAM = ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Mexico', 'Peru']


def location_line(desc_html):
    """The value after "Location:", stopping at the next tag, sentence or label.

    Tags become a double space (not collapsed) so a value that sits in its own
    paragraph ends there; a run-on line ("Location: Remote (US Only) Job
    Summary: ...") ends at the next "Label:".
    """
    txt = html.unescape(re.sub(r'<[^>]+>', '  ', desc_html or ''))
    m = re.search(r'Location\s*:\s*(.+?)(?=\s{2,}|\s+[A-Z][A-Za-z/ ]{2,24}\s?:|\.\s|$)', txt, re.S)
    return re.sub(r'\s+', ' ', m.group(1)).strip()[:400] if m else ''   # long country lists exist


def narrow(loc, base):
    """Apply a description's location wording to a base country list."""
    l = (loc or '').lower()
    if re.search(r'on-?site|hybrid|in-person', l) and 'remote' not in l:
        return 'ONSITE'
    if 'latam' in l or 'latin america' in l:
        want = LATAM
    elif 'namer' in l and 'europe' in l:
        want = ['United States', 'Canada', 'Mexico'] + WEU + ['Greece']
    elif 'western europe' in l:
        want = ['United States'] + WEU
    elif re.search(r'us,? canada,? (and )?uk|united states, canada,? (and )?united kingdom', l):
        want = ['United States', 'Canada', 'United Kingdom']
    elif re.search(r'\bus or canada\b|\bus and canada\b|united states (or|and) canada', l):
        want = ['United States', 'Canada']
    elif re.search(r'\bus\b|u\.s\.|united states|usa', l) and not re.search(r'ideally|prefer', l):
        want = ['United States']
    else:
        return list(base) if base else None
    if base:
        order = {c: i for i, c in enumerate(base)}
        want = [c for c in want if c in order]
        want.sort(key=order.get)
    return want or (list(base) if base else None)


def m1_countries(desc_html):
    """micro1: the Location line, every region it names, limited to micro1's
    onboarding list (M58). A single-region reading used to turn
    'Northern America, Latin America, Europe, UK, Oceania' into LATAM only."""
    loc = location_line(desc_html)
    l = loc.lower()
    if re.search(r'on-?site|hybrid|in-person', l) and 'remote' not in l:
        return 'ONSITE'
    if re.search(r'ideally|prefer', l):
        return list(M58)
    l = re.sub(r'\bnorthern america\b', 'north america', l)
    hits = []
    pos = {c: l.find(c.lower()) for c in COUNTRY_NAMES if re.search(r'\b' + re.escape(c.lower()) + r'\b', l)}
    if pos:
        hits.append(sorted(pos, key=pos.get))
    for pat, cs in REGION:
        if re.search(pat, l):
            hits.append(cs)
    if not hits or re.search(r'\bworldwide\b|\bglobal\b|\banywhere\b', l):
        return list(M58)
    want = {c for cs in hits for c in cs}
    out = [c for c in M58 if c in want]
    return out or list(M58)


def turing_countries(title, desc_html):
    """Turing publishes no country field. Restrictions live in the title or text."""
    probe = ' '.join([title, location_line(desc_html)])
    probe += ' ' + ' '.join(re.findall(r'[^.]{0,40}\b(?:US[- ]based|based in the (?:US|United States)|'
                                       r'must (?:be|reside)[^.]{0,30}(?:US|United States))[^.]{0,20}',
                                       plain(desc_html), re.I))
    r = narrow(probe, None)
    if r == 'ONSITE':
        return 'ONSITE'
    return r or ['Worldwide']


def mercor_countries(listing):
    codes = listing.get('eligibleLocation') or listing.get('eligibleResidenceLocation') or []
    if codes:
        names = [ISO3.get(c) for c in codes]
        if all(names):
            return names
        raise ValueError('unmapped ISO3 code in %r' % codes)
    loc = listing.get('location') or 'Remote'
    if re.search(r'(?i)on-?site|hybrid', loc) and 'remote' not in loc.lower():
        return 'ONSITE'
    import sys
    sys.path.insert(0, 'automation')
    import joblocation
    restricted, name = joblocation.parse(loc)
    if not restricted:
        return ['Worldwide']
    names = name if isinstance(name, list) else [name]
    if any(re.search(r'[/(]|europe', n, re.I) for n in names):
        return None     # free text we cannot map safely; caller must decide
    return names


def country_visible(cs):
    if cs == ['Worldwide']:
        return 'Worldwide (no restriction)'
    return ', '.join(cs) if len(cs) <= 6 else ', '.join(cs[:6]) + f' and {len(cs) - 6} more'


def country_faq(cs):
    if cs == ['Worldwide']:
        return 'no country restriction'
    return ', '.join(cs) if len(cs) <= 8 else ', '.join(cs[:8]) + f', and {len(cs) - 8} more countries'


# ---------------------------------------------------------------- page build
def ldjson(d):
    return '<script type="application/ld+json">' + json.dumps(d, ensure_ascii=False) + '</script>'


def build_page(job, shell, related):
    """job: normalised dict. shell: html of a live page to clone. related: [(slug,title,plat)]."""
    title, plat, slug = job['title'], job['platform'], job['slug']
    Plat = {'micro1': 'micro1', 'mercor': 'Mercor', 'turing': 'Turing'}[plat]
    org = job.get('company') or Plat
    url = f'{SITE}/{slug}.html'
    pay = job['pay']
    cs = job['countries']
    hub, hub_label, _cls, rel_label = HUB.get(job['field'], HUB['general'])
    skills = [nod(s) for s in job['skills'] if s][:8]
    etype = job['etype']
    type_word = 'Full-time' if etype == 'FULL_TIME' else ('Part-time' if etype == 'PART_TIME' else 'Contractor')
    type_short = 'Full-time' if etype == 'FULL_TIME' else ('Part-time' if etype == 'PART_TIME' else 'Contract')

    onsite = job.get('onsite')
    where = (f"On-site in {onsite['addressLocality']}, {onsite['addressRegion']}" if onsite else 'Remote')
    lead = f'{title} at {org}. {where} role via {Plat}.'
    if pay:
        lead += f' Pay: {pay["text"]}.'
    if skills:
        lead += ' Skills: ' + ', '.join(skills[:4]) + '.'
    meta_desc = nod(lead)
    if len(meta_desc) < 70:                  # Google wants 70-160
        meta_desc += ' See requirements and apply through NeonLabs.'
    while len(esc(meta_desc)) > 158:        # measured as stored (&amp; is 5 chars)
        meta_desc = meta_desc[:len(meta_desc) - 8].rsplit(' ', 1)[0].rstrip(',.;:') + '...'
    # Pay belongs in the title. Google bolds a dollar figure in the SERP and it
    # is the one thing that distinguishes our result from Indeed's and
    # Glassdoor's on the same query. short_title() already protects the role
    # name first and only adds the rate when it fits in 60 characters; it was
    # written for the long-title repair script and never wired in here, so 663
    # live pages carried a rate in their schema and not in their title.
    _where = onsite['addressLocality'] if onsite else 'Remote'
    _pay_short = compact_pay(pay['lo'], pay['hi'], pay['unit']) if pay else None
    page_title = short_title(title, _pay_short, _where)

    # ---------- schema
    jp = {'@context': 'https://schema.org', '@type': 'JobPosting', 'title': nod(title),
          'description': job['desc'], 'datePosted': job['posted'], 'validThrough': VALID,
          'employmentType': etype,
          'hiringOrganization': {'@type': 'Organization', 'name': org, 'sameAs': ORG_URL[plat],
                                 'logo': f'{SITE}/assets/icons/{LOGO[plat]}'},
          **({'jobLocation': {'@type': 'Place', 'address': dict({'@type': 'PostalAddress'}, **job['onsite'])}}
             if job.get('onsite') else
             {'jobLocationType': 'TELECOMMUTE',
              'applicantLocationRequirements': [{'@type': 'Country', 'name': c} for c in cs]}),
          'identifier': {'@type': 'PropertyValue', 'name': Plat, 'value': str(job['id'])},
          'url': url}
    if pay and pay['schema']:
        jp['baseSalary'] = {'@type': 'MonetaryAmount', 'currency': 'USD',
                            'value': {'@type': 'QuantitativeValue', 'minValue': pay['lo'],
                                      'maxValue': pay['hi'], 'unitText': pay['unit']}}
    bc = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': f'{SITE}/'},
        {'@type': 'ListItem', 'position': 2, 'name': 'Jobs', 'item': f'{SITE}/jobs.html'},
        {'@type': 'ListItem', 'position': 3, 'name': nod(title), 'item': url}]}

    faq = [(f'How much does the {title} role pay?',
            f'{Plat} lists this {title} position at {pay["text"]}. Pay is set by {Plat} and your exact '
            f'offer depends on your experience and the scope of the work.' if pay else
            f'{Plat} does not publish a pay rate for this {title} position. Pay is shared during the '
            f'application process and depends on your experience and the scope of the work.'),
           (f'Is the {title} role remote, and can I work from home?',
            (f'No. {Plat} lists this {title} position as on-site in {onsite["addressLocality"]}, '
             f'{onsite["addressRegion"]}, so you need to be able to work in person there.') if onsite else
            (f'Yes. {Plat} lists this {title} position as fully remote, so you can work from home or '
             f'anywhere with a reliable computer and internet connection.')),
           (f'Is {title} full time or part time?',
            f'{Plat} lists this as a {type_word.lower()} remote role. Full details are in the role description above.'),
           (f'Which countries can apply for {title}?',
            (f'This is an on-site role in {onsite["addressLocality"]}, {onsite["addressRegion"]}. You must be '
             f'able to work in person at that location.') if onsite else
            (f'{Plat} lists this role with {country_faq(cs)}. Check the {Plat} listing for current '
             f'requirements before applying.') if cs == ['Worldwide'] else
            (f'{Plat} lists eligibility for {country_faq(cs)}. Check the {Plat} listing for current '
             f'requirements before applying.')),
           (f'Do I need experience to apply for {title}?',
            f'The requirements are listed in the role description above. {Plat} screens applicants '
            f'through its own process, and relevant skills or credentials strengthen your application.'),
           (f'How do I apply for the {title} role, and is it legit?',
            f'Use the apply button on this page to go straight to the official {Plat} listing. {Plat} '
            f'is a real hiring marketplace and applying is free. No legitimate employer charges you to apply.')]
    faq = [(nod(q), nod(a)) for q, a in faq]
    fq = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]}

    # ---------- body regions
    link = 'style="color:var(--link-color,#9ecbff)"'
    crumbs = (f'<nav class="breadcrumb" aria-label="Breadcrumb" style="max-width:900px;margin:0 auto 1rem;'
              f'font-size:.85rem;opacity:.75"><a href="/" {link}>Home</a> / <a href="/jobs.html" {link}>'
              f'Remote Jobs</a> / <span>{esc(title)}</span></nav>')
    chips = []
    if pay:
        chips.append(f'<span class="fact"><strong>Pay:</strong> {esc(pay["chip"])}</span>')
    chips.append(f'<span class="fact"><strong>Type:</strong> {type_word}</span>')
    chips.append('<span class="fact"><strong>Remote:</strong> No, on-site</span>' if onsite else
                 '<span class="fact"><strong>Remote:</strong> Yes</span>')
    glance = ('<div class="at-a-glance" style="margin:0.75rem 0 1.25rem; display:flex; flex-wrap:wrap; '
              'gap:0.75rem; font-size:0.95rem; color:var(--muted-text,#a0abd8);">' + ''.join(chips) + '</div>')
    tags = ''.join(f'<li class="tag">{esc(s)}</li>' for s in skills)
    details = [f'<li><strong>Pay:</strong> {esc(pay["text"])}</li>' if pay else
               '<li><strong>Pay:</strong> Shared during the application process</li>',
               f'<li><strong>Company:</strong> {esc(org)}</li>',
               f'<li><strong>Location:</strong> {esc(where)}</li>',
               f'<li><strong>Eligible locations:</strong> '
               f'{esc(where + " only (no remote option)" if onsite else country_visible(cs))}</li>',
               f'<li><strong>Platform:</strong> {Plat}</li>']
    apply = job['apply']
    cta = [f'<a class="btn btn-apply" href="{apply}" rel="noopener sponsored" target="_blank">Apply Now</a>']
    if plat == 'micro1':
        cta.append(f'<a class="btn btn-job" href="{M1_EXPLORE}" rel="noopener sponsored" target="_blank">Explore micro1</a>')
    elif plat == 'turing':
        cta.append(f'<a class="btn btn-job" href="{apply}" rel="noopener sponsored" target="_blank">Explore Turing</a>')
    cta.append('<a class=\'btn btn-job\' href="/jobs.html">Back to Jobs</a>')

    detail = ('<section class="job-detail">\n\n'
              f'<h1>{esc(title)}</h1>\n{glance}\n\n'
              f'<p class="meta">{esc(where)} &bull; {type_short} &bull; via {Plat}</p>\n'
              f'<h2>About this role</h2>\n{job["desc"]}\n'
              + (f'<h2>Key skills</h2><ul class="tags">{tags}</ul>\n' if tags else '') +
              '\n<h2>Details</h2>\n\n<ul class="extra">\n' + '\n'.join(details) + '\n</ul>\n\n'
              '<div class="cta-row">\n' + '\n'.join(cta) + '\n</div>\n</section>')

    a_style = 'style="color:var(--link-color,#9ecbff);text-decoration:none"'
    rel_items = ''.join(
        f'<li style="margin:0"><a href="/{s}.html" {a_style}>{esc(t)}</a> '
        f'<span style="opacity:.5;font-size:.85em">({p})</span></li>\n' for s, t, p in related)
    related_html = (
        '<section class="related-roles-seo" aria-label="Related roles" style="max-width:900px;margin:2rem auto 0;'
        'padding:1.5rem;border:1px solid var(--card-border,rgba(123,108,255,.18));border-radius:16px;'
        'background:var(--card-bg,rgba(18,18,55,.4))">\n'
        f'<h2 style="margin:0 0 1rem;font-size:1.15rem">Related {rel_label} roles</h2>\n'
        '<ul style="list-style:none;padding:0;margin:0;display:grid;gap:.6rem">\n' + rel_items + '</ul>\n'
        f'<p data-hublink="1" style="margin:1rem 0 0"><a href="/{hub}.html" style="color:var(--link-color,#9ecbff);'
        f'font-weight:600">Browse more {esc(hub_label)} remote jobs &rarr;</a></p>\n'
        '<p style="margin:.5rem 0 0"><a href="/jobs.html" style="color:var(--link-color,#9ecbff);font-weight:600">'
        'Browse all open roles &rarr;</a></p>\n</section>')

    sticky_meta = ' &bull; '.join(x for x in [esc(pay['text']) if pay else '', esc(where), type_word] if x)
    sticky = ('<div class="sticky-apply" id="stickyApply" aria-hidden="true">\n'
              '  <div class="sticky-apply__info">\n'
              f'    <span class="sticky-apply__role" id="stickyRole">{esc(title)}</span>\n'
              f'    <span class="sticky-apply__meta" id="stickyMeta">{sticky_meta}</span>\n'
              '  </div>\n  <div class="sticky-apply__actions">\n'
              f'    <a class="btn btn-apply" id="stickyPrimary" href="{apply}" target="_blank" '
              'rel="noopener sponsored">Start Application</a>\n  </div>\n</div>')
    faq_html = ('<section class="nl-jfaq"><h2>Frequently asked questions</h2>' +
                ''.join(f'<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>' for q, a in faq) +
                '</section>')

    # ---------- splice into the shell
    s = shell
    s = re.sub(r'<title>.*?</title>', lambda m: f'<title>{esc(page_title)}</title>', s, count=1, flags=re.S)

    def meta(attr, key, val, s):
        pat = r'<meta\s+%s="%s"\s+content="[^"]*"\s*/?>' % (attr, re.escape(key))
        new = f'<meta {attr}="{key}" content="{esc(val)}"/>'
        return re.sub(pat, lambda m: new, s, count=1) if re.search(pat, s) else s
    s = meta('name', 'description', meta_desc, s)
    s = meta('name', 'robots', 'index, follow', s)
    s = meta('property', 'og:title', page_title, s)
    s = meta('property', 'og:description', meta_desc, s)
    s = meta('property', 'og:url', url, s)
    s = meta('name', 'twitter:title', page_title, s)
    s = meta('name', 'twitter:description', meta_desc, s)
    s = re.sub(r'<link rel="canonical" href="[^"]*"\s*/?>', lambda m: f'<link rel="canonical" href="{url}"/>', s, count=1)

    blocks = {'JobPosting': ldjson(jp), 'BreadcrumbList': ldjson(bc), 'FAQPage': ldjson(fq)}

    def swap_ld(m):
        try:
            t = json.loads(m.group(1)).get('@type')
        except Exception:
            return m.group(0)
        return blocks.pop(t, '') if t in ('JobPosting', 'BreadcrumbList', 'FAQPage') else m.group(0)
    s = re.sub(r'<script type="application/ld\+json">(.*?)</script>', swap_ld, s, flags=re.S)
    if blocks:
        s = s.replace('</head>', ''.join(blocks.values()) + '\n</head>', 1)

    s = re.sub(r'<nav class="breadcrumb".*?</nav>', lambda m: crumbs, s, count=1, flags=re.S)
    s = re.sub(r'<section class="job-detail">.*?</section>', lambda m: detail, s, count=1, flags=re.S)
    s = re.sub(r'<section class="related-roles-seo".*?</section>', lambda m: related_html, s, count=1, flags=re.S)
    # info </div> is followed by the actions <div>, so the first "</div></div>"
    # pair is actions-close + bar-close: exactly the sticky block
    s = re.sub(r'<div class="sticky-apply" id="stickyApply".*?</div>\s*</div>', lambda m: sticky, s, count=1, flags=re.S)
    if re.search(r'<section class="nl-jfaq">', s):
        s = re.sub(r'<section class="nl-jfaq">.*?</section>', lambda m: faq_html, s, count=1, flags=re.S)
    else:
        # Mercor / Turing layouts have no visible FAQ; Google requires FAQPage
        # markup to be visible, so place it right after the related roles
        s = s.replace('</section>\n\n<div class="notify-block"', '</section>\n' + faq_html + '\n\n<div class="notify-block"', 1) \
            if '</section>\n\n<div class="notify-block"' in s else \
            re.sub(r'(<section class="related-roles-seo".*?</section>)', lambda m: m.group(1) + '\n' + faq_html, s, count=1, flags=re.S)
    s = re.sub(r'\s*<p class="nl-(?:lang|guide)-link"[^>]*>.*?</p>', '', s, flags=re.S)
    s = re.sub(r'\s*<p class="nl-expired".*?</p>', '', s, flags=re.S)
    return s


LABEL_SOUP = re.compile(
    r'^\s*(?:Job\s*Title|Job\s*Type|Role|Position|Location|Employment\s*Type|'
    r'Department|Company|Overview|About\s+the\s+role|Your\s+Role|Summary)\s*:\s*',
    re.I)


def card_summary(desc, limit=150):
    """The first sentence a human would actually read.

    micro1 and Turing descriptions open with a stack of labels: "Job Title:
    Strategic Project Lead, Robotics Job Type: Full-time Location: Remote Your
    Role: ..." On a phone card that is the whole visible excerpt spent
    repeating the title and two facts already shown as chips.

    Three things get stripped, in order: the label stack, the orphan value a
    stripped label left behind ("Remote"), and a bare section heading ("The
    Role", "Overview"). Entities are unescaped first, because the source is
    already-escaped page HTML and escaping it again produced "You&#x27;ll".
    """
    # unescape until stable: some stored descriptions are double-escaped
    # ("&amp;#x27;"), so a single pass still leaves "&#x27;" on the card
    s = plain(desc, 6000)
    for _ in range(3):
        u = html.unescape(s)
        if u == s:
            break
        s = u
    for _ in range(10):
        m = LABEL_SOUP.match(s)
        if not m:
            break
        rest = s[m.end():]
        nxt = re.search(r'(?=\b(?:Job\s*Title|Job\s*Type|Role|Position|Location|'
                        r'Employment\s*Type|Department|Company|Overview|Your\s*Role|'
                        r'About\s+the\s+role|Responsibilities|Summary)\s*:)', rest, re.I)
        s = (rest[nxt.start():] if nxt else rest).strip()
    # orphan values and bare headings a stripped label can leave in front
    for _ in range(4):
        s2 = re.sub(r'^(?:Remote|Hybrid|On[- ]site|Worldwide|Full[- ]time|Part[- ]time|'
                    r'Contract|Freelance|Anywhere|Global|The\s+Role|Role\s+Overview|'
                    r'Overview|About\s+(?:the\s+)?(?:role|job|us)|Description|'
                    r'Responsibilities|Summary|Introduction)\b[\s:.,-]*', '', s, flags=re.I).strip()
        if s2 == s:
            break
        s = s2
    s = s or html.unescape(plain(desc, limit))
    if len(s) <= limit:
        return s
    return s[:limit].rsplit(' ', 1)[0] + '...'


def posted_phrase(posted):
    """'Posted today' / 'Posted 3 days ago' / a date once it stops being news."""
    try:
        d = datetime.date.fromisoformat(str(posted)[:10])
    except Exception:
        return ''
    n = (datetime.date.today() - d).days
    if n <= 0:
        return 'Posted today'
    if n == 1:
        return 'Posted yesterday'
    if n < 14:
        return f'Posted {n} days ago'
    return 'Posted ' + d.strftime('%d %b %Y').lstrip('0')


def build_card(job):
    plat = job['platform']
    Plat = {'micro1': 'micro1', 'mercor': 'Mercor', 'turing': 'Turing'}[plat]
    cls = HUB.get(job['field'], HUB['general'])[2]
    kind = 'fulltime' if job['etype'] == 'FULL_TIME' else 'contract'
    where = (esc(job['onsite']['addressLocality']) + ' (on-site)') if job.get('onsite') else 'Remote'
    if plat == 'mercor' and job['countries'] == ['United States']:
        where = 'United States'
    # Mercor cards route through the job page (attribution stays on our page)
    apply = f'/{job["slug"]}.html' if plat == 'mercor' else job['apply']
    extra = '' if plat == 'mercor' else ' rel="noopener sponsored" target="_blank"'

    # The card used to open with a meta line, then "Company: X - JobHub by
    # NeonLabs", then a status pill, and only then the job title, followed by
    # a label-soup excerpt and a tag row repeating the meta line word for
    # word. On a phone that reads as a wall of text with the one thing the
    # reader is scanning for, the role and the rate, buried in the middle.
    # Order now follows what a job seeker actually decides on: role, rate,
    # freshness, then the detail. Every class another script binds to is kept:
    # .summary (search.js, nl-saved-js, nl-morefilters-js), .meta and .tag
    # (search.js, nl-views-js), .job-status, .btn-job, .btn-apply.
    pay = (f'<p class="summary pay-line">{esc(job["pay"]["chip"])}</p>\n'
           if job['pay'] else '<p class="summary pay-line pay-none">Rate not published</p>\n')
    posted = posted_phrase(job.get('posted'))
    fresh = ' is-fresh' if posted in ('Posted today', 'Posted yesterday') else ''
    return (f'<div class="card job {cls}" data-source="{plat}" data-kind="{kind}">\n'
            f'<h3><img alt="{Plat} logo" class="icon" loading="lazy" width="24" height="24" '
            f'src="assets/icons/{LOGO[plat]}" decoding="async"> {esc(job["title"])}</h3>\n'
            f'{pay}'
            f'<p class="meta{fresh}">{posted}</p>\n'
            f'<div class="tags"><span class="tag">{where}</span>'
            f'<span class="tag">{"Full-time" if kind == "fulltime" else "Contract"}</span>'
            f'<span class="tag">{Plat}</span></div>\n'
            f'<p class="summary card-excerpt">{esc(card_summary(job["desc"]))}</p>\n'
            '<div class="card-actions">\n'
            f'<a class="btn btn-job" href="/{job["slug"]}.html">View Details</a>\n'
            f'<a class="btn btn-apply" href="{apply}"{extra}>Apply</a>\n</div>\n</div>\n')


# ---------------------------------------------------------------- Turing regions
EUROPE = ['Austria', 'Belgium', 'Bulgaria', 'Croatia', 'Czechia', 'Denmark', 'Estonia', 'Finland',
          'France', 'Germany', 'Greece', 'Hungary', 'Ireland', 'Italy', 'Latvia', 'Lithuania',
          'Netherlands', 'Norway', 'Poland', 'Portugal', 'Romania', 'Slovakia', 'Slovenia', 'Spain',
          'Sweden', 'Switzerland', 'United Kingdom']
LATAM_T = ['Argentina', 'Brazil', 'Chile', 'Colombia', 'Costa Rica', 'Mexico', 'Peru', 'Uruguay']
REGION = [  # (pattern, countries); order is the order they are listed on the page
    (r'\bnorth america\b|\bnamer\b|\bna\b', ['United States', 'Canada', 'Mexico']),
    (r'\busa?\b|\bu\.s\.a?\b|\bunited states\b', ['United States']),
    (r'\bcanada\b', ['Canada']),
    (r'\blatam\b|\blatin america\b', LATAM_T),
    (r'\buk\b|\bunited kingdom\b', ['United Kingdom']),
    (r'\bweu\b|\bwestern europe\b', ['Austria', 'Belgium', 'France', 'Germany', 'Ireland', 'Italy',
                                        'Netherlands', 'Portugal', 'Spain', 'Switzerland', 'United Kingdom']),
    (r'(?<!western )\beurope\b|\beu\b|\bemea\b', EUROPE),
    (r'\bindia\b', ['India']),
]
COUNTRY_NAMES = sorted(set(list(ISO3.values()) + EUROPE + LATAM_T + [
    'Bangladesh', 'Ghana', 'Ethiopia', 'Morocco', 'Tunisia', 'Algeria', 'Sri Lanka', 'Nepal',
    'Uganda', 'Tanzania', 'Rwanda', 'Cameroon', 'Senegal', 'Jordan', 'Lebanon', 'Saudi Arabia',
    'Qatar', 'Kuwait', 'Bahrain', 'Oman', 'Kazakhstan', 'Uzbekistan', 'Russia', 'Belarus',
    'Serbia', 'Bosnia', 'Albania', 'North Macedonia', 'Moldova', 'Georgia', 'Armenia',
    'Azerbaijan', 'Venezuela', 'Ecuador', 'Bolivia', 'Paraguay', 'Guatemala', 'Honduras',
    'Dominican Republic', 'Panama', 'El Salvador', 'Nicaragua', 'Jamaica']), key=len, reverse=True)
BROAD = r'\bapac\b|\bmea\b|\basia\b|\bafrica\b|\bglobal\b|\bworldwide\b|\banywhere\b'


def _location_phrases(title, desc_html):
    """Only text that talks about WHERE someone must be, never the subject."""
    title = re.sub(r'(?i)\b(?:us|u\.s\.|american)\s+english\b|\benglish\s*[-(]?\s*(?:us|u\.s\.)\b\)?',
                   'English', title)
    out = re.findall(r'\(([^)]{1,60})\)', title)                      # "(LATAM, US)"
    out += re.findall(r'[-,]\s*((?:US|USA|LATAM|UK|Europe)[^,()]{0,20})$', title.strip())   # "... - US"
    out += re.findall(r'\b((?:US|USA)\s+only)\b', title, re.I)
    out += re.findall(r'\bUSA?$', title.strip())
    body = plain(desc_html)
    out.append(location_line(desc_html))
    out += re.findall(r'(?:must be|currently|should be)\s+(?:currently\s+)?(?:based|located|residing)\s+'
                      r'(?:in|out of)\s+([^.;]{2,70})', body, re.I)
    out += re.findall(r'\b((?:US|USA|U\.S\.)[- ]based)\b', body)
    out += re.findall(r'\b(United States only|US only)\b', body, re.I)
    return [x for x in out if x and x.strip()]


def turing_regions(title, desc_html):
    """-> (countries, evidence). Unrestricted -> (['Worldwide'], '')."""
    phrases = _location_phrases(title, desc_html)
    blob = ' | '.join(phrases)
    # "US English" / "English (US)" is a dialect, not where the person lives
    low = re.sub(r'\b(?:us|u\.s\.|american)\s+english\b|\benglish\s*[-(]?\s*(?:us|u\.s\.)\b\)?', ' ', blob.lower())
    if re.search(r'on-?site|hybrid|in-office', low) and 'remote' not in low:
        return 'ONSITE', blob
    hits = []
    pos = {}
    for c in COUNTRY_NAMES:
        m = re.search(r'\b' + re.escape(c.lower()) + r'\b', low)
        if m:
            pos[c] = m.start()
    named = sorted(pos, key=pos.get)          # the listing's own order
    if len(named) >= 2:          # an explicit list of countries wins over region words
        hits.append(named)
    for pat, cs in REGION:
        if re.search(pat, low):
            hits.append(cs)
    if not hits or re.search(BROAD, low):
        return ['Worldwide'], blob
    seen, out = set(), []
    for cs in hits:
        for c in cs:
            if c not in seen:
                seen.add(c); out.append(c)
    return out, blob


def turing_countries(title, desc_html):   # noqa: F811  (supersedes the simple rule above)
    return turing_regions(title, desc_html)[0]


CITY = {'san francisco': ('San Francisco', 'CA', 'US'), 'new york': ('New York', 'NY', 'US'),
        'washington, d.c.': ('Washington', 'DC', 'US'), 'washington dc': ('Washington', 'DC', 'US')}


def onsite_address(loc):
    """'On-site, San Francisco' -> PostalAddress fields, or None if the city is not known."""
    l = (loc or '').lower()
    for k, (city, region, country) in CITY.items():
        if k in l:
            return {'addressLocality': city, 'addressRegion': region, 'addressCountry': country}
    return None


# ---------------------------------------------------------------- short titles
def compact_money(v):
    v = float(v)
    if v >= 1e6:
        s = f'{v / 1e6:.1f}'.rstrip('0').rstrip('.') + 'M'
    elif v >= 1e4:
        s = f'{v / 1e3:.0f}K'
    else:
        s = f'{v:,.0f}' if v == int(v) else f'{v:,.2f}'
    return '$' + s


def compact_pay(lo, hi, unit):
    suf = {'HOUR': '/hr', 'YEAR': '/yr', 'MONTH': '/mo', 'TASK': '/task', 'ONETIME': ''}.get(unit, '')
    a, b = compact_money(lo), compact_money(hi)
    return (a if a == b else f'{a}-{b}') + suf


def short_title(role, pay_short=None, where='Remote', limit=60):
    """'<role> - <pay> <where> | NeonLabs' in <= limit rendered chars.

    The role name is what makes a title unique, so it is protected first:
    full role + pay, else full role alone, else the role cut at a word
    boundary with no pay (cutting the tail of a role is what makes several
    'Subject Matter Expert, ...' pages collide)."""
    role = nod(html.unescape(role)).strip()
    tail = f' - {where} | NeonLabs'
    if pay_short and len(role) + len(f' - {pay_short} {where} | NeonLabs') <= limit:
        return role + f' - {pay_short} {where} | NeonLabs'
    # A long role name used to push the rate out of the title entirely. On a
    # job query the rate is worth more than the brand suffix: nobody searching
    # "arabic linguistic expert pay" is looking for NeonLabs by name, and
    # Google bolds the dollar figure. So the suffix yields the room first and
    # the role name is still never cut to make space.
    if pay_short and len(role) + len(f' - {pay_short} {where}') <= limit:
        return role + f' - {pay_short} {where}'
    if len(role) + len(tail) <= limit:
        return role + tail
    room = limit - len(tail)
    r = role[:room + 1].rsplit(' ', 1)[0]
    r = re.sub(r'[\s,/&(:;-]+$', '', r)
    if r.count('(') > r.count(')'):
        r = r[:r.rfind('(')].rstrip(' ,-/')
    return r + tail
