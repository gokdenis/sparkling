@echo off
setlocal
cd /d "%~dp0"
set "ENV=.runtime"
if exist "%ENV%\ready-@VERSION@" goto run
echo Preparing Sparkling locally. No reservation is needed.
py -3.12 -I -c "import sys,platform; sys.exit(platform.machine()!='AMD64' or sys.maxsize<2**32)" || goto python
py -3.12 -I -m venv "%ENV%" || goto python
"%ENV%\Scripts\python.exe" -I -m pip --isolated install --disable-pip-version-check --no-index --no-cache-dir --require-hashes --find-links wheels -r requirements.txt || goto failed
"%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /out:core\fingerprint.exe Fingerprint.cs || goto failed
"%ENV%\Scripts\python.exe" -I -c "import webview, clr" || goto failed
echo @VERSION@ >"%ENV%\ready-@VERSION@"
:run
start "" "%ENV%\Scripts\pythonw.exe" -I -B -X utf8 windows.py
exit /b
:python
echo Install Python 3.12 x64 including the py launcher, then reopen Sparkling.cmd.
pause
exit /b 1
:failed
echo Setup stopped. Check .NET Framework and extract the whole ZIP to a writable folder.
pause
exit /b 1
