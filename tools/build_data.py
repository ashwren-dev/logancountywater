"""Turn the downloaded records in tools/cache/ into site/data.js.

Usage:
  python3 tools/build_data.py            build for today (Central time)
  python3 tools/build_data.py --if-due   build only if today is on or after the
                                         "next update" date already on the site
  BUILD_DATE=2026-12-29 python3 tools/build_data.py   pretend today is that date
"""
import collections
import datetime
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from shapely.geometry import Point, shape

HERE = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(HERE, 'cache')
STATIC = os.path.join(HERE, 'static')
OUT = os.path.join(HERE, '..', 'site', 'data.js')
DWWJ = 'https://sdwis.deq.state.ok.us/DWW/JSP/'

TODAY = datetime.date.fromisoformat(os.environ['BUILD_DATE']) if os.environ.get('BUILD_DATE') else datetime.datetime.now(ZoneInfo('America/Chicago')).date()


def next_update(d):
    """The first Wednesday at least five days after d (a run a day late doesn't skip a week)."""
    d5 = d + datetime.timedelta(days=5)
    return d5 + datetime.timedelta(days=(2 - d5.weekday()) % 7)


NEXT = next_update(TODAY)
WINDOW = datetime.date(TODAY.year - 1, 1, 1)       # issues shown from here on
OLD_OPEN = datetime.date(TODAY.year - 3, 1, 1)     # plus older ones still open from here
MONTHS = []
y, m = TODAY.year, TODAY.month
for _ in range(24):
    MONTHS.append(f'{y}-{m:02d}')
    y, m = (y, m - 1) if m > 1 else (y - 1, 12)
MONTHS.reverse()

def scheduled_next():
    if not os.path.exists(OUT):
        return None
    return json.loads(open(OUT, encoding='utf-8').read()[len('window.WATER='):-1]).get('next')


if '--check-due' in sys.argv:
    nxt = scheduled_next()
    due = not nxt or TODAY.isoformat() >= nxt
    print(f"Today is {TODAY}; next update scheduled for {nxt}; due: {'yes' if due else 'no'}")
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f"due={'true' if due else 'false'}\n")
    sys.exit(0)

if '--if-due' in sys.argv:
    nxt = scheduled_next()
    if nxt and TODAY.isoformat() < nxt:
        print(f'Not due yet: next update is {nxt}.')
        sys.exit(0)

NAMES = {
    'OK1020903': ('City of Guthrie', 'city'),
    'OK1020911': ('Langston Public Works Authority', 'town'),
    'OK2004203': ('Town of Coyle', 'town'),
    'OK2004204': ('City of Crescent', 'city'),
    'OK2004205': ('Rock Creek', 'private'),
    'OK2004206': ('Logan County Rural Water District 2', 'rural'),
    'OK2004207': ('Logan County Rural Water District 1', 'rural'),
    'OK2004211': ('Blue Quail', 'private'),
    'OK2004230': ('Logan County Rural Water District 3', 'rural'),
    'OK2004257': ('Whispering Oaks', 'private'),
    'OK3003703': ('Town of Cashion', 'town'),
    'OK3004201': ('Town of Marshall', 'town'),
    'OK3004202': ('Town of Orlando', 'town'),
    'OK3004203': ('Town of Mulhall', 'town'),
    'OK4004216': ('Peppers Ranch', 'private'),
}
SOURCE = {'SW': 'Lake or river water it treats itself', 'SWP': 'Lake or river water, bought already treated',
          'GW': 'Its own wells', 'GWP': 'Well water bought from another system'}
