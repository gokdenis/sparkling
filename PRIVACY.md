# Privacy

Sparkling keeps your work on your own computer. It has no account, no server and no analytics.

## What leaves your computer

- **SSH to your reserved DGX.** Sparkling connects only to the address you enter, using OpenSSH and your own key. File lists, project files and backups travel inside that SSH connection.
- **Package downloads on the DGX.** When a project environment is set up, the DGX itself downloads packages from the Python Package Index, and for the PyTorch profile from download.pytorch.org. Your computer does not contact these sites.
- **Local connection.** The Mac and Windows apps open a local connection to 127.0.0.1 to check the JupyterLab tunnel. They send no usage data, crash reports or identifiers anywhere.

## What stays on your computer

Sparkling stores its backup history in the `.labport` folder in your home folder. Copies you export go to the folder you choose.

| Item | Contents |
|---|---|
| `config.json` | The last SSH address (`user@host`), port, the path to your key file, project name and profile. The key itself is never copied or read by Sparkling. |
| `snapshots/` | Your verified backups, one folder per backup time, with a manifest of file names and SHA-256 digests. |
| `sessions/` | The planned end time and the result of the last backup checks for each project. While a backup or restore runs, `progress.json` holds the bytes sent, the total and the start time. It is removed when the transfer ends. |

Uninstalling the app leaves this history in place. Deleting `.labport` removes local versions, session records and preferences. First verify a separate copy of anything you need. Exported folders have their own lifecycle. A folder managed by a sync service may be uploaded according to that service’s settings.

Keep credentials outside the project. Filename exclusions such as `.env` and `.ssh` cannot detect secrets embedded in code, notebook outputs or other project files. Treat history and exports as sensitive. The verification hashes do not encrypt them.

## What Sparkling does not do

- It does not read your reservation system, VPN settings or passwords. You enter the address and end time yourself.
- It does not run commands you paste. The address field accepts only `user@host`.
- It does not back up your whole home folder on the DGX, only the project folder you choose. Files it does not keep, such as excluded model formats, are counted and shown in the app.
