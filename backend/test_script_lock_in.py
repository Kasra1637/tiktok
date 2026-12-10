"""The plan's lock-in block (Kasra's order, Dec 9 2026).

Kasra's order, from the hook research he worked through that
night: the seconds after a hook are where a viewer decides to
stay, and a video that drifts to a new topic — or asserts
without ever proving anything — loses them there. So the first
sentences after the hook (the lock-in block: two to four in
Create's longer stories, one to two in a short script) must
(1) confirm the hook's promise on the hook's own topic, the
speaker staying inside her moment, and (2) land PROOF early:
one concrete, real detail drawn only from the app's recorded
profile facts — never an invented number, result, user count
or testimonial. Then the script flows into the demo exactly as
it always has.

The gate is the answer gate's shape pointed at the opening:
`_judge_script_lock_in` reads only the block's sentences
against the recorded facts, and `_enforce_plan_script_lock_in`
(wired into generate_creative_plan after the answer gate)
corrects a convicted script in a bounded script-only loop with
the hook frozen. Exhaustion ships the settled plan — a weak
opening is not an unshippable plan — and a silent judge, or a
profile with no recorded facts to ground proof in, never
refuses a draft.
"""

import asyncio


def _run(coro):
    return asyncio.run(coro)


HOOK = "I'm racing for my words after masking before they fade."
# The locking shape, sized to the 15-second plan band the
# generation enforces (140–155 characters, the answer gate's
# precedent for rated shapes): the opening takes up the hook's
# race for its words, and its second sentence — inside the
# lock-in block, the script's first two sentences — carries a
# detail the profile below records: the app names the exact
# feeling in her own words.
LOCKING = (
    "Out loud, my words stop fading. "
    "I speak, and it names the exact feeling in my words. "
    "My chest loosens a little. "
    "I still wonder what it carries."
)
# The drifting shape (plan v11's, from the answer gate's own
# tests): a standing action and a new body signal, the hook's
# race never engaged, and no recorded detail anywhere in it.
DRIFTING = (
    "I speak out loud right then and my chest feels tight. "
    "Hearing my voice back eases me a little straight away. "
    "I still wonder what this heaviness is called."
)

PROFILE = {
    "brand_name": "Vocolens",
    "app_category": "voice journaling",
    "brand_description": "A private voice journal that names feelings.",
    "core_features": [
        "voice journaling that names the exact feeling in your words",
    ],
    "problems_solved": ["feelings go unnamed in the moment"],
    "primary_use_cases": ["naming a feeling out loud"],
    "outcome_statements": [{
        "outcome": "the feeling gets its exact name",
        "from_feature": (
            "voice journaling that names the exact feeling in "
            "your words"),
    }],
}

FACTS = {
    "app_name": "Vocolens",
    "category": "voice journaling",
    "problems": ["feelings go unnamed in the moment"],
    "features": [
        "voice journaling that names the exact feeling in your words",
    ],
    "outcome_statements": [{
        "outcome": "the feeling gets its exact name",
        "from_feature": (
            "voice journaling that names the exact feeling in "
            "your words"),
    }],
}

TOPIC_CHARGE = (
    "the block leaves the hook's race for its words for a new topic"
)
PROOF_CHARGE = (
    "no sentence in the block carries a detail the facts record"
)
INVENTED_CHARGE = (
    "the block's only concrete detail is one the facts do not record"
)


def _plan(script):
    return {
        "hook_line": HOOK,
        "script": script,
        "beat_timeline": [
            {"start": 0, "end": 3, "label": "hook", "text": HOOK},
            {"start": 3, "end": 15, "label": "middle", "text": script},
        ],
        "visual_direction": "A person reflecting at their desk.",
        "demo_brief": "Record the emotion suggestions.",
        "voice_direction": "Conversational.",
        "sound_direction": "Voice only.",
        "claims_used": [],
    }


