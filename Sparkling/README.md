# Sparkling · CLI for desktop 0.9.2

This directory contains the Python engine and command-line interface, based on the 0.7 development series. The [Mac application](../Sparkling-Mac/README.md) includes its own copy of this engine.

**A portable AI workspace for temporary GPU environments.**

Keep a local project history, rebuild your Python environment and continue
on your next reservation. You can use NVIDIA Sync for monitoring and editor
shortcuts independently. Sparkling uses OpenSSH directly. Its core file
workflow needs no AI Workbench service, Docker or administrator rights.


Take a student project from one temporary GPU reservation to the next.
Sparkling runs on your laptop. It streams regular files over OpenSSH and stores
versioned snapshots locally. No persistent server agent or administrator
account is needed for file transfer.

For compatibility, the previous command and the existing ~/.labport backup and settings paths still work.

## Try it without a reservation

Run `python3 sparkling.py demo` from this folder. Two temporary home directories
simulate separate machines. The demo creates a sample project, imports a notebook with saved output, saves it,
restores it in the second home, compares the files and removes the demo data.
It does not connect to a network.

Run `python3 sparkling.py` for the English menu. On macOS you can also open
`Sparkling.command`. Use Python 3.9+ on macOS, Linux or WSL with the OpenSSH
client. The remote Linux host needs Python 3.9+. Environment setup also
requires venv, pip and suitable packages for the machine's architecture.
Use Python 3.11 or 3.12 for the example notebook profile.

## Guided start for a reservation

Run `python3 sparkling.py start` or choose **21**. Reserve the host yourself
and connect to the required VPN first. Wait until the account is ready.
On ResCon, use the login and address for the current Direct SSH reservation.

1. Enter only `student@host.example` or `ssh student@host.example` using your
   assigned values. Enter the port separately. Options, IPv6 literals and
   shell commands are unsupported. Supply a private key **path** or use
   `-` for SSH defaults. Never enter a password or key contents in Sparkling.
2. Choose a unique project name and profile. Reuse both to continue a project.
   Confirm the destination. Verify the host fingerprint with the provider
   before accepting an OpenSSH prompt. The check times out after 90 seconds.
3. After successful SSH, Python and path checks, Sparkling updates its local
   settings. A failed GPU query is a warning. Run check (3) for details.
   Error hints suggest possible causes. Sparkling cannot see VPN or booking status.
4. For a fresh project confirm creation and installation separately from
   the connection check. If installation fails, retry prepare (5).
   For an existing folder review preview (15). For an empty destination with
   local history use inspect (17), then resume (14). Neither case automatically
   replaces files. Save (8) and verify (10) before the booking ends.

An assisted macOS trial used the wizard across two reservations in 0.6.
The new label workflow has only been tested locally. Native Windows is unverified.

## Separate courses with the same folder name

Usually a simple project name like `lab` works. To keep independent histories
for two different folders called `lab` on different machines, enter
`lab@math` for one and `lab@python` for the other in setup or guided start.
Both use ~/projects/lab on their respective hosts. Reuse the full label and
profile on the next reservation. On a single host use different folder names
if both projects must coexist. Labels cannot switch the contents of a folder.

Sparkling reserves the hidden file `.labport-history` in the project root.
Creation, restore and first backup can write this short history label there.
Keep it in place. It is excluded from new snapshots. If the marker differs,
double-check the selection before continuing. This is a mistake-prevention
measure. A duplicate of a folder with its marker retains the same label.

Old backups keep their original names. On an empty machine, resume as usual.
For an **existing, unmarked** folder with prior backups, use menu 22 or
`python3 sparkling.py link` only if you recognize it as the same project.
Review the local and remote file lists and type the full project label.
Linking adds the marker without merging files. Review changes (18) before
saving. For unrelated work choose a fresh label in setup. If an old snapshot
already contains the reserved filename, restore stops to protect that file.

## Manual first reservation

1. Reserve a machine through your school and connect to its VPN if required.
2. Run `python3 sparkling.py setup`. Enter the assigned host, your SSH username,
   port and identity file path. Use `-` for the default identity. Never paste
   key contents. Pick a unique project name and the python, notebook, science or pytorch profile.
3. Run `python3 sparkling.py check`. Verify the host fingerprint with the provider
   on first use. Stop on a changed key until the provider confirms it.
4. Run `python3 sparkling.py new` to create ~/projects/PROJECT/hello.py remotely.
   Skip new if that folder already contains your work.
5. Run `python3 sparkling.py prepare` to create the remote virtual environment.
   For the notebook profile use `python3 sparkling.py lab` and open the printed
   loopback URL including its private token. Keep that terminal open.
6. Work inside the chosen project folder. Use `python3 sparkling.py ssh` for
   a shell and change into the project directory yourself. Save editor changes.
