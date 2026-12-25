param([string]$Destination = 'D:\Users\User\Documents\Project Numeris\outputs\桌面與下載整理\桌面')
$ErrorActionPreference = 'Stop'
$Destination = [IO.Path]::GetFullPath($Destination)
if (-not $Destination.StartsWith('D:\Users\User\Documents\', [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Project outputs must be stored under D:\Users\User\Documents.'
}
$projectRoot = 'D:\Users\User\Documents\Project Numeris'
$logPath = Join-Path $projectRoot 'outputs/539-aibrief-update.log'
$source = 'https://www.pilio.idv.tw/lto539/sqlaibrief.asp'
try {
    [IO.Directory]::CreateDirectory($Destination) | Out-Null
    $response = Invoke-WebRequest -Uri $source -UseBasicParsing -TimeoutSec 45
    $html = [System.Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray())
    $dateMatch = [regex]::Match($html, '開獎更新日期\s*[:：]\s*(\d{4}/\d{2}/\d{2})')
    $articleMatch = [regex]::Match($html, '(?s)<div\s+class="ai-brief"\s*>(.*?)</div>')
    if (-not $dateMatch.Success -or -not $articleMatch.Success) { throw '來源格式改變，保留原快報。' }
    $article = $articleMatch.Groups[1].Value -replace '(?is)<script\b.*?</script>', '' -replace '(?i)<br\s*/?>', "`r`n" -replace '<[^>]+>', ''
    $article = [System.Net.WebUtility]::HtmlDecode($article).Trim()
    if ($article.Length -lt 100) { throw '文章不完整，保留原快報。' }
    $now = [TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow, 'Taipei Standard Time')
    $target = Join-Path $Destination '今彩539_AI快報.txt'
    if (Test-Path -LiteralPath $target) {
        $previous = Get-Content -LiteralPath $target -Raw -Encoding UTF8
        $oldDate = [regex]::Match($previous, '開獎更新日期：(\d{4}/\d{2}/\d{2})')
        if ($oldDate.Success -and $oldDate.Groups[1].Value -gt $dateMatch.Groups[1].Value) { throw '來源日期較舊，保留原快報。' }
    }
    $content = "今彩539 AI快報｜來源文章`r`n開獎更新日期：$($dateMatch.Groups[1].Value)`r`n抓取時間：$($now.ToString('yyyy/MM/dd HH:mm:ss'))（台灣時間）`r`n來源：$source`r`n`r`n$article`r`n`r`n以上為來源網站的 AI 文章，統計未另行核實，歷史統計不代表未來中獎機率。`r`n"
    $temporary = "$target.tmp"
    [IO.File]::WriteAllText($temporary, $content, (New-Object System.Text.UTF8Encoding($true)))
    Move-Item -LiteralPath $temporary -Destination $target -Force
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "$($now.ToString('s')) 成功：$($dateMatch.Groups[1].Value)"
    Write-Output "已更新：$target；來源日期 $($dateMatch.Groups[1].Value)"
} catch {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "$([DateTime]::Now.ToString('s')) 失敗：$($_.Exception.Message)"
    Write-Error $_
    exit 1
}
