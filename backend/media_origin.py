"""Isolated media-only tunnel origin. Serve one approved asset through an expiring capability."""

import hmac
import re

from fastapi import FastAPI,HTTPException,Request,Response

from backend.config import database_url,env_reader
from backend.phase4_controls import now
from backend.publishing import signed_media
from backend.repository import Repository

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None,redirect_slashes=False)


@app.api_route("/media/{job_id}/{expires}/{signature}",methods=["GET","HEAD"])
def asset(job_id:int,expires:int,signature:str,request:Request):
    secret=env_reader()("PUBLISH_MEDIA_SECRET")
    if len(secret)<32 or len(signature)!=64 or not 0<expires-now().timestamp()<=480:
        raise HTTPException(404)
    if not hmac.compare_digest(signature,signed_media(job_id,expires,secret)):
        raise HTTPException(404)
    with Repository(database_url()).connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        row=db.execute("""SELECT mime,media FROM publishing_jobs JOIN application_settings ON singleton
                       WHERE id=%s AND state='processing' AND approved_at IS NOT NULL AND expires_at>clock_timestamp()
                       AND floor(extract(epoch FROM expires_at))=%s AND controls_revision=application_settings.updated_at
                       AND NOT automation_enabled AND dry_run""",(job_id,expires)).fetchone()
    if not row:
        raise HTTPException(404)
    content=row["media"]
    total=len(content)
    headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Accept-Ranges":"bytes"}
    status=200
    requested=request.headers.get("range")
    if requested and request.method=="GET":
        match=re.fullmatch(r"bytes=([0-9]{0,12})-([0-9]{0,12})",requested)
        if not match or not any(match.groups()):
            return Response(status_code=416,headers={**headers,"Content-Range":f"bytes */{total}"})
        begin,end=match.groups()
        first=int(begin) if begin else max(0,total-int(end))
        last=min(total-1,int(end)) if begin and end else total-1
        if not 0<=first<=last<total:
            return Response(status_code=416,headers={**headers,"Content-Range":f"bytes */{total}"})
        content=content[first:last+1]
        headers["Content-Range"]=f"bytes {first}-{last}/{total}"
        status=206
    headers["Content-Length"]=str(len(content))
    return Response(content if request.method=="GET" else b"",status_code=status,media_type=row["mime"],headers=headers)
