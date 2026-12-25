$ErrorActionPreference = 'Stop'

# Register (or refresh) the job that keeps http://127.0.0.1:8765 available.
# Keep this file ASCII-only: Windows PowerShell 5.1 decodes a .ps1 without a BOM using
# the system ANSI codepage, so non-ASCII text here would be misparsed.
$scriptPath = 'D:\Users\User\Documents\Project Numeris\scripts\start_539_docs_server.ps1'
$taskName = 'Numeris 539 Docs Server'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name

$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" `
    -WorkingDirectory 'D:\Users\User\Documents\Project Numeris' `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""

$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$logon.Delay = 'PT1M'

# Boot trigger: start the server as soon as Windows is up, before anyone logs in.
# An Interactive principal cannot run in that phase, so the principal below is S4U.
$boot = New-ScheduledTaskTrigger -AtStartup

# Revive the server at four fixed local times (09:00, 11:00, 21:00, 23:00) rather than a
# continuous sweep. The Daily parameter set does not accept -RepetitionInterval on this
# PowerShell version, so each requested hour gets its own daily trigger.
$patrol = @(
    (New-ScheduledTaskTrigger -Daily -At '09:00'),
    (New-ScheduledTaskTrigger -Daily -At '11:00'),
    (New-ScheduledTaskTrigger -Daily -At '21:00'),
    (New-ScheduledTaskTrigger -Daily -At '23:00')
)

# S4U = run whether the user is logged on or not, without storing a password. Verified on
# this machine: a task with this principal can still launch the loopback server process.
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
# The server must outlive the launcher, so the task itself only returns after the check.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 10)

Register-ScheduledTask -TaskName $taskName -Action $action -Trigger (@($logon, $boot) + $patrol) `
    -Principal $principal -Settings $settings `
    -Description 'Starts the local report site (127.0.0.1:8765) at system boot and one minute after logon, then checks again daily at 09:00, 11:00, 21:00 and 23:00. Loopback only; never exposed to the local network.' -Force | Out-Null

Start-ScheduledTask -TaskName $taskName
Start-Sleep -Seconds 8
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State | Format-Table -AutoSize
Get-ScheduledTaskInfo -TaskName $taskName | Select-Object LastRunTime, LastTaskResult, NextRunTime | Format-Table -AutoSize
(Get-ScheduledTask -TaskName $taskName).Triggers | ForEach-Object { $_.CimClass.CimClassName }
(Get-ScheduledTask -TaskName $taskName).Principal | Select-Object LogonType, RunLevel | Format-Table -AutoSize
