"""Download the public records the site is built from.

Pulls, for every community water system in Logan County, Oklahoma:
  - system details from EPA's Safe Drinking Water records (Envirofacts)
  - violations, bacteria tests and lead/copper results from Oklahoma DEQ's
    Drinking Water Watch
  - lead/copper summaries from EPA
  - service area boundaries from EPA

Everything lands in tools/cache/. Run build_data.py afterwards.

Usage: python3 tools/fetch_data.py
"""
import json
import os
import re
import sys
import time
import datetime
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, 'cache')
EPA = 'https://data.epa.gov/efservice/'
DWW = 'https://sdwis.deq.state.ok.us/DWW/JSP/'
BOUNDS = 'https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/Water_System_Boundaries/FeatureServer/0/query'
UA = 'logancountywater.com data refresh (public records lookup)'

# Systems outside the county's ID range that still serve Logan County.
EXTRA = {'OK1020903', 'OK1020911', 'OK3003703'}  # Guthrie, Langston, Cashion


def get(url, params=None, tries=4, binary=False):
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params)
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
                return data if binary else data.decode('utf-8', errors='replace')
        except Exception as e:  # network hiccups: back off and retry
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f'Could not fetch {url}: {last}')


def save(path, text):
    full = os.path.join(CACHE, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        f.write(text)


def main():
    os.makedirs(CACHE, exist_ok=True)
    year = datetime.date.today().year

    # 1. Every active community water system in Oklahoma, then keep Logan County's.
    systems = json.loads(get(EPA + 'WATER_SYSTEM/PRIMACY_AGENCY_CODE/OK/PWS_TYPE_CODE/CWS/PWS_ACTIVITY_CODE/A/ROWS/0:5000/JSON'))
    if len(systems) < 500:
        sys.exit(f'EPA returned only {len(systems)} Oklahoma systems; stopping so the site keeps its last good data.')
    save('epa/ok_cws.json', json.dumps(systems))
    ids = sorted(s['pwsid'] for s in systems if s['pwsid'][3:7] == '0042' or s['pwsid'] in EXTRA)
    print(f'{len(ids)} Logan County systems')

    # 2. Drinking Water Watch: find each system's internal number.
    dww_ids = {}
    for p in ids:
        html = get(DWW + 'SearchDispatch', {'number': p, 'name': '', 'county': 'All', 'WaterSystemType': 'All', 'SourceWaterType': 'All',
                                            'PointOfContactType': 'None', 'SampleType': 'null', 'begin_date': '', 'end_date': '', 'action': 'Search For Water Systems'})
        m = re.search(r'tinwsys_is_number=(\d+)', html)
        if not m:
            sys.exit(f'Drinking Water Watch has no record for {p}; stopping.')
        dww_ids[p] = m.group(1)
        time.sleep(0.2)
    save('dww/ids.json', json.dumps(dww_ids))

    # 3. Per system: violations (and details for recent ones), bacteria tests, lead and copper.
    for p, n in dww_ids.items():
        q = f'tinwsys_is_number={n}&tinwsys_st_code=OK'
        viol = get(f'{DWW}Violations.jsp?{q}')
        save(f'dww/viol/{p}.html', viol)
        save(f'dww/tcr/{p}.html', get(f'{DWW}TcrSampleResults.jsp?{q}&begin_date=&end_date=&counter=0'))
        save(f'dww/lcr/{p}.html', get(f'{DWW}LeadAndCopperSampleSummaryResults.jsp?{q}&begin_date=&end_date=&counter=0'))
        links = re.findall(r'href="(Violation\.jsp\?[^"]+)"[^>]*>\s*(?:<font[^>]*>)?\s*(\d{4})-(\d+)', viol)
        recent = [(h.replace('&amp;', '&'), f'{y}-{num}') for h, y, num in links if int(y) >= year - 4]
        for href, vno in recent:
            save(f'dww/vdetail/{p}_{vno}.html', get(DWW + href))
            time.sleep(0.2)
        save(f'epa/lcr/{p}.json', get(f'{EPA}LCR_SAMPLE_RESULT/PWSID/{p}/JSON'))
        save(f'epa/lcr/{p}_s.json', get(f'{EPA}LCR_SAMPLE/PWSID/{p}/JSON'))
        print(f'{p}: {len(recent)} recent violation records')

    # 4. Service area boundaries.
    where = 'PWSID IN (' + ','.join(f"'{p}'" for p in ids) + ')'
    geo = get(BOUNDS, {'where': where, 'outFields': '*', 'outSR': '4326', 'f': 'geojson', 'geometryPrecision': '6'})
    if '"features"' not in geo:
        sys.exit('EPA boundary service returned no features; stopping.')
    save('epa/boundaries.geojson', geo)
    save('fetched.json', json.dumps({'when': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'ids': ids}))
    print('done')


if __name__ == '__main__':
    main()
