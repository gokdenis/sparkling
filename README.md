<p align="center">
  <img src="docs/images/icon.png" width="128" height="128" alt="Sparkling app icon: three rising green bars on a dark squircle">
</p>

<h1 align="center">Sparkling</h1>

<p align="center">
  <b>Keep your notebook between DGX Spark reservations.</b><br>
  A desktop app that keeps notebook projects across time-limited GPU reservations,<br>
  with verified backups on your own computer and guided restore in your next session.
</p>

<p align="center">
  <img alt="Version 0.9.2" src="https://img.shields.io/badge/version-0.9.2-99dfaf?style=flat-square&labelColor=18191b">
  <img alt="macOS 13 or later on Apple silicon" src="https://img.shields.io/badge/macOS-13%2B%20%C2%B7%20Apple%20silicon-99dfaf?style=flat-square&labelColor=18191b&logo=apple&logoColor=white">
  <img alt="Windows x64 pilot" src="https://img.shields.io/badge/Windows-x64%20pilot-99dfaf?style=flat-square&labelColor=18191b">
  <img alt="SSH only, no cloud account" src="https://img.shields.io/badge/network-SSH%20only-99dfaf?style=flat-square&labelColor=18191b">
  <img alt="Engine uses the Python standard library only" src="https://img.shields.io/badge/engine-Python%20stdlib-99dfaf?style=flat-square&labelColor=18191b&logo=python&logoColor=white">
</p>

<p align="center">
  <a href="#try-it-in-one-minute">Try it</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="Sparkling-Mac/README.md">Mac guide</a> ·
  <a href="Sparkling-Windows/README.md">Windows guide</a> ·
  <a href="PRIVACY.md">Privacy</a> ·
  <a href="docs/presentation.html">Presentation</a>
</p>

<p align="center">
  <img src="docs/images/hero.png" alt="Sparkling on macOS: the Wave-lab sample project with its backup history, a Verified badge and the saved plot comparing the original and damped waves" width="920">
</p>

## Why

A DGX Spark at school is booked for a few hours at a time. Your files may be gone by the next reservation. A manual copy with `scp` is easy to forget and takes an extra step to verify.

Sparkling does that part for you. Connect once, work in JupyterLab as usual, and every backup lands on your Mac or PC as a version you can open, inspect and restore, even with no device or network at all.

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>Verified, not just copied</h3>
      Every file is checked against its SHA-256 digest before a backup is listed. A failed or partial backup is never shown as complete, and it never changes an earlier one.
    </td>
    <td width="33%" valign="top">
      <h3>See what you saved</h3>
      Browse each version by time, read file sizes and preview saved plots and text outputs straight from the notebook. No code runs on your computer.
    </td>
    <td width="33%" valign="top">
      <h3>Pick up anywhere</h3>
      Restore any version into a new folder on your next reservation, or copy it to your computer to keep working offline.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h3>Automatic, with a timer</h3>
      Backups run on an interval you choose while the session lasts. A countdown shows how long your reservation has left.
    </td>
    <td valign="top">
      <h3>Ready-made environments</h3>
      Start from Notebook, Python, Data science or PyTorch with CUDA. Extra package versions are recorded, so you can review them before reinstalling on the next device.
    </td>
    <td valign="top">
      <h3>Private by design</h3>
      Connect over SSH using your school credentials. Sparkling has no separate account or analytics. Backups stay in <code>~/.labport</code> on your computer.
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

