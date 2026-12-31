param([string]$MirrorRoot = '')
$ErrorActionPreference = 'Stop'
$taskName = 'LinuxSME-Codex-Chat-Logger'
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$local = [Environment]::GetFolderPath('LocalApplicationData')
$profile = [Environment]::GetFolderPath('UserProfile')
$install = Join-Path $local 'LinuxSME\ChatLogger'
$output = Join-Path $local 'LinuxSME\ChatLogs'
$python = Join-Path $local 'Programs\Python\Python312\python.exe'
$pythonw = Join-Path $local 'Programs\Python\Python312\pythonw.exe'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $pythonw)) { throw 'Install Python3.12 for this user first, or adapt these two reviewed paths.' }
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) { throw 'Task exists. Inspect it; this installer will not replace it.' }
New-Item -ItemType Directory -Path $install,$output -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'logger.py') -Destination (Join-Path $install 'logger.py')
$codex = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $profile '.codex' }
$config = @{source_roots=@((Join-Path $codex 'sessions'),(Join-Path $codex 'archived_sessions'));output_root=$output}
if ($MirrorRoot) { $config.mirror_root = $MirrorRoot }
$configPath=Join-Path $install 'config.json'
[IO.File]::WriteAllText($configPath,($config|ConvertTo-Json -Depth 5),(New-Object System.Text.UTF8Encoding($false)))
$script=Join-Path $install 'logger.py'
& $python -X utf8 $script --config $configPath --print-status
if ($LASTEXITCODE -notin @(0,2)) { throw 'Archive failed; task not registered.' }
$arguments='-X utf8 "{0}" --config "{1}"' -f $script,$configPath
$action=New-ScheduledTaskAction -Execute $pythonw -Argument $arguments -WorkingDirectory $install
$daily=New-ScheduledTaskTrigger -Daily -At '00:00'
$repeat=New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Days 1)
$daily.Repetition=$repeat.Repetition
$logon=New-ScheduledTaskTrigger -AtLogOn -User $identity
$principal=New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Hidden -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger @($daily,$logon) -Principal $principal -Settings $settings -Description 'Private original local VS Code Codex chat archive; no public upload.' | Out-Null
Start-ScheduledTask -TaskName $taskName
Get-ScheduledTaskInfo -TaskName $taskName
