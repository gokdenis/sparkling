# Build and test the Windows preview

For coursework use the [installer guide](../Sparkling-Windows/README.md). These steps reproduce the [installer workflow](../.github/workflows/install.yml) from a clean checkout. Use the same commit in both jobs. The published 0.10.0 source tag is `v0.10.0`.

## 1. Prepare the sample on Linux

The simulated DGX uses POSIX filesystem behavior. From the repository root run

```sh
python3 Sparkling-Mac/sample.py lesson
```

Copy the **contents** of the resulting lesson directory into `Sparkling-Windows/.build/lesson/` on Windows. The workflow transfers these files as the offline-lesson artifact. Keep the directory structure intact.

## 2. Build on Windows x64

Use PowerShell with Python and pip, .NET Framework 4.8, Inno Setup 6 and Node.js for the JavaScript check. The build downloads uv, standalone CPython and the pinned packages. Use an empty build workspace for each run. Setup uses the [root version](../VERSION).

```powershell
$ErrorActionPreference = 'Stop'
cd Sparkling-Windows
$env:RUNNER_TEMP = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))).FullName
python -m pip install uv==0.12.24
uv python install 3.12.15 --no-bin --install-dir "$env:RUNNER_TEMP\cpython"
$py = "$env:RUNNER_TEMP\cpython\cpython-3.12.15-windows-x86_64-none\python.exe"
& $py -m venv .runtime
.\.runtime\Scripts\python.exe -m pip install packaging
.\.runtime\Scripts\python.exe -B build_installer.py
.\.runtime\Scripts\python.exe -B -m unittest test_bridge test_distribution
```

Check each exit code before continuing. The unsigned installer is under `.build` with a name ending in `Windows-x64-Setup.exe`. The intermediate source ZIP is for development only.

## 3. Exercise the installer

Use a disposable Windows account or VM with WebView2 and no existing Sparkling installation. In the same PowerShell session run `.\test_install.ps1`. Close that shell after the test because the script changes the test profile and PATH.

The test installs, runs the offline service twice, reinstalls and uninstalls. It checks a marker in a temporary history folder. Separately test the actual GUI, native dialogs, a real upgrade with synthetic snapshots, SSH and recovery on hardware. Record results against the exact installer hash. See the [release criteria](roadmap.md).
