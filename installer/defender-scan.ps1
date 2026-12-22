# Scan the finished files with Microsoft Defender; fails the build when it reports a threat.
# -DisableRemediation also makes the scan ignore the exclusions that build machines have.
param([Parameter(Mandatory)][string[]]$Paths)
$ErrorActionPreference = "Stop"
$mp = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"

& $mp -SignatureUpdate | Out-Host
# Defender may be replacing its own program at this moment, and its service stops meanwhile
$limit = (Get-Date).AddMinutes(8)
while (-not (Get-MpComputerStatus -ErrorAction SilentlyContinue).AMServiceEnabled) {
  if ((Get-Date) -gt $limit) { throw "the Defender service did not start: nothing was scanned" }
  Start-Service WinDefend -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 10
}
Get-MpComputerStatus | Format-List AMServiceEnabled, AntivirusSignatureVersion, AntivirusSignatureLastUpdated | Out-Host

# The standard harmless test file must be detected, or a clean result would mean nothing.
$control = Join-Path $env:RUNNER_TEMP "eicar.txt"
$eicar = 'X5O!P%@AP[4\PZX54(P^)7CC)7}$' + 'EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
[IO.File]::WriteAllText($control, $eicar)
# the exit code is also 2 when the scan itself fails, so the text has to name the threat
$found = & $mp -Scan -ScanType 3 -File $control -DisableRemediation | Out-String
Write-Host $found
if ($LASTEXITCODE -ne 2 -or $found -notmatch "EICAR") { throw "Defender did not detect the test file (exit $LASTEXITCODE): the scan is not working" }
Remove-Item $control -ErrorAction SilentlyContinue

foreach ($path in $Paths) {
  $full = (Resolve-Path $path).Path
  & $mp -Scan -ScanType 3 -File $full -DisableRemediation | Out-Host
  if ($LASTEXITCODE -ne 0) { throw "Defender reported a problem in $full (exit $LASTEXITCODE)" }
  Write-Host "Defender: nothing found in $full"
}
exit 0