No reservation needed. [Download Sparkling for Mac](https://github.com/gokdenis/sparkling/releases/download/v0.9.2-mac.9/Sparkling-0.9.2-Mac.zip) (Apple silicon, macOS 13+). Unzip, drag **Sparkling.app** into Applications and open it. Install Apple’s Command Line Tools if prompted. Choose **Try sample project**.

For the Windows pilot, [build from source](#build-from-source) and open **Sparkling.cmd** in the extracted ZIP.

1. Pick a time in **Backup history**. The oldest version only has notes.
2. Open the latest version and use the arrows to compare the saved plots.
3. Choose **Copy to Mac** or **Copy to PC** to recover an editable folder.

The sample is separate from your own projects. The [example notebook](Sparkling-Mac/Waves.ipynb) also opens in JupyterLab.

## In a reservation

Choose Notebook, Python starter, Data science or PyTorch. **Import course file → Add Signal-lab.ipynb** starts a [moving-average experiment](Sparkling/Signal-lab.ipynb) in Data science or PyTorch. The GPU profile also includes a CUDA check. **Backup options** shows file sizes and lets you choose which datasets, training files and model formats to keep. **Packages** records selected additional version pins for review before reinstalling.

## How it works

```mermaid
flowchart LR
  A["Your Mac or PC<br/>Sparkling app"] -- "SSH only<br/>your key, your address" --> B["Reserved DGX Spark<br/>~/projects/NAME"]
  B -- "changed files + SHA-256" --> A
  A --> C[("~/.labport/snapshots<br/>verified versions")]
  C -- "restore into a new folder" --> D["Next DGX reservation"]
```

Each backup copies only changed files and checks every file's SHA-256 digest before it is listed as verified. On APFS, unchanged files can share disk space between versions. A failed backup never changes an earlier one.

| 5 GiB project, measured on a Mac | Time |
|---|---|
| First backup | 23.7 s |
| Nothing changed | 5.7 s |
| One 1 GiB file changed | 10.3 s |
| Restore into a new folder | 22.2 s |

<sub>Measured locally without a network, so these numbers show the cost of hashing, copying and verifying only. Transfer over the campus VPN adds time.</sub>

## What a backup covers

Only eligible files saved inside the selected project are included. Save open editors first. Check that the notebook appears in the verified version. Unsaved edits, external files, environments and some model formats are excluded. A new restore requires an unused destination.

## Status

**0.9.2 · pilot.** [Mac build 9](https://github.com/gokdenis/sparkling/releases/tag/v0.9.2-mac.9) is Developer ID signed and notarized by Apple. Local builds use ad hoc signing by default.

- **Hardware trial with 0.9.0.** The Mac desktop service completed an assisted two-reservation test on the same DGX Spark. After a VPN interruption, automatic backup captured the pending edit. All seven files matched their original SHA-256 digests in a fresh folder before the notebook ran again. CUDA checks passed on the GB10 with a PyTorch compute capability warning.
- **Automated.** More than 160 offline tests cover the backup engine, the Mac service, the Windows bridge and eight interface scenarios that click through the real app window, including keyboard focus and WCAG contrast.
- **Still open.** Native Windows, a different physical DGX and an unassisted student trial.

## Build from source

<details>
<summary><b>Mac client</b></summary>

Use an Apple silicon Mac with macOS 13 or later, Xcode or Apple command line tools and [uv](https://docs.astral.sh/uv/). The build places a private Python 3.13 in the app, so students need neither.

```sh
cd Sparkling-Mac
bash build.sh
bash package.sh
```

Open Sparkling.app to inspect local projects. A live session requires a ready Direct SSH reservation, any required VPN and a supported Python environment on the device. Sparkling does not book hardware. On macOS 26 and later the sidebar uses Liquid Glass. Earlier versions get the standard sidebar material.

Run `bash check.sh` for Mac service and window tests, or `bash shots.sh` to regenerate the images on this page from the app itself.
</details>

<details>
<summary><b>Windows pilot</b></summary>

Use Python 3.11 or 3.12 on macOS or Linux to build the Windows ZIP. The build downloads Python dependencies once. The extracted Windows launcher installs them from the included wheels. See [Windows prerequisites](Sparkling-Windows/README.md).

```sh
cd Sparkling-Windows
python3 -m pip download --only-binary=:all: --platform win_amd64 --python-version 312 --no-deps -d ../windows-wheels pywebview==6.1 pythonnet==3.0.5 clr_loader==0.2.7.post0 cffi==1.17.1 pycparser==2.22 bottle==0.13.4 typing_extensions==4.15.0
python3 -m pip wheel --no-deps -w ../windows-wheels proxy_tools==0.1.0
python3 -B package.py ../windows-wheels
python3 -B -m unittest test_distribution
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
| [`Sparkling-Mac`](Sparkling-Mac/README.md) | macOS app: Swift window, WKWebView interface, desktop service |
| [`Sparkling-Windows`](Sparkling-Windows/README.md) | Windows app: the same interface and service in WebView2 |
| [`docs`](docs/presentation.html) | Images for this page and the project presentation |

<p align="center"><sub>Built for students who book GPU time at PJATK. Not affiliated with NVIDIA or Apple.</sub></p>
