"""
Unit tests for utils.py (topic slug generation).
"""

import pytest
from utils import slugify_topic


class TestSlugifyTopic:
    def test_slugify_with_entities(self):
        entities = ["Raw Pressery", "Yu!", "Coconut Water"]
        slug = slugify_topic("Compare two brands", entities=entities)
        assert slug == "raw_pressery_yu_coconut_water"

    def test_slugify_with_query_only(self):
        query = "Impact of mephentermine on digestion and hormonal health"
        slug = slugify_topic(query)
        assert "mephentermine" in slug
        assert "digestion" in slug
        assert "impact" in slug
        assert "mephentermine" in slug
        assert "digestion" in slug
        for stop in ("of", "on", "and"):
            assert f"_{stop}_" not in f"_{slug}_"

    def test_slugify_punctuation_only_entities_falls_back_to_query(self):
        slug = slugify_topic("Quantum cryptography basics", entities=["???", "!!!"])
        assert slug == "quantum_cryptography_basics"

    def test_slugify_removes_special_characters(self):
        query = "Is AI > Human? (2026 update) @ OpenAI!"
        slug = slugify_topic(query)
        assert "@" not in slug
        assert ">" not in slug
        assert "?" not in slug
        assert "!" not in slug

    def test_slugify_empty_input_returns_default(self):
        assert slugify_topic("") == "research_report"
        assert slugify_topic("???") == "research_report"
