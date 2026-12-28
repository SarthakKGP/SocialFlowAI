"""Deterministic lead priorities based on consent and recorded conversation evidence."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from backend.config import env_reader
from backend.operator_api import _query, operator

router=APIRouter(prefix="/api/growth")
DEFAULT_WEIGHTS={"intent":30,"product":15,"pricing":15,"engagement":15,"contact":15,"consent":10}


def weights():
    try:
        overrides=json.loads(env_reader()("LEAD_SCORE_WEIGHTS_JSON","{}"))
        if not isinstance(overrides,dict) or any(k not in DEFAULT_WEIGHTS or type(v) is not int or not 0<=v<=100
                                                 for k,v in overrides.items()):
            raise ValueError
        return {**DEFAULT_WEIGHTS,**overrides}
    except ValueError:
        raise HTTPException(503,"Lead scoring weights are invalid") from None


LEADS_SQL=r"""
WITH settings AS (SELECT %s::text account,%s::jsonb weights),
evidence AS (
 SELECT l.*,c.consent_event_id,c.consent_event_id IS NOT NULL AS consent,
    l.email IS NOT NULL OR l.phone IS NOT NULL AS contact,
    bool_or(e.body ~* '\m(i (want|would like) to (enroll|enrol|join|sign up|buy|purchase)|how (can|do) i (enroll|enrol|join|sign up|buy))\M'
            AND e.body !~* '\m(not|never|don''t|do not)\M') IS TRUE AS intent,
    bool_or(position('?' in e.body)>0 AND e.body ~* '\m(course|product|program|curriculum|lessons|features|training)\M') IS TRUE AS product,
    bool_or(e.body ~* '\m(how much|what (is|are) the (price|fee|cost)|pricing|tuition)\M' AND position('?' in e.body)>0) IS TRUE AS pricing,
    count(DISTINCT m.event_id) FILTER (WHERE length(btrim(e.body))>=12 AND m.event_id IS DISTINCT FROM c.consent_event_id)>=2 AS engagement
 FROM conversation_leads l JOIN conversations c ON c.id=l.conversation_id
 JOIN settings s ON s.account=c.account_id
 LEFT JOIN messages m ON m.conversation_id=c.id
 LEFT JOIN webhook_events e ON e.id=m.event_id AND e.account_id=c.account_id AND e.actor_id=c.contact_id
 WHERE c.consent_event_id IS NOT NULL
 GROUP BY l.conversation_id,c.consent_event_id
), scored AS (
 SELECT e.*,greatest(0,least(100,coalesce(sum((s.weights->>f.key)::integer) FILTER (WHERE f.present),0))) AS score,
        coalesce(jsonb_object_agg(f.key,(s.weights->>f.key)::integer) FILTER (WHERE f.present),'{}') AS factors
 FROM evidence e CROSS JOIN settings s
 CROSS JOIN LATERAL (VALUES ('intent',e.intent),('product',e.product),('pricing',e.pricing),
                            ('engagement',e.engagement),('contact',e.contact),('consent',e.consent)) f(key,present)
 GROUP BY e.conversation_id,e.name,e.email,e.phone,e.interest,e.experience,e.requirements,e.status,
          e.created_at,e.updated_at,e.consent_event_id,e.consent,e.contact,e.intent,e.product,e.pricing,e.engagement
), ranked AS (
 SELECT *, CASE WHEN score>=70 THEN 'hot' WHEN score>=40 THEN 'warm' ELSE 'cold' END AS band FROM scored
)
SELECT conversation_id,name,email,phone,interest,experience,requirements,status,updated_at,score,band,factors
FROM ranked WHERE (%s::text IS NULL OR status=%s) AND (%s::text IS NULL OR band=%s)
AND (%s::bigint IS NULL OR conversation_id=%s)
AND strpos(lower(concat_ws(' ',name,email,phone,interest,experience,requirements)),lower(%s))>0
ORDER BY CASE WHEN %s='score' THEN score END DESC,updated_at DESC,conversation_id DESC LIMIT %s OFFSET %s
"""


@router.get("/leads")
def leads(status:Literal["new","qualified","closed"]|None=None,band:Literal["cold","warm","hot"]|None=None,
          sort:Literal["recent","score"]="recent",q:str=Query(default="",max_length=100),
          limit:int=Query(default=25,ge=1,le=100),offset:int=Query(default=0,ge=0),id:int|None=None,auth=Depends(operator)):
    return _query(auth,LEADS_SQL,(json.dumps(weights()),status,status,band,band,id,id,q.strip(),sort,limit,offset))


class StatusChange(BaseModel):
    model_config=ConfigDict(extra="forbid")
    status:Literal["new","qualified","closed"]


@router.patch("/leads/{conversation_id}/status")
def update_status(conversation_id:int,change:StatusChange,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        previous=db.execute("""SELECT l.status FROM conversation_leads l JOIN conversations c ON c.id=l.conversation_id
            WHERE c.account_id=%s AND c.id=%s AND c.consent_event_id IS NOT NULL FOR UPDATE OF c,l""",
                            (account,conversation_id)).fetchone()
        if not previous:
            raise HTTPException(404,"Lead not found")
        if previous["status"]!=change.status:
            db.execute("UPDATE conversation_leads SET status=%s,updated_at=now() WHERE conversation_id=%s",
                       (change.status,conversation_id))
            db.execute("""INSERT INTO lead_status_audit(conversation_id,previous_status,new_status,actor)
                VALUES (%s,%s,%s,'dashboard_operator')""",(conversation_id,previous["status"],change.status))
    return {"status":change.status}
