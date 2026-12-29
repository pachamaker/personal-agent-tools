import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import check_duplicates as check


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        self.cwd = Path.cwd().resolve()
        self.skill = dict(name='example', enabled=True, scope='user', path='private-location')
        self.row = dict(cwd=str(self.cwd), errors=[], skills=[self.skill])

    def run_check(self, data, code):
        with patch.object(check, 'catalog', return_value=data), \
                patch.object(sys, 'argv', ['check_duplicates.py']), \
                patch('sys.stdout', new_callable=io.StringIO) as out, \
                patch('sys.stderr', new_callable=io.StringIO):
            self.assertEqual(check.main(), code)
            self.assertNotIn('private-location', out.getvalue())
            return out.getvalue()

    def test_conflicts_across_and_within_scopes(self):
        self.row['skills'].extend([dict(self.skill, scope='system'), dict(self.skill, path='other')])
        self.assertEqual(json.loads(self.run_check([self.row], 1)),
                         dict(name='example', scopes=['system', 'user', 'user']))

    def test_disabled_copy_and_distinct_name(self):
        self.row['skills'].extend([dict(self.skill, enabled=False), dict(self.skill, name='another')])
        self.run_check([self.row], 0)

    def test_incomplete_catalog(self):
        for data in ([], [self.row, self.row], [dict(self.row, cwd='other')],
                     [dict(self.row, errors=['load failed'])], [dict(self.row, skills=[{}])],
                     [dict(self.row, skills=[dict(self.skill, enabled='false')])]):
            with self.subTest(data=data):
                self.run_check(data, 2)

    @patch('os.getcwd', side_effect=FileNotFoundError)
    @patch.object(check, 'catalog')
    def test_removed_working_directory(self, catalog, getcwd):
        catalog.return_value = [self.row]
        with patch.object(sys, 'argv', ['check_duplicates.py']), \
                patch('sys.stderr', new_callable=io.StringIO):
            self.assertEqual(check.main(), 2)
        catalog.assert_not_called()
        with patch.object(sys, 'argv', ['check_duplicates.py', '--cwd', str(self.cwd)]), \
                patch('sys.stdout', new_callable=io.StringIO):
            self.assertEqual(check.main(), 0)
        catalog.assert_called_once_with(self.cwd)

    @patch('check_duplicates.subprocess.Popen')
    def test_protocol(self, popen):
        server = popen.return_value.__enter__.return_value
        server.stdin = io.StringIO()
        server.stdout = iter(map(json.dumps, [
            {'id': 1, 'result': {}}, {'method': 'notification'},
            {'id': 2, 'result': {'data': [self.row]}}
        ]))
        self.assertEqual(check.catalog(self.cwd), [self.row])
        calls = list(map(json.loads, server.stdin.getvalue().splitlines()))
        self.assertEqual([c['method'] for c in calls], ['initialize', 'initialized', 'skills/list'])
        self.assertEqual(calls[-1]['params'], dict(cwds=[str(self.cwd)], forceReload=True))
        server.terminate.assert_called_once()

    @patch('check_duplicates.subprocess.Popen')
    def test_server_error_or_closed_pipe(self, popen):
        server = popen.return_value.__enter__.return_value
        server.stdin = io.StringIO()
        for lines in ([], ['{"id":1,"error":{}}'], ['invalid']):
            server.stdout = iter(lines)
            with self.assertRaises(ValueError):
                check.catalog(self.cwd)