7. In another local terminal in this folder run `python3 sparkling.py save`,
   then `python3 sparkling.py verify`. Check the printed location and file count.
   Inspect the files before relying on a snapshot.

## Bring course files into the backup

If you used WinSCP or SCP to put files directly in your **remote home folder**,
they are outside the project. After setup and new, use these commands on your
laptop. Replace the sample names with your own. The files must already exist
on the remote machine.

```sh
python3 sparkling.py preview
python3 sparkling.py import start_spark.py start_spark.ipynb
python3 sparkling.py preview
```

Menu 15 previews the remote project, 16 copies selected files, and 17 inspects
the last local snapshot. In preview, + means eligible, - marks a skipped entry
or directory, and ! marks a home file outside the project. Preview is read-only.
It only checks the top level of the remote home for visible .py and .ipynb files.
Skipped directories count once. Sparkling does not inspect their contents.
If two files have matching names, their contents can still differ. Preview
shows both locations. Save and changes summarize exclusions by reason and
warn if only hello.py qualifies. An empty selection stops the operation and
keeps earlier backups. Store excluded trained model weights separately.

**Edit the copies in ~/projects/PROJECT/**. The originals stay in home and do
not sync. Existing destinations are refused. If interrupted, check preview
before retrying. For notebooks, use the notebook profile, prepare and lab.
Save the notebook with its output before running these commands.

```sh
python3 sparkling.py save
python3 sparkling.py inspect
```

Look for your notebook in the verified file list before your booking ends.
Inspect works offline. A successful save alone cannot tell you whether
you edited the project copy. Keep your original until you check the result.

## Compare changes and recover an earlier version

1. Run `python3 sparkling.py changes` (18) for a read-only comparison with
   the most recent verified local snapshot. New, changed and removed paths
   are listed. Removed means missing from the eligible set, including files
   moved out of scope. Renames appear as removal plus addition.
2. Run `python3 sparkling.py save` (8). It repeats the scan, so the preview
   cannot become an outdated transfer plan. The byte count measures file
   contents only. SSH traffic also includes metadata and protocol overhead.
3. Run `python3 sparkling.py list` (9) offline. Each snapshot is checked
   against its manifest. This can take time on large histories. Copy an OK ID.
4. Use `python3 sparkling.py inspect --snapshot ID` (17) to review saved files.
   Use `python3 sparkling.py restore --snapshot ID --target recovered` (11)
   to restore them to a new remote folder. Without an ID, inspect and restore
   use the latest snapshot and stop if it fails verification.

Before requesting changed files, Sparkling checks free local space for a full
independent copy plus its manifest. This is a minimum estimate. Filesystem
overhead, quotas and concurrent writes can still cause a save to fail.
An unchanged, verified backup needs no additional full copy.

A failed transfer leaves earlier snapshots in place. Retry save after reconnecting.
Partial files are not resumed. A save can reuse an older verified baseline if
the newest snapshot fails verification. If every eligible file is gone, save
reports an error and keeps the existing history.

## Next reservation

Run setup again with the newly assigned host. Press Enter to retain the project
name and profile. Run check, list, restore, then prepare. Do not run new first.
Restore verifies the local backup, writes to a temporary directory on the
destination and reads it back. Sparkling checks the paths and SHA-256 hashes
against the original manifest before making the project available. Existing projects are refused. To recover an older version use
`python3 sparkling.py restore --snapshot ID --target recovered`. Select the new
name in setup before working there. The saved profile is recorded in manifest.json.
Prepare uses the current local profile. Compare it with the recorded package list
if you changed it. Only direct dependencies are pinned.

## Session Manager

Try menu 20 or `python3 sparkling.py session-demo` offline. The accelerated
simulation edits a file, intentionally fails a scan, retries the backup and
restores the new contents. The displayed times are simulated.

For an actual booking, run setup and check first. Verify the SSH host and
make sure the key works without prompts (use an SSH agent when needed).
Keep your laptop awake, VPN up and this local terminal open. Run only one
watch per project. In menu 12 enter the **end time on your laptop's clock**.
Use HH:MM for today, YYYY-MM-DD HH:MM for tomorrow or a number of minutes
remaining. Confirm the displayed local date, time and UTC offset. A time
that has already passed is rejected. For a clock change that skips or
repeats your end time, use minutes remaining. The maximum is 24 hours.

The command line starts immediately, without a confirmation prompt. Choose
one example and replace the end time with your own.

```sh
python3 sparkling.py watch 17:56
python3 sparkling.py watch "2026-12-16 00:15"
python3 sparkling.py watch 45 --interval 10 --scan 60
```

- The countdown uses your input. It cannot read or extend ResCon bookings.
  Terminal reminders appear at 10, 5, 2 and 1 minute and 30 seconds if
  reached. The terminal may sound a bell. No system notifications are sent.
  The countdown and reminders pause during transfers. If the waiting loop
  wakes over five seconds late with time left, it attempts a save immediately.
  No new transfer starts after expiry. Check menu 19 after an interruption.
- A save runs immediately and then every 10 minutes after completion.
  Extra saves are scheduled with 2 minutes and 20 seconds left. For shorter
  sessions these margins are capped at half and one sixth of the entered time.
  A busy transfer can delay the next action. Changes after the final save
  need a manual save. Save the editor first, then use menu 8 in a separate
  Sparkling terminal while the booking is still active. Check menu 10 to verify.
  Ctrl+C stops the watcher without an extra save.
- Change checks run between saves every 60 seconds by default. They read
  eligible files on disk and verify a local baseline. Use `--scan 0` for
  large projects to skip these checks. Unsaved editor buffers are invisible.
- The watcher uses noninteractive SSH. Failures trigger fresh save attempts
  after 5, 10, 20 and then 30 seconds, shortened near the last save.
  It cannot reconnect a VPN. It stops starting transfers at the deadline.
  An ongoing transfer may finish later. Save early for large files.
- Menu 19 or `python3 sparkling.py status` reads the most recent timed session
  report for this project offline and verifies its recorded snapshot.
  Last OK means the last successful save check, even if nothing changed.
  The report includes exclusion counts from that check without recording
  excluded paths. A failed transfer preserves the last observed pending count
  until another successful save or scan. This cannot detect unsaved edits.
  The report is a record of events, not proof that a process is still running.
  If the final save fails, use list and inspect before choosing a restore ID.
  A later manual save appears in list, not in this report.

## Desktop preferences in 0.9

The CLI reads the latest verified backup preferences for saves and previews. Change the data, checkpoint and model selection in the desktop app. Older histories default to datasets and training files enabled, GGUF and SafeTensors disabled. A restore always uses the complete selected snapshot. The science profile adds pandas. The pytorch profile uses the [PyTorch CUDA 13 wheel index](https://download.pytorch.org/whl/cu130/torch/). Prepare and resume ask before reinstalling additional pinned packages. Review all pins first.

## Scope and privacy

- Settings and snapshots live under ~/.labport on the laptop, outside this
  repository. Keep them private. Files are stored unencrypted. Snapshots
  and session reports are keyed by the full project label across hosts.
- Only files inside ~/projects/PROJECT are included. Empty directories, links,
  Git history, virtual environments, caches, common secret files and some model
  formats are skipped. Inspect the skip function in transfer.py for exact rules.
  Filters cannot detect every secret. Keep credentials outside projects.
- Each save hashes eligible remote files and verifies the local baseline.
  Only new or modified files (including executable-bit changes) are sent in full.
  Each snapshot is independently editable. On supported macOS and Linux
  volumes, unchanged files use copy-on-write clones. Other volumes use full
  copies. The space check still budgets a full copy. No automatic pruning.
  Keep large datasets and weights outside the project. Pause writes before saving.
- Checkpoints must be written by your application. Running processes, GPU memory,
  external application data and files elsewhere are not restored.
- Review profiles before installing packages. Add a JSON file in profiles using
  the example format and select its filename without the extension in setup.
- This is an independent prototype. It does not book machines, install GPU
  drivers or include the earlier model launchers. Test with disposable data first.

## Development

Run `python3 -B -m unittest -v`. The new course import and preview have been tested locally. The suite uses temporary directories and a
local SSH stand-in. A live pilot on a GB10 with Python 3.12.3 verified SSH transfers,
the GPU status query, restoring a Python sample into a new directory,
running that sample in its rebuilt environment, installing the notebook
profile and reading the JupyterLab page and project file list through
the authenticated loopback tunnel. A later booking restored the Python sample and
rebuilt its environment. A live incremental test transferred zero file bytes
on an unchanged save, then ten bytes for one added script. Both files matched
after restore. In an assisted 0.6 trial on macOS, notebook plots and saved output
survived two bookings on the same device. The notebook ran again after a
kernel restart. The 0.7 storage checks have only been tested locally. No school credentials are included.

## Test a live reservation

After setup and check, choose 13 or run `python3 sparkling.py pilot`.
This creates a randomly named sample project, saves it, restores a separate
copy on the same host, downloads that copy and compares both SHA-256 manifests.
Both directories and local snapshots remain available for inspection.
This test does not require a second booking. A separate reservation is needed
to demonstrate recovery after an actual account reset.

## Resume in one step

On a fresh machine, run setup with the same project and profile, then check.
Choose 14 or run `python3 sparkling.py resume`. Sparkling verifies the latest
snapshot and compares the recorded profile with your local JSON before
restoring files and preparing the environment. If the destination already
exists, the command refuses to overwrite it. If package setup fails after
restore, retry with prepare. Launch JupyterLab separately with lab.
