param(
 [Parameter(Mandatory=$true)][string]$Python,
 [string]$TaskName='Portable-WordPress-Weekly-Archive'
)
# Run as the intended signed-in user. Registers ONE limited task; no password/policy changes.
$ErrorActionPreference='Stop'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {throw 'Supply the full path to the prepared venv pythonw.exe'}
$Python=[IO.Path]::GetFullPath($Python)
if ([IO.Path]::GetFileName($Python) -ne 'pythonw.exe') {throw 'Use pythonw.exe from the reviewed virtual environment'}
if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {throw 'Task already exists. Inspect it; this installer never replaces tasks.'}
$user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($user -match 'CodexSandbox') {throw 'Run as the intended signed-in user'}
$program=$PSScriptRoot
$config=Join-Path $program 'config.json'
if (-not (Test-Path -LiteralPath $config -PathType Leaf)) {throw 'Create config.json and pass a full manual build first'}
$cfg=Get-Content -LiteralPath $config -Raw | ConvertFrom-Json
$latest=Join-Path $cfg.output_root 'latest-success.json'
if (-not (Test-Path -LiteralPath $latest -PathType Leaf)) {throw 'A verified manual archive is required before registering a task'}
# Due calculation is fixed to IST. Do NOT silently change the system timezone.
if ((Get-TimeZone).Id -ne 'India Standard Time') {throw 'This release schedules Sunday09:00 IST. Use manual builds in other timezones or review/adapt BOTH scheduler and due/health logic.'}
$action=New-ScheduledTaskAction -Execute $Python -Argument ('-X utf8 "{0}"' -f (Join-Path $program 'run_task.py')) -WorkingDirectory $program
$triggers=@((New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek Sunday -At '09:00'),(New-ScheduledTaskTrigger -AtLogOn -User $user))
$principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) -Hidden
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Principal $principal -Settings $settings -Description 'Public WordPress portable archive. Sunday09:00IST; due-only sign-in catch-up; no pruning.' | Out-Null
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName,State
Write-Output 'Task registered. No build started by the installer. Test startup separately and inspect last-task-status.json.'
