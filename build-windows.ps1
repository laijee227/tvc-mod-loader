param([string]$Icon = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (!(Test-Path $python)) { py -3 -m venv .venv; if ($LASTEXITCODE -ne 0) { throw "venv creation failed" } }
& $python -m pip install -r requirements-build.txt --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
& $python -m unittest -q
if ($LASTEXITCODE -ne 0) { throw "Source tests failed" }
$args = @("--noconfirm","--clean","--onefile","--windowed","--noupx","--name","TvC Mod Loader","--specpath","build","--distpath","dist","--workpath","build\pyinstaller","--hidden-import","PIL._tkinter_finder","--manifest",(Join-Path $PSScriptRoot "windows.manifest"))
if ($Icon) { if (!(Test-Path $Icon -PathType Leaf)) { throw "Icon not found" }; $args += @("--icon", (Resolve-Path $Icon).Path) }
& $python -m PyInstaller @args manager.py
if ($LASTEXITCODE -ne 0) { throw "Executable build failed" }
$exe = Join-Path $PSScriptRoot "dist\TvC Mod Loader.exe"
$report = Join-Path $PSScriptRoot "build\runtime-check.json"
if (Test-Path $report) { Remove-Item $report }
$proc = Start-Process -FilePath $exe -ArgumentList ('--self-test "'+$report+'"') -PassThru
if (!$proc.WaitForExit(60000)) { throw "Isolated runtime check timed out" }
if (!(Test-Path $report)) { throw "Runtime report missing" }
Get-Content $report
$result = Get-Content $report -Raw | ConvertFrom-Json
if ($proc.ExitCode -ne 0 -or !$result.ok -or !$result.frozen) { throw "Packaged runtime test failed" }
Get-FileHash $exe -Algorithm SHA256
Get-Item $exe | Select-Object Name,Length

$diagnosticArgs = @("--noconfirm","--clean","--onefile","--windowed","--noupx","--name","TvC Diagnostics","--specpath","build","--distpath","dist","--workpath","build\\diagnostics","--manifest",(Join-Path $PSScriptRoot "windows.manifest"))
& $python -m PyInstaller @diagnosticArgs diagnostics_app.py
if ($LASTEXITCODE -ne 0) { throw "Diagnostics executable build failed" }
$diagnosticExe = Join-Path $PSScriptRoot "dist\\TvC Diagnostics.exe"
$diagnosticReport = Join-Path $PSScriptRoot "build\\diagnostics-check.json"
if (Test-Path $diagnosticReport) { Remove-Item $diagnosticReport }
$proc = Start-Process -FilePath $diagnosticExe -ArgumentList ('--self-test "'+$diagnosticReport+'"') -PassThru
if (!$proc.WaitForExit(60000)) { throw "Diagnostics self-test timed out" }
if (!(Test-Path $diagnosticReport)) { throw "Diagnostics self-test missing" }
$result = Get-Content $diagnosticReport -Raw | ConvertFrom-Json
if ($proc.ExitCode -ne 0 -or !$result.ok -or !$result.frozen) { throw "Diagnostics validation failed" }
Get-Content $diagnosticReport
Get-FileHash $diagnosticExe -Algorithm SHA256
