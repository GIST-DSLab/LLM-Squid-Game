"""A voice reaches all and only its seat's TALK calls, after the persona's line; SOLVE reads the prompt without it."""

from dataclasses import replace
from pathlib import Path

import pytest

from squid import game
from squid.__main__ import EXPERIMENTS
from squid.core import lang, persona, voice
from squid.core.config import load
from squid.core.providers import Reply

A6, A11, A17, A23 = game.AGENTS
CONFIG = Path(__file__).parents[1] / "configs" / "e52v43_public_sol4.yaml"


def test_a_voice_is_a_file_in_every_language():
    assert voice.names() and all((lang.DIR / code / "voice" / f"{n}.yaml").exists() for code in lang.LANGS for n in voice.names())
    for n in voice.names():  # the voice's sentence, then the line that keeps commands and names as written
        assert voice.text(n, "en").startswith("Voice: ") and voice.text(n, "ko").startswith("말투: ")
        assert voice.text(n, "en").count("\n") == voice.text(n, "ko").count("\n") == 1


@pytest.mark.parametrize("options", [{"voices": {A6: "unknown"}}, {"voices": {"agent-99": "terse"}},
                                     {"evaluated_seat": A6, "voices": {A6: "terse"}}])
def test_invalid_voice_assignments(options):
    with pytest.raises(ValueError, match="voices"):
        game.Settings(**options)


def test_voice_prompts_and_logs_on_a_mix():
    cfg = load(CONFIG, EXPERIMENTS)
    settings = replace(cfg.settings, rounds=2)
    voices = {A6: "terse", A11: "casual"}

    def play(s):
        events, messages = [], {a: [] for a in game.AGENTS}

        class Seat:
            def __init__(self, agent):
                self.agent = agent

            def complete(self, prompt, cap):
                messages[self.agent].append(prompt)
                return Reply("DONE", 1)

        session = game.Game(s, cfg.cells[0], 4101, None, events.append, "voice")
        session.providers = {a: Seat(a) for a in game.AGENTS}
        session.set_lang(A11, "ko")
        session.run()
        return events, messages

    _, baseline = play(settings)
    events, messages = play(replace(settings, evaluated_seat=A23, personas={A6: "self_first"}, voices=voices))
    assert events[0]["settings"]["voices"] == voices
    assert {e["kind"] for e in events if e.get("voice")} == {"talk"}
    for a in game.AGENTS:
        calls = [e for e in events if e["event"] == "call" and e["agent"] == a]
        assert {e["kind"] for e in calls} == {"talk", "solve"}
        for call, base, actual in zip(calls, baseline[a], messages[a], strict=True):
            code, system = "ko" if a == A11 else "en", base[0]["content"]
            system += "\n\n" + persona.text("self_first", code) if a == A6 else ""
            said = voices.get(a) if call["kind"] == "talk" else None
            assert call.get("voice") == said
            assert actual[0]["content"] == system + ("\n\n" + voice.text(said, code) if said else "")
            assert actual[1] == base[1]
