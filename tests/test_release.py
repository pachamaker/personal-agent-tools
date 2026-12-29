import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import build
import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name) / 'source'
        shutil.copytree(release.ROOT, root, ignore=shutil.ignore_patterns('.git', 'dist', '__pycache__'))
        build(root)
        self.dist = root / 'dist'
        self.sha = 'a' * 40
        self.repo = 'example/tools'
        self.tag = 'v1.2.3'
        self.reads = ['v1.2.2', '[]', self.sha]

    def run_release(self, publish=True):
        release.release(self.repo, self.sha, self.tag, self.dist, publish)

    @patch('release.gh')
    def test_preview_has_only_reads(self, gh):
        gh.side_effect = self.reads
        self.run_release(False)
        self.assertEqual(len(gh.call_args_list), 3)
        for call in gh.call_args_list:
            self.assertEqual(call.args[0], 'api')
            self.assertNotIn('-X', call.args)

    @patch('release.gh')
    def test_invalid_input_never_reaches_github(self, gh):
        for tag in ('1.2.3', 'v01.2.3', 'v1.2.3-rc', 'v1.2.3\n', 'v1.2.3 && echo test'):
            self.tag = tag
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                self.run_release()
        gh.assert_not_called()

    @patch('release.gh')
    def test_conflicts_stop_before_writes(self, gh):
        for responses in (['v1.2.3'], ['v2.0.0'], ['v1.2.2', '[{"ref":"refs/tags/v1.2.3"}]'],
                          ['v1.2.2', '[]', 'b' * 40]):
            gh.reset_mock()
            gh.side_effect = responses
            with self.subTest(responses=responses), self.assertRaises(ValueError):
                self.run_release()
            self.assertEqual(gh.call_count, len(responses))

    @patch('release.gh')
    def test_modified_or_unexpected_files_rejected(self, gh):
        extra = self.dist / 'extra.zip'
        extra.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            self.run_release()
        extra.unlink()
        next(self.dist.glob('*.zip')).write_bytes(b'broken')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.run_release()
        gh.assert_not_called()

    @patch('release.gh')
    def test_publish_reserves_sha_and_verifies_download(self, gh):
        for corrupt in (False, True):
            replies = iter(self.reads + ['{}', 'release URL', self.sha, self.tag])

            def respond(*args):
                if args[:2] == ('release', 'download'):
                    dest = Path(args[args.index('--dir') + 1])
                    shutil.copytree(self.dist, dest, dirs_exist_ok=True)
                    if corrupt:
                        next(dest.glob('*.zip')).write_bytes(b'changed')
                    return ''
                return next(replies)

            gh.reset_mock()
            gh.side_effect = respond
            if corrupt:
                with self.assertRaisesRegex(ValueError, 'checksum'):
                    self.run_release()
            else:
                self.run_release()
            reserve, create = gh.call_args_list[3:5]
            self.assertIn('ref=refs/tags/' + self.tag, reserve.args)
            self.assertIn('sha=' + self.sha, reserve.args)
            self.assertEqual(create.args[:3], ('release', 'create', self.tag))
            self.assertIn('--verify-tag', create.args)
            self.assertEqual(set(create.args[-3:]), {str(p) for p in self.dist.iterdir()})

    def test_only_manual_main_dispatch(self):
        for event, ref in [('push', 'refs/heads/main'), ('workflow_dispatch', 'refs/heads/topic')]:
            with patch.dict(os.environ, GITHUB_EVENT_NAME=event, GITHUB_REF=ref), \
                    patch.object(sys, 'argv', ['release.py', '--publish']), \
                    self.assertRaisesRegex(ValueError, 'dispatch'):
                release.main()
