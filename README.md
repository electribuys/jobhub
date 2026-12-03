# JobHub

A remote job board for AI training and expert work. Over 1,500 live listings from Mercor, Turing, micro1, Handshake and other platforms, refreshed every week.

**Live:** [neonlabshub.com/jobs](https://neonlabshub.com/jobs)

![JobHub board](screenshots/jobs.png)

## How it works

It's a static site with a Python pipeline behind it. No database and no server to keep running.

1. **Import.** New listings come in from each platform's feed and get turned into a job page (title, pay, location rules, skills, FAQ).
2. **Generate.** Every job page carries Google `JobPosting` structured data, so listings can show up in Google Jobs.
3. **Verify.** Before every deploy, validators check every page: pay matches the source in all 7 places it appears, the apply link matches the job, country rules are right, and there are no duplicates or broken schema.
4. **Retire.** Closed jobs get marked noindex and moved to an archive instead of turning into 404s.
5. **Index.** New URLs go to Google's Indexing API (within its daily quota) and to IndexNow (Bing, Yahoo, DuckDuckGo).
6. **Distribute.** New jobs post to Discord and Telegram automatically.

The site also has a pay index, a job-match quiz and an eligibility checker built from the same data.

## What's in this repo

A selection of the real pipeline code. Platform logins, referral links and API keys are left out.

```
automation/
  jobgen.py               builds a job page from a listing
  import-new-jobs.py      imports a platform feed, skips duplicates
  validate-jobs.py        per-page checks, blocks the deploy on errors
  verify-jobs-deep.py     cross-checks every page against the source feed
  build-jobs-sitemap.py   jobs sitemap with correct lastmod dates
  build-job-feed.py       XML feed for job aggregators
  check-crawl-health.py   catches duplicate URLs that waste crawl budget
  job-matcher.py          matches a person's skills to open jobs
indexing/
  submit-to-google.js     Google Indexing API, quota-aware, resumable
  submit-indexnow.js      IndexNow for Bing, Yahoo, DuckDuckGo
examples/
  sample-job-page.html    one generated job page
```

## Stack

Python, JavaScript (Node.js), HTML/CSS, JSON-LD structured data, Google Indexing API, IndexNow, Netlify.

## Screenshots

| Job page | Pay index |
|---|---|
| ![Job page](screenshots/jobpage.png) | ![Pay index](screenshots/payindex.png) |

Shared for portfolio review. All rights reserved.
