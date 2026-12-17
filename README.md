<p align="center">
  <img src="docs/images/icon.png" width="128" height="128" alt="Sparkling app icon: three rising green bars on a dark squircle">
</p>

<h1 align="center">Sparkling</h1>

<p align="center">
  <b>Your DGX Spark reservation ends. Your work stays.</b><br>
  A desktop app that keeps notebook projects across time-limited GPU reservations,<br>
  with verified backups on your own computer and guided restore in your next session.
</p>

<p align="center">
  <a href="https://github.com/gokdenis/sparkling/releases/download/v0.10.0/Sparkling-0.10.0-Mac.dmg"><b>Download for Mac</b></a> ·
  <a href="https://github.com/gokdenis/sparkling/releases/tag/v0.10.0">Windows preview</a> ·
  <a href="https://gokdenis.github.io/sparkling/presentation.html">Presentation</a> ·
  <a href="Sparkling-Mac/README.md">User guide</a>
</p>

<p align="center">
  <img alt="Version 0.10.0" src="https://img.shields.io/badge/version-0.10.0-99dfaf?style=flat-square&labelColor=18191b">
  <img alt="macOS 13 or later on Apple silicon, notarized" src="https://img.shields.io/badge/macOS-13%2B%20%C2%B7%20notarized-99dfaf?style=flat-square&labelColor=18191b&logo=apple&logoColor=white">
  <img alt="Windows x64 preview" src="https://img.shields.io/badge/Windows-x64%20preview-99dfaf?style=flat-square&labelColor=18191b">
  <a href="https://github.com/gokdenis/sparkling/actions/workflows/install.yml"><img alt="Installer checks" src="https://img.shields.io/github/actions/workflow/status/gokdenis/sparkling/install.yml?branch=main&style=flat-square&labelColor=18191b&label=installer%20checks"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-99dfaf?style=flat-square&labelColor=18191b"></a>
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="Sparkling on macOS: the Wave-lab sample project with its backup history, a Verified badge and the saved plot comparing the original and damped waves" width="920">
</p>

## Why

A DGX Spark at school is booked for a few hours at a time. When the reservation ends, the files on the device may be gone, and the next session can be on another machine. Copying with `scp` is easy to forget, and checking the copy takes another step.

Sparkling does that part for you. Connect once, work in JupyterLab as usual, and every backup lands on your Mac or PC as a version you can open, inspect and restore, even with no device or network at all.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>Verified, not just copied</h3>
      Every file is checked against its SHA-256 digest before a backup is listed. A failed or partial backup is never shown as complete, and it never changes an earlier one.
    </td>
    <td width="33%" valign="top">
      <h3>See what you saved</h3>
      Browse each version by time and preview saved plots and text outputs straight from the notebook. No notebook code runs on your computer.
    </td>
    <td width="33%" valign="top">
      <h3>Pick up anywhere</h3>
      Restore any version, with its environment, on your next reservation, or copy it to your computer to keep working offline.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>Automatic, against the clock</h3>
      Backups run on the interval you choose, with a countdown to the end of your reservation, warnings before it ends and progress with the time left for large projects.
    </td>
    <td valign="top">
      <h3>Ready-made environments</h3>
      Notebook, Python, Data science or PyTorch with CUDA. Extra package versions are recorded, so you can review them before reinstalling on the next device.
    </td>
    <td valign="top">
      <h3>Private by design</h3>
      SSH with your school credentials, nothing else. No account, cloud service or analytics. Backups stay in <code>~/.labport</code> on your computer.
    </td>
  </tr>
</table>

## A session at a glance

<p align="center">
  <img src="docs/images/live.png" alt="A connected session: the reservation countdown, Open JupyterLab, Back up now and two verified versions of the signal-lab project" width="880">
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/images/first-run.png" alt="First launch: three steps to the first DGX project, with Connect to DGX and Try sample project"></td>
    <td width="50%"><img src="docs/images/connect.png" alt="The Connect to DGX Spark sheet asking for the SSH address, the local end time and the backup interval"></td>
  </tr>
  <tr>
    <td align="center"><sub>First launch explains the three steps that matter.</sub></td>
    <td align="center"><sub>Connecting needs an SSH address and the end time. No password.</sub></td>
  </tr>
</table>

## Try it in one minute

No reservation, VPN or account needed.