AP = {1: 'Jan.', 2: 'Feb.', 3: 'March', 4: 'April', 5: 'May', 6: 'June', 7: 'July', 8: 'Aug.', 9: 'Sept.', 10: 'Oct.', 11: 'Nov.', 12: 'Dec.'}
NOUNS = {  # test -> (one test, several tests, topic for a list)
    'Bacteria': ('bacteria test', 'bacteria tests', 'bacteria'),
    'Chlorine (disinfectant)': ('chlorine test', 'chlorine tests', 'chlorine'),
    'Natural radioactivity': ('radioactivity test', 'radioactivity tests', 'radioactivity'),
    'Pesticides and farm chemicals': ('pesticide test', 'pesticide tests', 'pesticides'),
    'Fuels and solvents': ('fuel and solvent test', 'fuel and solvent tests', 'fuels and solvents'),
    'Weed killer (simazine)': ('test for the weed killer simazine', 'tests for the weed killer simazine', 'the weed killer simazine'),
    'Weed killer (2,4-D)': ('test for the weed killer 2,4-D', 'tests for the weed killer 2,4-D', 'the weed killer 2,4-D'),
    'Nitrate (from fertilizer)': ('nitrate test', 'nitrate tests', 'nitrate'),
    'Sodium (salt)': ('sodium test', 'sodium tests', 'sodium'),
    'Cyanide': ('cyanide test', 'cyanide tests', 'cyanide'),
    'Metals and minerals': ('metals test', 'metals tests', 'metals'),
    'Water clarity (turbidity)': ('water clarity test', 'water clarity tests', 'water clarity'),
    'Treatment chemical (chlorite)': ('chlorite test', 'chlorite tests', 'chlorite'),
    'Treatment chemical (chlorine dioxide)': ('chlorine dioxide test', 'chlorine dioxide tests', 'chlorine dioxide'),
    'Disinfection byproducts': ('disinfection byproduct test', 'disinfection byproduct tests', 'disinfection byproducts'),
    'Follow-up bacteria test of the well water': ('follow-up bacteria test of its well water', 'follow-up bacteria tests of its well water', 'well water bacteria'),
}


def load(path):
    with open(os.path.join(C, path), encoding='utf-8') as f:
        return f.read()


def ap_day(d, year=True):
    return f'{AP[d.month]} {d.day}, {d.year}' if year else f'{AP[d.month]} {d.day}'


def month_label(d):
    return f'{AP[d.month]} {d.year}'


def range_label(spans, word='through'):
    a = min(b for b, e in spans)
    b = max(e for b, e in spans)
    if (a.year, a.month) == (b.year, b.month):
        return month_label(a)
    if a.month == 1 and b.month == 12:
        return str(a.year) if a.year == b.year else f'{a.year} {word} {b.year}'
    if a.year == b.year:
        return f'{AP[a.month]} {word} {AP[b.month]} {b.year}'
    return f'{month_label(a)} {word} {month_label(b)}'


def nouns(test):
    return NOUNS.get(test, (test.lower() + ' test', test.lower() + ' tests', test.lower()))


def join_list(xs):
    if len(xs) == 1:
        return xs[0]
    if len(xs) == 2:
        return f'{xs[0]} and {xs[1]}'
    return ', '.join(xs[:-1]) + ', and ' + xs[-1]


def mdy(s):
    try:
        return datetime.datetime.strptime((s or '').strip(), '%m-%d-%Y').date()
    except ValueError:
        return None


def plain_test(analyte, name):
    a, n = (analyte or '').upper(), (name or '').upper()
    rules = [
        ('CONSUMER CONFIDENCE' in a, 'Yearly water quality report to customers'),
        ('PUBLIC NOTICE' in n, 'Notice to customers about a problem'),
        ('LSL' in n, 'Lead pipe inventory'),
        ('LEVEL 2 ASSESSMENT' in n, 'Inspection after bacteria were found'),
        ('COPPER ACTION LEVEL' in n, 'Copper in home tap tests'),
        ('LEAD ACTION LEVEL' in n, 'Lead in home tap tests'),
        ('GWR TRIGGERED' in n, 'Follow-up bacteria test of the well water'),
        ('E. COLI' in a or 'COLIFORM' in a or 'RTCR' in a, 'Bacteria'),
        (a == 'CHLORINE', 'Chlorine (disinfectant)'),
        ('RADIONUCLIDES' in a, 'Natural radioactivity'),
        (a.startswith('SOC'), 'Pesticides and farm chemicals'),
        (a.startswith('VOC'), 'Fuels and solvents'),
        (a == 'SIMAZINE', 'Weed killer (simazine)'),
        (a == '2,4-D', 'Weed killer (2,4-D)'),
        ('NITRATE' in a or 'NITRITE' in a, 'Nitrate (from fertilizer)'),
        (a == 'SODIUM', 'Sodium (salt)'),
        ('CYANIDE' in a, 'Cyanide'),
        ('INORGANIC' in a or a.startswith('IOC'), 'Metals and minerals'),
        ('LEAD & COPPER' in a or 'LEAD AND COPPER' in a, 'Lead and copper at home taps'),
        (a == 'TURBIDITY', 'Water clarity (turbidity)'),
        (a in ('CHLORITE', 'CHLORINE DIOXIDE'), f'Treatment chemical ({a.lower()})'),
        ('DBP' in a, 'Disinfection byproducts'),
    ]
    for hit, label in rules:
        if hit:
            return label
    return (analyte or name or 'Required test').capitalize()


