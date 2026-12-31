"""Private archive health, capacity estimates and retention PREVIEW. Never deletes."""
import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from archive_common import IST, save_json, within

GIB = 1024 ** 3
BUILD_ID = re.compile(r'^\d{4}-\d{2}-\d{2}-\d{6}-[a-f0-9]{6}$')

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def timestamp(value):
    result = dt.datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError('Archive timestamp must include a timezone')
    return result.astimezone(IST)

def sunday_due(now):
    now = now.astimezone(IST)
    due = (now - dt.timedelta(days=(now.weekday() + 1) % 7)).replace(hour=9, minute=0, second=0, microsecond=0)
    return due if now >= due else due - dt.timedelta(days=7)

def limits(cfg):
    value = cfg.get('monitoring', {})
    result = dict(grace_hours=float(value.get('grace_hours', 24)), stale_after_days=float(value.get('stale_after_days', 9)), slow_build_seconds=float(value.get('slow_build_seconds', 7200)))
    if not 0 <= result['grace_hours'] <= 168 or not 1 <= result['stale_after_days'] <= 365 or result['slow_build_seconds'] < 60:
        raise ValueError('Invalid monitoring bounds')
    return result

def item_count(counts):
    return sum(int(counts.get(k, {}).get('total', 0)) for k in ('posts', 'pages'))

def tree_bytes(root):
    return sum(p.stat().st_size for p in Path(root).rglob('*') if p.is_file())

def accepted_snapshot(root):
    """Presence/size checks only; does NOT re-hash the accepted ZIP."""
    root = Path(root).resolve()
    value = read_json(root / 'latest-success.json')
    bid = value.get('build_id', '')
    if value.get('status') != 'success' or not BUILD_ID.fullmatch(bid):
        raise ValueError('Invalid accepted snapshot identity')
    folder = within(root / 'builds' / bid, root / 'builds')
    site = folder / 'site'
    archive = folder / ('linuxsme-static-' + bid + '.zip')
    if Path(value['site']).resolve() != site.resolve() or Path(value['zip']['path']).resolve() != archive.resolve():
        raise ValueError('Accepted snapshot paths do not match its build ID')
    if not (site / 'index.html').is_file() or not archive.is_file():
        raise ValueError('Accepted site/ZIP is missing')
    if archive.stat().st_size != int(value['zip']['bytes']):
        raise ValueError('Accepted ZIP size differs from its recorded size')
    timestamp(value['created_ist'])
    return value

