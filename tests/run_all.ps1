# Runs every test on every installed Blender (4.2+) and builds the extension zip.
#   powershell -File tests/run_all.ps1
# Installs go into a temporary user folder, so your own Blender setup is never touched.

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$root = "C:\Program Files\Blender Foundation"
$blenders = Get-ChildItem $root -Directory |
    Where-Object { Test-Path (Join-Path $_.FullName "blender.exe") } |
    Sort-Object Name
if (-not $blenders) { throw "No Blender found in $root" }

$newest = Join-Path $blenders[-1].FullName "blender.exe"
New-Item -ItemType Directory -Force (Join-Path $repo "dist") | Out-Null
& $newest --factory-startup --command extension build --source-dir (Join-Path $repo "object_recreator") --output-dir (Join-Path $repo "dist")
$zip = Get-ChildItem (Join-Path $repo "dist") -Filter "object_recreator-*.zip" | Sort-Object LastWriteTime | Select-Object -Last 1

$failed = 0
foreach ($dir in $blenders) {
    $exe = Join-Path $dir.FullName "blender.exe"
    Write-Host "==== $($dir.Name) ====" -ForegroundColor Cyan
    foreach ($test in "run_roundtrip.py", "run_render_compare.py") {
        & $exe -b --factory-startup --python (Join-Path $PSScriptRoot $test) 2>&1 | Select-String "^RESULT"
        if ($LASTEXITCODE -ne 0) { $failed++ }
    }
    $userFolder = Join-Path $env:TEMP ("objrec_user_" + $dir.Name.Replace(" ", "_"))
    $env:BLENDER_USER_RESOURCES = $userFolder
    & $exe --factory-startup --command extension install-file -r user_default -e $zip.FullName | Out-Null
    & $exe -b --python (Join-Path $PSScriptRoot "run_installed.py") 2>&1 | Select-String "^RESULT.*(FAIL|SUMMARY)"
    if ($LASTEXITCODE -ne 0) { $failed++ }
    Remove-Item Env:\BLENDER_USER_RESOURCES
}
foreach ($dir in $blenders) {
    & (Join-Path $dir.FullName "blender.exe") -b --factory-startup --python (Join-Path $PSScriptRoot "run_cross_version.py") 2>&1 | Select-String "^RESULT SUMMARY"
    if ($LASTEXITCODE -ne 0) { $failed++ }
}
if ($failed) { Write-Host "$failed test run(s) failed" -ForegroundColor Red; exit 1 }
Write-Host "All tests passed. Extension: $($zip.FullName)" -ForegroundColor Green
