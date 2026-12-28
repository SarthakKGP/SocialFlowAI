"""Persistent, exact-content publishing approvals and single-attempt Graph writes."""

import hashlib
import hmac
import json
import subprocess
import tempfile
from datetime import UTC, timedelta
from fractions import Fraction
from pathlib import Path
from urllib.parse import urlsplit

from backend.config import env_reader
from backend.meta import MetaError
from backend.phase4_controls import blocked, now, safe_controls

MAX_UPLOAD = 32_000_000


class InvalidMedia(ValueError):
    pass


def jpeg_size(data):
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise InvalidMedia("Upload a complete JPEG file")
    index = 2
    dimensions = None
    while index+4 <= len(data) and data[index] == 255:
        marker = data[index+1]
        length = int.from_bytes(data[index+2:index+4],"big")
        if length < 2 or index+2+length > len(data):
            break
        if marker in {0xc0,0xc2} and length>=8 and data[index+4]==8 and data[index+9] in {1,3}:
            dimensions = (int.from_bytes(data[index+7:index+9],"big"),int.from_bytes(data[index+5:index+7],"big"))
        if marker == 0xda and dimensions and index+2+length<len(data)-2:
            return dimensions
        index += 2+length
    raise InvalidMedia("JPEG header or scan is invalid")


def video_metadata(data):
    with tempfile.TemporaryDirectory(prefix="socialflow-media-") as folder:
        path=Path(folder)/"upload.mov"
        path.write_bytes(data)
        try:
            result=subprocess.run(["ffprobe","-v","error","-protocol_whitelist","file","-f","mov","-enable_drefs","0","-use_absolute_path","0",
                                   "-show_streams","-show_format","-of","json",str(path)],
                                  capture_output=True,timeout=12,check=True)
            return json.loads(result.stdout)
        except FileNotFoundError:
            raise InvalidMedia("Install FFmpeg and add ffprobe to PATH to validate video") from None
        except (subprocess.SubprocessError,ValueError):
            raise InvalidMedia("Could not inspect video media") from None


def validate_media(kind, data, caption):
    if kind not in {"image","story","reel"} or not data or len(data)>MAX_UPLOAD or len(caption)>2200:
        raise InvalidMedia("Invalid media type, size or caption length")
    if kind=="story" and caption:
        raise InvalidMedia("Story captions are unavailable")
    if kind=="image" or (kind=="story" and data.startswith(b"\xff\xd8")):
        if len(data)>8_000_000:
            raise InvalidMedia("JPEG must be at most 8 MB")
        width,height=jpeg_size(data)
        if not height or not 320<=width<=1440 or (kind=="image" and not .8<=width/height<=1.91):
            raise InvalidMedia("JPEG dimensions are outside the supported range")
        return "image/jpeg"
    atoms=[]
    index=0
    while index+8<=len(data):
        size=int.from_bytes(data[index:index+4],"big")
        if size<8 or index+size>len(data):
            raise InvalidMedia("Use a standard fast-start MP4 or MOV")
        atoms.append(data[index+4:index+8])
        index+=size
    if index!=len(data) or not atoms or atoms[0]!=b"ftyp" or b"moov" not in atoms or b"mdat" not in atoms or atoms.index(b"moov")>atoms.index(b"mdat"):
        raise InvalidMedia("Use a standard fast-start MP4 or MOV")
    try:
        metadata=video_metadata(data)
        video,= [s for s in metadata["streams"] if s["codec_type"]=="video"]
        audio=[s for s in metadata["streams"] if s["codec_type"]=="audio"]
        duration=float(metadata["format"]["duration"])
        ratio=video["width"]/video["height"]
        bitrate=int(video.get("bit_rate") or metadata["format"]["bit_rate"])
        if not (video["codec_name"] in {"h264","hevc"} and video["pix_fmt"]=="yuv420p"
                and video.get("field_order")=="progressive" and 23<=Fraction(video["avg_frame_rate"])<=60
                and 0<video["width"]<=1920 and (.1 if kind=="story" else .01)<=ratio<=10
                and bitrate<=25_000_000 and 3<=duration<=(60 if kind=="story" else 900)
                and len(audio)<=1 and all(s["codec_name"]=="aac" and 0<int(s["sample_rate"])<=48000
                                          and s["channels"] in {1,2} and 0<int(s["bit_rate"])<=128000 for s in audio)):
            raise ValueError
    except InvalidMedia:
        raise
    except (KeyError,TypeError,ValueError,ZeroDivisionError,OverflowError):
        raise InvalidMedia("Video codec, duration, audio, dimensions or rate are unsupported") from None
    return "video/quicktime" if data[8:12]==b"qt  " else "video/mp4"


def exact_job(job):
    content=[job[key] for key in ("account_id","kind","media_sha256","caption")]
    content.append(job["scheduled_at"].astimezone(UTC).isoformat())
    if job.get("schedule_revision"):
        content.append(job["schedule_revision"])
    return hashlib.sha256(json.dumps(content,ensure_ascii=False).encode()).hexdigest()


def signed_media(job_id, expires, secret):
    return hmac.new(secret.encode(),f"{job_id}.{expires}".encode(),"sha256").hexdigest()


def media_config():
    read=env_reader()
    base=read("PUBLISH_MEDIA_ORIGIN")
    secret=read("PUBLISH_MEDIA_SECRET")
    try:
        parsed=urlsplit(base)
    except ValueError:
        return None
    if (not base or not base.isascii() or len(secret)<32 or parsed.scheme!="https" or not parsed.hostname
            or parsed.username or parsed.password or parsed.path not in {"","/"} or parsed.query or parsed.fragment):
        return None
    return base.rstrip("/"),secret


