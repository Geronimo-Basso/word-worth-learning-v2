"""Comprehensive tests for the 5-stage offline scoring engine, CLI, and FastAPI server."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from word_worth_learning import ScoringConfig, evaluate_word
from word_worth_learning.server import app


class TestStage0ValidationAndPhonetics:
    def test_numbers_and_ordinals(self) -> None:
        r = evaluate_word("23rd")
        assert r.token_type == "number"
        assert r.tier == "number"

        r2 = evaluate_word("30,000")
        assert r2.tier == "number"

    def test_spoken_slips_and_phonetic_suggestions(self) -> None:
        emb = evaluate_word("embassiment")
        assert emb.token_type == "non_word"
        assert emb.tier == "not_a_word"
        assert "embarrassment" in emb.suggestions
        assert "embodiment" in emb.suggestions
        assert "embezzlement" in emb.suggestions

        epi = evaluate_word("epifany")
        assert epi.tier == "not_a_word"
        assert epi.suggestions[0] == "epiphany"

        pneu = evaluate_word("nemonia")
        assert pneu.tier == "not_a_word"
        assert pneu.suggestions[0] == "pneumonia"

        defi = evaluate_word("definitly")
        assert defi.tier == "not_a_word"
        assert defi.suggestions[0] == "definitely"

    def test_proper_nouns_and_acronyms(self) -> None:
        assert evaluate_word("Kilimanjaro").tier == "proper_noun"
        assert evaluate_word("Karpathy").tier == "proper_noun"
        assert evaluate_word("LLM").tier == "domain_term"
        assert evaluate_word("vLLM").tier == "domain_term"


class TestStage1WordFamilies:
    def test_inadvertent_gains_credit_from_inadvertently(self) -> None:
        r = evaluate_word("inadvertent")
        assert r.exact_zipf is not None and r.effective_zipf is not None
        assert r.effective_zipf > r.exact_zipf + 0.5
        fam_words = {m.word for m in r.family_members}
        assert "inadvertently" in fam_words
        assert r.family_best_cd_count >= 40

    def test_flabbergasted_not_dragged_down_by_flabbergast(self) -> None:
        r = evaluate_word("flabbergasted")
        assert r.lemma == "flabbergasted"
        assert (r.effective_zipf or 0) >= 2.65
        assert r.tier == "learn"

    def test_incentivize_links_to_incentive_family(self) -> None:
        r = evaluate_word("incentivize")
        assert "incentive" in {m.word for m in r.family_members}
        assert (r.effective_zipf or 0) >= 4.0
        assert r.tier == "learn"

    def test_slop_does_not_merge_unrelated_slopes(self) -> None:
        r = evaluate_word("slop")
        fam_words = {m.word for m in r.family_members}
        assert "slopes" not in fam_words
        assert "sloped" not in fam_words


class TestStage2And3ConcretenessOntologyAndCEFR:
    def test_abstract_gems_have_low_concreteness_and_high_native_familiarity(self) -> None:
        ser = evaluate_word("serendipity", profile="c1_c2")
        assert ser.concreteness is not None and ser.concreteness < 2.2
        assert ser.native_known_pct is not None and ser.native_known_pct >= 90.0
        assert ser.legacy_tier == "skip"
        assert ser.tier == "learn"

    @pytest.mark.parametrize(
        "word",
        ["dowry", "mitosis", "femur", "burlap", "spatula", "hemoglobin", "obsidian", "chrysanthemum"],
    )
    def test_concrete_and_specialist_nouns_are_recognise_in_c1_c2(self, word: str) -> None:
        r = evaluate_word(word, profile="c1_c2")
        assert r.tier == "recognise", f"{word} got {r.tier}: {r.verdict_headline}"

    @pytest.mark.parametrize("word", ["mitosis", "hemoglobin", "obsidian"])
    def test_scientific_nouns_promoted_in_research_profile(self, word: str) -> None:
        r = evaluate_word(word, profile="research")
        assert r.tier == "learn", f"{word} in research got {r.tier}: {r.verdict_headline}"

    def test_cefr_tags_populated(self) -> None:
        assert evaluate_word("House").cefr_level == "A1"
        assert evaluate_word("ephemeral").cefr_level == "C2"
        assert evaluate_word("tacit").cefr_level == "C2"
        assert evaluate_word("altruism").cefr_level == "C1"


class TestStage4Irreplaceability:
    @pytest.mark.parametrize(
        "word",
        [
            "conundrum",
            "serendipity",
            "ubiquitous",
            "inadvertent",
            "nuance",
            "complacent",
            "ephemeral",
            "tacit",
            "apathy",
            "ambivalent",
            "vicarious",
            "idiosyncratic",
            "esoteric",
            "juxtapose",
            "pragmatic",
            "paradigm",
            "heuristic",
            "orthogonal",
            "epistemic",
        ],
    )
    def test_high_value_c1_c2_irreplaceable_words_learn(self, word: str) -> None:
        r = evaluate_word(word, profile="c1_c2")
        assert r.tier == "learn", f"{word} got {r.tier}: {r.rule_summary}"
        assert r.irreplaceability_score >= 60

    @pytest.mark.parametrize(
        "word,expected_top_alt",
        [
            ("utilize", "use"),
            ("ameliorate", "improve"),
            ("perambulate", "walk"),
            ("pulchritudinous", "beautiful"),
            ("cognizant", "aware"),
            ("loquacious", "talkative"),
        ],
    )
    def test_replaceable_words_surface_natural_top_swap(self, word: str, expected_top_alt: str) -> None:
        r = evaluate_word(word, profile="c1_c2")
        assert r.irreplaceability_label == "Replaceable"
        assert r.tier in ("recognise", "skip")
        assert r.simpler_alternatives
        assert r.simpler_alternatives[0].word == expected_top_alt

    def test_ultra_rare_trivia_and_archaic_skip(self) -> None:
        for w in ("defenestrate", "perambulate", "pulchritudinous", "loquacious", "pusillanimous", "sesquipedalian"):
            assert evaluate_word(w, profile="c1_c2").tier == "skip"


class TestStage5ProfilesConfigAndApi:
    def test_core_and_c1_switch_across_profiles(self) -> None:
        assert evaluate_word("House", profile="c1_c2").tier == "already_core"
        assert evaluate_word("House", profile="everyday").tier == "learn"
        assert evaluate_word("conundrum", profile="c1_c2").tier == "learn"
        assert evaluate_word("conundrum", profile="everyday").tier == "recognise"

    def test_custom_config_override(self) -> None:
        # Raising concrete_specialist_min_conc allows dowry (3.29) to qualify as Learn
        relaxed = ScoringConfig(concrete_specialist_min_conc=4.0)
        assert evaluate_word("dowry", profile="c1_c2", config=relaxed).tier == "learn"

    def test_api_endpoints(self) -> None:
        client = TestClient(app)

        home = client.get("/")
        assert home.status_code == 200
        assert "Word Worth Learning" in home.text

        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["lexicons"]["concreteness_words"] > 35000
        assert health["lexicons"]["cefr_words"] > 7000

        ev = client.get("/api/evaluate", params={"word": "serendipity", "profile": "c1_c2"}).json()
        assert ev["tier"] == "learn"
        assert ev["legacy_tier"] == "skip"
        assert ev["concreteness"] < 2.0

        presets = client.get("/api/presets").json()
        assert "essay_excerpt" in presets

        batch = client.post(
            "/api/batch",
            json={"text": presets["essay_excerpt"]["text"], "profile": "c1_c2"},
        ).json()
        by_word = {r["lower"]: r for r in batch["results"]}
        assert by_word["conundrum"]["tier"] == "learn"
        assert by_word["tacit"]["tier"] == "learn"
        assert by_word["ephemeral"]["tier"] == "learn"
        assert by_word["perambulate"]["tier"] == "skip"
        assert by_word["ameliorate"]["tier"] == "skip"
        assert by_word["superfluous"]["tier"] == "recognise"
        assert by_word["llm"]["tier"] == "domain_term"
