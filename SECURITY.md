# Security

Sparkling handles students' coursework and SSH access to school devices. Reports are welcome.

## Reporting

Private vulnerability reporting is currently disabled. If you have no private contact for the maintainer, use the [issue form](https://github.com/gokdenis/sparkling/issues/new/choose) only to request a private channel. Enter “Private contact requested” instead of technical details. Wait for a private channel before sharing a report. Please do not open a public issue for a vulnerability, and do not include real host names, user names, keys or reservation details.

## What Sparkling does

- It connects only over SSH with the address and key you choose. It never asks for or stores a password.
- A new or changed device key must be confirmed against the fingerprint your school provides. A changed key is never accepted silently.
- Backups are verified with SHA-256 before they are listed. Restores go into a new folder and never overwrite an existing one.
- Notebook previews show saved PNG images and text only. No notebook code runs on your computer.
- The Mac app's Python helper starts only Sparkling's own services and accepts no other command. Mac releases are signed with a Developer ID and notarized by Apple.
- There is no account, server, telemetry or analytics. See [Privacy](PRIVACY.md) for storage and network details.

## Supported versions

The current preview is 0.10.0. The Windows installer is unsigned. Fixes target the current development line. Verify older backups before migrating or removing any history.
