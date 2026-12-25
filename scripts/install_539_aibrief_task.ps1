$ErrorActionPreference = 'Stop'
$scriptPath = 'D:\Users\User\Documents\Project Numeris\scripts\update_539_aibrief.ps1'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -WorkingDirectory 'D:\Users\User\Documents\Project Numeris' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay = 'PT1M'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 6 -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit (New-TimeSpan -Minutes 3) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'Numeris 539 AI Brief Logon Update' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description '登入後更新D槽539 AI快報，失敗每5分鐘重試，最多6次。' -Force | Out-Null
Start-ScheduledTask -TaskName 'Numeris 539 AI Brief Logon Update'
Get-ScheduledTask -TaskName 'Numeris 539 AI Brief Logon Update' | Select-Object TaskName,State
