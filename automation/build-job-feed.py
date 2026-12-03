#!/usr/bin/env python3
"""
Build an Indeed-format XML job feed from every JobPosting page on the site.
Reads the JobPosting JSON-LD we already generate, so it stays in sync with the pages.
Output: jobs-feed.xml in the repo root (host it at https://neonlabshub.com/jobs-feed.xml).
The same XML format is accepted by many job boards, not just Indeed.

Run:  python3 automation/build-job-feed.py
"""
import os, re, json, glob, html, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://neonlabshub.com"
OUT  = os.path.join(ROOT, "jobs-feed.xml")
TODAY = datetime.date.today()   # never hardcode: a pinned cutoff ships expired jobs

def find_jobposting(h):
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', h, re.S):
        blob = m.group(1)
        if '"JobPosting"' not in blob:
            continue
        try:
            d = json.loads(blob)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("@type") == "JobPosting":
            return d
    return None

def canonical(h, fallback):
    m = re.search(r'<link rel="canonical" href="([^"]+)"', h)
    return m.group(1) if m else fallback

def salary_text(d):
    bs = d.get("baseSalary")
    if not isinstance(bs, dict):
        return ""
    v = bs.get("value", {})
    mn, mx = v.get("minValue"), v.get("maxValue")
    unit = {"HOUR": "/hr", "YEAR": "/yr", "MONTH": "/mo", "WEEK": "/wk", "DAY": "/day"}.get(v.get("unitText"), "")
    def money(x):
        try: x = float(x)
        except: return None
        return "$%s" % (("%.0f" % x) if x == int(x) else ("%.2f" % x))
    a, b = money(mn), money(mx)
    if a and b and a != b: return f"{a} to {b}{unit}"
    return (b or a or "") + (unit if (a or b) else "")

def jobtype(d):
    et = d.get("employmentType")
    et = et if isinstance(et, list) else [et]
    et = [str(x).upper() for x in et if x]
    if "FULL_TIME" in et: return "fulltime"
    if "PART_TIME" in et: return "parttime"
    if "CONTRACTOR" in et: return "contract"
    if "TEMPORARY" in et: return "temporary"
    if "INTERN" in et:    return "internship"
    return "contract"

def cd(s):
    return "<![CDATA[%s]]>" % ("" if s is None else str(s))

# Aggregators geocode city+state+country. Every remote role used to go out as
# city "Remote", state "", country "US", which is not a resolvable place: the
# partners reported seeing only the 3 ads that carried a real city (San
# Francisco x2, Washington DC) as US and bucketing the other 1,425 as non-US or
# unknown. The pages already carry the truth in JSON-LD
# applicantLocationRequirements, so the feed reads it instead of guessing:
# nationwide-remote ads go out as city "United States" (the convention the
# aggregators resolve to a country-level location), and a role that is NOT open
# to the US goes out under the country that may actually apply, which also
# stops 70 ads claiming US eligibility they do not have.
ISO = {
 'Albania':'AL','Algeria':'DZ','Argentina':'AR','Australia':'AU','Austria':'AT','Bahrain':'BH',
 'Bangladesh':'BD','Belarus':'BY','Belgium':'BE','Bolivia':'BO','Bosnia and Herzegovina':'BA',
 'Brazil':'BR','Bulgaria':'BG','Canada':'CA','Chile':'CL','Colombia':'CO','Costa Rica':'CR',
 'Croatia':'HR','Cuba':'CU','Czechia':'CZ','Denmark':'DK','Dominican Republic':'DO','Ecuador':'EC',
 'Egypt':'EG','El Salvador':'SV','Estonia':'EE','Ethiopia':'ET','Finland':'FI','France':'FR',
 'Germany':'DE','Ghana':'GH','Greece':'GR','Guatemala':'GT','Guyana':'GY','Honduras':'HN',
 'Hong Kong':'HK','Hungary':'HU','Iceland':'IS','India':'IN','Indonesia':'ID','Iraq':'IQ',
 'Ireland':'IE','Italy':'IT','Japan':'JP','Jordan':'JO','Kazakhstan':'KZ','Kenya':'KE',
 'Kosovo':'XK','Kuwait':'KW','Kyrgyzstan':'KG','Latvia':'LV','Lebanon':'LB','Libya':'LY',
 'Liechtenstein':'LI','Lithuania':'LT','Luxembourg':'LU','Malaysia':'MY','Malta':'MT',
 'Mexico':'MX','Moldova':'MD','Monaco':'MC','Morocco':'MA','Netherlands':'NL','New Zealand':'NZ',
 'Nicaragua':'NI','Nigeria':'NG','North Macedonia':'MK','Norway':'NO','Oman':'OM','Pakistan':'PK',
 'Palestine':'PS','Panama':'PA','Paraguay':'PY','Peru':'PE','Philippines':'PH','Poland':'PL',
 'Portugal':'PT','Qatar':'QA','Romania':'RO','Russia':'RU','San Marino':'SM','Saudi Arabia':'SA',
 'Serbia':'RS','Singapore':'SG','Slovakia':'SK','Slovenia':'SI','South Africa':'ZA','Spain':'ES',
 'Sri Lanka':'LK','Sweden':'SE','Switzerland':'CH','Taiwan':'TW','Thailand':'TH','Tunisia':'TN',
 'Turkey':'TR','United Arab Emirates':'AE','United Kingdom':'GB','United States':'US',
 'Uruguay':'UY','Uzbekistan':'UZ','Venezuela':'VE','Vietnam':'VN',
}

