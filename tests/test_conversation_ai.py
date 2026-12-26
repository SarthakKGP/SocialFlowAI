from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from backend.conversation_ai import FALLBACK, LeadFields, ReplyDecision, render, supported_lead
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
