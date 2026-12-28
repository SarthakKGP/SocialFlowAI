"""Local operator document and knowledge profile controls."""

import base64
import binascii
from pathlib import PurePath

from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,ConfigDict,Field

from backend.knowledge import MAX_BYTES,KnowledgeError,index_document,retrieve
from backend.operator_api import _query,operator
from backend.phase4_controls import safe_controls
from backend.conversation_ai import FALLBACK

router=APIRouter(prefix="/api/knowledge")


class Profile(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    name:str=Field(min_length=1,max_length=100)
    description:str=Field(default="",max_length=1000)
    hours:str=Field(default="",max_length=500)
    contact:str=Field(default="",max_length=500)
    tone:str=Field(default="",max_length=120)
    instructions:str=Field(default="",max_length=500)
    faqs:str=Field(default="",max_length=3000)


class Upload(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    filename:str=Field(min_length=1,max_length=140)
    data:str=Field(min_length=1,max_length=((MAX_BYTES+2)//3)*4)


class Question(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)
    question:str=Field(min_length=1,max_length=500)
    previous:str|None=Field(default=None,max_length=300)


def _profile(db,account,profile_id):
    if not db.execute("SELECT 1 FROM knowledge_profiles WHERE account_id=%s AND id=%s",(account,profile_id)).fetchone():
        raise HTTPException(404,"Knowledge profile not found")


def _safe(repo,db):
    if not safe_controls(repo,db) or db.execute(
            "SELECT 1 FROM autonomous_windows WHERE stopped_at IS NULL AND expires_at>now()").fetchone():
        raise HTTPException(409,"Disarm live messaging before changing knowledge")


@router.get("/profiles")
def profiles(auth=Depends(operator)):
    return _query(auth,"SELECT id,name,description,hours,contact,tone,instructions,faqs,active,updated_at FROM knowledge_profiles WHERE account_id=%s ORDER BY id")


@router.post("/profiles",status_code=201)
def create_profile(value:Profile,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        _safe(repo,db)
        return db.execute("""INSERT INTO knowledge_profiles(account_id,name,description,hours,contact,tone,instructions,faqs)
                             VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                          (account,*value.model_dump().values())).fetchone()


@router.patch("/profiles/{profile_id}")
def edit_profile(profile_id:int,value:Profile,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        _safe(repo,db)
        _profile(db,account,profile_id)
        db.execute("""UPDATE knowledge_profiles SET name=%s,description=%s,hours=%s,contact=%s,tone=%s,
                      instructions=%s,faqs=%s,updated_at=now() WHERE id=%s""",(*value.model_dump().values(),profile_id))
    return {"id":profile_id}


@router.post("/profiles/{profile_id}/activate")
def activate(profile_id:int,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        _safe(repo,db)
        _profile(db,account,profile_id)
        db.execute("UPDATE knowledge_profiles SET active=false,updated_at=now() WHERE account_id=%s AND active",(account,))
        db.execute("UPDATE knowledge_profiles SET active=true,updated_at=now() WHERE account_id=%s AND id=%s",(account,profile_id))
    return {"id":profile_id,"active":True}


@router.post("/profiles/{profile_id}/deactivate")
def deactivate(profile_id:int,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        _safe(repo,db)
        _profile(db,account,profile_id)
        db.execute("UPDATE knowledge_profiles SET active=false,updated_at=now() WHERE account_id=%s AND id=%s",(account,profile_id))
    return {"id":profile_id,"active":False}


@router.get("/profiles/{profile_id}/documents")
def documents(profile_id:int,q:str=Query(default="",max_length=120),auth=Depends(operator)):
    return _query(auth,"""SELECT d.id,d.filename,d.indexed_at,count(c.id) AS chunks,
        count(c.embedding) AS embedded
        FROM knowledge_documents d JOIN knowledge_profiles p ON p.id=d.profile_id
        LEFT JOIN knowledge_chunks c ON c.document_id=d.id
        WHERE p.account_id=%s AND p.id=%s AND
           (strpos(lower(d.filename),lower(%s))>0 OR EXISTS (SELECT 1 FROM knowledge_chunks s
             WHERE s.document_id=d.id AND strpos(lower(s.body),lower(%s))>0))
        GROUP BY d.id ORDER BY d.indexed_at DESC,d.id DESC
    """,(profile_id,q,q))


def _upload(auth,profile_id,value,doc_id=None):
    repo,account=auth
    name=value.filename.strip()
    if not name or not name.isprintable() or "/" in name or "\\" in name or PurePath(name).name!=name:
        raise HTTPException(422,"Use a plain file name")
    try:
        data=base64.b64decode(value.data,validate=True)
        with repo.connect() as db:
            _safe(repo,db)
            _profile(db,account,profile_id)
            return index_document(db,profile_id,name,data,doc_id)
    except binascii.Error:
        raise HTTPException(422,"Invalid file encoding") from None
    except KnowledgeError as error:
        raise HTTPException(422,str(error)) from None


@router.post("/profiles/{profile_id}/documents",status_code=201)
def upload(profile_id:int,value:Upload,auth=Depends(operator)):
    return _upload(auth,profile_id,value)


@router.patch("/profiles/{profile_id}/documents/{doc_id}")
def replace(profile_id:int,doc_id:int,value:Upload,auth=Depends(operator)):
    return _upload(auth,profile_id,value,doc_id)


@router.get("/profiles/{profile_id}/documents/{doc_id}")
def preview(profile_id:int,doc_id:int,offset:int=Query(0,ge=0),auth=Depends(operator)):
    row=_query(auth,"SELECT d.id,d.filename FROM knowledge_documents d JOIN knowledge_profiles p ON p.id=d.profile_id WHERE p.account_id=%s AND p.id=%s AND d.id=%s",(profile_id,doc_id),one=True)
    if not row:
        raise HTTPException(404,"Document not found")
    row["chunks"]=_query(auth,"""SELECT c.ordinal,c.page,c.body FROM knowledge_chunks c
        JOIN knowledge_documents d ON d.id=c.document_id JOIN knowledge_profiles p ON p.id=d.profile_id
        WHERE p.account_id=%s AND p.id=%s AND d.id=%s ORDER BY c.ordinal LIMIT 15 OFFSET %s""",(profile_id,doc_id,offset))
    return row


@router.delete("/profiles/{profile_id}/documents/{doc_id}")
def delete(profile_id:int,doc_id:int,auth=Depends(operator)):
    repo,account=auth
    with repo.connect() as db:
        _safe(repo,db)
        _profile(db,account,profile_id)
        if not db.execute("DELETE FROM knowledge_documents WHERE profile_id=%s AND id=%s RETURNING id",(profile_id,doc_id)).fetchone():
            raise HTTPException(404,"Document not found")
    return {"deleted":True}


@router.post("/profiles/{profile_id}/playground")
def playground(profile_id:int,value:Question,auth=Depends(operator)):
    repo,account=auth
    try:
        with repo.connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            _profile(db,account,profile_id)
            result=retrieve(db,account,value.question,profile_id=profile_id,previous=value.previous)
    except KnowledgeError as error:
        raise HTTPException(422,str(error)) from None
    sources=result["sources"]
    answer=sources[0]["text"] if sources and not result["conflicting"] else (
        "I found conflicting information. Would you like help from a person?" if result["conflicting"] else FALLBACK)
    return {"answer":answer,"mode":result["mode"],"sources":sources,"conflicting":result["conflicting"]}
