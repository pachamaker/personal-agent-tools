"""Integrity checks only. Behavioral scoring requires independent model runs."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_unique(name):
    def unique(pairs):
        data = dict(pairs)
        if len(pairs) != len(data):
            raise ValueError('duplicate key in ' + name)
        return data

    return json.loads((ROOT / 'evals' / name).read_text(encoding='utf-8'),
                      object_pairs_hook=unique)


class QualityEvals(unittest.TestCase):
    def setUp(self):
        self.prompts = load_unique('quality-prompts.json')
        self.rubric = load_unique('quality-rubric.json')

    def test_prompts_have_independent_rubrics(self):
        self.assertEqual(self.prompts.keys(), self.rubric.keys())
        self.assertEqual(len(set(self.prompts.values())), len(self.prompts))
        for key, prompt in self.prompts.items():
            with self.subTest(case=key):
                self.assertTrue(prompt.strip())
                rule = self.rubric[key]
                self.assertFalse(set(rule) - {'expect', 'role', 'skill'})
                self.assertIsInstance(rule['expect'], list)
                self.assertTrue(rule['expect'])
                for expectation in rule['expect']:
                    self.assertTrue(expectation.strip())
                for field, root, suffix in (
                    ('skill', 'plugins/personal-agent-kit/skills', '/SKILL.md'),
                    ('role', 'integrations/codex/agents', '.toml'),
                ):
                    if field in rule:
                        target = rule[field]
                        self.assertRegex(target, r'^[a-z0-9-]+$')
                        self.assertNotIn(target, prompt)
                        self.assertTrue((ROOT / root / (target + suffix)).is_file())

    def test_regression_coverage(self):
        # A missing pair of prompt and rubric must fail even when other
        # scenarios still exercise the same role or skill.
        required = {
            'linked-work': ('personal-feature-work', None),
            'wrong-field': ('personal-delivery-loop', None),
            'lost-response': ('personal-delivery-loop', None),
            'legacy-resume': ('personal-delivery-loop', None),
            'stale-test': ('personal-readiness-check', 'readiness-reviewer'),
            'coverage': ('personal-evidence-map', 'evidence-auditor'),
            'credit': ('personal-evidence-map', 'evidence-auditor'),
            'shortened-text': ('personal-evidence-map', 'evidence-auditor'),
            'unknown-set': (None, 'evidence-auditor'),
            'two-requests': ('personal-pr-follow-up', None),
            'moving-head': ('personal-pr-follow-up', None),
            'green-build': ('personal-pr-follow-up', None),
            'rollback': (None, 'regression-reviewer'),
            'consumer-test': (None, 'regression-reviewer'),
            'hidden-segment': ('personal-metrics', None),
            'tiny-question': (None, None),
        }
        for key, route in required.items():
            with self.subTest(case=key):
                self.assertIn(key, self.rubric)
                case = self.rubric[key]
                self.assertEqual((case.get('skill'), case.get('role')), route)
