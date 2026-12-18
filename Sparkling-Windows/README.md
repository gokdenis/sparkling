# Sparkling 0.10.0 for Windows x64 · preview

The installer is built and tested on every change on GitHub's Windows machines: install, two launches of the service, reinstall and removal with backups left intact. The window, native file dialogs and a live SSH session have not been checked on a Windows PC yet, and the installer is not signed.

## Install

1. Use Windows 10 (build 19041 or later) or Windows 11 on x64 with .NET Framework 4.8 and the Edge WebView2 Runtime. Both come with current Windows 11. Setup checks them and says what to install if one is missing. Direct SSH also needs the Windows OpenSSH Client.
2. Download **Sparkling-0.10.0-Windows-x64-Setup.exe** and its SHA-256 file from the [release page](https://github.com/gokdenis/sparkling/releases/tag/v0.10.0). Compare the file hash before running Setup. The checksum checks file integrity. The publisher remains unverified. If SmartScreen or school policy blocks installation, ask IT to review it. Setup includes Python and installs for your account. The desktop shortcut is optional.
3. Choose **Try sample project**. Select the middle version and the latest version. Compare the two graphs. **Copy to PC** saves an editable copy in a new folder. **Back to my projects** returns to your personal history.

Updating or uninstalling keeps your history in `%USERPROFILE%\.labport`. The [developer build](https://github.com/gokdenis/sparkling/blob/main/docs/windows-build.md) creates an intermediate ZIP that is separate from the student installer.

On Windows 11 the window uses a dark title bar, rounded corners and Mica. Windows 10 gets the dark title bar where supported. This styling has not been checked on a Windows PC yet.

## A reservation

Connect to the campus VPN and use **Connect to DGX** after Direct SSH is ready. Enter the assigned user@host and your local end time. Use the SSH agent, a default identity or choose a key in SSH options. Verify any fingerprint independently with the school. Stop if the device identity cannot be verified.

Select **New project**, type a short name and choose an environment. Python starter is terminal-only. Notebook provides JupyterLab. Data science adds pandas. PyTorch uses CUDA 13 and requires a compatible device. Setup needs network access from the DGX. Python 3.11 or 3.12 is recommended on the device.

**Import course file** copies a .py or .ipynb file up to 12 MiB from your PC, or a supported course file from your DGX home folder. Data science and PyTorch offer **Add Signal-lab.ipynb**. Open JupyterLab and run the lesson. Save the editor before using **Back up now**. Check your filename and saved output in the latest backup.

**Backup options** shows the sizes of eligible file groups. Datasets, training files, and archives and binaries start enabled. GGUF and SafeTensors start disabled, including weights you trained. Files with names Windows reserves, such as aux.py or a:b.csv, are kept under protected names on this PC and restored to the DGX with their original names. **Copy to PC** places them in *Renamed by Sparkling*. Old versions stay intact. **Packages** records selected directly installed package versions. Review them before restoring. This does not save the virtual environment or lock every dependency.

While a backup, restore or setup runs, the window refuses to close and explains why. Wait until it finishes. Keep the app open and the PC awake. Only saved eligible project files are covered. Network interruption, closing the laptop and time limits can prevent the final save. End the session after verifying the backup. The next reservation needs a fresh target folder. Use **Restore project**, review the saved packages, and check the restored notebook before continuing.

## If something goes wrong

- **Connection failed** — Check VPN, reservation time, SSH address and key. If the fingerprint differs, stop and confirm it with the provider.
- **Backup paused** — Keep the PC awake. Check disk space and connectivity, then save the editor and retry. Confirm the notebook appears in the verified version.
- **Setup failed after restore** — Review package versions and the remote disk. Retry setup in the restored project. Use **Copy to PC** to recover eligible files independently.
- **Need help?** Read the [privacy notes](https://github.com/gokdenis/sparkling/blob/main/PRIVACY.md) before sharing a redacted error message.
