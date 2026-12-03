#!/usr/bin/env python3
"""Job matching over jobs.json. The only component allowed to name a real job.

The single worst thing a job bot can do is invent a role or a rate. A confident
"Dermatology Evaluator, $250/hr" that does not exist costs a user an afternoon
and costs us them permanently. So the rule this module exists to enforce is:

    the language model talks, this module decides what is true.

Every job the bot mentions must come out of a function here. Nothing is ever
described from the model's own memory, because the model has no way to know
whether a role closed yesterday.

Freshness is checked on load, not trusted. jobs.json carries a `generated`
timestamp and this refuses to serve anything older than MAX_AGE_HOURS, because
serving a stale board is the same failure as inventing one, just slower.

Usage:
    from matcher import Matcher
    m = Matcher()                       # raises if the data is stale
    m.search(field="medical", min_pay=80, limit=5)
    m.similar_to("micro1-cad-expert")   # "you applied to X, you may like Y"
"""
import json, os, re, math, datetime, urllib.request

DATA_URL = "https://neonlabshub.com/jobs.json"
LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs.cache.json")
# The repo copy, used when the file has not been deployed yet. Kept last in the
# chain on purpose: it lives on an external drive that is often unmounted, so it
# is a development convenience, never the production source.
REPO = os.environ.get("JOBS_JSON", "jobs.json")
MAX_AGE_HOURS = 72          # a board older than this is not safe to recommend from

FIELDS = ["medical","legal","finance","engineering","science","safety",
          "language","writing","design","business","data","general"]

class StaleData(Exception):
    pass

