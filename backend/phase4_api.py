"""Browser routes mounted exclusively by the loopback dashboard."""

import base64
import binascii
import hashlib
from datetime import datetime,timedelta

import httpx
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict,Field
from typing import Literal

from backend.config import ConfigError,MetaSettings,env_reader
from backend.events import numeric_id
from backend.manual_delivery import fingerprint,send_review
from backend.meta import MetaClient
from backend.operator_api import _query,operator
from backend.phase4_controls import now
from backend.publishing import MAX_UPLOAD,InvalidMedia,exact_job,validate_media

router=APIRouter(prefix="/api")


class ConfirmDM(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    digest: str=Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: Literal[True]


@router.post("/dashboard/conversations/{conversation_id}/reviews/{review_id}/send")
def send(conversation_id:int, review_id:int, confirmation:ConfirmDM, auth=Depends(operator)):
    read=env_reader()
    if read("PHASE4_MANUAL_LIVE")!="on":
        raise HTTPException(409,"Manual live delivery is disabled in the dashboard process")
    repo,account=auth
    try:
        settings=MetaSettings.load()
        with httpx.Client(trust_env=False,transport=httpx.HTTPTransport(retries=0)) as http:
            outcome=send_review(repo,MetaClient(settings,http),account,numeric_id(read("INSTAGRAM_TEST_CUSTOMER_ID")),
                                conversation_id,review_id,confirmation.digest)
    except (ConfigError,psycopg.Error):
        raise HTTPException(503,"Delivery state unavailable. Check history before taking further action.") from None
    if outcome not in {"sent","failed","unknown"}:
        raise HTTPException(409,"Delivery blocked by review, recipient, freshness, duplicate or safety checks")
    return {"outcome":outcome}


@router.get("/dashboard/manual-status")
def manual_status(auth=Depends(operator)):
    return {"enabled":env_reader()("PHASE4_MANUAL_LIVE")=="on"}


PUBLISH_COLUMNS="""id,kind,mime,caption,media_sha256,state,scheduled_at,approved_at,created_at,requests,
                  updated_at,outcome,http_status,meta_code"""


@router.get("/publisher/jobs")
def jobs(auth=Depends(operator)):
    return _query(auth,f"SELECT {PUBLISH_COLUMNS} FROM publishing_jobs WHERE account_id=%s ORDER BY id DESC LIMIT 100")


class Upload(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    kind: Literal["image","reel","story"]
    caption: str=Field(default="",max_length=2200)
    media: str=Field(min_length=1,max_length=((MAX_UPLOAD+2)//3)*4)


@router.post("/publisher/jobs",status_code=201)
def upload(payload:Upload,auth=Depends(operator)):
    repo,account=auth
    try:
        content=base64.b64decode(payload.media,validate=True)
        mime=validate_media(payload.kind,content,payload.caption)
    except (InvalidMedia,binascii.Error,ValueError) as error:
        raise HTTPException(422,str(error) if isinstance(error,InvalidMedia) else "Invalid media encoding") from None
    try:
        with repo.connect() as db:
            return db.execute("""INSERT INTO publishing_jobs(account_id,kind,mime,media,media_sha256,caption)
                                 VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                              (account,payload.kind,mime,content,hashlib.sha256(content).hexdigest(),payload.caption)).fetchone()
    except psycopg.Error:
        raise HTTPException(503,"Database unavailable") from None


@router.get("/publisher/jobs/{job_id}/media")
def preview(job_id:int,auth=Depends(operator)):
    row=_query(auth,"SELECT mime,media FROM publishing_jobs WHERE account_id=%s AND id=%s",(job_id,),one=True)
    if not row:
        raise HTTPException(404,"Media not found")
    return Response(row["media"],media_type=row["mime"])


class Schedule(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scheduled_at:datetime | None=None


@router.post("/publisher/jobs/{job_id}/schedule")
def schedule(job_id:int,value:Schedule,auth=Depends(operator)):
    stamp=value.scheduled_at or now()
    if stamp.utcoffset() is None or (value.scheduled_at and not now()<stamp<=now()+timedelta(days=30)):
        raise HTTPException(422,"Select a future time with timezone, within 30 days")
    repo,account=auth
    with repo.connect() as db:
        row=db.execute("""UPDATE publishing_jobs SET state='scheduled',scheduled_at=%s,updated_at=clock_timestamp()
                        WHERE id=%s AND account_id=%s AND state='draft' RETURNING *""",(stamp,job_id,account)).fetchone()
        if not row:
            raise HTTPException(409,"Only a saved draft can be scheduled")
        return {"id":job_id,"scheduled_at":row["scheduled_at"],"approval_digest":exact_job(row)}


@router.get("/publisher/jobs/{job_id}/approval")
def approval(job_id:int,auth=Depends(operator)):
    row=_query(auth,"SELECT id,account_id,kind,media_sha256,caption,scheduled_at,schedule_revision FROM publishing_jobs WHERE account_id=%s AND id=%s AND state='scheduled' AND approved_at IS NULL",(job_id,),one=True)
    if not row:
        raise HTTPException(404,"No pending approval")
    return {"id":job_id,"scheduled_at":row["scheduled_at"],"approval_digest":exact_job(row)}


class Reschedule(BaseModel):
    model_config=ConfigDict(extra="forbid")
    scheduled_at:datetime


@router.post("/publisher/jobs/{job_id}/reschedule")
def reschedule(job_id:int,value:Reschedule,auth=Depends(operator)):
    stamp=value.scheduled_at
    if stamp.utcoffset() is None or not now()<stamp<=now()+timedelta(days=30):
        raise HTTPException(422,"Select a future time with timezone, within 30 days")
    repo,account=auth
    with repo.connect() as db:
        previous=db.execute("""SELECT scheduled_at FROM publishing_jobs
            WHERE id=%s AND account_id=%s AND state='scheduled' AND approved_at IS NULL
            AND requests=0 AND claim_until IS NULL AND container_id IS NULL AND published_id IS NULL
            AND NOT EXISTS (SELECT 1 FROM publishing_requests WHERE job_id=%s)
            FOR UPDATE""",(job_id,account,job_id)).fetchone()
        if not previous or previous["scheduled_at"]==stamp:
            raise HTTPException(409,"Only an unapproved, unattempted job can move to a different time")
        row=db.execute("""UPDATE publishing_jobs SET scheduled_at=%s,approval_digest=NULL,expires_at=NULL,
            controls_revision=NULL,next_check_at=NULL,schedule_revision=schedule_revision+1,updated_at=clock_timestamp()
            WHERE id=%s AND %s>clock_timestamp()
            RETURNING account_id,kind,media_sha256,caption,scheduled_at,schedule_revision""",(stamp,job_id,stamp)).fetchone()
        if not row:
            raise HTTPException(422,"Select a future time")
        db.execute("""INSERT INTO publishing_schedule_audit (job_id,previous_time,new_time,actor)
            VALUES (%s,%s,%s,'dashboard_operator')""",(job_id,previous["scheduled_at"],row["scheduled_at"]))
        return {"id":job_id,"scheduled_at":row["scheduled_at"],"approval_digest":exact_job(row)}


@router.post("/publisher/jobs/{job_id}/cancel")
def cancel(job_id:int, auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        row=db.execute("""UPDATE publishing_jobs SET state='cancelled',outcome='operator_cancelled',updated_at=clock_timestamp()
                        WHERE id=%s AND account_id=%s AND state IN ('draft','scheduled','processing') AND claim_until IS NULL
                        RETURNING id,state""",(job_id,account)).fetchone()
        if not row:
            raise HTTPException(409,"Job cannot be cancelled while an API operation is in progress or after completion")
        return row


def review_digest(row):
    return {**row,"digest":fingerprint(row["body"])}