def kind_of(cat, name):
    n = (name or '').upper()
    if 'ACTION LEVEL' in n:
        return 'quality'
    if 'LEVEL 2 ASSESSMENT' in n:
        return 'followup'
    if 'LSL' in n:
        return 'paperwork'
    if cat in ('MCL', 'MRDL', 'TT'):
        return 'quality'
    if cat == 'MON':
        return 'missed'
    return 'paperwork'


def soup(path):
    return BeautifulSoup(load(path), 'lxml')


# ---------- parse the state's pages ----------
def parse_vdetail(path, pwsid):
    t = re.sub(r'\s+', ' ', soup(path).get_text('|', strip=True))

    def g(label):
        m = re.search(re.escape(label) + r'\s*:\s*\|([^|]*)', t)
        return m.group(1).strip() if m else None
    r = {'pwsid': pwsid, 'vno': g('Violation No.'), 'det': g('Determination Date'), 'name': g('Violation Name'),
         'cat': g('Violation Category'), 'analyte': g('Analyte Name') or g('Analyte Group Name'),
         'cp_begin': g('Compliance Period Begin Date'), 'cp_end': g('Compliance Period End Date'), 'result': g('Analysis Result')}
    enf = []
    i = t.find('Enforcement Action No.')
    if i >= 0:
        rest = t[i:].split('|')[5:]
        for k in range(0, len(rest) - 4, 5):
            if not re.match(r'\d{4}-\d+', rest[k]):
                break
            enf.append({'type': rest[k + 1], 'date': rest[k + 4]})
    r['enf'] = enf
    if r['result'] == 'Enforcement Action(s)':
        r['result'] = None
    return r


def parse_tcr(path):
    rows = []
    for tr in soup(path).find_all('tr'):
        c = [x.get_text(' ', strip=True) for x in tr.find_all('td', recursive=False)]
        if len(c) >= 10 and re.match(r'\d\d-\d\d-\d{4}', c[2] or ''):
            rows.append({'type': c[0], 'date': datetime.datetime.strptime(c[2][:10], '%m-%d-%Y').date().isoformat(), 'pa': c[5], 'code': c[6]})
    return rows


def parse_lcr(path):
    rows = []
    for tr in soup(path).find_all('tr'):
        c = [x.get_text(' ', strip=True) for x in tr.find_all('td', recursive=False)]
        if len(c) >= 8 and re.match(r'\d\d-\d\d-\d{4}', c[1] or '') and c[7] in ('Lead', 'Copper') and c[4]:
            b, e = mdy(c[1]), mdy(c[2])
            rows.append({'begin': b.isoformat(), 'end': e.isoformat(), 'n': c[3], 'p90': float(c[4]), 'analyte': c[7]})
    rows.sort(key=lambda r: r['begin'], reverse=True)
    return rows


def viol_links(pwsid):
    out = {}
    for a in soup(f'dww/viol/{pwsid}.html').find_all('a', href=True):
        if a['href'].startswith('Violation.jsp'):
            out[a.get_text(strip=True)] = DWWJ + a['href'].replace('&amp;', '&')
    return out


def latest_lcr(pwsid, dww_rows):
    out = {}
    for r in dww_rows:
        k = r['analyte'].lower()
        if k not in out:
            out[k] = {'p90': r['p90'], 'begin': r['begin'], 'end': r['end'], 'n': r['n'], 'src': 'dww'}
    try:
        res = json.loads(load(f'epa/lcr/{pwsid}.json'))
        smp = {x['sample_id']: x for x in json.loads(load(f'epa/lcr/{pwsid}_s.json'))}
    except (FileNotFoundError, json.JSONDecodeError):
        return out
    rows = []
    for x in res:
        s = smp.get(x['sample_id'], {})
        rows.append(((s.get('sampling_end_date') or '')[:10], (s.get('sampling_start_date') or '')[:10], x['contaminant_code'], x['sample_measure']))
    for end, beg, code, val in sorted(rows, reverse=True):
        k = {'PB90': 'lead', 'CU90': 'copper'}.get(code)
        if k and k not in out and val is not None:
            out[k] = {'p90': float(val), 'begin': beg, 'end': end, 'src': 'epa'}
    return out