def storage_preflight(root, counts):
    """Conservative heuristic, not a guarantee about future downloads."""
    root = Path(root)
    previous = None
    if (root / 'latest-success.json').exists():
        previous = accepted_snapshot(root)
    expanded = 0
    ratio = 1.0
    if previous:
        expanded = sum(int(row['bytes']) for row in read_json(Path(previous['site']) / 'file-manifest.json'))
        ratio = max(1.0, item_count(counts) / max(item_count(previous['counts']), 1))
    estimated = max(2 * GIB, int(expanded * ratio * 3 + GIB // 2))
    free = shutil.disk_usage(root).free
    result = dict(free_bytes=free, estimated_required_bytes=estimated, previous_expanded_site_bytes=expanded, content_growth_factor=round(ratio, 3), method='Minimum 2GiB; otherwise 3x prior expanded site scaled by item-count growth plus 512MiB reserve. Heuristic only.', passed=free >= estimated)
    if not result['passed']:
        raise ValueError(f'Capacity estimate needs {estimated} bytes free; only {free} available. No archives were deleted.')
    return result

def growth_report(site, root, counts, assets, started, preflight, previous=None):
    site = Path(site)
    files = [p for p in site.rglob('*') if p.is_file()]
    sizes = [(p, p.stat().st_size) for p in files]
    def size_under(part):
        return sum(size for p, size in sizes if p.is_relative_to(site / part))
    current = item_count(counts)
    old = item_count(previous.get('counts', {})) if previous else None
    return dict(published_items=current, posts=int(counts.get('posts', {}).get('total', 0)), pages=int(counts.get('pages', {}).get('total', 0)), categories=int(counts.get('categories', {}).get('total', 0)), change_since_previous=None if old is None else current-old, html_pages=sum(p.suffix.lower()=='.html' for p in files), expanded_site_bytes=sum(s for _, s in sizes), image_bytes=size_under('assets/images'), video_bytes=size_under('assets/videos'), download_bytes=size_under('assets/downloads'), asset_files=len(assets), largest_assets=sorted([dict(path=v['path'], bytes=v['bytes']) for v in assets.values()], key=lambda v:v['bytes'], reverse=True)[:10], elapsed_seconds=round((dt.datetime.now(IST)-started).total_seconds(), 3), free_bytes_after_build=shutil.disk_usage(root).free, capacity_preflight=preflight)

def retention_preview(root, cfg, latest, now):
    """Classify only. No delete/move operation exists in this module."""
    root = Path(root).resolve()
    settings = cfg.get('retention', {})
    if settings.get('mode', 'preview-only') != 'preview-only':
        raise ValueError('Only preview-only retention is supported; deletion requires a separate reviewed action')
    recent = int(settings.get('recent_successes', 8))
    months = int(settings.get('monthly_periods', 12))
    failed_days = int(settings.get('review_failed_after_days', 30))
    if not 1 <= recent <= 104 or not 1 <= months <= 120 or not 1 <= failed_days <= 3650:
        raise ValueError('Invalid retention preview bounds')
    rows = []
    builds = root / 'builds'
    if builds.exists():
        for folder in builds.iterdir():
            if not folder.is_dir() or not BUILD_ID.fullmatch(folder.name):
                continue
            within(folder, builds)
            row = dict(build_id=folder.name, bytes=tree_bytes(folder), action='keep', reasons=[])
            try:
                result = read_json(folder / 'result.json')
                if result.get('status') != 'success' or result.get('build_id') != folder.name:
                    raise ValueError('Unclassified result')
                row['created_ist'] = timestamp(result['created_ist']).isoformat()
                row['kind'] = 'accepted-success'
            except Exception:
                row['kind'] = 'incomplete-or-unclassified'
                age = (now.timestamp()-folder.stat().st_mtime) / 86400
                if age >= failed_days and (folder / 'public-posts.json').exists() and folder.name != latest:
                    row.update(action='review-only', reasons=['Old incomplete candidate; inspect before any removal'])
                else:
                    row['reasons'] = ['Incomplete/unclassified: retained by default']
            rows.append(row)
    successes = sorted([r for r in rows if r['kind']=='accepted-success'], key=lambda r:r['created_ist'], reverse=True)
    for row in successes[:recent]:
        row['reasons'].append('One of the newest successful snapshots')
    seen_months = set()
    seen_years = set()
    current_month = now.year * 12 + now.month
    for row in successes:
        created = timestamp(row['created_ist'])
        month = created.year * 12 + created.month
        if 0 <= current_month-month < months and month not in seen_months:
            row['reasons'].append('Newest snapshot in a retained calendar month')
            seen_months.add(month)
        if created.year not in seen_years:
            row['reasons'].append('Newest yearly snapshot; yearly history retained')
            seen_years.add(created.year)
        if row['build_id'] == latest:
            row['reasons'].append('Current latest-success: always protected')
        if not row['reasons']:
            row.update(action='review-only', reasons=['Outside proposed recent/monthly/yearly retention; approval still required'])
    return dict(mode='preview-only', deletion_enabled=False, policy=dict(recent_successes=recent, monthly_periods=months, keep_yearly=True, review_failed_after_days=failed_days), builds=sorted(rows, key=lambda r:r['build_id'], reverse=True), total_build_bytes=sum(r['bytes'] for r in rows), review_only_bytes=sum(r['bytes'] for r in rows if r['action']=='review-only'), cache_and_video_stage='Not candidates for deletion; not included in proposed savings')

def collect_health(cfg, now=None, task_status=None):
    now = now or dt.datetime.now(IST)
    policy = limits(cfg)
    root = Path(cfg['output_root'])
    report = dict(checked_ist=now.isoformat(), state='healthy', alerts=[], monitoring=policy, latest_snapshot=None, retention=None, verification_scope='Snapshot presence/ZIP size and saved validation results only; no fresh ZIP hash, no cloud-sync or public-hosting check', notifications='Local/shared dashboard only; no email, push or new scheduled task')
    def alert(code, message, severity='warning'):
        report['alerts'].append(dict(code=code, severity=severity, message=message))
    try:
        if not root.is_dir():
            raise OSError('Archive share/directory is unavailable')
        latest = accepted_snapshot(root)
        created = timestamp(latest['created_ist'])
        due = sunday_due(now)
        growth = latest.get('growth')
        if growth is None:
            manifest = read_json(Path(latest['site'])/'file-manifest.json')
            growth = dict(published_items=item_count(latest['counts']), html_pages=latest.get('static_validation',{}).get('html_pages'), expanded_site_bytes=sum(int(x['bytes']) for x in manifest), video_bytes=sum(int(x['bytes']) for x in manifest if x['path'].startswith('assets/videos/')), download_bytes=sum(int(x['bytes']) for x in manifest if x['path'].startswith('assets/downloads/')), image_bytes=sum(int(x['bytes']) for x in manifest if x['path'].startswith('assets/images/')), timing_available=False, note='Legacy snapshot: sizes derived from saved manifest; build timings were not recorded')
        report['latest_snapshot'] = dict(build_id=latest['build_id'], created_ist=created.isoformat(), age_days=round((now-created).total_seconds()/86400, 3), counts=latest['counts'], zip_bytes=latest['zip']['bytes'], zip_sha256=latest['zip']['sha256'], growth=growth, latest_due_ist=due.isoformat())
        if created > now + dt.timedelta(minutes=5):
            alert('future_timestamp', 'Snapshot time is in the future; check the clock', 'error')
        if (now-created).total_seconds() > policy['stale_after_days']*86400 or (created < due and now >= due+dt.timedelta(hours=policy['grace_hours'])):
            alert('stale_snapshot', 'The latest verified snapshot is stale/overdue. Check task output and refresh when the laptop/network are available.', 'error')
        elif created < due:
            alert('refresh_due', 'Weekly refresh is due; it is still within the configured grace period', 'info')
        if (root/'last-run.json').exists():
            last = read_json(root/'last-run.json')
            if last.get('status')=='failed' and timestamp(last['at_ist']) >= created:
                alert('last_build_failed', 'The latest build failed; the last good archive is retained. ' + str(last.get('error',''))[:400], 'error')
        report['free_bytes'] = shutil.disk_usage(root).free
        report['retention'] = retention_preview(root, cfg, latest['build_id'], now)
        report['storage_usage'] = dict(builds_bytes=report['retention']['total_build_bytes'], cache_bytes=tree_bytes(root/'cache') if (root/'cache').is_dir() else 0, video_stage_bytes=tree_bytes(root/'video-stage') if (root/'video-stage').is_dir() else 0)
        growth = latest.get('growth') or {}
        required = (growth.get('capacity_preflight') or {}).get('estimated_required_bytes', 2*GIB)
        if report['free_bytes'] < required:
            alert('low_space', 'Available space is below the previous build capacity estimate. Review storage; nothing has been deleted.')
        elif report['free_bytes'] < required*1.5:
            alert('limited_storage_headroom', 'Free space is less than 1.5x the prior/minimum build estimate. Growth or several retained weekly copies may exhaust it; review storage before that happens.')
        if growth.get('elapsed_seconds', 0) >= policy['slow_build_seconds']:
            alert('slow_build', 'The previous build approached the task runtime budget; review timings before increasing limits.')
    except Exception as error:
        alert('archive_unavailable_or_invalid', str(error)[:400], 'error')
    if task_status and task_status.get('exit_code', 0):
        alert('task_failed', 'The wrapper reported a failure. Inspect local last-task-output.txt; accepted archives are unchanged.', 'error')
    severities = {a['severity'] for a in report['alerts']}
    report['state'] = 'error' if 'error' in severities else 'warning' if 'warning' in severities else 'due' if 'info' in severities else 'healthy'
    return report

def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name+'.tmp-'+uuid.uuid4().hex[:8])
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)

