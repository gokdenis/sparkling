# Security

Sparkling handles students' coursework and SSH access to school devices. Reports are welcome.

## Reporting

Use **Report a vulnerability** on the repository's Security tab. It reaches the maintainer privately. Please do not open a public issue for a vulnerability, and do not include real host names, user names, keys or reservation details.

## What Sparkling does

- It connects only over SSH with the address and key you choose. It never asks for or stores a password.
- A new or changed device key must be confirmed against the fingerprint your school provides. A changed key is never accepted silently.
- Backups are verified with SHA-256 before they are listed. Restores go into a new folder and never overwrite an existing one.
- Notebook previews show saved PNG images and text only. No notebook code runs on your computer.
- The Mac app's Python helper starts only Sparkling's own services and accepts no other command. Mac releases are signed with a Developer ID and notarized by Apple.
- There is no account, server, telemetry or analytics. See [Privacy](PRIVACY.md) for every file Sparkling stores.

## Supported versions

Fixes go into the latest release. Backups from earlier versions stay readable.
