import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('release', Path(__file__).with_name('release.py'))
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class ReleaseTests(unittest.TestCase):
    def test_code_preparation_is_idempotent(self):
        self.assertEqual(1003, r.next_code(1002, [{'versionCode': 1002}]))
        self.assertEqual(1003, r.next_code(1003, [{'versionCode': 1002}]))
        self.assertEqual(1004, r.next_code(1003, [{'versionCode': 1003}]))

    def test_retry_never_overwrites_another_apk(self):
        m = dict(apkName='new.apk', sha256='abc')
        assets = [dict(name='new.apk', digest='sha256:abc'), dict(name='old.apk')]
        self.assertEqual([('metadata', 'update.json'), ('verify', 'new.apk'), ('delete', 'old.apk')], r.upload_plan(assets, m))
        assets[0]['digest'] = 'sha256:other'
        with self.assertRaises(ValueError):
            r.upload_plan(assets, m)

    def test_publish_order_and_failed_verification_retains_old_apk(self):
        for fail in (False, True):
            with self.subTest(fail=fail), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                apk = root / 'new.apk'
                apk.write_bytes(b'apk')
                m = dict(apkName='new.apk', versionCode=6, versionName='1.5.1', minSdk=30, sha256='hash', commit='a'*40)
                old = dict(id=10, tag_name='1.5.1', body='', assets=[dict(name='old.apk')])
                online = dict(tag_name='1.5.1', html_url='https://example.com', assets=[dict(name='update.json', id=1), dict(name='new.apk', id=2)])
                record = {**m, 'certificates': ['cert']}
                events = []
                def run(*args, **kwargs):
                    events.append(args)
                    return ''
                def download(repo, asset):
                    if asset['id'] == 1:
                        return b'{}' if fail else r.json.dumps(m).encode()
                    return b'apk'
                with patch.object(r, 'OUT', root), patch.object(r, 'run', side_effect=run), patch.object(r, 'api', return_value=online), patch.object(r, 'download', side_effect=download), patch.object(r, 'inspect', return_value=record):
                    if fail:
                        with self.assertRaises(ValueError):
                            r.publish('owner/repo', old, m, apk, root / 'notes')
                        self.assertFalse(any('delete-asset' in e for e in events))
                    else:
                        r.publish('owner/repo', old, m, apk, root / 'notes')
                        self.assertEqual(['upload', 'upload', 'edit', 'delete-asset'], [e[2] for e in events])
                        self.assertIn('new.apk', events[0][4])
                        self.assertIn('update.json', events[1][4])

    def test_new_draft_is_resolved_by_id_not_tag_endpoint(self):
        metadata = dict(versionName='1.1.0', commit='a'*40, apkName='new.apk', sha256='hash')
        draft = dict(id=123, tag_name='1.1.0', draft=True, assets=[])
        endpoints = []
        def api(repo, endpoint):
            endpoints.append(endpoint)
            raise ValueError('stop at ID lookup')
        with patch.object(r, 'run', return_value='a'*40 + '\trefs/tags/1.1.0'), patch.object(r, 'releases', return_value=[draft]), patch.object(r, 'api', side_effect=api):
            with self.assertRaisesRegex(ValueError, 'stop at ID lookup'):
                r.publish('o/r', None, metadata, Path('new.apk'), Path('notes'))
        self.assertEqual(['releases/123'], endpoints)

    def test_apk_version_and_signature_guards(self):
        actual = dict(versionCode=6, versionName='1.5.1', minSdk=30,
                      packageName='dev.stone.pinshot', sha256='new', certificates=['key'])
        prior = {**actual, 'versionCode': 5, 'sha256': 'old'}
        r.validate_build(actual, [prior], '1.5.1', 6)
        for bad in ({**prior, 'certificates': ['other']}, {**prior, 'packageName': 'other'},
                    {**prior, 'versionCode': 6}):
            with self.assertRaises(ValueError):
                r.validate_build(actual, [bad], '1.5.1', 6)
        with self.assertRaises(ValueError):
            r.validate_build(actual, [prior], '1.5.1', 7)

    def test_remote_lock_conflict_does_not_delete_someone_elses_lock(self):
        calls = []
        def run(*args, **kwargs):
            calls.append(args)
            if 'POST' in args:
                raise ValueError('already locked')
            return 'a' * 40
        with patch.object(r, 'repo', return_value='o/r'), patch.object(r, 'run', side_effect=run):
            with self.assertRaises(ValueError):
                with r.remote_lock(True):
                    self.fail('must not enter')
        self.assertFalse(any('DELETE' in c for c in calls))

    def test_immutable_release_stops(self):
        with self.assertRaises(ValueError):
            r.publish('o/r', dict(immutable=True), dict(versionName='1'), None, None)


if __name__ == '__main__':
    unittest.main()