def _plan_fake(monkeypatch, draft_script, lock_in_verdicts,
               corrections=()):
    """A context-dispatching _chat_json fake for the plan chain.

    `lock_in_verdicts` is the queue for the lock-in check; once
    it runs out its judge stands the script. Every earlier gate
    is answered so the draft reaches the lock-in gate settled:
    the shift and answer judges stand it, the hook candidates
    are empty, and any other judge context gets a reply it
    cannot use, which its judge reads as silence.
    """
    import ai_service

    calls = []
    verdicts = list(lock_in_verdicts)
    fixes = list(corrections)

    async def fake(system_message, prompt, context, **kwargs):
        calls.append((context, prompt))
        if context == "Script lock-in check":
            if verdicts:
                return verdicts.pop(0)
            return {"stands": True, "charge": ""}
        if context == "Creative plan lock-in correction":
            return _plan(fixes.pop(0) if fixes else LOCKING)
        if context in ("Script answer check", "Script shift check"):
            return {"stands": True, "charge": ""}
        if context == "Creative plan hook candidates":
            return {"hooks": []}
        return _plan(draft_script)

    monkeypatch.setattr(ai_service, "_chat_json", fake)
    return calls


def _contexts(calls):
    return [context for context, _prompt in calls]


class TestLockInBlockSentences:
    def test_a_two_sentence_script_is_all_block(self):
        import ai_service
        script = "Out loud, my words stop fading. I speak, and it names it."
        assert ai_service._lock_in_block_sentences(script) == (
            ai_service._split_sentences(script))

    def test_a_three_sentence_scripts_block_is_its_first_sentence(self):
        import ai_service
        assert ai_service._lock_in_block_sentences(DRIFTING) == [
            "I speak out loud right then and my chest feels tight."]

    def test_the_block_never_reaches_the_last_two_sentences(self):
        import ai_service
        script = "One here. Two here. Three here. Four here. Five here."
        assert ai_service._lock_in_block_sentences(script) == [
            "One here.", "Two here.", "Three here."]

    def test_the_block_caps_at_four_sentences(self):
        import ai_service
        script = (
            "One here. Two here. Three here. Four here. "
            "Five here. Six here. Seven here.")
        assert len(ai_service._lock_in_block_sentences(script)) == 4


class TestLockInJudge:
    def _judge(self, monkeypatch, reply):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            assert context == "Script lock-in check"
            return reply

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        return _run(ai_service._judge_script_lock_in(HOOK, LOCKING, FACTS))

    def test_a_standing_verdict_parses(self, monkeypatch):
        assert self._judge(monkeypatch, {"stands": True, "charge": ""}) == (
            True, "")

    def test_a_topic_switch_is_convicted_with_its_charge(self, monkeypatch):
        stands, charge = self._judge(
            monkeypatch, {"stands": False, "charge": TOPIC_CHARGE})
        assert stands is False
        assert "new topic" in charge

    def test_a_proof_free_block_is_convicted(self, monkeypatch):
        stands, charge = self._judge(
            monkeypatch, {"stands": False, "charge": PROOF_CHARGE})
        assert stands is False
        assert "no sentence in the block" in charge

    def test_an_invented_detail_is_convicted(self, monkeypatch):
        stands, charge = self._judge(
            monkeypatch, {"stands": False, "charge": INVENTED_CHARGE})
        assert stands is False
        assert "do not record" in charge

    def test_the_judge_reads_only_the_block_against_the_facts(
            self, monkeypatch):
        import ai_service
        prompts = []

        async def fake(system_message, prompt, context, **kwargs):
            prompts.append(prompt)
            return {"stands": True, "charge": ""}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        script = (
            "Out loud, my words stop fading before I can hold them. "
            "I speak, and it names the exact feeling in my own words. "
            "Hearing it named, my chest loosens a little. "
            "The ending sentence is not the block's business. "
            "I still wonder what else it has been carrying.")
        _run(ai_service._judge_script_lock_in(HOOK, script, FACTS))
        (prompt,) = prompts
        # The recorded facts are the ground, stated in the prompt.
        assert "names the exact feeling in your words" in prompt
        # The block's own sentences are judged...
        assert "it names the exact feeling in my own words" in prompt
        # ...and the ending's sentences are not before the judge.
        assert "not the block's business" not in prompt
        assert "what else it has been carrying" not in prompt

    def test_a_failed_judge_call_leaves_the_script_standing(
            self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise RuntimeError("provider down")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_lock_in(
            HOOK, DRIFTING, FACTS)) is None

    def test_an_unusable_reply_leaves_the_script_standing(
            self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            return {"verdicts": []}

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_lock_in(
            HOOK, DRIFTING, FACTS)) is None

    def test_no_recorded_facts_means_no_judgment(self, monkeypatch):
        import ai_service

        async def fake(system_message, prompt, context, **kwargs):
            raise AssertionError("no call should be made")

        monkeypatch.setattr(ai_service, "_chat_json", fake)
        assert _run(ai_service._judge_script_lock_in(HOOK, DRIFTING, {})) is None
        assert _run(ai_service._judge_script_lock_in(HOOK, "", FACTS)) is None


