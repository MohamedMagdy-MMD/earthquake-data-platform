param([switch]$CheckNow)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$health = Join-Path $PSScriptRoot 'src\health.py'
if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $health)) {
    throw 'Install the project virtual environment first.'
}
if ($CheckNow) {
    $folder = Join-Path $PSScriptRoot 'logs'
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    $log = Join-Path $folder 'health.log'
    Add-Content -LiteralPath $log -Value (Get-Date -Format o)
    $ErrorActionPreference = 'Continue'
    & $python $health *>> $log
    exit $LASTEXITCODE
}
$name = 'MMD-DE01-Health'
if (!(Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) {
    $arguments = '-NoProfile -NonInteractive -File "' + $PSCommandPath + '" -CheckNow'
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -Daily -At '12:00'
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings | Out-Null
}
Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName,NextRunTime,LastRunTime,LastTaskResult
