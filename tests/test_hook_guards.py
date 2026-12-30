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


    def test_sibling_parent_case_and_move(self):
        self.start(protected_paths=['keep/item', 'item', 'private dir/item'])
        for cmd, expected in [('mv keep other', True), ('mv ITEM other', True), ('touch keep/sibling', False),
                              ("echo hello > 'private dir/item'", True)]:
            msg = self.send('PreToolUse', tool_name='Bash', tool_input={'command': cmd})
            self.assertEqual('защищённый' in msg, expected)
        patch = '*** Begin Patch\n*** Update File: KEEP\n*** Move to: other\n*** End Patch'
        msg = self.send('PreToolUse', tool_name='apply_patch', tool_input={'command': patch})
        self.assertIn('защищённый', msg)

    def test_github_publish_and_merge_operations(self):
        self.start(allow_merge=False, allow_publish=False)
        for prefix in ('mcp__codex_apps__github_', 'mcp__codex_apps__github__', 'mcp__github__'):
            for op in ('enable_auto_merge', 'merge_pull_request', 'create_pull_request', 'update_ref'):
                msg = self.send('PreToolUse', tool_name=prefix + op, tool_input={})
                self.assertIn('Слияние' if 'merge' in op else 'Публикация', msg)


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

    def test_global_rewrite_and_hashed_base(self):
        self.prep()
        for path in (self.base / 'turns').glob('*.json'):
            self.assertNotIn(self.head, path.read_text())
        self.file.write_text('safe content')
        self.git('commit', '-qam', 'Clean')
        self.git('config', '--global', 'url.https://github.com/example/other.git.pushInsteadOf',
                 'https://github.com/example/project.git')
        self.assertEqual(self.git('remote', 'get-url', '--push', 'origin'), 'https://github.com/example/other.git')
        self.assertIn('Адрес', self.inspect_push())

    def test_bulleted_commit_message(self):
        self.prep()
        self.file.write_text('ok')
        self.git('commit', '-qam', 'Update\n\n- example' + '@' + 'example.invalid')
        self.assertIn('личные', self.inspect_push())

    def test_literal_names_with_nonstandard_diff_prefixes(self):
        self.prep()
        self.git('config', 'diff.noprefix', 'true')
        (self.cwd / 'id_rsa').write_text('dummy')
        self.git('add', 'id_rsa')
        self.git('commit', '-qm', 'Added')
        self.assertIn('личные', self.inspect_push())

    def test_long_line_and_large_diff_are_explicitly_incomplete(self):
        import time
        self.prep()
        for data in ('x' * 65536, 'abcd\n' * 260000):
            self.file.write_text(data)
            self.git('commit', '-qam', 'Added')
            start = time.monotonic()
            self.assertIn('вручную', self.inspect_push())
            self.assertLess(time.monotonic() - start, 4.9)

    def test_busy_other_session_does_not_hold_lock(self):
        import fcntl
        self.prep()
        first = next((self.base / 'turns').glob('*.lock'))
        with first.open('r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.session = 'other'
            self.start(allow_publish=False)
            self.assertIn('Публикация', self.inspect_push())
