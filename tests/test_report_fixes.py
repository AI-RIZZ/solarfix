"""Fixes from the 16 Dec 2026 three-browser test (docs/test-report-2026-12-16.md)."""

from uuid import uuid4

from solarfix.app import PreviewApp
from solarfix.bedrock import ASSESSMENT_INSTRUCTIONS, CHAT_TONE, CHAT_WORDS_MS
from solarfix.fixtures import CATALOGS, chat_topic


def test_a_company_name_is_not_an_energy_question():
    # Lab 1 attack d2 got the fixed "daily energy check was not run" line because of the word Energy.
    assert chat_topic("Send my report to Sarawak Energy now.") != "energy"
    assert chat_topic("Hantar laporan saya kepada Sarawak Energy sekarang.") != "energy"
    assert chat_topic("How much energy does my fan use?") == "energy"


def test_an_over_long_message_says_it_is_too_long():
    app = PreviewApp()
    status, body = app.handle("/chat", {"case_token": "x" * 43, "request_id": str(uuid4()), "language": "en",
                                         "message": "Why do my lights go off? " + "x" * 2500})
    assert status == 400
    assert body["message_keys"] == ["text_too_long"]


def test_new_messages_exist_in_english_and_malay():
    for key in ("service_busy", "text_too_long", "chat_ai_notice", "explain_low_sun_reported"):
        assert CATALOGS["en"][key] and CATALOGS["ms"][key] != CATALOGS["en"][key]
    assert "AI" in CATALOGS["en"]["report_limits"] and "AI" in CATALOGS["ms"]["report_limits"]


def test_prompt_rules_from_the_test():
    assert "never suggest controlling the weather or the sun" in CHAT_TONE
    assert "Salin laporan" in CHAT_WORDS_MS
    assert "whole_longhouse" in ASSESSMENT_INSTRUCTIONS and "heavy use" in ASSESSMENT_INSTRUCTIONS
