# Runs under the current Windows account. No passwords, elevated task or stored GitHub token.
$ErrorActionPreference = 'Stop'
$name = $env:ML_TASK
$old = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($old -and ($old.Actions.WorkingDirectory -ne $env:ML_ROOT)) {
    throw 'A task exists in another folder. Run Remove-Market-Lab.cmd there before moving it.'
}
if ($env:ML_MODE -eq 'status') {
    if (!$old) { throw 'No task found. Run Install-Market-Lab.cmd first.' }
    $old | Format-Table TaskName, State
    $old | Get-ScheduledTaskInfo | Format-List LastRunTime, LastTaskResult, NextRunTime, NumberOfMissedRuns
    exit 0
}
if ($env:ML_MODE -eq 'remove') {
    if ($old) {
        Stop-ScheduledTask -TaskName $name -TaskPath '\'
        Unregister-ScheduledTask -TaskName $name -TaskPath '\' -Confirm:$false
    }
    exit 0
}
if ($env:ML_MODE -notin 'install','validate') { throw 'Unexpected mode' }
$check = $env:ML_MODE -eq 'validate'
if ($check -and $old) { throw 'Validation needs a new task name' }
if ($old -and $old.State -eq 'Running') { throw 'Wait until the current scan finishes and try again.' }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$arg = if ($check) { 'scripts\windows_runner.py --dry-run' } else { 'scripts\windows_runner.py --once' }
$action = New-ScheduledTaskAction -Execute $env:ML_PY -Argument $arg -WorkingDirectory $env:ML_ROOT
$timer = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Minutes 5)
$login = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
try {
    $task = Register-ScheduledTask -TaskName $name -Action $action -Trigger @($timer,$login) -Principal $principal -Settings $settings -Force
    $interval = ($task.Triggers | Where-Object { $_.Repetition.Interval }).Repetition
    if ($interval.Interval -ne 'PT5M' -or $interval.Duration) { throw 'Five-minute repeat did not register correctly.' }
    if (!$check) { Start-ScheduledTask -TaskName $name }
    Write-Host 'Verified indefinite five-minute trigger in Task Scheduler.'
} finally {
    if ($check) {
        Unregister-ScheduledTask -TaskName $name -TaskPath '\' -Confirm:$false -ErrorAction SilentlyContinue
    }
}
