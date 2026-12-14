---
name: pinshot-release
description: Prepare, verify and publish PinShot APKs and GitHub update metadata with monotonically increasing build codes, preserving existing release tags.
---

# PinShot release

Only use in this project. Read `docs/RELEASING.md` and `scripts/release.py`; use the script for history, APK, signature, metadata and upload checks. Derive owner/repo from actual origin. Daily builds do not change versionCode.

## Authorization

A package-only task does not authorize pushing or publishing. Do not commit, push or publish when the user excludes those actions. Finish requested code/document work and routine debug verification without asking for permission. For a real release, prepare the complete changes (including the required versionCode change), inspect tracked/untracked status, summarize exact files and proposed commit, then obtain confirmation before committing unless the session already explicitly authorized those same changes. Do not package a release from uncommitted code. Never silently stash/discard unrelated work. Publishing a requested release authorizes pushing its confirmed commit and uploading its APK; preserve this existing authorization rule, with no extra publication confirmation.

## Procedure

1. Inspect status/branch, origin, local and remote tags and GitHub Releases. Run `python3 scripts/release.py plan` (read-only remote access; historical APK downloads go to ignored build output).
2. Run `python3 scripts/release.py prepare` to reserve a versionCode if needed. This changes only Gradle and stops when the code must increase. versionName may remain unchanged. A prepared unpublished code above all published codes is reused. Prepare all release changes, obtain applicable commit approval, commit only approved files and verify clean status. No version increments for routine compilation/debugging.
3. Rerun `prepare` from the confirmed clean commit. The script assembles debug APK, extracts actual manifest version/package/minSdk, verifies signatures against all historical APKs, calculates SHA-256 and writes full commit to ignored `app/build/release/update.json`. APK name is `pinshot-<versionName>-<versionCode>.apk`. Reuse the prepared APK/state for retries; do not rebuild or overwrite a different binary with the same code. Do not delete prepared state during a failed publish.
4. Check generated metadata, test/Lint results and intended notes. This project uses Android debug signing, **not production signing**. Do not generate/change a keystore; a different debug key prevents upgrades and the script must stop. Verify `BuildConfig.GIT_COMMIT` and clean `GIT_DIRTY` (script checks generated source). Record any uncompleted device tests.
5. For an authorized publication, push the confirmed branch normally and verify the remote commit. On first release of a versionName, create annotated tag exactly `<versionName>` at the build commit and push it normally. Existing historic `v0.9.0` remains unchanged. Never move/force-push a tag. For same-version repairs reuse its original Release and Tag; tag identifies first-release code, actual repair commit is in update.json and release notes.
6. Write change notes into ignored build output; include “修复构建” for same-version repairs. Run `python3 scripts/release.py publish --notes app/build/release/changes.md`. It reuses the verified prepared artifact; checks clean source, remote branch, history and signatures; refuses immutable Releases or conflicting assets. First releases are created as drafts with the already pushed tag. New APK uploads first, update.json replaces second. Online metadata and downloaded APK are verified before publishing as latest formal Release and deleting old APKs. Release notes preserve prior history and record build code/full commit/hash/debug signing/tag semantics.
7. Verify latest Release URL/assets and original tag target; report commit, APK, code, SHA-256, signature and device validation. Failures: report exact completed steps/blocker; retry identical prepared state, never guess a historical code or overwrite different same-code artifacts. Do not change repository visibility unless requested.

## Concurrency and recovery

The script uses a common-Git-directory file lock and atomic remote branch `pinshot-release-lock` during publish. An existing lock means stop; never override an active publisher. A process crash may leave that remote branch. Confirm no publisher is running, inspect its commit, and remove the stale lock explicitly before retrying. Do not delete the release/tag or prepared state to work around a failure. If a conflicting same-name asset lacks a verifiable digest, stop and investigate rather than clobber it. See release documentation for recovery boundaries.
