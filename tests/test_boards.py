"""Glassdoor is off on every card by default and comes back through config, not code."""
from __future__ import annotations

import pytest

import job_scraper
from job_scraper import boards_for, resolve_week

CARDS = ["banks", "ANZSCO 224712", "AI Enablement"]


@pytest.mark.parametrize("card", CARDS)
def test_no_card_scrapes_glassdoor_by_default(card: str, monkeypatch):
    monkeypatch.delenv("SCRAPE_BOARDS", raising=False)
    selected = boards_for(resolve_week(card))
    assert "glassdoor" not in selected and selected


def test_the_default_keeps_the_other_four_boards(monkeypatch):
    monkeypatch.delenv("SCRAPE_BOARDS", raising=False)
    assert boards_for(resolve_week("ANZSCO 224712")) == ["linkedin", "seek", "efinancialcareers", "indeed"]
    assert "glassdoor" in job_scraper.BOARDS, "the scraper stays registered so config can turn it back on"


def test_scrape_boards_or_an_explicit_list_turns_glassdoor_back_on(monkeypatch):
    monkeypatch.setenv("SCRAPE_BOARDS", "seek, glassdoor")
    assert boards_for(resolve_week("AI Enablement")) == ["seek", "glassdoor"]
    assert boards_for(resolve_week("banks")) == ["seek"], "banks never uses Glassdoor"
    monkeypatch.delenv("SCRAPE_BOARDS")
    assert boards_for(resolve_week("ANZSCO 224712"), ["li,gd"]) == ["linkedin", "glassdoor"]


def test_a_misspelt_board_stops_instead_of_scraping_everything(monkeypatch):
    monkeypatch.delenv("SCRAPE_BOARDS", raising=False)
    with pytest.raises(SystemExit, match="Unknown board 'glasdoor'"):
        boards_for(resolve_week("ANZSCO 224712"), ["seek,glasdoor"])


def test_the_cli_defaults_leave_the_board_choice_to_the_scraper():
    import pipeline
    p = pipeline.build_parser()
    assert p.parse_args(["scrape"]).boards is None
    assert p.parse_args(["run-all"]).boards is None
