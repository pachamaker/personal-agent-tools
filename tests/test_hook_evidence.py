import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import manage_hooks


class Turn(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        manager = manage_hooks.Manager(home)
        self.base = manager.base
        manage_hooks.directory(self.base)
        manager.change('install', manage_hooks.bundle(manage_hooks.SOURCE)[0])
        self.runner = manager.inspect(manager.config.read_bytes())[1]
        self.cwd = home / 'project'
        self.cwd.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Example')
        self.git('config', 'user.email', 'example' + '@users.noreply.github.com')
        self.file = self.cwd / 'item'
        self.file.write_text('v1')
        self.git('add', 'item')
        self.git('commit', '-qm', 'Initial')
        self.head = self.git('rev-parse', 'HEAD')
        self.session = 'local-sentinel'
        self.turn = 'current'

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.cwd, text=True,
                                       env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)).strip()

    def send(self, name, **kwargs):
        payload = dict(cwd=str(self.cwd), session_id=self.session, turn_id=self.turn,
                       hook_event_name=name, **kwargs)
        r = subprocess.run(self.runner, input=json.dumps(payload), shell=True, cwd=self.cwd,
                           capture_output=True, text=True, check=True, timeout=5)
        self.assertFalse(r.stderr)
        self.assertNotIn('sentinel', r.stdout)
        output = json.loads(r.stdout)
        self.assertFalse(set(output) - {'systemMessage', 'hookSpecificOutput'})
        self.assertNotIn('permissionDecision', output.get('hookSpecificOutput', {}))
        return output.get('systemMessage', '')

    def start(self, **opts):
        self.assertEqual(self.send('UserPromptSubmit', prompt='harness: ' + json.dumps(opts) +
                                   '\nprivate-sentinel'), '')

    def check(self, result, change=False):
        args = dict(tool_name='Bash', tool_use_id='test', tool_input={'command': 'pytest'})
        self.send('PreToolUse', **args)
        if change:
            self.file.write_text('other')
        self.send('PostToolUse', tool_response=result, **args)


class TestEvidence(Turn):
    def test_edit_test_and_edit_again(self):
        self.start()
        self.file.write_text('v2')
        self.check({'exit_code': 0})
        self.assertEqual(self.send('Stop'), '')
        self.start()
        self.check({'exit_code': 0})
        self.file.write_text('v3')
        self.assertIn('теста', self.send('Stop'))
        self.assertEqual(self.send('Stop'), '')

    def test_no_success_from_unknown_failed_or_concurrent_runs(self):
        for result in ('passed', {'exit_code': 1}, {'exit_code': False}, {'exit_code': 0, 'session_id': 3}):
            self.start(test='pytest')
            self.check(result)
            self.assertIn('теста', self.send('Stop'))
        self.start(test='pytest')
        self.check({'exit_code': 0}, change=True)
        self.assertIn('теста', self.send('Stop'))

    def test_untracked_index_and_commit(self):
        self.start()
        (self.cwd / 'new').write_text('x')
        self.assertIn('теста', self.send('Stop'))
        self.start()
        self.git('add', 'new')
        self.assertIn('теста', self.send('Stop'))
        self.start()
        self.git('commit', '-qm', 'New')
        self.assertIn('теста', self.send('Stop'))

    def test_review_requires_matching_start_end_and_verdict(self):
        for status, revision, count, ok in [('ready', self.head, 0, True), ('ready', 'old', 0, False),
                                            ('not_verified', self.head, 0, False), ('ready', self.head, 1, False)]:
            self.start(review=True)
            data = dict(agent_type='readiness-reviewer', agent_id='agent-sentinel')
            self.send('SubagentStart', **data)
            msg = json.dumps(dict(revision=revision, status=status, blocking_findings=count))
            self.send('SubagentStop', last_assistant_message='private-sentinel\n' + msg, **data)
            self.assertEqual('ревью' not in self.send('Stop'), ok)

    def test_ci_for_clean_head_and_expected_workflow(self):
        for sha, result, ok in [(self.head, 'success', True), ('old', 'success', False),
                                (self.head, 'failure', False)]:
            self.start(ci={'repo': 'demo/project', 'workflow': 'Checks'})
            run = dict(name='Checks', head_sha=sha, status='completed', conclusion=result)
            self.send('PostToolUse', tool_name='mcp__github__fetch_commit_workflow_runs',
                      tool_input=dict(commit_sha=self.head, repo_full_name='demo/project'),
                      tool_response={'structuredContent': {'workflow_runs': [run]}})
            self.assertEqual('CI' not in self.send('Stop'), ok)

    def test_turn_isolation_no_transcript_and_no_forced_retry(self):
        self.assertEqual(self.send('UserPromptSubmit', prompt='normal chat'), '')
        self.assertFalse((self.base / 'turns').exists())
        self.start(review=True, test='pytest sentinel')
        for path in (self.base / 'turns').glob('*.json'):
            self.assertNotIn('sentinel', path.read_text() + path.name)
            self.assertNotIn(str(self.cwd), path.read_text())
        self.turn = 'other'
        self.assertEqual(self.send('Stop'), '')
        self.turn = 'current'
        self.assertEqual(self.send('Stop', stop_hook_active=True), '')
        self.assertFalse(list((self.base / 'turns').glob('*.json')))
