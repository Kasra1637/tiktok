"""The plan's Shot Timeline must describe the plan's own lines
(Kasra's live catch, Dec 5 2026).

The timeline's beat texts were the model's free text: a plan whose
hook line was "Numb after dinner, I'm chasing my words before they
fade." carried a hook beat describing "hearing numb words reflected
back as a clear emotion name" — a hook that was never written — and
its middle beat claimed the piece was "ending mid-sentence … mouth
still moving" while the strategy copy on the same page says the
middle ends on the payoff words with one short physical beat.

The fix is at the source, in generate_creative_plan: each beat's
stored text is bound to the plan's final lines — what is said is the
hook line / the script, word for word — and the middle carries the
one canonical ending sentence for the plan's camera setup, the
same ending the strategy copy states. Any plan, every time.
"""

import asyncio

from test_plan_create_picks import PROFILE, HOOK, SCRIPT, _plan_fake


def _run(coro):
    return asyncio.run(coro)


def _draft_with_stale_beats():
    """A draft whose beat texts describe a different hook and an
    ending the plan never had — Kasra's live example's shape."""
    return {
        "hook_line": HOOK,
        "script": SCRIPT,
        "beat_timeline": [
            {
                "start": 0, "end": 3, "label": "hook",
                "text": (
                    "She talks about hearing numb words reflected back "
                    "as a clear emotion name"
                ),
            },
            {
                "start": 3, "end": 15, "label": "middle",
                "text": (
                    "She speaks her entry aloud at the kitchen table, "
                    "ending mid-sentence, her mouth still moving"
                ),
            },
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def _generate(monkeypatch, camera_setup):
    import ai_service

    _plan_fake(monkeypatch, _draft_with_stale_beats())
    return _run(ai_service.generate_creative_plan(
        profile=PROFILE,
        template={"hook_seconds": 3},
        duration_seconds=15,
        camera_setup=camera_setup,
    ))


class TestBeatBinding:
    def test_the_hook_beat_carries_the_actual_hook_line(self, monkeypatch):
        result = _generate(monkeypatch, "handheld")
        hook_beat = result["beat_timeline"][0]
        assert hook_beat["label"] == "hook"
        assert f'What is said: "{HOOK}"' in hook_beat["text"]

    def test_the_hook_beat_never_describes_another_hook(self, monkeypatch):
        result = _generate(monkeypatch, "handheld")
        hook_beat = result["beat_timeline"][0]
        assert "reflected back as a clear emotion name" not in hook_beat["text"]

    def test_the_middle_beat_carries_the_actual_script(self, monkeypatch):
        result = _generate(monkeypatch, "handheld")
        middle = result["beat_timeline"][1]
        assert middle["label"] == "middle"
        assert f'What is said: "{SCRIPT}"' in middle["text"]

    def test_the_middle_ends_on_the_one_canonical_ending(self, monkeypatch):
        result = _generate(monkeypatch, "handheld")
        middle = result["beat_timeline"][1]
        assert middle["text"].endswith(
            "It ends on the payoff words — one short physical beat closes it."
        )
        assert "mid-sentence" not in middle["text"]
        assert "mouth still moving" not in middle["text"]

    def test_a_fixed_camera_middle_ends_on_the_phone_beat(self, monkeypatch):
        result = _generate(monkeypatch, "fixed")
        middle = result["beat_timeline"][1]
        assert middle["text"].endswith(
            "It ends at the moment you'd reach for your phone — "
            "your own demo takes over there."
        )
        assert "mouth still moving" not in middle["text"]
