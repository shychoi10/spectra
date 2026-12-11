"""Offline regressions for lexical label checks; no model or corpus is used."""
from __future__ import annotations

from pathlib import Path
import ast
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import glossary_check as glossary


class GlossaryCheckTests(unittest.TestCase):
    def test_allowlisted_terms_use_the_same_case_policy(self):
        for term in glossary.COMMON_TERMS:
            for variant in (term, term.lower(), term.upper(), term.title()):
                with self.subTest(term=term, variant=variant):
                    self.assertTrue(glossary.is_label_grounded(variant, ""))

    def test_common_tokens_are_case_insensitive_inside_labels(self):
        for label in ("custom gNB label", "custom GNB label", "custom gnb label"):
            self.assertTrue(glossary.is_label_grounded(label, ""))

    def test_repeated_word_counts_as_one_overlapping_token(self):
        self.assertFalse(glossary.is_label_grounded("Novel novel", "novel"))
        self.assertTrue(glossary.is_label_grounded("Novel distinct", "novel and distinct"))
        self.assertFalse(glossary.is_label_grounded("Novel distinct", "novel"))

    def test_verbatim_phrase_keeps_its_existing_precedence(self):
        self.assertTrue(glossary.is_label_grounded("Novel novel", "a novel novel label"))

    def test_duplicate_label_lists_have_a_stable_order(self):
        answer = "**Zulu label** **Alpha label**\n| Zulu label | Alpha label |\n"
        labels = glossary.extract_labels(answer)
        self.assertEqual(labels["bold_emphasis"], ["Alpha label", "Zulu label"])
        self.assertEqual(labels["table_cells"], ["Alpha label", "Zulu label"])
        issues = glossary.detect_invented_labels(answer, {})
        self.assertEqual(issues["bold_issues"], ["Alpha label", "Zulu label"])

    def test_plain_labels_still_require_lexical_evidence(self):
        self.assertFalse(glossary.is_label_grounded("Invented taxonomy", ""))
        self.assertTrue(glossary.is_label_grounded("Invented taxonomy", "invented taxonomy"))

    def test_rule_four_uses_the_same_allowlist_and_unique_token_policy(self):
        source = Path(__file__).with_name("audit_answer.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name == "check_rule_4_no_invented_label"]
        self.assertEqual(len(nodes), 1)
        namespace = {"re": re, "_gloss_is_common_term": glossary.is_common_term,
                     "_gloss_extract_labels": glossary.extract_labels,
                     "_gloss_log_text": glossary.get_log_text}
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])),
                     str(source), "exec"), namespace)
        check = namespace["check_rule_4_no_invented_label"]
        log = {"text": "unrelated retained source"}
        for label in ("custom Summary label", "custom SUMMARY label", "Novel novel"):
            self.assertTrue(check(f"**{label}**", log)["passed"], label)
        result = check("**Zulu taxonomy** **Alpha taxonomy**", log)
        self.assertFalse(result["passed"])
        self.assertEqual(result["violations"], ["Alpha taxonomy", "Zulu taxonomy"])


if __name__ == "__main__":
    unittest.main()