def feed_location(d, loc):
    """(city, state, country) an aggregator can actually resolve."""
    city = (loc.get("addressLocality") or "").strip()
    if city and city.lower() not in ("remote", "anywhere", "worldwide"):
        return city, (loc.get("addressRegion") or ""), (loc.get("addressCountry") or "US")
    alr = d.get("applicantLocationRequirements") or []
    if not isinstance(alr, list):
        alr = [alr]
    names = {x.get("name", "") for x in alr if isinstance(x, dict)}
    # "Worldwide", an empty requirement, or any US wording all include the US
    if not names or "Worldwide" in names or any("United States" in n or n.startswith("US") for n in names):
        return "United States", "", "US"
    for n in sorted(names):
        if n in ISO:
            return n, "", ISO[n]
    return "United States", "", "US"

def main():
    jobs = []
    for f in sorted(glob.glob(os.path.join(ROOT, "*.html"))):
        base = os.path.basename(f)
        if base.startswith("._"):
            continue
        try:
            h = open(f, encoding="utf-8", errors="ignore").read()
        except Exception:
            continue
        d = find_jobposting(h)
        if not d:
            continue
        # never feed a closed role to a job board
        if re.search(r'name="robots"[^>]+noindex', h, re.I):
            continue
        vt = str(d.get("validThrough", ""))[:10]
        try:
            if vt and datetime.date.fromisoformat(vt) < TODAY:
                continue
        except Exception:
            pass
        def first(x):
            return x[0] if isinstance(x, list) and x else (x if not isinstance(x, list) else {})
        url = canonical(h, f"{SITE}/{base}")
        org = first(d.get("hiringOrganization", {})) or {}
        if not isinstance(org, dict): org = {}
        jl = first(d.get("jobLocation") or {})
        loc = (jl.get("address") if isinstance(jl, dict) else {}) or {}
        if not isinstance(loc, dict): loc = {}
        ref = (d.get("identifier") or {}).get("value") or base.replace(".html", "")
        _city, _state, _country = feed_location(d, loc)
        jobs.append({
            "title": d.get("title", ""),
            "date": d.get("datePosted", ""),
            "ref": ref,
            "url": url,
            "company": org.get("name", "NeonLabs Job Hub"),
            "city": _city,
            "state": _state,
            "country": _country,
            "desc": d.get("description", ""),
            "salary": salary_text(d),
            "jobtype": jobtype(d),
            "remote": "Fully remote" if d.get("jobLocationType") == "TELECOMMUTE" else "",
            "platform": ("micro1" if base.startswith("micro1-") else
                         "Terac" if base.startswith("terac-") else
                         "Mercor" if "mercor.com" in h else
                         "Turing" if "turing.com/r/" in h else
                         "Handshake" if "joinhandshake" in h else ""),
        })

    # de-dup by url
    seen, uniq = set(), []
    for j in jobs:
        if j["url"] in seen: continue
        seen.add(j["url"]); uniq.append(j)

    build_date = datetime.date.today().isoformat()  # stamped at build time so aggregators see a fresh feed
    parts = ['<?xml version="1.0" encoding="utf-8"?>', "<source>",
             f"  <publisher>NeonLabs Job Hub</publisher>",
             f"  <publisherurl>{SITE}</publisherurl>",
             f"  <lastBuildDate>{build_date}</lastBuildDate>"]
    for j in uniq:
        parts.append("  <job>")
        parts.append(f"    <title>{cd(j['title'])}</title>")
        parts.append(f"    <date>{cd(j['date'])}</date>")
        parts.append(f"    <referencenumber>{cd(j['ref'])}</referencenumber>")
        parts.append(f"    <url>{cd(j['url'])}</url>")
        parts.append(f"    <company>{cd(j['company'])}</company>")
        parts.append(f"    <city>{cd(j['city'])}</city>")
        parts.append(f"    <state>{cd(j['state'])}</state>")
        parts.append(f"    <country>{cd(j['country'])}</country>")
        parts.append(f"    <jobtype>{cd(j['jobtype'])}</jobtype>")
        if j["remote"]:
            parts.append(f"    <remotetype>{cd(j['remote'])}</remotetype>")
        if j["salary"]:
            parts.append(f"    <salary>{cd(j['salary'])}</salary>")
        if j.get("platform"):
            parts.append(f"    <platform>{cd(j['platform'])}</platform>")
        parts.append(f"    <description>{cd(j['desc'])}</description>")
        parts.append("  </job>")
    parts.append("</source>")
    open(OUT, "w", encoding="utf-8").write("\n".join(parts))
    print(f"Wrote {OUT} with {len(uniq)} jobs.")

if __name__ == "__main__":
    main()