class Matcher:
    def __init__(self, path=None, allow_stale=False, refresh=True):
        doc = None
        if refresh:
            try:
                raw = urllib.request.urlopen(
                    urllib.request.Request(DATA_URL, headers={"User-Agent":"NeonLabsJobBot/1.0"}),
                    timeout=30).read()
                doc = json.loads(raw)
                open(LOCAL, "wb").write(raw)      # cache so a network blip is survivable
            except Exception:
                doc = None
        if doc is None:
            for src in [path, LOCAL, REPO]:
                if src and os.path.exists(src):
                    doc = json.load(open(src, encoding="utf-8"))
                    break
        if doc is None:
            raise StaleData(
                "no jobs data available: network failed, no cache, no repo copy. "
                "Refusing to run rather than recommending nothing or guessing.")

        self.generated = datetime.datetime.fromisoformat(doc["generated"])
        self.age_hours = (datetime.datetime.now() - self.generated).total_seconds() / 3600
        if self.age_hours > MAX_AGE_HOURS and not allow_stale:
            raise StaleData(
                f"jobs.json is {self.age_hours:.0f}h old (limit {MAX_AGE_HOURS}h). "
                "Refusing to recommend, because roles may have closed.")
        self.jobs = doc["jobs"]

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _hourly(j):
        """Comparable hourly figure, or None. Salaries are not converted:
        an invented hourly rate from an annual figure is exactly the kind of
        made-up number this module exists to prevent."""
        if j.get("pay_unit") == "hour" and j.get("pay_max"):
            return j["pay_max"]
        return None

    def _tokens(self, s):
        # 2 chars, not 3. At 3 the whole filter silently switched off for
        # ["UX"], ["QA"], ["AI"], ["HR"]: the token set came out empty, the
        # `if kw` guard was skipped, and the search returned all 1252 jobs
        # sorted by pay. A "UX" query answered with a $400/hr M&A attorney.
        return set(re.findall(r"[a-z0-9]{2,}", (s or "").lower()))

    # ---------------------------------------------------------------- search
    def search(self, field=None, min_pay=None, keywords=None, platform=None,
               limit=5, exclude=()):
        """Live roles matching the filters, best paying first.

        Returns [] rather than falling back to loosely related roles. A bot that
        pads an empty result with near-misses teaches people to distrust it.
        """
        if field is not None:
            field = field.strip().lower()
            if field not in FIELDS:
                raise ValueError(
                    f"unknown field {field!r}. A silent empty result here reads "
                    f"as 'no jobs exist', which is a different and wrong answer. "
                    f"Valid: {', '.join(FIELDS)}")
        out = []
        kw = self._tokens(" ".join(keywords)) if keywords else set()
        for j in self.jobs:
            if j["slug"] in exclude:
                continue
            if field and j["field"] != field:
                continue
            if platform and platform.lower() not in j["platform"].lower():
                continue
            if min_pay is not None:
                h = self._hourly(j)
                if h is None or h < min_pay:
                    continue
            if kw:
                title_tokens = self._tokens(j["title"])
                # substring fallback catches tokens fused into other words
                # ("ux" inside "UX/UI"), which token equality alone misses
                if not (kw & title_tokens) and not any(
                        k in j["title"].lower() for k in kw if len(k) > 2):
                    continue
            out.append(j)
        out.sort(key=lambda j: (self._hourly(j) or 0), reverse=True)
        return out[:limit]

    # ------------------------------------------------------- recommendations
    def similar_to(self, slug, limit=4):
        """Roles resembling one the person already engaged with.

        Scored on field, pay band and platform rather than title wording, since
        titles on this board repeat heavily ("Domain Expert - X") and would make
        everything look similar to everything.
        """
        src = next((j for j in self.jobs if j["slug"] == slug), None)
        if not src:
            return []
        sh = self._hourly(src)
        scored = []
        for j in self.jobs:
            if j["slug"] == slug:
                continue
            s = 0.0
            if j["field"] == src["field"]:
                s += 3.0
            jh = self._hourly(j)
            if sh and jh:
                # within 40% of the original rate reads as "comparable money"
                ratio = min(sh, jh) / max(sh, jh)
                s += 2.5 * ratio if ratio > 0.6 else 0
            if j["platform"] == src["platform"]:
                s += 0.5
            overlap = self._tokens(src["title"]) & self._tokens(j["title"])
            s += min(len(overlap), 3) * 0.4
            if s > 0:
                scored.append((s, j))
        scored.sort(key=lambda x: (-x[0], -(self._hourly(x[1]) or 0)))
        # The board carries 76 duplicate titles (10x "Python Developer"), so an
        # unfiltered list can show the same role four times and read as broken.
        out, seen_titles = [], {src["title"].lower()}
        for _, j in scored:
            t = j["title"].lower()
            if t in seen_titles:
                continue
            seen_titles.add(t)
            out.append(j)
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------ formatting
    def describe(self, j):
        """One-line summary. The ONLY place a job is turned into prose, so a
        rate can never be paraphrased into something the listing does not say."""
        if j.get("pay_max") and j.get("pay_unit") == "hour":
            lo, hi = j.get("pay_min"), j["pay_max"]
            pay = f"${lo:.0f} to ${hi:.0f}/hr" if lo and lo != hi else f"${hi:.0f}/hr"
        elif j.get("pay_max") and j.get("pay_unit") == "year":
            lo, hi = j.get("pay_min"), j["pay_max"]
            # print both ends. Showing only the max turned a $200k-$280k role
            # into "$280,000/yr", overstating 33 listings in the one module
            # whose job is to never overstate a rate.
            pay = f"${lo:,.0f} to ${hi:,.0f}/yr" if lo and lo != hi else f"${hi:,.0f}/yr"
        else:
            pay = "rate not published"
        return f"{j['title']} | {pay} | {j['platform']} | {j['url']}"

    def field_stats(self, field=None):
        """Median and top hourly rate for one field, or the whole board.

        Added because the system prompt held up "across 76 live medical listings
        the median top rate is $90/hr" as the house style, while the only stats
        tool covered the whole board and could not be narrowed. The prompt was
        therefore modelling a number the bot had no way to obtain, which is the
        exact fabrication the architecture exists to prevent. Now it is real.
        """
        pool = [j for j in self.jobs if (field is None or j["field"] == field)]
        paid = sorted(p for p in (self._hourly(j) for j in pool) if p)
        return {"field": field or "all", "listings": len(pool),
                "with_rate": len(paid),
                "median_top_hourly": paid[len(paid)//2] if paid else None,
                "max_hourly": paid[-1] if paid else None}

    def stats(self):
        paid = [self._hourly(j) for j in self.jobs]
        paid = sorted(p for p in paid if p)
        return {"total": len(self.jobs), "with_rate": len(paid),
                "median_top": paid[len(paid)//2] if paid else None,
                "max": paid[-1] if paid else None,
                "age_hours": round(self.age_hours, 1)}

if __name__ == "__main__":
    m = Matcher()
    print("stats:", m.stats())
    print("\nmedical, $80+/hr:")
    for j in m.search(field="medical", min_pay=80, limit=4):
        print("  ", m.describe(j)[:104])
    print("\nsimilar to a micro1 CAD role:")
    for j in m.similar_to("micro1-cad-expert", limit=4):
        print("  ", m.describe(j)[:104])
