import pytest

from backend.publishing import InvalidMedia, signed_media, validate_media


def test_jpeg_header_validation_and_story_caption_restriction():
    jpeg=bytes.fromhex("ffd8 ffc00011080438043803011100021101031101 ffda0008010100003f00 00 ffd9")
    assert validate_media("image",jpeg,"A caption") == "image/jpeg"
    assert validate_media("story",jpeg,"") == "image/jpeg"
    with pytest.raises(InvalidMedia):
        validate_media("story",jpeg,"Unsupported caption")
    with pytest.raises(InvalidMedia):
        validate_media("image",jpeg[:-2],"")


def test_video_validation_requires_supported_streams_and_duration(monkeypatch):
    data=bytes.fromhex("0000000c6674797069736f6d 000000086d6f6f76 000000086d646174")
    value={"format":{"duration":"7","bit_rate":"1000000"},"streams":[{"codec_type":"video","codec_name":"h264",
           "pix_fmt":"yuv420p","field_order":"progressive","avg_frame_rate":"30/1","width":1080,"height":1920}]}
    monkeypatch.setattr("backend.publishing.video_metadata",lambda _:value)
    assert validate_media("reel",data,"A Reel") == "video/mp4"
    assert validate_media("story",data,"") == "video/mp4"
    value["format"]["duration"]="61"
    with pytest.raises(InvalidMedia):
        validate_media("story",data,"")
    assert validate_media("reel",data,"") == "video/mp4"
    with pytest.raises(InvalidMedia):
        validate_media("reel",data[:12]+data[20:]+data[12:20],"")


def test_media_capability_binds_job_and_expiry():
    key="fixture-only-key"*3
    assert len(signed_media(1,100,key))==64
    assert len({signed_media(1,100,key),signed_media(2,100,key),signed_media(1,101,key)})==3


def test_each_schedule_revision_has_a_distinct_fingerprint_even_at_same_time():
    from datetime import UTC, datetime
    from backend.publishing import exact_job

    job = {"account_id":"100","kind":"story","media_sha256":"fixture","caption":"",
           "scheduled_at":datetime(2026,1,1,tzinfo=UTC)}
    assert exact_job(job)==exact_job({**job,"schedule_revision":0})
    assert len({exact_job({**job,"schedule_revision":n}) for n in range(3)})==3
