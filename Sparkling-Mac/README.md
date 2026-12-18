# Sparkling 0.10.0 for Mac

Sparkling keeps verified copies of your coursework on your Mac across time-limited DGX sessions. A reservation, campus VPN access and a ready Direct SSH account come from your school.

## Install

Open the [disk image](https://github.com/gokdenis/sparkling/releases/download/v0.10.0/Sparkling-0.10.0-Mac.dmg), drag Sparkling to Applications and open it. It needs an Apple silicon Mac with macOS 13 or later and includes Python. The app and image are signed with Developer ID and notarized by Apple. Compare the disk image's SHA-256 with the [release checksum](https://github.com/gokdenis/sparkling/releases/tag/v0.10.0) if you need to verify the download. To update, replace the app. Your backups stay where they are. The offline sample works without a reservation.

## Try the sample offline

1. Open Sparkling and choose **Try sample project**. If you already have backups, look in the lower left while disconnected.
2. Select the earliest time in **Wave-lab**. The backup is verified, but contains only the assignment notes. Select the middle version for the first graph, then the latest for the two curves. Use the arrows above the plot to compare the saved outputs.
3. Choose **Copy to Mac** and select a parent folder. Open the new folder in Finder. The notebook and notes are independent copies. **Back to my projects** returns to your own history. No booking or SSH connection is needed.

## First session

1. Open **Sparkling.app → Connect to DGX**. Enter the assigned user@host and the end time on your Mac. Use HH:MM for today, YYYY-MM-DD HH:MM for tomorrow or minutes remaining. This timer does not reserve or extend device time.
2. If needed, open **SSH options** to select your SSH identity file or change the port. Sparkling also supports keys already available to your SSH agent. It does not collect passwords or passphrases. For a first connection, independently check the displayed SSH fingerprint with your provider. Stop on any mismatch.
3. Choose **New project** or **+**, enter a short project name, choose an environment, then **Create and prepare**. The app creates a folder under ~/projects and prepares a remote Python environment. Installation requires access to the package index from the DGX.
4. Choose **Import course file** and pick **From this Mac** or **From the DGX home folder**. Mac uploads accept a single .py or .ipynb file up to 12 MiB. Check the destination project before selecting **Upload copy**. Existing files are kept. Rename duplicates before trying again. Only the new project copy is backed up.
5. For notebook environments choose **Open JupyterLab**. Your default browser opens over SSH. Keep Sparkling open and the Mac awake. Save in JupyterLab before choosing **Back up now**. Wait for a successful check and inspect your file in the newest version.

## Choose an environment

| Environment | What you get |
|---|---|
| Notebook | JupyterLab, NumPy and Matplotlib. Compatible with the original notebook profile. |
| Python starter | A minimal virtual environment. Use your existing SSH terminal to run Python scripts. |
| Data science | Notebook tools and pandas. |
| PyTorch | Data science tools and PyTorch for CUDA 13. Requires compatible NVIDIA hardware, drivers and enough time and space for a large download. |

For a guided experiment, use **Import course file → Add Signal-lab.ipynb** in Data science or PyTorch. Open JupyterLab, run the cells in order and change the moving average window. Save and choose **Back up now**. Compare your two plots in backup history. PyTorch also offers **Test GPU** to verify a small CUDA matrix calculation and a notebook cell that compares GPU results with pandas.

## Keep the right files and packages

- **Backup options** shows the file counts and total sizes in the active project. Files are grouped by extension. Datasets, training files, and archives and binaries (BIN, PKL, Joblib, ZIP, TAR and similar) start enabled. GGUF and SafeTensors start disabled, including any you trained. Code, notebooks and other files are always included. **What was verified?** shows how many files a backup left out by choice. Check the names and total size before applying. A large transfer can exceed the remaining time. Applying a change saves a new backup without editing earlier versions.
- **Packages** lists additional directly requested packages from the public package index, including pre- and post-releases such as 2.1rc1 or 1.0.post1. Select up to 40 and save the list. Packages that cannot be reinstalled automatically are listed with the reason, for example a local build such as 0.4.0+cu130 or a package installed from a folder or link. Dependencies without a direct request are omitted. Removing a pin does not uninstall anything. **What was verified?** shows the saved package names and included groups.
- On restore, check the extra packages before accepting the installation. Use **Copy to Mac** to recover files without installing anything. Rebuilding requires access to compatible packages. Sparkling does not copy .venv, custom indexes, credentials, the Python runtime or GPU drivers.

## If the device identity changes

If Sparkling reports a changed SSH key, stop and check the exact address and port in your reservation. Ask your school to confirm the new SHA-256 fingerprint independently. Paste that fingerprint into **Device identity changed** and choose **Verify for this session**. Cancel if you cannot confirm it. Sparkling keeps the old entry in your SSH history and uses a separate temporary file for the replacement. You may need to confirm again on the next reservation.

## Next reservation

Connect to the newly assigned host. Choose the project, check the date, files and saved output, then choose **Restore project**. Earlier versions use **Restore as copy**. Check the suggested destination before confirming. Sparkling refuses an existing target. A different target name starts separate local history. **Use existing DGX folder** works only for an existing project with a matching Sparkling history label. It backs up that folder and prepares it without restoring.

Sparkling reuses the saved profile and approved extra package list. During setup, Sparkling can continue to back up saved files. It stops waiting for setup before the final backup window. Check the last verified time if setup stops.

## Before leaving

- During an active project, the app checks for changes about every 30 seconds and backs up at your chosen interval. The quick check uses remote file metadata. It can flag a change even when file content is identical. Every backup and restore checks file content with SHA-256. Only files saved inside the project are covered. Virtual environments, unselected groups, linked files and unsaved browser edits are outside the backup. Keep separate copies of model weights and important data.
- Near the deadline the app attempts an extra save and a final check. During a connection Sparkling requests that macOS prevent idle system sleep. Keep the lid open. Manual sleep, a long transfer or a network outage can still delay or prevent a check. Save early. Changes after the final check require another manual backup.
- **Verified** means that the selected local files matched their saved SHA-256 manifest at the last check. This says nothing about newer DGX changes. If a check fails, keep the old backup, check VPN and reservation, then use **Check connection**. An active project retries failed save checks while time remains.
- **End session** stops monitoring and JupyterLab without cancelling your reservation. Save before ending. One project can be active at a time. Do not monitor the same project in another app window or in the CLI at the same time.

## Local history and privacy

Browse existing Sparkling and LabPort histories without a reservation. **Refresh** reloads local versions. **Copy to Mac** verifies the chosen version, creates a new folder, copies only its listed files and checks their contents. Existing folders are preserved with a numeric suffix on the new copy. **Show backup in Finder** locates the original backup when no project is active. Edit the exported copy only. Below the backup history Sparkling shows how many backups a project has and how much space they take on this Mac. Files that did not change between backups are counted once, because APFS shares them. On other disks the real use can be higher. During a backup or restore of at least 1 MiB the status line shows the amount sent and, after a few seconds, the time left. The app uses ~/.labport/snapshots and writes the latest timed session record and the running transfer's progress to ~/.labport/sessions. See [Privacy](../PRIVACY.md) for everything Sparkling stores and sends. Earlier CLI connection settings can prefill the form. The app does not replace your CLI configuration.

The preview shows saved PNG and text without running notebook code. HTML and widgets are omitted. Limits are 12 MiB per notebook, 12 displayed outputs, 4 MiB of encoded PNG data, 4,000 characters per text output and 64 KiB for plain text files. Check for private content before sharing your screen. Do not share browser sign-in URLs.

## If something goes wrong

- **Sparkling needs repair** — The app’s own Python helper is missing or damaged, usually after a partial copy. Install Sparkling again from the original download. Backups live in ~/.labport and are not affected.
- **Connection not established** — The message names the next step. *Did not answer* means VPN or a reservation that has not started. *Address was not found* means the address or VPN. *Did not accept your key* means the username or key file. *Not accepting SSH yet* means the account is still being prepared. Use **Review settings** to correct your SSH address or local end time. Usernames with dots, such as jan.kowalski, are accepted.
- **Setup failed** — The message names the cause when the DGX reports it: a full disk, a package that cannot be installed (remove it in **Packages**), missing python3-venv (ask lab staff) or no internet access from the DGX. Your project and backups stay in place. Choose **Retry setup**.
- **JupyterLab did not open** — The message names the cause. *Not installed yet* needs **Retry setup**. *DGX disk is full* needs space on the DGX. *Cannot reach the DGX* means VPN or an ended reservation. *Could not get a free port* is retried automatically up to three times. Your project files are unchanged in every case.
- **Upload unconfirmed** — Keep the Mac original. Reconnect and inspect the newest file list before retrying. If the file reached the DGX, use **Back up now**.
- **Unable to verify** — Try another version. Sparkling blocks copying and restoring the damaged version.
- **Copy not saved** — Pick a writable folder outside your backup history, or free space and try again.
- **Renamed files after Copy to Mac** — Linux allows Model.py and model.py in one folder. A Mac folder usually does not. Sparkling keeps both in the backup and restores both to the DGX. A copy on your Mac places the second file in *Renamed by Sparkling* with a list of original paths.
- **Backup paused** — The message names the cause. *Cannot reach the DGX* means VPN or SSH. *Different Sparkling project* or *project folder is missing* needs your action on the DGX. *Files changed during the backup* retries by itself. *The DGX disk is full* means space on the DGX, not on your Mac. Earlier backups are never changed by a failed attempt.
- **Restore stopped** — The message says whether the DGX could not be reached or its disk is full. The backup on your Mac is unchanged. Fix the cause and restore again.
- **Updating Sparkling** — Replace the app with the new version. Backups, backup options and connection settings live in ~/.labport and carry over. Deleting the app never deletes your backups.

## Requirements

Apple silicon with macOS 13 or later. The app runs its local services with a private Python 3.13 inside the bundle: a signed helper, `SparklingWorker`, starts only the reader, the session service or the SSH fingerprint check and accepts no other command. Version 0.9.2 and earlier used /usr/bin/python3 from Apple's Command Line Tools. Building needs [uv](https://docs.astral.sh/uv/), which downloads the checksummed runtime once, or `SPARKLING_PYTHON_HOME` pointing at a standalone CPython 3.13 for macOS arm64. A clean Mac without developer tools has not been tested yet. Also requires OpenSSH and a remote Python 3.9+ for the starter profile or 3.10+ for notebooks, with venv and package versions compatible with the bundled profile. Tested on the development Mac with temporary devices and a loopback SSH server. The 0.9.0 desktop service passed an assisted campus recovery test across two reservations on the same DGX. A student trial through the full Mac interface and a second physical host are still pending. The Windows version is a separate app with the same interface, see [Windows](../Sparkling-Windows/README.md).

On macOS 26 and later the sidebar uses Liquid Glass. Earlier versions show the standard sidebar material. With Reduce transparency turned on, the sidebar is solid. Drag the window by the top of the sidebar or the top edge of the window. Run `bash shots.sh` to regenerate the images in [docs/images](../docs/images) from the app itself.

## Signed release

Development builds are signed locally and open without a warning only on the Mac that built them. For distribution to students, use a Developer ID Application certificate and notarize the build.

1. In Xcode, open Settings → Accounts, select the team, choose Manage Certificates and add a **Developer ID Application** certificate. Only the account holder can create it.
2. Create an app-specific password at account.apple.com under Sign-In and Security. Then store it for notarytool. The command asks for the password itself:

   ```sh
   xcrun notarytool store-credentials sparkling-notary --apple-id YOUR_APPLE_ID --team-id YOUR_TEAM_ID
   ```

3. Build, notarize and check the archive:

   ```sh
   SPARKLING_SIGN="Developer ID Application: YOUR NAME (YOUR_TEAM_ID)" bash build.sh
   SPARKLING_NOTARY=sparkling-notary bash package.sh
   SPARKLING_NOTARY=sparkling-notary bash dmg.sh
   ```

`build.sh` adds the hardened runtime and a secure timestamp. `package.sh` submits the ZIP, staples the ticket to the app, zips it again and stops unless Gatekeeper reports a notarized Developer ID. `dmg.sh` builds the disk image students open: Sparkling.app, a shortcut to Applications and the app icon on the volume. With `SPARKLING_NOTARY` it notarizes and staples the app first, then signs, notarizes and staples the disk image. It mounts the result, compares it with the build, runs the private runtime and asks Gatekeeper about the image and about a quarantined copy of the app, as after a download. Without the variables it makes an unsigned image for local checks. The password and the certificate stay in your keychain and never enter the repository.
