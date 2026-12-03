#!/usr/bin/env node
/**
 * IndexNow submitter: instantly notifies Bing, Yahoo, DuckDuckGo, and Yandex.
 * No auth needed. Requires the key file to be LIVE on the site first:
 *   https://neonlabshub.com/<KEY>.txt   (contents = the key)
 *
 * Run:  node submit-indexnow.js
 * Submits every URL in urls.txt in one request (IndexNow allows up to 10,000).
 */
const fs = require('fs');
const path = require('path');

const HOST = 'neonlabshub.com';
const KEY = fs.readFileSync(path.join(__dirname, 'indexnow-key.txt'), 'utf8').trim();
const KEY_LOCATION = `https://${HOST}/${KEY}.txt`;
// optional: node submit-indexnow.js <file>   (defaults to urls.txt)
// IndexNow has no content-type restriction, so unlike the Google Indexing
// API this is a valid channel for blog and hub pages.
const URLS_FILE = process.argv[2] || 'urls.txt';
const urls = fs.readFileSync(path.resolve(__dirname, URLS_FILE), 'utf8').split('\n').map(s => s.trim()).filter(Boolean);

(async () => {
  // preflight: confirm the key file is live
  try {
    const check = await fetch(KEY_LOCATION);
    const body = (await check.text()).trim();
    if (check.status !== 200 || body !== KEY) {
      console.error(`Key file not live/valid at ${KEY_LOCATION} (status ${check.status}).`);
      console.error(`Deploy the file "${KEY}.txt" (contents: ${KEY}) to your site root first, then re-run.`);
      process.exit(1);
    }
    console.log('Key file verified live at', KEY_LOCATION);
  } catch (e) {
    console.error('Could not fetch key file:', e.message, '\nDeploy it and re-run.');
    process.exit(1);
  }

  const payload = { host: HOST, key: KEY, keyLocation: KEY_LOCATION, urlList: urls };
  // IndexNow (api.indexnow.org fans out to Bing, Yandex, etc.). Bing also accepts directly.
  for (const endpoint of ['https://api.indexnow.org/indexnow', 'https://www.bing.com/indexnow']) {
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json; charset=utf-8' },
        body: JSON.stringify(payload),
      });
      console.log(`${endpoint} -> ${res.status} ${res.statusText}  (${urls.length} URLs)`);
    } catch (e) {
      console.error(`${endpoint} -> ERROR ${e.message}`);
    }
  }
  console.log('Done. 200/202 = accepted. Bing/Yahoo/DuckDuckGo will crawl over the coming days.');
})();
