"""Register the verified Python reporter directly with Windows Task Scheduler."""
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
from settings import SITE, require_config
NAME = "WPStatsLocal-" + SITE + "-Daily-10AM-IST"
def ps(code):
    r = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',code],capture_output=True,text=True)
    if r.returncode: raise RuntimeError('Windows scheduler or identity query failed: '+r.stderr.strip())
    return r.stdout.strip()
def main():
    require_config()
    if ps('(Get-TimeZone).Id') != 'India Standard Time':
        raise RuntimeError('Expected India Standard Time; no system timezone change made.')
    existing = ps("$t=Get-ScheduledTask -TaskName '"+NAME+"' -ErrorAction SilentlyContinue; if($t){'EXISTS'}; exit 0")
    if existing: raise RuntimeError('Task already exists; refusing to overwrite it.')
    preflight = subprocess.run([sys.executable,str(ROOT/'traffic_report.py')])
    if preflight.returncode: raise RuntimeError('Live report preflight failed; no task created.')
    sid = ps('[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value')
    pythonw = Path(sys.executable).with_name('pythonw.exe')
    if not pythonw.is_file(): raise RuntimeError('pythonw.exe missing; cannot configure hidden direct Python runner.')
    start = datetime.now().replace(hour=10,minute=0,second=0,microsecond=0)
    if start <= datetime.now(): start += timedelta(days=1)
    ns='http://schemas.microsoft.com/windows/2004/02/mit/task'
    ET.register_namespace('',ns)
    def node(parent,name,text=None,**attrs):
        child=ET.SubElement(parent,'{'+ns+'}'+name,attrs)
        if text is not None: child.text=str(text)
        return child
    task=ET.Element('{'+ns+'}Task',{'version':'1.2'})
    reg=node(task,'RegistrationInfo'); node(reg,'Description','Read-only WordPress traffic report; daily 10AM IST; local files only. Requires the same logged-in user, internet, and workspace access.')
    triggers=node(task,'Triggers'); trigger=node(triggers,'CalendarTrigger')
    node(trigger,'StartBoundary',start.isoformat()); node(trigger,'Enabled','true')
    daily=node(trigger,'ScheduleByDay'); node(daily,'DaysInterval','1')
    principals=node(task,'Principals'); principal=node(principals,'Principal',id='Author')
    node(principal,'UserId',sid); node(principal,'LogonType','InteractiveToken'); node(principal,'RunLevel','LeastPrivilege')
    settings=node(task,'Settings')
    for key,value in [('MultipleInstancesPolicy','IgnoreNew'),('DisallowStartIfOnBatteries','false'),('StopIfGoingOnBatteries','false'),('AllowHardTerminate','true'),('StartWhenAvailable','true'),('RunOnlyIfNetworkAvailable','false'),('AllowStartOnDemand','true'),('Enabled','true'),('Hidden','false'),('RunOnlyIfIdle','false'),('WakeToRun','false'),('ExecutionTimeLimit','PT10M'),('Priority','7')]: node(settings,key,value)
    actions=node(task,'Actions',Context='Author'); action=node(actions,'Exec')
    node(action,'Command',pythonw)
    node(action,'Arguments','"'+str(ROOT/'traffic_report.py')+'" --output-dir "'+str(ROOT/'reports')+'"')
    node(action,'WorkingDirectory',str(ROOT))
    path=ROOT/'scheduled-task.xml'
    ET.ElementTree(task).write(path,encoding='utf-16',xml_declaration=True)
    result=subprocess.run(['schtasks.exe','/Create','/TN',NAME,'/XML',str(path)],capture_output=True,text=True)
    if result.returncode: raise RuntimeError('Task registration failed: '+result.stderr.strip()+result.stdout.strip())
    print(result.stdout.strip())
    details=ps("$t=Get-ScheduledTask -TaskName '"+NAME+"'; $i=Get-ScheduledTaskInfo -TaskName '"+NAME+"'; [pscustomobject]@{Name=$t.TaskName;State=[string]$t.State;Enabled=$t.Settings.Enabled;NextRunTime=$i.NextRunTime.ToString('o');Timezone=(Get-TimeZone).Id;Command=$t.Actions.Execute;Arguments=$t.Actions.Arguments;LogonType=[string]$t.Principal.LogonType}|ConvertTo-Json")
    (ROOT/'SCHEDULE_STATUS.json').write_text(details,encoding='utf-8'); print(details)
if __name__=='__main__':
    try: main()
    except Exception as error: print('ERROR: '+str(error),file=sys.stderr); sys.exit(2)

