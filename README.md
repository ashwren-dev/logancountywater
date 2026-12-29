# Logan County Water

The site at logancountywater.com. It shows what the state's records say about every public water system in Logan County, Oklahoma, and refreshes itself every Wednesday.

```
site/                 everything that gets published
  index.html          the page
  data.js             the records, rebuilt each week
  vendor/             Leaflet map library and its touch/scroll plugin
  img/                photos of Guthrie
tools/
  fetch_data.py       downloads the records from DEQ and EPA into tools/cache/
  build_data.py       turns them into site/data.js
  static/             county outline and town points (Census Bureau)
  requirements.txt
.github/workflows/refresh.yml   the weekly schedule
```

## 1. Connect the report form

The "Spot a mistake?" form sends through Web3Forms, so the inbox address never appears in the site's files.

1. Go to web3forms.com and enter the inbox the reports should go to. They email an access key.
2. In `site/index.html`, find `const FORM_KEY = '';` and paste the key between the quotes.

Until a key is in place, the form tells visitors it isn't working yet instead of failing silently.

## 2. Put it online (Cloudflare Pages)

The code lives in a private GitHub repository. GitHub Actions does the weekly data refresh and commits the new `site/data.js`; Cloudflare Pages sees each push and republishes the site.

1. In the Cloudflare dashboard: **Workers & Pages → Create → Pages → Connect to Git.**
2. Let Cloudflare see the `logancountywater` repository, then pick it.
3. Build settings:
   - Production branch: `main`
   - Framework preset: `None`
   - Build command: `exit 0`
   - Build output directory: `site`
4. **Save and Deploy.** The site goes live at a `*.pages.dev` address.
5. In the new Pages project: **Custom domains → Set up a custom domain →** `logancountywater.com`. The domain is already on Cloudflare, so it adds the DNS record itself. Add `www.logancountywater.com` the same way if you want it.

## 3. The weekly refresh

Every Wednesday at 5 a.m. Central, the GitHub workflow checks the "next update" date on the site. When it has arrived, it downloads fresh records, rebuilds `site/data.js` and commits it, and Cloudflare republishes. If a run fails, the site keeps the last good data, GitHub emails the repository owner, and two days after a missed date the page adds "That update is running late."

To refresh right away: in GitHub, **Actions → Weekly data refresh → Run workflow**, and tick **Refresh now**.

## Running it on your own server instead

Serve the `site/` folder as plain static files, then schedule this weekly, for example Wednesdays at 5 a.m.:

```
cd /path/to/logancountywater
pip install -r tools/requirements.txt   # once
python3 tools/fetch_data.py && python3 tools/build_data.py --if-due
```

`build_data.py` refuses to write data that looks incomplete, so a bad download never replaces good data.

## Where the data comes from

- Violations, bacteria tests and lead and copper results: Oklahoma DEQ, Drinking Water Watch
- Water system details and older lead and copper summaries: EPA Safe Drinking Water records (Envirofacts)
- Service area boundaries: EPA Public Water System Service Areas
- Map backgrounds: USGS The National Map (topographic, aerial) and OpenStreetMap (streets). Keep the attribution line on the map.
- Top panorama (`site/img/guthrie-1910-*`): "Panoram #1 of Guthrie, Okla.", about 1910, Haines Photo Co. Library of Congress, item 2007662688, no known restrictions. Keep the credit line on it.
- Bottom photos (`site/img/guthrie-*`): downtown Guthrie, 1996, by John Margolies. Library of Congress, John Margolies Roadside America photograph archive, no known restrictions on use.
