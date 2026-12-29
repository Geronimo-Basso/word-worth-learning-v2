"""Unit tests for the preserved legacy v1 Zipf-only scorer."""

import unittest

from word_worth_learning.legacy import Thresholds, evaluate_word


class TestLegacyWordScorer(unittest.TestCase):
    def test_benchmark_words_and_lemmas(self) -> None:
        house = evaluate_word("House")
        self.assertEqual(house.lower, "house")
        self.assertEqual(house.lemma, "house")
        self.assertAlmostEqual(house.zipf or 0, 5.71, delta=0.05)
        self.assertEqual(house.tier, "learn")

        shoes = evaluate_word("shoes")
        self.assertEqual(shoes.lemma, "shoe")
        self.assertAlmostEqual(shoes.zipf or 0, 4.24, delta=0.05)
        self.assertEqual(shoes.tier, "recognise")

        abided = evaluate_word("abided")
        self.assertEqual(abided.lemma, "abide")
        self.assertAlmostEqual(abided.zipf or 0, 3.59, delta=0.05)
        self.assertEqual(abided.tier, "recognise")

        experienced = evaluate_word("experienced")
        self.assertEqual(experienced.lemma, "experience")
        self.assertGreaterEqual(experienced.zipf or 0, 5.0)
        self.assertEqual(experienced.tier, "learn")

        inadvertent = evaluate_word("inadvertent")
        self.assertLess(inadvertent.zipf or 0, 3.0)
        self.assertEqual(inadvertent.tier, "skip")

        perambulate = evaluate_word("perambulate")
        self.assertLess(perambulate.zipf or 0, 2.0)
        self.assertEqual(perambulate.tier, "skip")

    def test_custom_thresholds(self) -> None:
        custom = Thresholds(learn_min_zipf=4.0, recognise_min_zipf=3.0)
        shoes = evaluate_word("shoes", thresholds=custom)
        self.assertEqual(shoes.tier, "learn")

    def test_numbers_and_punctuation_stripping(self) -> None:
        num = evaluate_word("1891,")
        self.assertEqual(num.tier, "number")
        self.assertIsNone(num.zipf)

        ord_tok = evaluate_word("23rd")
        self.assertEqual(ord_tok.tier, "number")

        punct = evaluate_word("Nurturing.")
        self.assertEqual(punct.lower, "nurturing")
        self.assertEqual(punct.lemma, "nurture")
        self.assertEqual(punct.tier, "recognise")

    def test_syllables_and_stress(self) -> None:
        flab = evaluate_word("flabbergasted")
        self.assertEqual(flab.syllables, 4)
        self.assertEqual(flab.split, "flab-ber-gast-ed")
        self.assertEqual(flab.stress, 1)


if __name__ == "__main__":
    unittest.main()
