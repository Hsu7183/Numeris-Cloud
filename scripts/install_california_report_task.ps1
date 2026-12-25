$ErrorActionPreference = 'Stop'
$scriptPath = 'D:\Users\User\Documents\Project Numeris\scripts\update_539_local_report.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory 'D:\Users\User\Documents\Project Numeris' -Argument ('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $scriptPath + '"')
$triggers = @('00:10','10:40','11:10','20:45','21:00','21:15','21:30','21:45','22:00','22:10','22:15','23:00','23:20') | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 15)
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
$logon = New-ScheduledTaskTrigger -AtLogOn -User $identity
$logon.Delay = 'PT1M'
$triggers = @($triggers) + @($logon)
Register-ScheduledTask -TaskName 'Numeris-California-Daily-Report' -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Refresh official Daily 539, workbench, AI brief, California results, Lotto 6/49 and both local daily A4 PDFs/previews; catch up after login.' -Force | Select-Object TaskName,State
