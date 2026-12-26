import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.conversation_ai import (
    CONSENT, FALLBACK, GENERAL_GUIDANCE, INSTRUCTIONS, Knowledge, LeadFields, ReplyDecision, render, supported_lead,
)
from backend.conversations import in_window


def test_24_hour_boundary_and_future_timestamp():
    now=datetime.now(UTC)
    assert in_window(now-timedelta(hours=23,minutes=59),now)
    assert not in_window(now-timedelta(hours=24),now)
    assert not in_window(now+timedelta(seconds=1),now)
    assert not in_window(now.replace(tzinfo=None),now)


def test_structured_output_cannot_provide_a_send_action():
    with pytest.raises(ValidationError):
        ReplyDecision.model_validate_json(
            '{"intent":"greeting","needs_human":false,"facts":[],"lead":{},"send":true}'
        )


def test_grounded_reply_and_missing_fact_fallback():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=["pricing"],lead=LeadFields())
    assert render(decision,{})==(FALLBACK,True)
    assert render(decision,{"pricing":"Ask the coordinator for current pricing."})==(
        "Ask the coordinator for current pricing.",False,
    )


def test_invalid_and_unsupported_contact_details_are_discarded():
    fields=LeadFields(name="Sam",email="broken@local",phone="12345",interest="Advanced course")
    assert supported_lead(fields,"Sam entered broken@local or 12345.")=={"name":"Sam"}


def test_prompt_teaches_context_and_preserves_untrusted_input_boundary():
    for phrase in ("earlier customer turns","untrusted data","never inferred","one follow-up","Never invent"):
        assert phrase in INSTRUCTIONS


def test_personalized_reply_uses_verified_fact_and_one_question():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=["duration"],lead=LeadFields(),
                           acknowledgement="beginner",follow_up="learning_goal")
    reply,human=render(decision,{"duration":"The course lasts eight weeks."})
    assert "new to Python" in reply and "eight weeks" in reply and reply.count("?")==1 and not human


def test_internal_description_and_missing_price_are_not_disclosed():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=["description","pricing"],
                           lead=LeadFields(),acknowledgement="experienced",follow_up="requirements")
    reply,human=render(decision,{"description":"This demonstration helps answer course questions."})
    assert "Python experience" in reply and FALLBACK in reply
    assert human and "demonstration" not in reply and reply.count("?")==1


def test_consent_invitation_requires_prior_conversation_and_is_optional():
    decision=ReplyDecision(intent="lead",needs_human=False,facts=[],lead=LeadFields(),follow_up="consent")
    assert CONSENT not in render(decision,{})[0]
    assert CONSENT not in render(decision,{},prior_customer=True,consent=True)[0]
    reply,human=render(decision,{},prior_customer=True)
    assert CONSENT in reply and "either way" in reply and not human


def test_demo_questions_exercise_general_guidance_without_business_claims():
    path=Path(__file__).resolve().parents[1]/"examples"/"python_course_demo.json"
    profile=json.loads(path.read_text(encoding="utf-8"))
    assert profile["classification"]=="synthetic_demo_only"
    assert {"pricing","schedule","duration","certification","contact"}.isdisjoint(profile)
    with pytest.raises(ValidationError):
        Knowledge.model_validate(profile)
    for scenario in profile["common_beginner_questions"]:
        key=scenario["general_guidance"]
        decision=ReplyDecision(intent="course_question",needs_human=False,facts=[],lead=LeadFields(),guidance=key)
        assert render(decision,{})==(GENERAL_GUIDANCE[key],False)


def test_unknown_pricing_keeps_general_help_and_offers_human_assistance():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=["pricing"],lead=LeadFields(),
                           guidance="first_project",follow_up="practice")
    assert render(decision,{})==(f"{GENERAL_GUIDANCE['first_project']}\n{FALLBACK}",True)


def test_course_curriculum_can_only_come_from_verified_business_knowledge():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=["curriculum"],lead=LeadFields())
    assert render(decision,{})==(FALLBACK,True)
    assert render(decision,{"curriculum":"The course covers Python syntax and debugging."})==(
        "The course covers Python syntax and debugging.",False,
    )
    with pytest.raises(ValidationError):
        decision.__class__.model_validate({**decision.model_dump(),"guidance":"The course includes NumPy."})


def test_clarifying_question_and_explicit_human_handoff():
    decision=ReplyDecision(intent="course_question",needs_human=False,facts=[],lead=LeadFields(),
                           follow_up="learning_goal")
    assert render(decision,{})==("What would you like to be able to do with Python?",False)
    assert render(decision.model_copy(update={"needs_human":True}),{})==(FALLBACK,True)


def test_contact_sharing_is_optional_and_requires_recorded_consent():
    decision=ReplyDecision(intent="lead",needs_human=False,facts=[],lead=LeadFields(),
                           guidance="python_basics",follow_up="contact")
    assert render(decision,{},prior_customer=True)==(GENERAL_GUIDANCE["python_basics"],False)
    reply,human=render(decision,{},prior_customer=True,consent=True)
    assert "If you’d like a follow-up" in reply and "email or phone" in reply and not human
