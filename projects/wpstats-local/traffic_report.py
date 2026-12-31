#!/usr/bin/env python3
"""Read-only WordPress.com Stats -> local Markdown/JSON. Standard library only."""
import argparse
from datetime import date, datetime, timedelta, timezone
import html
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import sys
import tempfile
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler

from settings import SITE, require_config
IST = timezone(timedelta(hours=5, minutes=30), name='Asia/Kolkata')
ROOT = Path(__file__).resolve().parent

class ReportError(Exception):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ReportError('Unexpected API redirect refused; authorization was not forwarded.')

def token_file():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'WPStatsLocal' / SITE / 'wordpress-token.dpapi'

def load_token(path):
    if os.name != 'nt':
        raise ReportError('This credential adapter requires Windows. Use --demo for offline testing.')
    if not path.is_file():
        raise ReportError('WordPress authorization is missing. Run setup-token.ps1 locally; do not paste a token into chat.')
    # DPAPI ciphertext is decrypted only by the current Windows user. No token in argv or logs.
    code = r'''$ErrorActionPreference='Stop'; $encrypted=(Get-Content -LiteralPath $env:LINUXSME_TOKEN_FILE -Raw).Trim(); $s=ConvertTo-SecureString -String $encrypted; $p=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($s); try { [Console]::Write([Runtime.InteropServices.Marshal]::PtrToStringBSTR($p)) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($p) }'''
    env = dict(os.environ, LINUXSME_TOKEN_FILE=str(path))
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', code],
                            env=env, capture_output=True, text=True, timeout=20)
    token = result.stdout.strip()
    if result.returncode or not token or any(c.isspace() for c in token):
        raise ReportError('Could not read/decrypt the WordPress credential. Run under the same Windows user that saved it; do not overwrite it before diagnosis.')
    return token

