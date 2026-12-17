$ErrorActionPreference = 'Stop'
$root = Join-Path $env:RUNNER_TEMP 'Sparkling Test'
$setup = (Get-Item '.build/*Setup.exe').FullName
$env:USERPROFILE = Join-Path $env:RUNNER_TEMP 'Student Test'
$history = Join-Path $env:USERPROFILE '.labport/snapshots'
New-Item $history -ItemType Directory -Force | Out-Null
$marker = Join-Path $history 'keep.txt'
Set-Content $marker 'saved'
function Install-Sparkling {
    $result = Start-Process $setup -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$root`"" -Wait -PassThru
    if ($result.ExitCode -ne 0) { throw 'Setup failed' }
}
function Test-History {
    if ((Get-Content $marker) -ne 'saved') { throw 'Backup changed' }
}
Install-Sparkling
$python = Join-Path $root 'runtime/python.exe'
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
$env:PYTHONHOME = 'Z:\not-installed'
$check = (Resolve-Path test_distribution.py).Path
Push-Location $root
foreach ($i in 1,2) {
    $time = Measure-Command {
        & $python -I -B -X utf8 -c "import ast,sys,pathlib,webview,clr; assert pathlib.Path(sys.prefix).resolve()==(pathlib.Path.cwd()/'runtime').resolve(); exec(next(n.value.value for n in ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding='utf8')).body if isinstance(n,ast.Assign) and n.targets[0].id=='CHECK'))" $check
        if ($LASTEXITCODE) { throw 'Installed bridge failed' }
    }
    Write-Host "Offline bridge $i took $($time.TotalSeconds) s"
}
& .\core\fingerprint.exe "Password:"
if ($LASTEXITCODE -ne 1) { throw 'Helper accepted an unrelated prompt' }
# The expected refusal leaves exit code 1 behind. The job reports the last native exit code.
$global:LASTEXITCODE = 0
Pop-Location
Install-Sparkling
Test-History
$result = Start-Process "$root\unins000.exe" -ArgumentList '/VERYSILENT /NORESTART' -Wait -PassThru
if ($result.ExitCode -ne 0 -or (Test-Path "$root\Sparkling.exe")) { throw 'Uninstall failed' }
Test-History
Write-Host 'Install, reinstall and removal kept the backup history'
exit 0
