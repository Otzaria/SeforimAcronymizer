import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from alias_rules import MAX_VARIANTS, Rules, derived_aliases


class AliasRulesTests(unittest.TestCase):
    def setUp(self):
        self.rules = Rules([(1, 'category', 'משנה', 'משניות')])

    def test_category_requires_base_book_category(self):
        self.assertEqual(derived_aliases('משנה ברכות', self.rules), [])
        self.assertEqual(derived_aliases('משנה ברכות', self.rules, 'הלכה'), [])

    def test_category_does_not_alias_its_own_title(self):
        self.assertEqual(derived_aliases('משנה', self.rules, 'משנה'), [])

    def test_category_strips_only_a_whole_leading_pattern(self):
        self.assertEqual(derived_aliases('משנה ברכות', self.rules, 'משנה'), ['משניות ברכות'])
        self.assertEqual(derived_aliases('משנת ברכות', self.rules, 'משנה'), ['משניות משנת ברכות'])

    def test_invalid_and_future_rules_are_ignored(self):
        rules = Rules([
            (1, 'category', 'משנה', ''),
            (2, 'category', '', 'משניות'),
            (3, 'future_kind', 'משנה', 'משניות'),
        ])
        self.assertEqual(derived_aliases('משנה ברכות', rules, 'משנה'), [])

    def test_identity_category_does_not_repeat_phrase_variants(self):
        rules = Rules([
            (1, 'category', 'תלמוד בבלי', 'תלמוד בבלי'),
            (2, 'phrase', 'ראש השנה', 'רה'),
        ])
        self.assertEqual(derived_aliases('תלמוד בבלי ראש השנה', rules, 'תלמוד בבלי'),
                         ['תלמוד בבלי רה'])

    def test_bidirectional_spelling_is_single_pass_and_bounded(self):
        rules = Rules([(1, 'phrase', 'a', 'b'), (2, 'phrase', 'b', 'a')])
        self.assertEqual(derived_aliases('b', rules), ['a'])
        aliases = derived_aliases('a a a a a a', rules)
        self.assertEqual(len(aliases), MAX_VARIANTS)
        self.assertEqual(len(set(aliases)), MAX_VARIANTS)
        self.assertEqual(aliases[0], 'a a a a a b')
        self.assertEqual(aliases[-1], 'b a a a a a')

    def test_longer_after_al_pattern_protects_mishneh_torah(self):
        rules = Rules([
            (1, 'after_al', 'משנה', 'משניות'),
            (2, 'after_al', 'משנה תורה הלכות', 'הל'),
        ])
        self.assertEqual(derived_aliases('משנה למלך על משנה תורה הלכות שבת', rules),
                         ['משנה למלך על הל שבת'])

    def test_cli_rejects_missing_arguments_before_opening_database(self):
        script = Path(__file__).with_name('alias_rules.py')
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'missing.db'
            for args in [['--check'], ['--check-category'], ['--category', 'משנה']]:
                result = subprocess.run([sys.executable, str(script), str(db), *args],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(db.exists())

    def test_cli_rejects_malformed_fixtures(self):
        script = Path(__file__).with_name('alias_rules.py')
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'empty.db'
            db.touch()
            cases = Path(directory) / 'cases.tsv'
            cases.write_text('missing tabs\n', encoding='utf-8')
            for mode in ['--check', '--check-category']:
                result = subprocess.run([sys.executable, str(script), str(db), mode, str(cases)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('tab-separated fields', result.stdout)


if __name__ == '__main__':
    unittest.main()