class API:
    def __init__(self, token):
        self.token = token
        self.opener = build_opener(HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
    def get(self, version, suffix='', **params):
        url = f'https://public-api.wordpress.com/rest/{version}/sites/{SITE}' + suffix
        if params:
            url += '?' + urlencode(params)
        req = Request(url, headers={'Authorization': 'Bearer ' + self.token,
                                    'User-Agent': 'WPStatsLocal-Local-Traffic-Report/1.0', 'Accept': 'application/json'})
        try:
            with self.opener.open(req, timeout=30) as response:
                raw = response.read(5 * 1024 * 1024 + 1)
                if len(raw) > 5 * 1024 * 1024:
                    raise ReportError('API response exceeded the 5 MiB safety limit.')
                data = json.loads(raw)
        except HTTPError as error:
            message = {401: 'Authorization expired or invalid.', 403: 'WordPress Stats permission denied.',
                       429: 'WordPress rate limit reached; no automatic retry performed.'}.get(error.code, 'WordPress API request failed.')
            raise ReportError(f'{message} HTTP {error.code}') from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise ReportError('WordPress network/TLS/JSON error; no unverified data was substituted.') from None
        if not isinstance(data, dict) or data.get('error'):
            raise ReportError('WordPress returned an error or an unsupported response shape.')
        return data

def validate_site(site):
    if str(site.get('ID')) != SITE:
        raise ReportError('Authenticated response does not match the intended WordPress site.')
    options = site.get('options', {})
    tz = options.get('timezone') if isinstance(options, dict) else None
    if tz not in ('Asia/Kolkata', 'Asia/Calcutta', '5.5', 5.5, '+05:30', 'UTC+5.5'):
        raise ReportError('Site timezone could not be verified as IST. Inspect the site response; do not guess report dates.')
    return 'Asia/Kolkata'

def number(value):
    return value if type(value) is int and value >= 0 else None

def parse_visits(payload):
    fields, rows = payload.get('fields'), payload.get('data')
    if not isinstance(fields, list) or not isinstance(rows, list) or 'period' not in fields or 'views' not in fields:
        raise ReportError('Unsupported visits schema: expected fields/data with period and views.')
    result = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != len(fields):
            raise ReportError('Malformed visits row; refusing ambiguous totals.')
        item = dict(zip(fields, row))
        try:
            key = date.fromisoformat(str(item['period']))
        except ValueError:
            raise ReportError('Visits returned a non-daily period.') from None
        if key in result:
            raise ReportError('Duplicate visits day; refusing ambiguous totals.')
        result[key] = {'views': number(item.get('views')), 'visitors': number(item.get('visitors'))}
    return result

def total(rows, end, count):
    values = [rows.get(end - timedelta(days=i), {}).get('views') for i in range(count)]
    return sum(values) if all(v is not None for v in values) else None

def change(now, before):
    if now is None or before is None:
        return 'Unavailable (missing data)'
    if before == 0:
        return f'{now - before:+d}; percentage undefined because baseline is zero'
    return f'{now - before:+d} ({(now-before)/before*100:+.1f}%)'

def clean(value):
    text = html.unescape(re.sub(r'<[^>]*>', '', str(value)))
    return re.sub(r'\s+', ' ', text).replace('|', '\\|').replace('`', "'")[:240]

def breakdown(kind, payload):
    summary = payload.get('summary')
    key = {'posts': 'postviews', 'referrers': 'groups', 'countries': 'views'}[kind]
    items = summary.get(key) if isinstance(summary, dict) else summary
    if kind == 'posts' and items is None and isinstance(summary, dict):
        items = summary.get('posts')  # Previously used fixture/alternate layout.
    if items is None and isinstance(summary, dict) and kind == 'countries':
        items = summary
    out = []
    if isinstance(items, dict) and kind == 'countries':
        items = [{'country_code': k, 'views': v} for k, v in items.items()]
    if not isinstance(items, list):
        return None
    for item in items:
        if not isinstance(item, dict):
            return None
        label = next((item[k] for k in ('title', 'name', 'country', 'country_code', 'referrer') if item.get(k) is not None), None)
        value = number(item.get('total') if kind == 'referrers' and 'total' in item else item.get('views'))
        if label is None or value is None:
            return None
        out.append((clean(label), value))
    return sorted(out, key=lambda r: r[1], reverse=True)[:5]

def collect(api, today):
    site = api.get('v1.1', options='timezone')
    tz = validate_site(site)
    yesterday = today - timedelta(days=1)
    # API date cutoff semantics can vary: request extra rows and select explicit dates.
    visits = api.get('v1', '/stats/visits', unit='day', quantity=16, date=today.isoformat())
    rows = parse_visits(visits)
    report = {'site_id': SITE, 'site_url': site.get('URL'), 'timezone': tz,
              'generated_at': datetime.now(IST).isoformat(), 'report_date': yesterday.isoformat(),
              'daily': rows.get(yesterday, {'views': None, 'visitors': None}),
              'previous_day': rows.get(yesterday-timedelta(days=1), {'views': None, 'visitors': None}),
              'seven_days': {'start': (yesterday-timedelta(days=6)).isoformat(), 'end': yesterday.isoformat(),
                             'views': total(rows, yesterday, 7)},
              'previous_seven_days': {'start': (yesterday-timedelta(days=13)).isoformat(),
                                     'end': (yesterday-timedelta(days=7)).isoformat(),
                                     'views': total(rows, yesterday-timedelta(days=7), 7)},
              'breakdowns': {}, 'warnings': [], 'raw': {'visits': visits}}
    for kind, endpoint in [('posts','top-posts'), ('referrers','referrers'), ('countries','country-views')]:
        try:
            data = api.get('v1.1', '/stats/' + endpoint, period='day', num=1,
                           date=yesterday.isoformat(), max=5, summarize='true')
            report['raw'][kind] = data
            if data.get('date') != yesterday.isoformat():
                raise ReportError('Breakdown report date does not match the requested day.')
            parsed = breakdown(kind, data)
            report['breakdowns'][kind] = parsed
            if parsed is None:
                report['warnings'].append(f'{kind}: unrecognized summary layout; inspect the local JSON report.')
        except ReportError as error:
            report['breakdowns'][kind] = None
            report['warnings'].append(f'{kind}: {error}')
    if any(v is None for group in ('daily', 'previous_day') for v in report[group].values()):
        report['warnings'].append('Daily or comparison metric missing; unavailable is not zero.')
    if report['seven_days']['views'] is None or report['previous_seven_days']['views'] is None:
        report['warnings'].append('Incomplete seven-day data; no partial sum presented as a total.')
    return report

def render(report, demo=False):
    show = lambda v: 'Unavailable' if v is None else f'{v:,}'
    lines = ['# WPStatsLocal daily WordPress traffic report', '',
             '**DEMO: synthetic fixtures, not live traffic.**' if demo else '**Source: authenticated WordPress.com Stats.**', '',
             f"Reporting day: **{report['report_date']}** (Asia/Kolkata).",
             f"Generated: {report['generated_at']}", '', '## Completed day', '',
             '| Metric | Yesterday | Previous day | Change |', '|---|---:|---:|---|']
    for metric in ('views','visitors'):
        now, before = report['daily'][metric], report['previous_day'][metric]
        lines.append(f'| {metric.title()} | {show(now)} | {show(before)} | {change(now,before)} |')
    a,b = report['seven_days'],report['previous_seven_days']
    lines += ['', '## Seven complete days', '', f"{a['start']} through {a['end']}: **{show(a['views'])} views**.",
              f"Previous window {b['start']} through {b['end']}: **{show(b['views'])} views**.",
              f"Change: {change(a['views'],b['views'])}", '',
              'Views count page loads; visitors are WordPress-reported visitors. Daily visitor counts are not summed into a unique weekly audience.']
    for kind,title in [('posts','Top posts/pages'),('referrers','Top referrers'),('countries','Top visitor countries (by views)')]:
        lines += ['', '## '+title, '']
        items = report['breakdowns'].get(kind)
        if items is None:
            lines.append('Unavailable; see warnings or the companion JSON file.')
        elif not items:
            lines.append('WordPress returned no entries for this day.')
        else:
            lines += [f'- {label}: **{value:,} views**' for label,value in items]
    lines += ['', '## Warnings', ''] + (['- '+w for w in report['warnings']] or ['None reported.'])
    lines += ['', 'Private report: do not publish or commit the accompanying raw Stats JSON.',
              'Local files only: this program does not send email or post a message in Codex.','']
    return '\n'.join(lines)

def atomic_write(path, text):
    fd, temp = tempfile.mkstemp(prefix='.report-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            handle.write(text)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def demo_api(today):
    class Demo:
        def get(self, version, suffix='', **params):
            if not suffix: return {'ID': int(SITE), 'URL': 'https://example.wordpress.com', 'options': {'timezone': 5.5}}
            if suffix.endswith('/visits'):
                return {'fields':['period','views','visitors'], 'data':[
                    [(today-timedelta(days=i)).isoformat(), 40+i, 20+i] for i in range(1,17)]}
            items = [{'title':'Synthetic runbook page','views':12}] if suffix.endswith('top-posts') else [{'name':'Synthetic source' if suffix.endswith('referrers') else 'IN','views':8}]
            key = 'posts' if suffix.endswith('top-posts') else 'groups' if suffix.endswith('referrers') else 'views'
            return {'date': params['date'], 'summary': {key: items}}
    return Demo()

class Tests(unittest.TestCase):
    def test_dates(self):
        r=collect(demo_api(date(2026,12,9)),date(2026,12,9))
        self.assertEqual(r['report_date'],'2026-12-08')
        self.assertEqual(r['seven_days']['start'],'2026-12-02')
        self.assertEqual(r['seven_days']['views'],308)
    def test_missing_not_zero(self):
        self.assertIsNone(total({},date(2026,12,8),7))
    def test_zero(self):
        self.assertEqual(number(0),0); self.assertIsNone(number(True)); self.assertIsNone(number(-1))
    def test_baseline_zero(self):
        self.assertIn('undefined',change(5,0)); self.assertIn('Unavailable',change(None,3))
    def test_timezone(self):
        with self.assertRaises(ReportError):validate_site({'ID':int(SITE),'options':{'timezone':'UTC'}})
    def test_schema(self):
        with self.assertRaises(ReportError):parse_visits({'fields':['views'],'data':[[4]]})
    def test_duplicate(self):
        with self.assertRaises(ReportError):parse_visits({'fields':['period','views'],'data':[['2026-12-08',1],['2026-12-08',2]]})
    def test_live_posts_layout(self):
        data={'summary':{'postviews':[{'id':12,'title':'Synthetic post','views':9}], 'total_views':9}}
        self.assertEqual(breakdown('posts',data), [('Synthetic post',9)])
    def test_live_referrer_layout(self):
        data={'summary':{'groups':[{'name':'Synthetic search group','total':7,'results':[]}], 'total_views':7}}
        self.assertEqual(breakdown('referrers',data), [('Synthetic search group',7)])
    def test_referrer_missing_count(self):
        self.assertIsNone(breakdown('referrers',{'summary':{'groups':[{'name':'Unknown'}]}}))
    def test_unknown_breakdown(self):
        self.assertIsNone(breakdown('posts',{'summary':{'unexpected':1}}))
    def test_demo_label(self):
        self.assertIn('synthetic fixtures',render(collect(demo_api(date(2026,12,9)),date(2026,12,9)),True))
    def test_atomic_write(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'x'; atomic_write(p,'old'); atomic_write(p,'new'); self.assertEqual(p.read_text(),'new')
    def test_clean(self):
        self.assertEqual(clean('<b>A</b>\nB'),'A B')
    def test_redirect(self):
        with self.assertRaises(ReportError):NoRedirect().redirect_request(None,None,302,'',{},'https://example.com')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'reports')
    parser.add_argument('--token-file',type=Path,default=token_file())
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--date',type=date.fromisoformat,help='IST run date; defaults to today. Report covers preceding day.')
    args=parser.parse_args()
    if args.self_test:
        return 0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful() else 1
    out=args.output_dir.resolve(); out.mkdir(parents=True,exist_ok=True)
    prefix='demo-' if args.demo else ''
    try:
        today=args.date or datetime.now(IST).date()
        if not args.demo: require_config()
        api=demo_api(today) if args.demo else API(load_token(args.token_file))
        report=collect(api,today)
        stem=prefix+report['report_date']
        md=render(report,args.demo); raw=json.dumps(report,ensure_ascii=False,indent=2)
        atomic_write(out/(stem+'.json'),raw); atomic_write(out/(stem+'.md'),md)
        atomic_write(out/(prefix+'latest.md'),md)
        # Keep latest successful report intact on a later failure.
        status={'status':'DEMO' if args.demo else 'PARTIAL' if report['warnings'] else 'SUCCESS',
                'run_at':datetime.now(IST).isoformat(),'report_file':str(out/(stem+'.md'))}
        atomic_write(out/(prefix+'status.json'),json.dumps(status,indent=2))
        print(status['status']+': '+status['report_file'])
        return 0 if not report['warnings'] else 3
    except (ReportError,ValueError,OSError,subprocess.SubprocessError) as error:
        safe=str(error) if isinstance(error,(ReportError,ValueError)) else 'Local filesystem or credential-process failure.'
        atomic_write(out/(prefix+'status.json'),json.dumps({'status':'ERROR','run_at':datetime.now(IST).isoformat(),'error':safe},indent=2))
        print('ERROR: '+safe,file=sys.stderr)
        return 2

if __name__=='__main__':sys.exit(main())

