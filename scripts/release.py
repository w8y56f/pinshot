#!/usr/bin/env python3
"""Read-only plan, local prepare, or explicitly authorized publish. No commits/pushes."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'app/build/release'
GRADLE = ROOT / 'app/build.gradle.kts'


def run(*args, binary=False):
    output = subprocess.check_output(args, cwd=ROOT, text=not binary, timeout=600 if args[0] == './gradlew' else 120)
    return output if binary else output.strip()


def repo():
    origin = run('git', 'remote', 'get-url', 'origin')
    m = re.fullmatch(r'(?:git@github.com:|https://github.com/)([\w.-]+/[\w.-]+?)(?:\.git)?', origin)
    if not m:
        raise ValueError('origin must be a GitHub repository')
    return m[1]


def api(repository, endpoint):
    return json.loads(run('gh', 'api', f'repos/{repository}/{endpoint}'))


def releases(repository):
    pages = json.loads(run('gh', 'api', '--paginate', '--slurp', f'repos/{repository}/releases?per_page=100'))
    return [r for page in pages for r in page]


def download(repository, asset):
    return run('gh', 'api', '-H', 'Accept: application/octet-stream',
               f'repos/{repository}/releases/assets/{asset["id"]}', binary=True)


def tools():
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if not sdk:
        sdk = re.search(r'^sdk.dir=(.+)$', (ROOT / 'local.properties').read_text(), re.M)[1]
    paths = list((Path(sdk) / 'build-tools').glob('*'))
    path = max(paths, key=lambda p: tuple(int(x) for x in p.name.split('.') if x.isdigit()))
    return path / 'aapt', path / 'apksigner'


def inspect(apk):
    aapt, signer = tools()
    info = run(str(aapt), 'dump', 'badging', str(apk))
    p = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", info)
    sdk = re.search(r"sdkVersion:'(\d+)'", info)
    if not p or not sdk:
        raise ValueError('Cannot read APK manifest')
    signature = run(str(signer), 'verify', '--print-certs', str(apk))
    certs = sorted(re.findall(r'Signer #\d+ certificate SHA-256 digest: (\w+)', signature))
    if not certs:
        raise ValueError('APK has no verified signer')
    return dict(packageName=p[1], versionCode=int(p[2]), versionName=p[3], minSdk=int(sdk[1]),
                sha256=hashlib.sha256(apk.read_bytes()).hexdigest(), certificates=certs)


def historical(repository, release):
    assets = release['assets']
    apks = [a for a in assets if a['name'].endswith('.apk')]
    if not apks and release.get('draft'):
        return []  # Interrupted draft creation has never been published.
    if not apks:
        raise ValueError(f'{release["tag_name"]}: no historical APK; cannot verify signing/version')
    meta = next((a for a in assets if a['name'] == 'update.json'), None)
    metadata = json.loads(download(repository, meta)) if meta else None
    records = []
    for asset in apks:
        with tempfile.TemporaryDirectory(dir=OUT) as temp:
            apk = Path(temp) / 'history.apk'
            apk.write_bytes(download(repository, asset))
            record = inspect(apk)
        records.append(record)
        if metadata and asset['name'] == metadata.get('apkName'):
            for key in ('versionCode', 'versionName', 'minSdk', 'sha256'):
                if record[key] != metadata.get(key):
                    raise ValueError(f'Historical metadata/APK mismatch: {key}')
    if metadata and not any(a['name'] == metadata.get('apkName') for a in apks):
        raise ValueError('Historical metadata points to missing APK')
    # Reading actual historical APKs also handles ambiguous legacy release notes.
    return records


def validate_build(actual, history, version, code):
    if (actual['versionCode'], actual['versionName'], actual['packageName']) != (code, version, 'dev.stone.pinshot'):
        raise ValueError('APK does not match project version/package')
    for record in history:
        if record['versionCode'] == code and record['sha256'] != actual['sha256']:
            raise ValueError('Published build code already belongs to a different APK')
        if record['packageName'] != actual['packageName'] or record['certificates'] != actual['certificates']:
            raise ValueError('Signing certificate/package differs from historical APK; cannot upgrade')


def next_code(current, history):
    maximum = max((r['versionCode'] for r in history), default=0)
    return max(current, maximum + 1)


def upload_plan(assets, metadata):
    name = metadata['apkName']
    same = next((a for a in assets if a['name'] == name), None)
    if same and same.get('digest') != 'sha256:' + metadata['sha256']:
        raise ValueError('Existing build asset differs or lacks verifiable digest; refusing overwrite')
    return ([('apk', name)] if not same else []) + [('metadata', 'update.json'), ('verify', name)] + [
        ('delete', a['name']) for a in assets if a['name'].endswith('.apk') and a['name'] != name]


def publish(repository, release, metadata, apk, notes):
    if release and release.get('immutable'):
        raise ValueError('Release is immutable; cannot replace assets')
    tag = release['tag_name'] if release else metadata['versionName']
    if not release:
        # Tags are managed by the authorized skill; never create/move/push here.
        remote_tag = run('git', 'ls-remote', 'origin', f'refs/tags/{tag}', f'refs/tags/{tag}^{{}}')
        hashes = [line.split()[0] for line in remote_tag.splitlines()]
        if metadata['commit'] not in hashes:
            raise ValueError('First release tag must already point to the build commit on origin')
        run('gh', 'release', 'create', tag, '--repo', repository, '--verify-tag', '--draft',
            '--title', f'PinShot {tag}', '--notes-file', str(notes))
        release = next(r for r in releases(repository) if r['tag_name'] == tag)
    plan = upload_plan(release['assets'], metadata)
    if plan[0][0] == 'apk':
        run('gh', 'release', 'upload', tag, str(apk), '--repo', repository)
    # APK is in place before replacing pointer. A failed retry retains all old APKs.
    run('gh', 'release', 'upload', tag, str(OUT / 'update.json'), '--clobber', '--repo', repository)
    online = api(repository, f'releases/{release["id"]}')
    pointer = next(a for a in online['assets'] if a['name'] == 'update.json')
    if json.loads(download(repository, pointer)) != metadata:
        raise ValueError('Online metadata mismatch; retaining old APKs')
    asset = next(a for a in online['assets'] if a['name'] == metadata['apkName'])
    with tempfile.TemporaryDirectory(dir=OUT) as temp:
        check = Path(temp) / 'online.apk'
        check.write_bytes(download(repository, asset))
        actual = inspect(check)
    for key in ('versionCode', 'versionName', 'minSdk', 'sha256'):
        if actual[key] != metadata[key]:
            raise ValueError(f'Online APK mismatch: {key}; retaining old APKs')
    if actual['certificates'] != inspect(apk)['certificates']:
        raise ValueError('Online APK signature mismatch')
    # Persist notes/build number before cleanup; interruptions remain recoverable.
    run('gh', 'release', 'edit', tag, '--repo', repository, '--notes-file', str(notes),
        '--draft=false', '--prerelease=false', '--latest')
    for operation, name in plan:
        if operation == 'delete':
            run('gh', 'release', 'delete-asset', tag, name, '--repo', repository, '--yes')
    latest = api(repository, 'releases/latest')
    if latest['tag_name'] != tag:
        raise ValueError('Release was not selected as latest')
    print(latest['html_url'])


@contextlib.contextmanager
def remote_lock(enabled):
    if not enabled:
        yield
        return
    repository = repo()
    ref = 'heads/pinshot-release-lock'
    # GitHub creates refs atomically: a concurrent publisher gets HTTP 422 and stops.
    run('gh', 'api', '--method', 'POST', f'repos/{repository}/git/refs',
        '-f', 'ref=refs/' + ref, '-f', 'sha=' + run('git', 'rev-parse', 'HEAD'))
    try:
        yield
    finally:
        run('gh', 'api', '--method', 'DELETE', f'repos/{repository}/git/refs/{ref}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['plan', 'prepare', 'publish'])
    parser.add_argument('--notes', type=Path, help='UTF-8 release changes, required for publish')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    common = Path(run('git', 'rev-parse', '--git-common-dir'))
    if not common.is_absolute():
        common = ROOT / common
    with (common / 'pinshot-release.lock').open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Another release process is running')
        with remote_lock(args.mode == 'publish'):
            repository = repo()
            text = GRADLE.read_text()
            current = int(re.search(r'versionCode = (\d+)', text)[1])
            version = re.search(r'versionName = "([^"]+)"', text)[1]
            all_releases = releases(repository)
            history = [record for release in all_releases for record in historical(repository, release)]
            target = next((r for r in all_releases if r['tag_name'] in (version, 'v' + version)), None)
            if target and target.get('immutable'):
                raise ValueError('Release is immutable; stop')
            state_path = OUT / 'prepared.json'
            state = json.loads(state_path.read_text()) if state_path.exists() else None
            # Same committed prepared build may resume even after its APK/metadata was uploaded.
            head = run('git', 'rev-parse', 'HEAD')
            completed_path = OUT / 'published.json'
            completed = json.loads(completed_path.read_text()) if completed_path.exists() else None
            retry = (args.mode == 'publish' or completed != state) and state and state['commit'] == head and state['versionCode'] == current and state['versionName'] == version
            if retry and any(r['versionCode'] > current for r in history):
                raise ValueError('A newer build is already published; prepare a new build code')
            code = current if retry else next_code(current, history)
            print(f'{repository}: {version}, current code {current}, prepared code {code}')
            if args.mode == 'plan':
                return
            if code != current:
                if args.mode == 'publish':
                    raise ValueError('Run prepare, review and commit versionCode before publishing')
                GRADLE.write_text(re.sub(r'versionCode = \d+', f'versionCode = {code}', text))
                print('Updated versionCode. Review and commit changes before packaging; rerun prepare afterwards.')
                return
            if run('git', 'status', '--porcelain'):
                raise ValueError('Packaging requires a clean confirmed commit (see release skill)')
            if args.mode == 'publish' and not args.notes:
                raise ValueError('--notes required')
            source = OUT / state['apkName'] if retry else ROOT / 'app/build/outputs/apk/debug/app-debug.apk'
            if not retry:
                run('./gradlew', ':app:assembleDebug', '--console=plain')
                config = (ROOT / 'app/build/generated/source/buildConfig/debug/dev/stone/pinshot/BuildConfig.java').read_text()
                if f'GIT_COMMIT = "{head[:7]}"' not in config or 'GIT_DIRTY = false' not in config:
                    raise ValueError('Embedded commit/dirty flag mismatch')
            actual = inspect(source)
            validate_build(actual, history, version, code)
            metadata = {k: actual[k] for k in ('versionCode', 'versionName', 'minSdk', 'sha256')}
            metadata.update(apkName=f'pinshot-{version}-{code}.apk', commit=head)
            if retry and state != metadata:
                raise ValueError('Prepared build changed; refusing to reuse its code')
            if run('git', 'rev-parse', 'HEAD') != head or run('git', 'status', '--porcelain'):
                raise ValueError('Source changed during build')
            apk = OUT / metadata['apkName']
            if source != apk:
                shutil.copyfile(source, apk)
            (OUT / 'update.json').write_text(json.dumps(metadata, indent=2) + '\n')
            state_path.write_text(json.dumps(metadata))
            print(json.dumps(metadata, indent=2))
            if args.mode == 'publish':
                branch = run('git', 'symbolic-ref', '--short', 'HEAD')
                if run('git', 'ls-remote', 'origin', f'refs/heads/{branch}').split()[0] != head:
                    raise ValueError('Remote branch does not point to build commit; authorized push required')
                original = target.get('body', '') if target else ''
                marker = f'<!-- pinshot-build:{code} -->'
                original = original.split(marker)[0].rstrip()
                notes = OUT / 'notes.md'
                notes.write_text(original + '\n\n' + marker + '\n' + args.notes.read_text() +
                    f'\n\nversionName: {version}\nversionCode: {code}\nBuild commit: {head}\n' +
                    f'SHA-256: {actual["sha256"]}\nSigning: Android debug key (not production signing).\n' +
                    'Original tag identifies the first release code; repair build commit is recorded above.\n')
                publish(repository, target, metadata, apk, notes)
                completed_path.write_text(json.dumps(metadata))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired, KeyError, StopIteration) as error:
        raise SystemExit(str(error))
