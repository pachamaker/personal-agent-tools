import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if sys.version_info < (3, 11) or sys.platform == 'win32':
    raise unittest.SkipTest('Hooks need POSIX and Python 3.11+')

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
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(home / 'gitconfig'), GIT_CONFIG_NOSYSTEM='1')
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
                                       env=self.env).strip()

    def send(self, name, **kwargs):
        payload = dict(cwd=str(self.cwd), session_id=self.session, turn_id=self.turn,
                       hook_event_name=name, **kwargs)
        r = subprocess.run(self.runner, input=json.dumps(payload), shell=True, cwd=self.cwd, env=self.env,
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

    def test_global_ignore_prevents_reading_untracked_data(self):
        ignore = self.cwd.parent / 'ignore'
        ignore.write_text('local-only\n')
        self.git('config', '--global', 'core.excludesFile', str(ignore))
        hidden = self.cwd / 'local-only'
        hidden.write_text('private-sentinel')
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.start()
        hidden.write_text('changed')
        self.assertEqual(self.send('Stop'), '')
        hidden.unlink()
        hidden.symlink_to(self.file)
        self.start()  # A visible symlink would make snapshot unavailable.
        self.assertEqual(self.send('Stop'), '')

    def test_no_test_from_help_or_collection(self):
        for cmd in ('python3 -m unittest --help', 'python3 -m unittest -vh', 'pytest -qV',
                    'pytest --version', 'pytest --collect-only',
                    'cargo test --no-run', 'pytest --setup-plan'):
            self.start()
            self.file.write_text(cmd)
            args = dict(tool_name='Bash', tool_use_id='test', tool_input={'command': cmd})
            self.send('PreToolUse', **args)
            self.send('PostToolUse', tool_response={'exit_code': 0}, **args)
            self.assertIn('теста', self.send('Stop'))

    def test_explicit_runner_binds_status_even_when_cli_returns_text(self):
        import shlex
        for code in (1, 0):
            program = self.cwd / 'check.py'
            program.write_text('print(\'{"exit_code":0}\')\nraise SystemExit(' + str(code) + ')')
            argv = [sys.executable, '-B', 'check.py']
            cmd = subprocess.check_output(
                [sys.executable, '-IB', manage_hooks.__file__, 'test-command', '--', *argv],
                env=dict(self.env, CODEX_HOME=str(self.base.parent)), text=True).strip()
            self.start(test=shlex.join(argv))
            args = dict(tool_name='Bash', tool_use_id='test', tool_input={'command': cmd})
            self.send('PreToolUse', **args)
            actual = subprocess.run(shlex.split(cmd), cwd=self.cwd, capture_output=True, text=True)
            self.assertEqual(actual.returncode, code)
            self.send('PostToolUse', tool_response=actual.stdout, **args)
            self.assertEqual('теста' in self.send('Stop'), bool(code))
        self.start(test=shlex.join(argv))
        args['tool_input']['command'] = shlex.join(argv)
        self.send('PreToolUse', **args)
        self.send('PostToolUse', tool_response=actual.stdout, **args)
        self.assertIn('теста', self.send('Stop'))

    def spawn(self):
        data = dict(tool_name='collaborationspawn_agent', tool_use_id='call',
                    tool_input={'agent_type': 'readiness-reviewer', 'task_name': 'check'})
        self.send('PreToolUse', **data)
        self.send('PostToolUse', tool_response=json.dumps({'task_name': '/root/check'}), **data)

    def child(self, start, agent='one'):
        event = dict(agent_type='readiness-reviewer', agent_id=agent)
        if start:
            self.send('SubagentStart', **event)
        else:
            msg = json.dumps(dict(revision=self.head, status='ready', blocking_findings=0))
            self.send('SubagentStop', last_assistant_message=msg, **event)

    def test_distinct_child_turn_and_late_reply(self):
        self.start(review=True)
        self.spawn()
        self.turn = 'child'
        self.child(True)
        self.child(False, 'wrong')
        self.child(False)
        self.turn = 'current'
        self.assertEqual('', self.send('Stop'))
        self.turn = 'next'
        self.start(review=True)
        self.spawn()
        self.turn = 'child'
        self.child(False)
        self.turn = 'next'
        self.assertIn('ревью', self.send('Stop'))

    def test_ambiguous_children_never_share_credit(self):
        for self.turn in ('one', 'two'):
            self.start(review=True)
            self.spawn()
        self.turn = 'child'
        self.child(True)
        self.child(False)
        for self.turn in ('one', 'two'):
            self.assertIn('ревью', self.send('Stop'))

    def test_clean_revision_cannot_attest_dirty_changes(self):
        self.file.write_text('local edits')
        self.start(review=True)
        self.child(True)
        self.child(False)
        self.assertIn('ревью', self.send('Stop'))

    def test_ci_metadata_and_latest_failure_across_connectors(self):
        def ci(prefix, **extra):
            run = dict(name='Checks', status='completed', conclusion='success')
            run.update(extra)
            self.send('PostToolUse', tool_name='mcp__' + prefix + 'fetch_commit_workflow_runs',
                      tool_input=dict(commit_sha=self.head, repo_full_name='demo/project', event='pull_request'),
                      tool_response={'structuredContent': {'workflow_runs': [run]}})
        normalized = dict(id=12, workflow_id=24, run_number=4,
                          jobs_url='https://api.github.com/repos/demo/project/actions/runs/12/jobs')
        for prefix in ('codex_apps__github__', 'codex_apps__github_'):
            for extra, ok in [({}, False), (normalized, True), (dict(normalized, event='push'), False),
                              (dict(normalized, head_sha='bad'), False), (dict(normalized, jobs_url='bad'), False)]:
                self.start(ci={'repo': 'demo/project', 'workflow': 'Checks'})
                ci(prefix, **extra)
                self.assertEqual('CI' not in self.send('Stop'), ok)
            self.start(ci={'repo': 'demo/project', 'workflow': 'Checks'})
            ci('github__', head_sha=self.head)
            ci(prefix, head_sha=self.head, conclusion='failure')
            self.assertIn('CI', self.send('Stop'))

    def test_second_reviewer_cannot_overwrite_inflight_review(self):
        self.start(review=True)
        for turn in ('a', 'b'):
            self.turn = 'current'
            self.spawn()
            self.turn = turn
            self.child(True, turn)
        self.turn = 'a'
        msg = json.dumps(dict(revision=self.head, status='not_ready', blocking_findings=1))
        self.send('SubagentStop', agent_id='a', agent_type='readiness-reviewer', last_assistant_message=msg)
        self.turn = 'b'
        self.child(False, 'b')
        self.turn = 'current'
        self.assertIn('ревью', self.send('Stop'))

    def test_delayed_start_from_finished_turn_does_not_claim_new_spawn(self):
        self.start(review=True)
        self.spawn()
        self.assertIn('ревью', self.send('Stop'))
        self.turn = 'second'
        self.start(review=True)
        self.spawn()
        self.turn = 'old-child'
        self.child(True, 'old')
        self.child(False, 'old')
        self.turn = 'new-child'
        self.child(True, 'new')
        msg = json.dumps(dict(revision=self.head, status='not_ready', blocking_findings=1))
        self.send('SubagentStop', agent_id='new', agent_type='readiness-reviewer', last_assistant_message=msg)
        self.turn = 'second'
        self.assertIn('ревью', self.send('Stop'))
        self.session = 'fresh'
        self.start(review=True)
        self.spawn()
        self.turn = 'fresh-child'
        self.child(True)
        self.child(False)
        self.turn = 'second'
        self.assertEqual('', self.send('Stop'))
