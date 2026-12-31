"""Weekly wrapper: bounded build, persistent local/shared health, no pruning."""
import datetime
import json
import subprocess
import sys
import traceback
from pathlib import Path
from archive_monitor import atomic_text, publish_health, dashboard_html, limits
from archive_common import IST, save_json

def main():
    here = Path(__file__).parent
    status = {'finished': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'exit_code': 1}
    cfg = None
    try:
        cfg = json.loads((here/'config.json').read_text(encoding='utf-8-sig'))
        command = [sys.executable, '-X', 'utf8', str(here/'archive_builder.py'), '--config', str(here/'config.json'), '--due-only']
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', timeout=3*3600)
        atomic_text(here/'last-task-output.txt', result.stdout)
        status['exit_code'] = result.returncode
    except Exception as error:
        status['error'] = str(error)
        atomic_text(here/'last-task-output.txt', traceback.format_exc())
    status['finished'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    save_json(here/'last-task-status.json', status)
    try:
        if cfg is None:
            report = dict(checked_ist=datetime.datetime.now(IST).isoformat(), state='error', alerts=[dict(code='configuration_unavailable', severity='error', message=status.get('error','Cannot read configuration'))], monitoring=limits({}), latest_snapshot=None, retention=None)
            save_json(here/'archive-health.json', report)
            atomic_text(here/'archive-health.html', dashboard_html(report))
        else:
            report = publish_health(cfg, here, status)
            status['health_state'] = report['state']
            # An overdue snapshot/failed report must not look like a successful task.
            if report['state']=='error' and status['exit_code']==0:
                status['exit_code']=1
            save_json(here/'last-task-status.json', status)
    except Exception as error:
        status['monitor_error'] = str(error)
        status['exit_code'] = status['exit_code'] or 1
        save_json(here/'last-task-status.json', status)
    return status['exit_code']

if __name__ == '__main__':
    raise SystemExit(main())