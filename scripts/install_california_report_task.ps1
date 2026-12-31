$ErrorActionPreference = 'Stop'
$projectRoot = 'D:\Users\User\Documents\Project Numeris'
$scriptPath = Join-Path $projectRoot 'scripts/update_539_local_report.ps1'
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$taskName = 'Numeris-California-Daily-Report'
$backupFolder = Join-Path $projectRoot ('outputs/local-update/task-backups/' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $backupFolder -Force | Out-Null
$existing = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
if ($existing) {
    Export-ScheduledTask -TaskName $taskName | Set-Content -LiteralPath (Join-Path $backupFolder 'daily-report.xml') -Encoding UTF8
    $triggers = @($existing.Triggers)
} else {
    $triggers = @('00:10','10:40','11:10','20:45','21:00','21:15','21:30','21:45','22:00','22:10','22:15','23:00','23:20') | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
    $logon = New-ScheduledTaskTrigger -AtLogOn -User $identity
    $logon.Delay = 'PT1M'
    $triggers = @($triggers) + @($logon)
}
$execute = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$arguments = '-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $scriptPath + '"'
$action = New-ScheduledTaskAction -Execute $execute -WorkingDirectory $projectRoot -Argument $arguments
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Principal $principal -Description 'Refresh both lottery reports; rebuild saved draws offline, then fetch and publish after login or network reconnection.' -Force | Out-Null

# Native cmdlets do not expose EventTrigger; append it to the exported task XML.
[xml]$taskXml = Export-ScheduledTask -TaskName $taskName
$ns = $taskXml.DocumentElement.NamespaceURI
$manager = New-Object System.Xml.XmlNamespaceManager($taskXml.NameTable)
$manager.AddNamespace('t', $ns)
$triggerNode = $taskXml.SelectSingleNode('/t:Task/t:Triggers', $manager)
$networkTriggers = @($triggerNode.SelectNodes('t:EventTrigger', $manager) | Where-Object { $_.Subscription -like '*Microsoft-Windows-NetworkProfile/Operational*' })
if ($networkTriggers.Count -eq 0) {
    $event = $taskXml.CreateElement('EventTrigger', $ns)
    foreach ($pair in @(@('Enabled','true'), @('Subscription','<QueryList><Query Id="0" Path="Microsoft-Windows-NetworkProfile/Operational"><Select Path="Microsoft-Windows-NetworkProfile/Operational">*[System[(EventID=10000)]]</Select></Query></QueryList>'), @('Delay','PT30S'))) {
        $child = $taskXml.CreateElement($pair[0], $ns)
        $child.InnerText = $pair[1]
        [void]$event.AppendChild($child)
    }
    [void]$triggerNode.AppendChild($event)
    Register-ScheduledTask -TaskName $taskName -Xml $taskXml.OuterXml -Force | Out-Null
}

# S4U can run the offline build before login without saving a password.
# The existing interactive task performs network access with the user's credentials.
$bootName = 'Numeris Local Offline Startup'
if (Get-ScheduledTask -TaskName $bootName -ErrorAction SilentlyContinue) {
    Export-ScheduledTask -TaskName $bootName | Set-Content -LiteralPath (Join-Path $backupFolder 'offline-startup.xml') -Encoding UTF8
}
$boot = New-ScheduledTaskTrigger -AtStartup
$boot.Delay = 'PT30S'
$bootAction = New-ScheduledTaskAction -Execute $execute -WorkingDirectory $projectRoot -Argument ($arguments + ' -Offline')
$bootPrincipal = New-ScheduledTaskPrincipal -UserId $identity -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName $bootName -Action $bootAction -Trigger $boot -Settings $settings -Principal $bootPrincipal -Description 'Rebuild both lottery reports from saved official draws at startup, even offline; queue publication for login or reconnection.' -Force | Out-Null
Get-ScheduledTask -TaskName $taskName,$bootName | Select-Object TaskName,State