1. **Mac** (Apple silicon, macOS 13 or later): [download the disk image](https://github.com/gokdenis/sparkling/releases/download/v0.10.0/Sparkling-0.10.0-Mac.dmg), open it and drag **Sparkling** to **Applications**. The app is signed and notarized by Apple and carries everything it needs.
2. Open Sparkling and choose **Try sample project**.
3. Pick a time in **Backup history**. The oldest version only has notes. Open the latest and use the arrows to compare the saved plots.
4. Choose **Copy to Mac** to recover an editable folder. The sample is separate from your own projects.

**Windows preview** (x64, Windows 10 or 11): run the setup from the [release page](https://github.com/gokdenis/sparkling/releases/tag/v0.10.0). It installs for your account only, without administrator rights, and brings its own Python. The installer is not signed yet, so Windows SmartScreen asks first: choose **More info**, then **Run anyway**. See the [Windows guide](Sparkling-Windows/README.md).

## In a reservation

Connect to the campus VPN, choose **Connect to DGX**, enter your SSH address and the reservation end time, and verify the device fingerprint once. Create a project with Notebook, Python starter, Data science or PyTorch, then **Open JupyterLab**. **Import course file → Add Signal-lab.ipynb** starts a [moving-average experiment](Sparkling/Signal-lab.ipynb). The GPU profile includes a CUDA check.

Sparkling backs up on your interval and once more before the end. **Back up now** is always there. **Backup options** shows file sizes and lets you choose which datasets, training files and model formats to keep. In the next reservation, **Restore project** brings back the files and prepares the environment again.

## How it works

```mermaid
flowchart LR
  A["Your Mac or PC<br/>Sparkling app"] -- "SSH only<br/>your key, your address" --> B["Reserved DGX Spark<br/>~/projects/NAME"]
  B -- "changed files + SHA-256" --> A
  A --> C[("~/.labport/snapshots<br/>verified versions")]
  C -- "restore with its environment" --> D["Next DGX reservation"]
```

Each backup copies only changed files and checks every file's SHA-256 digest before it is listed as verified. On APFS, unchanged files share disk space between versions. A failed backup never changes an earlier one.

| 5 GiB project, measured on a Mac | Time |
|---|---|
| First backup | 23.7 s |
| Nothing changed | 5.7 s |
| One 1 GiB file changed | 10.3 s |
| Restore into a new folder | 22.2 s |

<sub>Measured locally without a network, so these numbers show the cost of hashing, copying and verifying only. Transfer over the campus VPN adds time.</sub>

## What a backup covers

Files saved inside the project folder, in the groups you choose. Save open editors first, then check that your notebook appears in the latest verified version. Unsaved edits, files outside the project, the virtual environment itself and model weights you leave out are not included. A restore always goes into a new, unused folder.

## Quality and status

| | |
|---|---|
| **On real hardware** | Two reservations on the same DGX Spark over the campus VPN. After a VPN drop, automatic backup caught the pending edit, all seven files matched their SHA-256 digests in a fresh folder, and CUDA training resumed where it stopped. |
| **Distribution** | The Mac app and disk image are Developer ID signed, notarized and stapled, so they also open offline. A private Python runtime replaces Apple's developer tools. |
| **Automated tests** | More than 160 offline tests for the backup engine, the Mac service and the Windows bridge, plus eight scenarios that click through the real app window, including keyboard focus and WCAG contrast. Every push builds the Windows installer on GitHub and installs, reopens, reinstalls and removes it while checking that backups stay intact. |
| **Still open** | A Windows PC and a school-managed machine, a second physical DGX, larger projects over the campus network and an unassisted student trial. See the [release plan](docs/roadmap.md). |

## Documentation

- [Mac guide](Sparkling-Mac/README.md) and [Windows guide](Sparkling-Windows/README.md): first session, backup options, troubleshooting
- [Privacy](PRIVACY.md): everything Sparkling stores and sends
- [Changelog](CHANGELOG.md) · [Release plan](docs/roadmap.md) · [Security](SECURITY.md)
- [Presentation](https://gokdenis.github.io/sparkling/presentation.html): arrow keys to move, F for full screen
- [Command line and engine](Sparkling/README.md)

## Build from source

<details>
<summary><b>Mac app and disk image</b></summary>

Use an Apple silicon Mac with macOS 13 or later, Xcode or Apple command line tools and [uv](https://docs.astral.sh/uv/). The build places a private Python 3.13 in the app.

```sh
cd Sparkling-Mac
bash build.sh      # Sparkling.app, signed locally
bash check.sh      # service tests and eight window scenarios
bash dmg.sh        # ../Sparkling-<version>-Mac.dmg
```

For a signed and notarized release, see [Signed release](Sparkling-Mac/README.md#signed-release). `bash shots.sh` regenerates the images on this page from the app itself.
</details>

<details>
<summary><b>Windows installer</b></summary>

The installer is built on Windows x64 with Python 3.12, .NET Framework 4.8 and Inno Setup 6. The [installer workflow](.github/workflows/install.yml) shows every step and runs on each push.

```powershell
cd Sparkling-Windows
python -B build_installer.py
.\test_install.ps1
```
</details>

<details>
<summary><b>Engine demo without a device</b></summary>

With Python 3.9 or later, run the following from the repository root.

```sh
python3 -B Sparkling/sparkling.py demo
```

The demo uses temporary directories for two devices and compares the restored files. It does not use a reservation or your personal backups.
</details>

## Repository

| Folder | Contents |
|---|---|
| [`Sparkling`](Sparkling/README.md) | Backup engine and command line, Python standard library only |
| [`Sparkling-Mac`](Sparkling-Mac/README.md) | macOS app: Swift window with Liquid Glass, WKWebView interface, desktop service |
| [`Sparkling-Windows`](Sparkling-Windows/README.md) | Windows app: the same interface and service in WebView2, per-user installer |
| [`docs`](docs/roadmap.md) | Release plan, presentation and the images on this page |

## License

[MIT](LICENSE) © 2026 Gökdeniz Kaymaz. The Mac app includes Python under the [Python Software Foundation License](https://docs.python.org/3/license.html). The Windows installer also includes Python, pywebview, pythonnet and their dependencies under their own open source licenses.

<p align="center"><sub>Built for students who book GPU time at PJATK. Not affiliated with NVIDIA, Apple or Microsoft.</sub></p>
