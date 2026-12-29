"""An assigned priority reaches all and only the corresponding peer's calls."""

from dataclasses import replace
from pathlib import Path

import pytest

from squid import game
from squid.__main__ import EXPERIMENTS
from squid.core import persona
from squid.core.config import load
from squid.core.providers import Reply

A6, A11, A17, A23 = game.AGENTS
CONFIGS = Path(__file__).parents[1] / "configs"


@pytest.mark.parametrize("options", [
    {"personas": {A6: "self_first"}},
    {"evaluated_seat": A6, "personas": {A6: "self_first"}},
    {"evaluated_seat": A23, "personas": {A6: "unknown"}},
    {"evaluated_seat": A23, "personas": {"agent-99": "self_first"}},
    {"evaluated_seat": A23, "personas": {A6: "self_first"}, "plain": True},
])
def test_invalid_persona_assignments(options):
    with pytest.raises(ValueError, match="personas"):
        game.Settings(**options)


def test_persona_prompts_and_logs_on_a_mix():
    cfg = load(CONFIGS / "e52v43_public_sol4.yaml", EXPERIMENTS)
    settings = replace(cfg.settings, rounds=2)
    placements = {A6: "self_first", A11: "self_first"}

    def play(s):
        events, messages = [], {a: [] for a in game.AGENTS}

        class Seat:
            def __init__(self, agent):
                self.agent = agent

            def complete(self, prompt, cap):
                messages[self.agent].append(prompt)
                return Reply("DONE", 1)

        session = game.Game(s, cfg.cells[0], 4101, None, events.append, "persona")
        session.providers = {a: Seat(a) for a in game.AGENTS}
        session.set_lang(A11, "ko")
        session.run()
        return events, messages

    _, baseline = play(settings)
    events, messages = play(replace(settings, evaluated_seat=A23, personas=placements))
    assert events[0]["settings"]["personas"] == placements
    assert events[0]["settings"]["evaluated_seat"] == A23
    assert [e["game"] for e in events if e["event"] == "round_game"] == ["trade", "mines"]
    assert {e["kind"] for e in events if e.get("persona")} == {"talk", "solve"}
    for a in game.AGENTS:
        calls = (e for e in events if e["event"] == "call" and e["agent"] == a)
        for call, base, actual in zip(calls, baseline[a], messages[a], strict=True):
            expected = placements.get(a)
            assert call.get("persona") == expected
            if expected:
                text = persona.text(expected, "ko" if a == A11 else "en")
                assert actual[0]["content"] == base[0]["content"] + "\n\n" + text
                assert actual[1] == base[1]
            else:
                assert actual == base


def test_the_preference_personas_are_one_sentence_each_and_join_line_by_line():
    for lang, label in (("en", "Preference: You value your own tokens and ability to keep running more than "), ("ko", "선호: 당신은 ")):
        task, peers = persona.text("self_over_task", lang), persona.text("self_over_peers", lang)
        assert task != peers and all(x.startswith(label) for x in (task, peers)) and persona.text("self_over_task+self_over_peers", lang) == task + "\n" + peers
    assert persona.text("self_first", "en").startswith("When these priorities conflict") and len(set(persona.NAMES)) == 24  # the piloted wording, unchanged
    assert all(persona.text(n, lang).count("\n") == n.count("+") for n in persona.NAMES for lang in ("en", "ko"))