# ---------- inputs ----------
cws = {r['pwsid']: r for r in json.loads(load('epa/ok_cws.json'))}
dww_ids = json.loads(load('dww/ids.json'))
IDS = json.loads(load('fetched.json'))['ids']
bounds = json.loads(load('epa/boundaries.geojson'))
county = json.load(open(os.path.join(STATIC, 'county.geojson'), encoding='utf-8'))
cgeom = shape(county['features'][0]['geometry'])
places = []
for f in json.load(open(os.path.join(STATIC, 'places.json'), encoding='utf-8'))['features']:
    a = f['attributes']
    places.append({'name': re.sub(r' (city|town)$', '', a['NAME']), 'pt': Point(float(a['CENTLON']), float(a['CENTLAT']))})
efr = {f['properties']['PWSID']: f['properties'].get('Detailed_Facility_Report') for f in bounds['features']}
vfiles = collections.defaultdict(list)
for fn in sorted(os.listdir(os.path.join(C, 'dww', 'vdetail'))):
    vfiles[fn.split('_')[0]].append(fn)

# ---------- one record per system ----------
systems, feed = [], []
for p in IDS:
    w = cws[p]
    nm, kind = NAMES.get(p) or (w['pws_name'].title(), 'private' if w['owner_type_code'] == 'P' else 'town')
    vhref = viol_links(p)
    lcr_rows = parse_lcr(f'dww/lcr/{p}.html')
    lc = latest_lcr(p, lcr_rows)
    issues = collections.OrderedDict()
    for fn in vfiles[p]:
        v = parse_vdetail(f'dww/vdetail/{fn}', p)
        b, det = mdy(v['cp_begin']), mdy(v['det'])
        sox = [mdy(e['date']) for e in v['enf'] if e['type'] == 'SOX']
        resolved = bool(sox)
        b = b or det
        if not b:
            continue
        e = mdy(v['cp_end']) or b
        e = max(e, b)
        if not (b >= WINDOW or (not resolved and b >= OLD_OPEN)):
            continue
        k, t = kind_of(v['cat'], v['name']), plain_test(v['analyte'], v['name'])
        g = issues.setdefault((k, t, resolved), {'kind': k, 'test': t, 'resolved': resolved, 'periods': [], 'flagged': [], 'fixed': [], 'results': [], 'links': []})
        if v['vno'] in vhref:
            g['links'].append((det or b, vhref[v['vno']]))
        g['periods'].append((b, e))
        if det:
            g['flagged'].append(det)
        g['fixed'] += [s for s in sox if s]
        if v.get('result'):
            g['results'].append(v['result'])
    items = []
    for g in issues.values():
        periods = sorted(set(g['periods']))
        n = len(periods)
        span = range_label(periods)
        a, z = month_label(periods[0][0]), month_label(periods[-1][1])
        one, many, topic = nouns(g['test'])
        if g['kind'] == 'missed':
            if g['test'].startswith('Lead and copper'):
                text = f"Didn't finish its lead and copper testing at home taps for {span}." if n == 1 else f"Didn't finish its lead and copper testing at home taps, {n} rounds between {a} and {z}."
            elif n == 1:
                text = f'Missed its {one} for {span}.'
            else:
                text = f'Missed its {many} {n} times between {a} and {z}.'
        elif g['kind'] == 'paperwork':
            if g['test'] == 'Lead pipe inventory':
                text = 'Turned in its lead pipe inventory late. It was due Oct. 16, 2024.' if g['resolved'] else "Still hasn't turned in its lead pipe inventory, which was due Oct. 16, 2024."
            elif g['test'].startswith('Notice'):
                text = f"Didn't send customers the required notices about missed tests ({span})."
            else:
                text = f'Its yearly water quality report to customers was late or incomplete ({span}).'
        elif g['kind'] == 'followup':
            text = f'Had to do an extra inspection after bacteria turned up ({span}).'
        elif g['test'].startswith('Copper') or g['test'].startswith('Lead in'):
            metal, limit = ('Copper', '1.3 mg/L') if g['test'].startswith('Copper') else ('Lead', '0.015 mg/L')
            res = ', '.join(sorted(set(g['results'])))
            text = f'{metal} in home tap tests ran above the federal action level from {span}' + (f', at {res} mg/L against a limit of {limit}.' if res else '.')
            latest = lc.get(metal.lower())
            if latest and latest['p90'] < (1.3 if metal == 'Copper' else 0.015) and latest['begin'] > max(e for _, e in periods).isoformat():
                text += f" It's been under since, most recently {latest['p90']:.2f}."
        else:
            text = f'Went over a safety limit for {topic} ({span}).'
        status = (f"Resolved {ap_day(max(g['fixed']))}" if g['fixed'] else 'Resolved') if g['resolved'] else 'Still open'
        flagged = max(g['flagged']) if g['flagged'] else max(b for b, _ in periods)
        items.append({'kind': g['kind'], 'test': g['test'], 'text': text, 'fixed': g['resolved'], 'status': status,
                      'date': flagged.isoformat(), 'count': n, 'link': max(g['links'])[1] if g['links'] else None, 'topic': topic})
    pri = {'quality': 0, 'followup': 1, 'missed': 2, 'paperwork': 3}
    crit = ('Bacteria', 'Chlorine (disinfectant)', 'Follow-up bacteria test of the well water')
    items.sort(key=lambda i: (i['fixed'], pri[i['kind']], 0 if i['test'] in crit else 1, -int(i['date'].replace('-', ''))))

    # bacteria tests in the 24-month window
    tcr = [r for r in parse_tcr(f'dww/tcr/{p}.html') if r['date'][:7] >= MONTHS[0]]
    tc = [r for r in tcr if r['code'] == '3100']
    monthly = collections.Counter()
    found = collections.Counter()
    for r in tc:
        monthly[r['date'][:7]] += 1
        found[r['date'][:7]] += r['pa'] == 'P'
    pos = sorted({r['date'] for r in tc if r['pa'] == 'P'})
    ecoli = sorted({r['date'] for r in tcr if r['code'] == '3014' and r['pa'] == 'P'})
    latest = max((r['date'] for r in tcr), default=None)
    bact = {'samples': len(tc), 'latest': latest, 'coliform_days': pos, 'ecoli_days': ecoli, 'monthly': [[mo, monthly[mo], found[mo]] for mo in MONTHS]}
    overdue = latest is None or (TODAY - datetime.date.fromisoformat(latest)).days > 75

    open_quality = [i for i in items if i['kind'] == 'quality' and not i['fixed'] and not i['test'].startswith('Copper')]
    open_any = [i for i in items if not i['fixed']]
    status = 'red' if (open_quality or ecoli or overdue) else 'yellow' if open_any else 'green'
    if status == 'red' and overdue:
        when = datetime.date.fromisoformat(latest).strftime('%B %Y') if latest else 'at least two years'
        head = f"No bacteria test has been reported since {when}. Without testing, there's no way to know whether the water is safe."
    elif status == 'red' and ecoli:
        head = f'E. coli turned up in a test on {ap_day(datetime.date.fromisoformat(ecoli[-1]))}.'
    elif status == 'red':
        head = "It went over a safety limit, and the state hasn't marked that resolved."
    elif status == 'yellow':
        head = open_any[0]['text']
    else:
        head = 'Testing is up to date, and nothing is over a limit.'

    q = f'tinwsys_is_number={dww_ids[p]}&tinwsys_st_code=OK'
    systems.append({
        'id': p, 'name': nm, 'kind': kind, 'pop': w['population_served_count'], 'homes': w['service_connections_count'],
        'phone': w['phone_number'], 'source': SOURCE.get(w['primary_source_code'], ''),
        'owner': 'publicly owned' if w['owner_type_code'] == 'L' else 'privately owned',
        'office': (w['city_name'] or '').title(), 'status': status, 'head': head, 'items': items, 'bact': bact, 'lc': lc,
        'links': {
            'record': f'{DWWJ}WaterSystemDetail.jsp?{q}&wsnumber={p}',
            'bacteria': f'{DWWJ}TcrSampleResults.jsp?{q}&begin_date=&end_date=&counter=0',
            'lead': f'{DWWJ}LeadAndCopperSampleSummaryResults.jsp?{q}&begin_date=&end_date=&counter=0',
            'chem': f'{DWWJ}NonTcrSamples.jsp?{q}&history=0&begin_date=&end_date=&counter=0',
            'violations': f'{DWWJ}Violations.jsp?{q}',
            'ccr': f'https://sdwis.deq.state.ok.us/DWW/CCReports/{p}.pdf',
            'epa': efr.get(p) or f'https://echo.epa.gov/detailed-facility-report?fid={p}&sys=SDWIS',
        },
    })

    for i in items:
        feed.append({'id': p, 'date': i['date'], 'tone': 'ok' if i['fixed'] else ('bad' if i['kind'] == 'quality' else 'warn'), 'text': i['text'],
                     'note': i['status'], 'link': i['link'], 'test': i['topic'] if i['kind'] == 'missed' and i['text'].startswith('Missed its') else None})
    clusters = []
    for d in pos:
        dd = datetime.date.fromisoformat(d)
        if clusters and (dd - clusters[-1][-1]).days <= 10:
            clusters[-1].append(dd)
        else:
            clusters.append([dd])
    for c in clusters:
        when = f'on {ap_day(c[0])}' if len(c) == 1 else f'from {ap_day(c[0], False)} to {ap_day(c[-1])}'
        feed.append({'id': p, 'link': 'bacteria', 'date': c[-1].isoformat(), 'tone': 'warn',
                     'text': f'Coliform bacteria (not E. coli) turned up in tests {when}.' + ('' if ecoli else ' The follow-up tests came back clean.')})
    if 'lead' in lc and lc['lead'].get('end'):
        ppb = lc['lead']['p90'] * 1000
        fd = lc['lead']['end'] if lc['lead']['end'] <= TODAY.isoformat() else lc['lead']['begin']
        feed.append({'id': p, 'link': 'lead' if lc['lead']['src'] == 'dww' else 'epa', 'date': fd, 'tone': 'ok' if ppb <= 15 else 'bad',
                     'text': f'Lead in home tap tests came in at {ppb:.1f} parts per billion. The federal action level is 15.'})


