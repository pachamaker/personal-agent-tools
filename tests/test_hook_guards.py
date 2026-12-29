from test_hook_evidence import Turn


class TestScope(Turn):
    def test_patch_move_and_unrelated_paths(self):
        self.start(protected_paths=['keep/'])
        for path, sensitive in [('keep/a', True), ('dir/../keep/b', True), ('keeper/a', False)]:
            patch = '*** Begin Patch\n*** Update File: old\n*** Move to: ' + path + '\n*** End Patch'
            msg = self.send('PreToolUse', tool_name='apply_patch', tool_input={'command': patch})
            self.assertEqual('защищённый' in msg, sensitive)

    def test_no_write_no_merge_no_publish(self):
        self.start(allow_file_changes=False, allow_publish=False, allow_merge=False)
        for cmd, expected in [('touch example', 'Изменение'), ('git push', 'Публикация'),
                              ('gh pr merge 1', 'Слияние')]:
            self.assertIn(expected, self.send('PreToolUse', tool_name='Bash', tool_input={'command': cmd}))
        msg = self.send('PreToolUse', tool_name='mcp__github__enable_auto_merge', tool_input={})
        self.assertIn('Слияние', msg)
        self.file.write_text('external change')
        self.assertIn('режиме чтения', self.send('Stop'))

    def test_no_free_text_policy_or_implicit_continuation(self):
        self.send('UserPromptSubmit', prompt='Do not merge')
        self.assertEqual('', self.send('PreToolUse', tool_name='mcp__github__merge_pull_request'))
        self.start(allow_merge=False)
        self.turn = 'other'
        self.assertEqual('', self.send('PreToolUse', tool_name='mcp__github__merge_pull_request'))
        self.assertIn('не удалось', self.send('UserPromptSubmit', prompt='harness: {"allow_merge":0}'))

    def test_external_change_in_protected_area(self):
        self.start(protected_paths=['item'])
        self.file.write_text('from outside the observed tools')
        self.assertIn('защищённой области', self.send('Stop'))

    def test_scope_works_without_git(self):
        self.cwd = self.cwd.parent
        self.assertIn('недоступен', self.send('UserPromptSubmit', prompt='harness: {"allow_publish":false}'))
        self.assertIn('Публикация', self.send('PreToolUse', tool_name='mcp__github__create_pull_request'))


class TestPublication(Turn):
    def prep(self):
        self.git('remote', 'add', 'origin', 'https://github.com/example/project.git')
        self.start(publication=dict(base=self.head, repo='example/project'))

    def inspect_push(self):
        return self.send('PreToolUse', tool_name='Bash', tool_input={'command': 'git push origin HEAD'})

    def test_clean_and_mismatched_destination(self):
        self.prep()
        self.file.write_text('safe content')
        self.git('commit', '-qam', 'Clean')
        self.assertEqual(self.inspect_push(), '')
        self.git('remote', 'set-url', '--push', 'origin', 'https://github.com/example/other.git')
        self.assertIn('Адрес', self.inspect_push())

    def test_secret_in_intermediate_commit_and_private_committer(self):
        self.prep()
        self.file.write_text('ghp_' + 'X' * 36 + '\nprivate-sentinel')
        self.git('config', 'user.email', 'local-sentinel' + '@' + 'example.invalid')
        self.git('commit', '-qam', 'Intermediate')
        self.file.write_text('safe again')
        self.git('commit', '-qam', 'Final')
        msg = self.inspect_push()
        self.assertIn('noreply', msg)
        self.assertIn('личные', msg)

    def test_unknown_range_cannot_attest(self):
        self.start()
        self.assertIn('вручную', self.inspect_push())
