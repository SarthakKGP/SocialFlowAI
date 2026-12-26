from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from backend.conversation_ai import CONSENT, FALLBACK, INSTRUCTIONS, LeadFields, ReplyDecision, render, supported_lead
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