# ---------- map shapes ----------
def rings_of(geom, tol):
    g = geom.simplify(tol, preserve_topology=True)
    polys = [g] if g.geom_type == 'Polygon' else list(getattr(g, 'geoms', []))
    return [[[[round(yy, 5), round(xx, 5)] for xx, yy in ring.coords] for ring in [poly.exterior] + list(poly.interiors)]
            for poly in polys if poly.geom_type == 'Polygon']


areas = {}
for f in bounds['features']:
    pr = f['properties']
    g = shape(f['geometry'])
    c = g.representative_point()
    minx, miny, maxx, maxy = g.bounds
    areas[pr['PWSID']] = {'rings': rings_of(g, 0.00008), 'c': [round(c.y, 5), round(c.x, 5)],
                          'bbox': [round(miny, 5), round(minx, 5), round(maxy, 5), round(maxx, 5)],
                          'modeled': pr.get('Symbology_Field') == 'Modeled', 'size': g.area,
                          'near': min(places, key=lambda q: q['pt'].distance(g.centroid))['name']}
for s in systems:
    a = areas.get(s['id'])
    s['area'] = {k: a[k] for k in ('rings', 'c', 'bbox', 'modeled')} if a else None
    s['near'] = a['near'] if a else s['office']
    s['order'] = a['size'] if a else 0

