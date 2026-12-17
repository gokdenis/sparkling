# Changelog

Old backups stay readable in every release. Updating or removing the app never touches `~/.labport`.

## 0.10.0 · 17 December 2026

**Install without developer tools**
- Mac: a disk image with an Applications shortcut. The app and the image are signed with a Developer ID, notarized and stapled, so they also open offline.
- Mac: Sparkling carries its own Python 3.13. Apple's Command Line Tools are no longer needed. A signed helper starts only Sparkling's own services and refuses any other command.
- Windows preview: a per-user installer with its own Python, Start menu entry and optional desktop shortcut. It checks for .NET Framework 4.8 and WebView2 before installing. Not signed yet.

**See what is happening**
- Backup history shows how many backups a project has and the space they take on this computer. Unchanged files count once.
- Backups and restores of 1 MiB or more show the amount sent and the time left, also during automatic backups.

**Checks**
- Every push builds the Windows installer on GitHub, installs it, opens the service twice, reinstalls and removes it, and checks that backup history is untouched.
- Release packaging checks the shipped runtime and refuses links outside the app.

## 0.9.2 · 16 December 2026

- Mac pilot, build 9, signed and notarized.
- A new window design: Liquid Glass sidebar on macOS 26 and later, a new icon and window controls inside the sidebar.
- Copy to Mac keeps working when the project already has a *Renamed by Sparkling* folder or very long Unicode names.

## 0.9.1 · 16 December 2026

- Every file name is kept, including pairs such as Model.py and model.py and names Windows reserves. They are restored to the DGX with their original names.
- A failed backup names its cause: network, full DGX disk, full local disk, changed files, missing project or verification.
- Connection, setup and JupyterLab failures explain the next step.

## 0.9.0 · 16 December 2026

- Windows pilot with the same interface and service.
- Environment profiles: Notebook, Python starter, Data science and PyTorch with CUDA. Extra package versions are recorded with each backup.
- Backup options to include or leave out datasets, training files and model formats.
- Field test on a DGX Spark: two reservations, a VPN interruption, seven files restored with matching digests and CUDA training resumed.

## 0.8 · 16 December 2026

- The Mac desktop app on top of the Python engine.
- Offline sample project, verified copies to the Mac and course file uploads.
- Timed automatic backups with a final check before the reservation ends.
