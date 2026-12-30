param(
  [Parameter(Mandatory=$true)][string]$InputPath,
  [Parameter(Mandatory=$true)][string]$OutputPath,
  [int]$Threads=4
)
$ErrorActionPreference='Stop'
if (-not ('NumerisBestEight.Searcher' -as [type])) {
  Add-Type -Path (Join-Path $PSScriptRoot '539_best_eight_search.cs') -CompilerOptions '/optimize+'
}
$searchInput=[IO.File]::ReadAllText($InputPath) | ConvertFrom-Json
$matrix=[int[][]]::new($searchInput.draws.Count)
for ($i=0; $i -lt $matrix.Length; $i++) { $matrix[$i]=[int[]]$searchInput.draws[$i] }
$result=[NumerisBestEight.Searcher]::Solve([int]$searchInput.number_count,$matrix,$Threads,$OutputPath+'.progress.json')
if (-not $result.Complete) { throw 'The exhaustive search did not finish.' }
[IO.File]::WriteAllText($OutputPath,($result | ConvertTo-Json -Depth 20),(New-Object Text.UTF8Encoding($false)))
Write-Output ('Checked '+$result.CheckedCandidates+' candidates in '+$result.ElapsedMilliseconds+' ms.')