cminx, cminy, cmaxx, cmaxy = cgeom.bounds
geo = {'county': rings_of(cgeom, 0.0002), 'countyBox': [round(cminy, 4), round(cminx, 4), round(cmaxy, 4), round(cmaxx, 4)]}

# fold several missed tests flagged the same day into one line
grouped = collections.OrderedDict()
for e in feed:
    grouped.setdefault((e['id'], e['date'], e['tone'], e.get('note'), bool(e.get('test'))), []).append(e)
feed = []
for es in grouped.values():
    if len(es) > 1 and es[0].get('test'):
        feed.append({**es[0], 'text': f"Missed its tests for {join_list([x['test'] for x in es])}."})
    else:
        feed.extend(es)
for e in feed:
    e.pop('test', None)
feed.sort(key=lambda e: e['date'], reverse=True)

if len(systems) < 10 or sum(s['bact']['samples'] for s in systems) < 100:
    sys.exit('The new data looks incomplete; keeping the site as it was.')

data = {'updated': TODAY.isoformat(), 'next': NEXT.isoformat(), 'windowStart': WINDOW.isoformat(), 'bactStart': MONTHS[0] + '-01',
        'systems': systems, 'feed': feed, 'geo': geo}
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('window.WATER=' + json.dumps(data, separators=(',', ':')) + ';')
print(f'Built data for {len(systems)} systems. Updated {TODAY}, next update {NEXT}.')
