$ErrorActionPreference = 'Stop'
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path $py) -or !(Test-Path "$PSScriptRoot\src\sync.py")) {throw 'Check project root'}
$name = 'MMD-DE01-USGS'
if (!(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) {
    $a = New-ScheduledTaskAction -Execute $py -Argument 'src\sync.py' -WorkingDirectory $PSScriptRoot
    $t = New-ScheduledTaskTrigger -Daily -At '09:00'
    $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $name -Action $a -Trigger $t -Settings $s | Out-Null
}
Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName,NextRunTime,LastRunTime,LastTaskResult
