"""Dependency-free contract checks for the training set and holdout."""

import unittest

from .task import examples, score


class CorpusTests(unittest.TestCase):
    def test_no_overlap(self):
        train = list(examples("train"))
        test = list(examples("test"))
        self.assertTrue(train and test)
        training_inputs = {s[1]["content"] for s in train}
        self.assertFalse(training_inputs.intersection(s[1]["content"] for s in test))
        self.assertEqual(len(training_inputs), len(train))
        for record in train + test:
            self.assertEqual([m["role"] for m in record], ["system", "user", "assistant"])
            self.assertTrue(all(score(record[-1]["content"], record).values()), record)
            self.assertFalse(any(score("invalid", record).values()))

    def test_split_typo_is_an_error(self):
        with self.assertRaises(ValueError):
            list(examples("testt"))
