"""CitePilot engine tests. Author: Aryanmouli Cherupalli."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "desktop"))

from agent import CitePilot, html_to_text, speak  # noqa: E402


def make_agent(tmp_path, key=""):
    return CitePilot(store_path=tmp_path / "state.json", gemini_key=key)


def loaded(tmp_path):
    agent = make_agent(tmp_path)
    agent.handle("sample sources")
    return agent


def test_sample_sources_load_three(tmp_path):
    agent = loaded(tmp_path)
    assert len(agent.state["sources"]) == 3
    assert agent.state["sources"][0]["id"] == "S1"


def test_add_source_pasted_text_persists(tmp_path):
    agent = make_agent(tmp_path)
    result = agent.handle(
        "add source Ocean Notes: Ocean temperatures rose by 1.2 degrees over "
        "forty years of satellite records. Coral bleaching events doubled "
        "in frequency during the same period."
    )
    assert result["verified"] is True
    again = make_agent(tmp_path)
    assert len(again.state["sources"]) == 1
    assert again.state["sources"][0]["title"] == "Ocean Notes"


def test_add_source_too_short_rejected(tmp_path):
    agent = make_agent(tmp_path)
    result = agent.handle("add source Tiny: too short")
    assert result["verified"] is False
    assert agent.state["sources"] == []


def test_add_file_source(tmp_path):
    note = tmp_path / "note.md"
    note.write_text(
        "Wind turbines generated 10 percent of national electricity in 2024. "
        "Offshore wind capacity grew faster than onshore capacity that year.",
        encoding="utf-8",
    )
    agent = make_agent(tmp_path)
    result = agent.handle("add file %s" % note)
    assert result["verified"] is True
    assert agent.state["sources"][0]["title"] == "note"


def test_add_missing_file_fails_plainly(tmp_path):
    agent = make_agent(tmp_path)
    result = agent.handle("add file /no/such/file.txt")
    assert result["verified"] is False
    assert "could not read" in result["reply"]


def test_html_to_text_strips_scripts():
    title, text = html_to_text(
        "<html><head><title>Solar News</title><script>evil()</script></head>"
        "<body><p>Solar costs fell again this year for homeowners.</p></body></html>"
    )
    assert title == "Solar News"
    assert "evil" not in text
    assert "Solar costs fell" in text


def test_ask_answers_with_citations(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("ask what does solar cost per watt?")["reply"]
    assert "[S1]" in reply
    assert "per watt" in reply


def test_ask_every_claim_line_is_cited(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("ask how did battery storage prices change?")["reply"]
    claim_lines = [l for l in reply.splitlines() if l.startswith("- ")]
    assert claim_lines
    assert all("[S" in line for line in claim_lines)


def test_ask_no_source_honesty(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("ask what is the best recipe for banana bread?")["reply"]
    assert "will not invent" in reply


def test_ask_with_no_sources_at_all(tmp_path):
    agent = make_agent(tmp_path)
    reply = agent.handle("ask anything at all")["reply"]
    assert "no sources yet" in reply


def test_summarize_one_source_cited(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("summarize S1")["reply"]
    assert "Summary of [S1]" in reply
    assert reply.count("[S1]") >= 2


def test_brief_covers_all_sources(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("brief")["reply"]
    for sid in ("[S1]", "[S2]", "[S3]"):
        assert sid in reply


def test_key_claims_extracts_numbers(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("claims S1")["reply"]
    assert "$2.80" in reply


def test_compare_shared_and_conflicts(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("compare S1 and S2")["reply"]
    assert "Shared topics" in reply
    assert "solar" in reply.lower()
    assert "Possible numeric conflicts" in reply


def test_credibility_checklist_not_verdict(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("credibility S1")["reply"]
    assert "not a truth verdict" in reply
    assert "names an author: yes" in reply
    assert "links to further evidence: yes" in reply


def test_follow_up_questions_find_gaps(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("follow up questions")["reply"]
    assert "Only [S" in reply


def test_followup_save_list_close(tmp_path):
    agent = make_agent(tmp_path)
    agent.handle("remember question What is the 2026 solar cost?")
    assert "2026 solar cost" in agent.handle("list follow ups")["reply"]
    agent.handle("close follow up 1")
    assert "No open follow ups" in agent.handle("list follow ups")["reply"]


def test_preferences_save_view_clear(tmp_path):
    agent = make_agent(tmp_path)
    agent.handle("set preference brief length short")
    assert "brief length: short" in agent.handle("what do you remember")["reply"]
    agent.handle("clear memory")
    assert "No saved preferences" in agent.handle("what do you remember")["reply"]


def test_brief_length_preference_changes_brief(tmp_path):
    agent = loaded(tmp_path)
    long_reply = agent.handle("brief")["reply"]
    agent.handle("set preference brief length short")
    short_reply = agent.handle("brief")["reply"]
    assert len(short_reply) < len(long_reply)


def test_briefing_counts_and_claims(tmp_path):
    agent = loaded(tmp_path)
    agent.handle("remember question Check 2026 battery prices")
    reply = agent.handle("briefing")["reply"]
    assert "Sources in your library: 3" in reply
    assert "Open follow ups: 1" in reply
    assert "[S1]" in reply


def test_offline_demo_mode_labelled(tmp_path):
    agent = make_agent(tmp_path, key="")
    assert "offline demo" in agent.mode
    reply = agent.handle("tell me a story about dragons")["reply"]
    assert "Offline demo mode" in reply


def test_fake_key_falls_back_honestly(tmp_path):
    agent = loaded(tmp_path)
    agent.gemini_key = "fake-key-for-test"
    answer, note = agent.gemini_answer("synthesise something general")
    assert answer is None
    assert "could not be used" in note
    # And through the command loop it never crashes.
    result = agent.handle("what is the meaning of research quality overall?")
    assert result["reply"]


def test_plan_line_present(tmp_path):
    agent = loaded(tmp_path)
    result = agent.handle("ask what does solar cost per watt?")
    assert result["plan"].startswith("Plan:")


def test_list_sources(tmp_path):
    agent = loaded(tmp_path)
    reply = agent.handle("list sources")["reply"]
    assert "[S3] Grid Storage Brief" in reply


def test_speak_reports_honestly():
    outcome = speak("hello")
    assert outcome  # either speaking or an honest unavailable note
    assert "hello" in outcome or "Speaking" in outcome


def test_help_lists_commands(tmp_path):
    agent = make_agent(tmp_path)
    reply = agent.handle("help")["reply"]
    assert "add source" in reply
    assert "credibility" in reply