def dashboard_html(report, launcher=False):
    snapshot = report.get('latest_snapshot')
    links = '<p>Keep the whole extracted site folder. This is a private archive, not public hosting.</p>'
    if launcher and snapshot:
        bid = snapshot['build_id']
        if not BUILD_ID.fullmatch(bid):
            raise ValueError('Unsafe dashboard build ID')
        links = f'<p><a href="builds/{bid}/site/index.html">Open the latest verified offline website</a></p><p><a href="builds/{bid}/linuxsme-static-{bid}.zip">Portable ZIP - extract before browsing</a></p><p><a href="HEALTH.html">Detailed health and retention preview</a></p>' + links
    alerts = ''.join('<li>'+html.escape(a['code']+': '+a['message'])+'</li>' for a in report['alerts']) or '<li>No recorded alerts at the last check.</li>'
    summary = ''
    if snapshot:
        g = snapshot.get('growth') or {}
        rows = [('Published posts', snapshot['counts'].get('posts',{}).get('total',0)), ('Published pages', snapshot['counts'].get('pages',{}).get('total',0)), ('Generated HTML pages', g.get('html_pages','Not recorded')), ('Expanded site MiB', round(g.get('expanded_site_bytes',0)/1024**2,2)), ('Portable ZIP MiB', round(snapshot['zip_bytes']/1024**2,2)), ('Free space GiB', round(report.get('free_bytes',0)/GIB,2)), ('Last build seconds', g.get('elapsed_seconds','Not recorded for the older snapshot'))]
        summary = '<h2>Growth and storage</h2><table>'+''.join('<tr><th style="text-align:left;padding-right:2rem">'+html.escape(str(k))+'</th><td>'+html.escape(str(v))+'</td></tr>' for k,v in rows)+'</table>'
    retention = report.get('retention')
    if retention:
        summary += '<h2>Retention preview only</h2><p>Proposed: newest 8 successful snapshots, one per calendar month for 12 months, and yearly snapshots. Current latest is always protected. Review-only space: '+str(round(retention['review_only_bytes']/1024**2,2))+' MiB. NO deletion is enabled.</p>'
    details = html.escape(json.dumps(report, ensure_ascii=False, indent=2))
    data = json.dumps(report, ensure_ascii=False).replace('<','\\u003c')
    script = r'''const r=JSON.parse(document.getElementById('health-data').textContent);const s=r.latest_snapshot;if(s){const now=Date.now(),created=Date.parse(s.created_ist),ist=new Date(now+19800000);let due=Date.UTC(ist.getUTCFullYear(),ist.getUTCMonth(),ist.getUTCDate()-ist.getUTCDay(),3,30);if(now<due)due-=604800000;const stale=now-created>r.monitoring.stale_after_days*86400000||(created<due&&now>=due+r.monitoring.grace_hours*3600000);const p=document.getElementById('live-age');p.textContent='Snapshot age now: '+((now-created)/86400000).toFixed(1)+' days. '+(stale?'STALE / OVERDUE - run the health check and inspect the weekly task.':'Not stale by the age/schedule rule.');p.className=stale?'error':'ok';}'''
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>Portable website archive health</title><style>body{font:16px system-ui;max-width:1000px;margin:2rem auto;padding:1rem;line-height:1.6}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f4f6;padding:1rem}.error{color:#991b1b;background:#fee2e2;padding:1rem}.ok{color:#14532d;background:#dcfce7;padding:1rem}a{color:#1d4ed8}</style><h1>Portable website archive: '+html.escape(report['state'].upper())+'</h1><p>Last health check: '+html.escape(report['checked_ist'])+'</p><p id="live-age">Enable JavaScript for a current-age warning. Recorded checks below are not live.</p>'+links+'<h2>Recorded alerts</h2><ul>'+alerts+'</ul>'+summary+'<p>The age warning recalculates when opened. File presence, failures, storage and retention update only when the checker runs. No email/push alerts. No files are deleted.</p><details><summary>Growth, health and retention details</summary><pre>'+details+'</pre></details><script id="health-data" type="application/json">'+data+'</script><script>'+script+'</script></html>'

def publish_health(cfg, local_dir=None, task_status=None):
    report = collect_health(cfg, task_status=task_status)
    if local_dir:
        save_json(Path(local_dir)/'archive-health.json', report)
        atomic_text(Path(local_dir)/'archive-health.html', dashboard_html(report))
    root = Path(cfg['output_root'])
    if root.is_dir():
        try:
            save_json(root/'health-report.json', report)
            if report['retention'] is not None:
                save_json(root/'retention-preview.json', report['retention'])
            atomic_text(root/'HEALTH.html', dashboard_html(report))
            if report['latest_snapshot']:
                atomic_text(root/'OPEN-LATEST.html', dashboard_html(report, launcher=True))
        except Exception as error:
            report['alerts'].append(dict(code='shared_report_write_failed', severity='error', message=str(error)[:400]))
            report['state']='error'
            if local_dir:
                save_json(Path(local_dir)/'archive-health.json', report)
                atomic_text(Path(local_dir)/'archive-health.html', dashboard_html(report))
    return report

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description='Read-only preservation health and retention preview; never deletes')
    parser.add_argument('--config', required=True)
    parser.add_argument('--local-dir')
    args=parser.parse_args()
    result=publish_health(read_json(args.config), args.local_dir)
    print(json.dumps(dict(state=result['state'], alerts=result['alerts'], retention_mode='preview-only'), ensure_ascii=False))
    raise SystemExit(1 if result['state']=='error' else 0)