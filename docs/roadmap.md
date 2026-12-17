# Sparkling · Road to 1.0

**Success means a student can move to another physical DGX Spark, recover the intended files and run the first notebook cell without help.** Treat remote files, packages and caches as temporary. The student's computer holds the verified history.

## 0.10.0 · Published preview

[Downloads](https://github.com/gokdenis/sparkling/releases/tag/v0.10.0) · [Changes](../CHANGELOG.md) · [Presentation](https://gokdenis.github.io/sparkling/)

- [x] Notarized Apple silicon DMG, unsigned Windows x64 preview, bundled runtimes, offline sample, project storage totals and transfer progress.
- [x] Windows CI checks installation, two service launches, reinstallation, removal and preservation of backup history. A real Windows desktop walkthrough remains open.
- [x] An assisted 0.9.0 test recovered a notebook and resumed PyTorch training across two reservations on **one device**, including a VPN interruption. This is historical evidence only.
- [x] MIT license, security policy, issue form, release notes and presentation.

## Next experiment · Two different machines

Run this first on the published build, then repeat on the release candidate. Use a disposable exercise and approved access. Record build, platform, timings and pass/fail without student files or machine identifiers.

1. On A, save a notebook with a recognizable plot, a small dataset, an extra package and a checkpoint with a known training step. Check file selection, record expected hashes and wait for a verified local backup.
2. Disconnect. Identify the correct snapshot by its offline preview. Confirm B is physically different through the provider. A new reservation alone is insufficient. Mark the result inconclusive if the device cannot be confirmed.
3. On B, restore to a fresh folder without using A's environment. Compare every selected path and hash **before running code**. Rebuild packages in user space, run a cell and resume from the recorded step. Check the step advances and a new verified backup reaches the computer.
4. If any file differs, stop before execution, preserve the original snapshot and reproduce the failure with synthetic data. Resolve blockers before involving volunteers.

## 0.11 · Make recovery understandable

- [ ] Guide first connection, VPN recovery, SSH trust and key selection, disk space, package errors and Jupyter startup. Keep reservation time user-controlled.
- [ ] Show the last verified time, later changes, excluded weights and any missing notebook. Warn when the transfer may exceed the remaining time or the student closes with pending changes.
- [ ] Preview space recoverable from selected old versions, accounting for shared files. Require explicit confirmation, preserve the last verified copy and allow cancellation. Keep automatic deletion off.
- [ ] Offer a portable export of selected files with a readable environment recipe. Explain how to copy an export to approved storage and how to check it. Exclude credentials and virtual environments. No cloud account required.

**Exit check** — With a missing notebook, a deselected weight, a failed save and an interrupted cleanup, students can tell what survived. The prior good snapshot still verifies and restores.

## 0.12 · Rebuild reliably

- [ ] Save the Python version, environment profile, selected package versions and installation instructions alongside each snapshot. Explain dependency gaps and incompatible CUDA or GB10 builds. Offer review and retry without running project scripts automatically.
- [ ] Test restore without a shared cache, administrator rights, containers or a pre-existing environment. Separate file recovery from environment setup so failed installs leave verified files usable.
- [ ] Run engine, bridge, UI and installer checks in CI where supported. Test legacy histories, concurrent writers, Unicode paths, full disks, interrupted updates and rollback. Review SSH trust, permissions, sensitive files, logs, dependency notices and signed update checks. Keep version metadata consistent across clients.

**Exit check** — An older snapshot and a fresh export recover on a clean target. A failed package install can be retried without transferring files again. No failure produces a false verified state.

## 0.13 · Validate under real conditions

- [ ] Repeat the two-machine exercise on both clients. Measure first, unchanged and small-change backups and restore for 5, 10 and 20 GB projects. Record package downloads, transfer time and shared GPU load separately. Use the results to tune deadline warnings.
- [ ] Test loss of VPN through expiry, sleep, interrupted writes, full disks and failed verification. Require a clear warning and a restorable previous version.
- [ ] Download as a new user on clean Apple silicon Macs including macOS 13 and on a physical Windows x64 PC. Include school-managed standard accounts. Measure first and second launch, sample export, upgrade and removal. Check responsiveness, keyboard navigation, scaling, VoiceOver and Narrator.

**Exit check** — Publish a redacted results matrix by build and platform. Unconfirmed devices and skipped tests remain open. Resolve data loss, incorrect verification and blocked recovery before the trial.

## 0.14 · Prepare the classroom release

- [ ] Verify Developer ID, notarization and Gatekeeper for the final Mac build. Sign the Windows installer and verify the publisher on a clean PC. Keep unsigned builds labeled preview.
- [ ] Update downloads, illustrated quick start, troubleshooting, accessibility guidance, contribution notes, privacy and third-party notices. Supply a short real restore walkthrough and a reusable exercise with synthetic data, expected outputs and an offline fallback.

**Exit check** — Both signed installers pass independent download and checksum checks. A reviewer can complete the exercise using only the guide and normal school access.

## 1.0 RC · Volunteer trial

After instructor review and volunteer agreement, compare the usual workflow with Sparkling for 5–10 students. Alternate method order. Include both platforms and different physical devices. Time SSH readiness to the first successful restored cell. Record assistance, missing files, correct interpretation of backup status and willingness to reuse. Report counts and median times, separating model downloads. Collect no personal files, credentials or raw session recordings.

**Pass criteria** — Zero lost work or false verification, zero terminal commands in the normal Sparkling flow, everyone correctly identifies protected work, both platforms succeed and at least 80% resume unaided. Stop on data loss. Fix failures and repeat affected trials.

## 1.0 · Stable

- [ ] Repeat the two-device check on the exact candidate. Close critical issues and confirm migration and rollback preserve history.
- [ ] Verify anonymous downloads, signatures, checksums and version labels. Publish limitations, measured results, release notes, support instructions and the updated demonstration. Promote only the tested artifacts.

**Deferred** — Automatic reservation changes, shared cache integration, direct cloud sync, container orchestration, Intel Mac support and automatic retention. Revisit external history drives after validating safe disconnect and recovery.