class TestPlanLockInGate:
    def _generate(self, monkeypatch, draft, verdicts, corrections=()):
        import ai_service
        calls = _plan_fake(monkeypatch, draft, verdicts, corrections)
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        return result, calls

    def test_a_convicted_script_is_rewritten_into_a_locking_one(
            self, monkeypatch):
        result, calls = self._generate(
            monkeypatch, DRIFTING,
            [{"stands": False, "charge": PROOF_CHARGE},
             {"stands": True, "charge": ""}],
            corrections=[LOCKING])
        assert result["script"] == LOCKING
        assert result["hook_line"] == HOOK
        assert "Creative plan lock-in correction" in _contexts(calls)
        correction_prompt = next(
            prompt for context, prompt in calls
            if context == "Creative plan lock-in correction")
        # The charge is named, and the recorded facts ride the
        # correction as the only ground proof may come from.
        assert PROOF_CHARGE in correction_prompt
        assert "names the exact feeling in your words" in correction_prompt
        assert "Never invent" in correction_prompt

    def test_a_locking_script_passes_untouched(self, monkeypatch):
        result, calls = self._generate(
            monkeypatch, LOCKING, [{"stands": True, "charge": ""}])
        assert result["script"] == LOCKING
        assert "Creative plan lock-in correction" not in _contexts(calls)

    def test_a_silent_judge_leaves_the_plan_standing(self, monkeypatch):
        import ai_service

        async def failing(system_message, prompt, context, **kwargs):
            if context == "Script lock-in check":
                raise RuntimeError("provider down")
            if context in ("Script answer check", "Script shift check"):
                return {"stands": True, "charge": ""}
            if context == "Creative plan hook candidates":
                return {"hooks": []}
            return _plan(DRIFTING)

        monkeypatch.setattr(ai_service, "_chat_json", failing)
        result = _run(ai_service.generate_creative_plan(
            profile=PROFILE, template={"hook_seconds": 3},
            duration_seconds=15,
        ))
        assert result["script"] == DRIFTING
        assert result["hook_line"] == HOOK

    def test_exhaustion_ships_the_settled_script(self, monkeypatch):
        result, calls = self._generate(
            monkeypatch, DRIFTING,
            [{"stands": False, "charge": PROOF_CHARGE}] * 8,
            corrections=[DRIFTING, DRIFTING, DRIFTING])
        assert result["script"] == DRIFTING
        assert result["hook_line"] == HOOK
        # Two corrections since Kasra's Dec 9 2026 call-budget
        # order (three before it); exhaustion still ships.
        assert _contexts(calls).count(
            "Creative plan lock-in correction") == 2


class TestLockInInstruction:
    def test_the_shared_block_carries_the_lock_in_rule(self):
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "THE LOCK-IN BLOCK" in block
        assert "PROOF, EARLY" in block
        assert "never invent" in block.lower()

    def test_the_hook_line_carries_her_next_step_now(self):
        """The Dec 6 withholding law, repealed by Kasra himself
        on Dec 9 2026: the hook may state her own next step —
        her act, in her words — while the app and any outcome
        stay unhinted."""
        import ai_service
        block = ai_service._spoken_line_rules_block()
        assert "BEFORE THE APP, AND HER NEXT STEP" in block
        assert "I'll name it in ten seconds" in block