def approve_job(repo,account,job_id,digest,*,stories=False):
    with repo.connect() as db:
        flags=safe_controls(repo,db)
        row=db.execute("SELECT * FROM publishing_jobs WHERE id=%s AND account_id=%s FOR UPDATE",(job_id,account)).fetchone()
        if (not flags or not row or row["state"]!="scheduled" or row["approved_at"] or
                (row["kind"]=="story" and not stories) or digest!=exact_job(row) or row["scheduled_at"]<now()-timedelta(minutes=5)):
            return False
        db.execute("""UPDATE publishing_jobs SET approved_at=clock_timestamp(),approval_digest=%s,
                   controls_revision=%s,expires_at=greatest(scheduled_at,clock_timestamp())+interval '8 minutes' WHERE id=%s""",
                   (digest,flags["updated_at"],job_id))
        return True


def cycle(repo,client,origin,secret,*,poll_seconds=60,request_limit=7,minute_limit=5):
    account=client.settings.account_id
    with repo.connect() as db:
        flags=safe_controls(repo,db)
        if not flags:
            return None
        db.execute("""UPDATE publishing_jobs SET state=CASE WHEN stage IN ('creating','publishing') THEN 'ambiguous' ELSE 'failed' END,
                      outcome='interrupted',updated_at=clock_timestamp() WHERE account_id=%s AND state='processing'
                      AND claim_until<=clock_timestamp()""",(account,))
        db.execute("""UPDATE publishing_jobs SET state='expired',outcome='approval_expired_or_revoked',updated_at=clock_timestamp()
                       WHERE account_id=%s AND state IN ('scheduled','processing') AND approved_at IS NOT NULL
                       AND claim_until IS NULL AND (expires_at<=clock_timestamp() OR controls_revision<>%s)""",
                   (account,flags["updated_at"]))
        if blocked(flags):
            return None
        row=db.execute("""SELECT * FROM publishing_jobs WHERE account_id=%s AND approved_at IS NOT NULL
                        AND state IN ('scheduled','processing') AND claim_until IS NULL
                        AND scheduled_at<=clock_timestamp() AND expires_at>clock_timestamp() AND controls_revision=%s
                        AND (next_check_at IS NULL OR next_check_at<=clock_timestamp())
                        ORDER BY scheduled_at,id LIMIT 1 FOR UPDATE SKIP LOCKED""",(account,flags["updated_at"])).fetchone()
        if not row:
            return None
        job=row["id"]
        if (row["approval_digest"]!=exact_job(row) or row["media_sha256"]!=hashlib.sha256(row["media"]).hexdigest()
                or row["requests"]>=request_limit or not origin.startswith("https://") or len(secret)<32):
            db.execute("UPDATE publishing_jobs SET state='failed',outcome='approval_or_request_budget' WHERE id=%s",(job,))
            return "failed"
        stage="creating" if not row["container_id"] else "publishing" if row["stage"]=="publishing" else "checking"
        usage=db.execute("""SELECT count(*) FILTER (WHERE reserved_at>=clock_timestamp()-interval '1 minute') AS minute,
                            count(*) FILTER (WHERE r.stage='publishing') AS publishes
                            FROM publishing_requests r JOIN publishing_jobs j ON j.id=r.job_id
                            WHERE j.account_id=%s AND reserved_at>=clock_timestamp()-interval '24 hours'""",(account,)).fetchone()
        if usage["minute"]>=minute_limit or (stage=="publishing" and usage["publishes"]>=20):
            return None
        db.execute("INSERT INTO publishing_requests(job_id,sequence,stage) VALUES (%s,%s,%s)",
                   (job,row["requests"]+1,stage))
        db.execute("""UPDATE publishing_jobs SET state='processing',stage=%s,requests=requests+1,
                   claim_until=clock_timestamp()+interval '2 minutes',updated_at=clock_timestamp() WHERE id=%s""",(stage,job))

    state,next_stage,outcome,container,published,http_status,code="processing","waiting",None,row["container_id"],None,None,None
    try:
        with repo.connect() as db:
            current=safe_controls(repo,db)
        if now()>=row["expires_at"] or not current or current["updated_at"]!=row["controls_revision"] or blocked(current):
            state,outcome="expired","approval_expired"
        elif stage=="creating":
            expiry=int(row["expires_at"].timestamp())
            url=f"{origin}/media/{job}/{expiry}/{signed_media(job,expiry,secret)}"
            container=client.create_media_container(row["kind"],url,row["mime"],row["caption"])
        elif stage=="publishing":
            published,http_status=client.publish_media_container(container)
            state="published"
        else:
            status=client.media_container_status(container)
            if status=="FINISHED":
                next_stage="publishing"
            elif status=="PUBLISHED":
                state,outcome="ambiguous","provider_reports_published_without_id"
            elif status in {"ERROR","EXPIRED"}:
                state,outcome="failed","container_"+status.lower()
    except MetaError as error:
        state="ambiguous" if stage!="checking" and error.outcome=="unknown" else "failed"
        outcome,http_status,code=error.outcome,error.status,error.code
        with repo.connect() as db:
            repo.settings(db,lock=True)
            repo.apply_meta_outcome(db,error.outcome)
    delay=0 if next_stage=="publishing" else poll_seconds
    with repo.connect() as db:
        db.execute("""UPDATE publishing_jobs SET state=%s,stage=%s,outcome=%s,container_id=%s,published_id=%s,
                   http_status=%s,meta_code=%s,claim_until=NULL,next_check_at=clock_timestamp()+make_interval(secs=>%s),
                   updated_at=clock_timestamp() WHERE id=%s""",(state,next_stage,outcome,container,published,http_status,code,delay,job))
    return state
