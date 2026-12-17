# Sparkling release plan

Published pilot: [0.9.2 Mac build 9](https://github.com/gokdenis/sparkling/releases/tag/v0.9.2-mac.9). Developer ID signed, notarized, downloaded again and checked with Gatekeeper. The assisted two-reservation test used 0.9.0 on one physical DGX. Each milestone below has its own acceptance criteria.

## 0.10 · Installation and first launch

- Apple silicon DMG with Applications shortcut and a private Python runtime. *Done on the install-0.10 branch: private runtime and a 12 MB notarized DMG. Apple accepted the app and the image, Gatekeeper accepts both, and all eight window scenarios pass with the Developer ID signature and hardened runtime. Open: a clean Mac without developer tools, a supported older macOS and a download from GitHub.* Verify the app, disk image, ticket, checksum, launch and offline sample. Test a clean Mac without developer tools and a supported older macOS.
- Windows x64 per-user installer with a private runtime, precompiled SSH helper, Start menu and optional desktop shortcuts. Check WebView2, .NET and OpenSSH, and give actionable instructions. Test install, second launch, upgrade and removal without touching backups. Verify the publisher signature before stable distribution.
- Test both on school-managed machines under standard accounts. Record startup times. Keep Intel Mac support outside the initial target.

## 0.11 · Student experience

Guide connection and recovery from VPN, key, disk, package and Jupyter errors. Distinguish the last verified version from newer edits. Show transfer progress, excluded files and model weights, deadline risk and exit warnings. Add storage totals and safe cleanup with last-good protection. *On the experience-0.11 branch: backup size per project, and progress with time left for backups and restores, also during automatic backups. Tested offline on the Mac; cleanup not started.* Evaluate external disks and retention. Review focus, scale, long paths, platform consistency, accessibility and support links.

## 0.12 · Reliability and maintenance

Run automated cross-platform regression and distribution checks on each change. Review dependencies, SSH trust, sensitive files, permissions and redaction. Separate shared services from platform shells, consolidate version metadata and maintain old backups. Test concurrent access, interrupted updates, signed update checks and recovery.

## 0.13 · Field validation

Use two distinct physical DGX systems. Verify files before execution, notebook outputs, package recreation, resumed training and the GB10 compatibility warning. Measure 5, 10 and 20 GB transfers, unchanged saves, small changes and restores. Test disconnect through expiry, sleep, full disks, interrupted writes and recovery. Check keyboard, VoiceOver and Narrator.

## 0.14 · Distribution and documentation

Prepare a download page, illustrated guide, troubleshooting, live walkthrough and classroom exercise. Review third-party notices, privacy and project licensing with the author. Publish support, security and contribution guidance, issue templates, release notes and measured results.

## 1.0 RC · Student trial

Compare the usual workflow and Sparkling with 5–10 volunteers, alternating order. Record time to first working cell after SSH readiness, assistance and losses without collecting personal files. Require zero lost work, no terminal commands in normal use, correct interpretation of backup status by all participants, success on both platforms and at least 80% unassisted resumption. Fix failures and repeat.

## 1.0 · Stable

Ship only after both signed installers, migration and recovery have passed the above checks. Verify anonymous downloads and checksums, document limitations and rollback. Publish stable release notes and an updated demonstration.
