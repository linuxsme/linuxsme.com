param(
 [Parameter(Mandatory=$true)][string]$Python,
 [Parameter(Mandatory=$true)][string]$Publisher,
 [Parameter(Mandatory=$true)][string]$Queue,
 [Parameter(Mandatory=$true)][string]$MediaRoot,
 [Parameter(Mandatory=$true)][string]$ChannelId,
 [string]$TaskName='LinuxSME-YouTube-Queue'
)
$ErrorActionPreference='Stop'
if($ChannelId -notmatch '^UC[A-Za-z0-9_-]{22}$'){throw 'Use your exact real channel ID'}
foreach($value in @($Python,$Publisher,$Queue,$MediaRoot)){
 if($value.Contains('"') -or $value.Contains("`r") -or $value.Contains("`n")){throw 'Unsupported path characters'}
}
$Python=(Resolve-Path -LiteralPath $Python).Path
$Publisher=(Resolve-Path -LiteralPath $Publisher).Path
$Queue=(Resolve-Path -LiteralPath $Queue).Path
$MediaRoot=(Resolve-Path -LiteralPath $MediaRoot).Path.TrimEnd('\')
if($Queue.StartsWith('\\') -or $MediaRoot.StartsWith('\\')){throw 'Use local hydrated queue and media storage, not an SMB path'}
if(Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue){throw 'Existing task preserved; inspect it instead of overwriting'}
$arguments='"'+$Publisher+'" worker --publish --queue "'+$Queue+'" --media-root "'+$MediaRoot+'" --channel-id '+$ChannelId+' --max-jobs 1'
$action=New-ScheduledTaskAction -Execute $Python -Argument $arguments -WorkingDirectory ([System.IO.Path]::GetDirectoryName($Publisher))
# Explicit finite duration: review and renew this schedule before the one-year end date.
$trigger=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 365)
$user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Reviewed local video queue; public uploads; max one job per run; annual schedule review.' | Select-Object TaskName,State
Write-Output 'Task registered. Verify a real run and public playback; registration is not proof of successful uploading.'

