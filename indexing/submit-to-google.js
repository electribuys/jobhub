#!/usr/bin/env node
/**
 * Google Indexing API submitter for JobPosting pages.
 * Self-contained (no npm install): uses Node's built-in crypto + fetch (Node 18+).
 *
 * Setup (one time): see README.md in this folder:
 *   1. Create a Google Cloud project, enable "Web Search Indexing API".
 *   2. Create a Service Account, add a JSON key, download it as service-account.json into THIS folder.
 *   3. In Google Search Console (Settings -> Users and permissions) add the service account's
 *      email (client_email from the JSON) as an OWNER of neonlabshub.com.
 *
 * Run:
 *   node submit-to-google.js                # submits up to 190 URLs, then stops (daily quota is 200)
 *   node submit-to-google.js --limit 50     # submit fewer
 *   node submit-to-google.js --type deleted # notify removal instead of update
 *
 * Progress is tracked in urls.done.txt so re-running the next day continues where it left off.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const DIR = __dirname;
const KEY_PATH = path.join(DIR, 'service-account.json');
// --urls / --done let a second queue (e.g. closed jobs submitted as deleted)
// run without touching the main queue's progress file.
const args = process.argv.slice(2);
function getArgEarly(flag, dflt) { const i = args.indexOf(flag); return i >= 0 && args[i + 1] ? args[i + 1] : dflt; }
const URLS_PATH = path.join(DIR, getArgEarly('--urls', 'urls.txt'));
const DONE_PATH = path.join(DIR, getArgEarly('--done', 'urls.done.txt'));

const getArg = (name, def) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : def; };
const DAILY_LIMIT = parseInt(getArg('--limit', '190'), 10);         // stay under the 200/day quota
const TYPE = getArg('--type', 'updated') === 'deleted' ? 'URL_DELETED' : 'URL_UPDATED';

function b64url(buf) { return Buffer.from(buf).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }

async function getAccessToken(key) {
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const claims = b64url(JSON.stringify({
    iss: key.client_email,
    scope: 'https://www.googleapis.com/auth/indexing',
    aud: 'https://oauth2.googleapis.com/token',
    iat: now, exp: now + 3600,
  }));
  const signingInput = `${header}.${claims}`;
  const signer = crypto.createSign('RSA-SHA256');
  signer.update(signingInput);
  const signature = b64url(signer.sign(key.private_key));
  const jwt = `${signingInput}.${signature}`;

  const res = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: jwt }),
  });
  const data = await res.json();
  if (!data.access_token) throw new Error('Token error: ' + JSON.stringify(data));
  return data.access_token;
}

async function publish(token, url) {
  const res = await fetch('https://indexing.googleapis.com/v3/urlNotifications:publish', {
    method: 'POST',
    headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ url, type: TYPE }),
  });
  return { status: res.status, body: await res.text() };
}

(async () => {
  if (!fs.existsSync(KEY_PATH)) {
    console.error('Missing service-account.json in', DIR, '\nSee README.md for setup.');
    process.exit(1);
  }
  const key = JSON.parse(fs.readFileSync(KEY_PATH, 'utf8'));
  const all = fs.readFileSync(URLS_PATH, 'utf8').split('\n').map(s => s.trim()).filter(Boolean);

  // Google's Indexing API only acts on pages carrying JobPosting or
  // BroadcastEvent markup. Anything else gets a 200 OK and is then discarded
  // silently, which is exactly how 366 blog URLs ended up in urls.done.txt
  // looking submitted while Search Console still reported them as
  // "URL is unknown to Google". Verified 2026-09-12 by URL Inspection:
  // 25 of 25 sampled blog posts had never been crawled.
  // So check the local file for JobPosting before spending quota on it.
  // Blog and hub pages reach search engines via sitemap.xml plus IndexNow
  // (submit-indexnow.js), which have no such content-type restriction.
  const SITE_ROOT = path.resolve(DIR, '..');
  function isJobPosting(url) {
    let rel;
    try { rel = new URL(url).pathname; } catch { return false; }
    rel = decodeURIComponent(rel).replace(/^\/+/, '');
    if (rel === '' || rel.endsWith('/')) rel += 'index.html';
    if (!rel.endsWith('.html')) rel += '.html';   // extensionless Pretty URLs
    const file = path.join(SITE_ROOT, rel);
    if (!file.startsWith(SITE_ROOT) || !fs.existsSync(file)) return false;
    return /"@type"\s*:\s*"?(JobPosting|BroadcastEvent)"?/.test(
      fs.readFileSync(file, 'utf8'));
  }

  const ineligible = all.filter(u => !isJobPosting(u));
  const eligible = all.filter(u => isJobPosting(u));
  if (ineligible.length) {
    console.log(`Skipping ${ineligible.length} URL(s) with no JobPosting markup ` +
                `(the Indexing API would discard them). e.g. ${ineligible[0]}`);
    console.log('  -> those reach Google via sitemap.xml, and Bing via submit-indexnow.js');
  }
  const done = new Set(fs.existsSync(DONE_PATH) ? fs.readFileSync(DONE_PATH, 'utf8').split('\n').map(s => s.trim()).filter(Boolean) : []);
  const todo = eligible.filter(u => !done.has(u)).slice(0, DAILY_LIMIT);

  if (!todo.length) { console.log('Nothing left to submit. All', eligible.length, 'eligible URLs already done.'); return; }
  console.log(`Submitting ${todo.length} URLs (type=${TYPE}). ${done.size} already done, ${eligible.length} eligible of ${all.length} listed.`);

  const token = await getAccessToken(key);
  let okCount = 0, fail = 0;
  const doneStream = fs.createWriteStream(DONE_PATH, { flags: 'a' });
  for (let i = 0; i < todo.length; i++) {
    const url = todo[i];
    try {
      const r = await publish(token, url);
      if (r.status === 200) { okCount++; doneStream.write(url + '\n'); }
      else { fail++; console.error(`  [${r.status}] ${url} -> ${r.body.slice(0, 120)}`); }
    } catch (e) { fail++; console.error(`  [ERR] ${url} -> ${e.message}`); }
    if ((i + 1) % 25 === 0) console.log(`  ...${i + 1}/${todo.length}`);
    await new Promise(r => setTimeout(r, 120)); // gentle pacing
  }
  doneStream.end();
  console.log(`\nDone. Success: ${okCount}, Failed: ${fail}. Remaining after this run: ${all.length - done.size - okCount}.`);
  console.log('Run again tomorrow to submit the next batch (quota resets daily).');
})();
