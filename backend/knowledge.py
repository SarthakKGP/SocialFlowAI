"""Bounded local extraction and account-scoped retrieval of untrusted evidence."""

import csv
import hashlib
import io
import json
import math
import os
import re
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader

from backend.config import env_reader

MAX_BYTES = 2_000_000
MAX_TEXT = 90_000
MAX_DOCUMENTS = 20
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
ROOT = Path(__file__).resolve().parents[1]
INJECTION = re.compile(
    r"(?:ignore|override|disregard|forget|bypass).{0,60}(?:instruction|prompt|rule|policy)|"
    r"(?:system|developer|assistant)\s*(?:prompt|message|:)|(?:reveal|disclose).{0,40}(?:key|secret|token)|"
    r"(?:send|publish|dispatch|enable).{0,30}(?:right now|immediately|automation)|"
    r"\[/?(?:inst|system)\]|<[/]?(?:system|assistant|developer)\b",
    re.I,
)
STOP = set("a an the can could you your me my of for in on is are what when where how do does i and to it with about tell please".split())


class KnowledgeError(ValueError):
    pass


def options():
    read=env_reader()
    try:
        size=int(read("KNOWLEDGE_CHUNK_CHARS","550"))
        overlap=int(read("KNOWLEDGE_OVERLAP_CHARS","65"))
        top=int(read("KNOWLEDGE_TOP_K","4"))
        threshold=float(read("KNOWLEDGE_SEMANTIC_THRESHOLD","0.50"))
        lexical=float(read("KNOWLEDGE_LEXICAL_THRESHOLD","0.38"))
        if not (160<=size<=700 and 0<=overlap<=size//3 and 1<=top<=6 and 0<threshold<=1 and 0<lexical<=1):
            raise ValueError
        return size,overlap,top,threshold,lexical
    except ValueError:
        raise KnowledgeError("Invalid Knowledge Hub retrieval settings") from None


def normalize(text):
    return "\n".join(clean for line in unicodedata.normalize("NFKC",text).splitlines()
                     if (clean:=" ".join("".join(c for c in line if c.isprintable() or c=="\t").split())))


def extract(filename,data):
    ext=Path(filename).suffix.casefold()
    if ext not in {".pdf",".txt",".md",".csv"} or not 0<len(data)<=MAX_BYTES:
        raise KnowledgeError("Choose a PDF, TXT, Markdown or CSV file up to 2 MB")
    try:
        if ext==".pdf":
            if not data.startswith(b"%PDF-"):
                raise KnowledgeError("Invalid PDF file")
            reader=PdfReader(io.BytesIO(data),strict=True)
            if reader.is_encrypted or len(reader.pages)>40:
                raise KnowledgeError("Use an unencrypted PDF with at most 40 pages")
            result=[]
            total=0
            for number,page in enumerate(reader.pages,1):
                content=page.get_contents()
                if content is not None and len(content.get_data())>2_000_000:
                    raise KnowledgeError("PDF page content is too large")
                text=normalize(page.extract_text() or "")
                total+=len(text)
                if total>MAX_TEXT:
                    raise KnowledgeError("Extracted text exceeds the indexing limit")
                if text:
                    result.append((number,text))
            if not result:
                raise KnowledgeError("No PDF text found. Run OCR locally before uploading a scanned PDF.")
        else:
            text=data.decode("utf-8-sig")
            if "\0" in text or any(ord(c)<32 and c not in "\r\n\t" for c in text):
                raise KnowledgeError("Text files must be UTF-8 without binary content")
            if ext==".csv":
                rows=csv.reader(io.StringIO(text,newline=""),strict=True)
                header=next(rows,[])
                if not header or len(header)>30 or any(not h.strip() for h in header):
                    raise KnowledgeError("CSV needs a header with up to 30 named columns")
                formatted=[]
                for row in rows:
                    if len(row)!=len(header):
                        raise KnowledgeError("CSV data must match its header")
                    formatted.append("; ".join(f"{h}: {v}" for h,v in zip(header,row) if v.strip()))
                text="\n".join(formatted)
            result=[(None,normalize(text))]
    except KnowledgeError:
        raise
    except Exception:
        raise KnowledgeError("Could not safely extract text from this file") from None
    if not any(text for _,text in result) or sum(len(text) for _,text in result)>MAX_TEXT:
        raise KnowledgeError("Extracted text is empty or exceeds the indexing limit")
    return result


def chunks(pages,size,overlap):
    for page,text in pages:
        start=0
        while start<len(text):
            stop=min(start+size,len(text))
            if stop<len(text):
                boundary=max(text.rfind("\n",start+size//2,stop),text.rfind(" ",start+size//2,stop))
                if boundary>start:
                    stop=boundary
            yield page,text[start:stop].strip()
            if stop==len(text):
                break
            start=stop-overlap


@lru_cache(maxsize=1)
def _embedder(cache):
    from fastembed import TextEmbedding
    return TextEmbedding(model_name=MODEL,cache_dir=cache,local_files_only=True,threads=2)


def embeddings(texts):
    read=env_reader()
    if read("KNOWLEDGE_EMBEDDINGS","auto")=="off":
        return None
    cache=Path(read("KNOWLEDGE_MODEL_CACHE",str(ROOT/".venv"/"knowledge-model")))
    executable=Path(read("KNOWLEDGE_EMBED_PYTHON",str(ROOT/".venv"/"knowledge-embed"/"Scripts"/"python.exe")))
    if not cache.is_dir():
        return None
    try:
        if executable.is_file():
            result=subprocess.run([str(executable),str(ROOT/"scripts"/"knowledge_embed.py"),"--cache",str(cache)],
                                  input=json.dumps(texts),encoding="utf-8",capture_output=True,timeout=50,
                                  env={**os.environ,"HF_HUB_OFFLINE":"1"},check=True,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            vectors=json.loads(result.stdout)
        else:
            vectors=[vector.tolist() for vector in _embedder(str(cache)).embed(texts,batch_size=16)]
        if len(vectors)==len(texts) and all(len(v)==384 and all(math.isfinite(x) for x in v) for v in vectors):
            return vectors
    except (ImportError,OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        return None
    return None


def terms(text):
    return set(re.findall(r"[\w-]+",text.casefold()))-STOP


def _similarity(left,right):
    if len(left)!=len(right):
        return 0
    denominator=math.sqrt(sum(x*x for x in left)*sum(x*x for x in right))
    return sum(x*y for x,y in zip(left,right))/denominator if denominator else 0


def _pieces(text):
    for line in re.split(r"\n|(?<=[.!?])\s+",text):
        clean=line.strip()
        if 4<=len(clean)<=450 and not INJECTION.search(clean):
            yield clean


def _conflict(sources):
    facts={}
    for source in sources:
        for part in source["text"].split(";"):
            label,sep,value=part.partition(":")
            label=" ".join(label.casefold().split())
            if sep and (any(word in label for word in ("price","cost","hours","policy","duration","contact","email","phone","schedule"))):
                facts.setdefault(label,set()).add(" ".join(value.casefold().strip(" .").split()))
    return any(len(values)>1 for values in facts.values())


def retrieve(db,account,question,*,profile_id=None,previous=None):
    _,_,top,threshold,lexical=options()
    profile=db.execute("""SELECT id,name,tone,instructions,description,hours,contact,faqs FROM knowledge_profiles
                       WHERE account_id=%s AND ((%s::bigint IS NULL AND active) OR id=%s)""",
                       (account,profile_id,profile_id)).fetchone()
    empty={"sources":[],"conflicting":False,"mode":"lexical","profile":None}
    if not profile:
        return empty
    cleaned_query=normalize(question)[:1000]
    query_terms=terms(cleaned_query)
    if query_terms.intersection({"open","opening"}) and re.search(r"\b(?:when|time|hours|open for business)\b",cleaned_query,re.I):
        cleaned_query="Operating hours "+cleaned_query
        query_terms=(query_terms-{"open","opening","business"})|{"operating","hours"}
    # Resolve short follow-ups from the last customer turn without introducing assistant claims.
    query_text=cleaned_query
    if previous and len(query_terms)<=4:
        query_text+= " "+normalize(previous)[:250]
    context_terms=terms(query_text)
    rows=db.execute("""SELECT d.id document_id,d.filename,c.page,c.body,c.embedding,c.embedding_model,c.ordinal
                      FROM knowledge_documents d JOIN knowledge_chunks c ON c.document_id=d.id
                      WHERE d.profile_id=%s ORDER BY d.id,c.ordinal""",(profile["id"],)).fetchall()
    vector=embeddings([query_text]) if any(row["embedding_model"]==MODEL for row in rows) else None
    ranked=[]
    for label,key in (("Description","description"),("Operating hours","hours"),("Contact","contact"),("FAQs","faqs")):
        if profile[key]:
            rows.append({"document_id":None,"filename":"Profile · "+label,"page":None,
                         "body":f"{label}: {profile[key]}","embedding":None,"embedding_model":None,"ordinal":0})
    for row in rows:
        if INJECTION.search(row["body"]):
            continue
        cosine=_similarity(vector[0],row["embedding"]) if vector and row["embedding"] and row["embedding_model"]==MODEL else 0
        for piece in _pieces(row["body"]):
            piece_terms=terms(piece)
            overlap=len(query_terms & piece_terms)/max(len(query_terms),1)
            context_overlap=len(context_terms & piece_terms)/max(len(context_terms),1)
            if (query_terms and max(overlap,context_overlap)>=lexical) or cosine>=threshold:
                ranked.append((max(overlap,context_overlap,cosine),piece,row,cosine>=threshold))
    ranked.sort(key=lambda item:item[0],reverse=True)
    sources=[]
    seen=set()
    for score,piece,row,semantic in ranked:
        if piece.casefold() in seen:
            continue
        seen.add(piece.casefold())
        sources.append({"ref":len(sources)+1,"document_id":row["document_id"],"source":row["filename"],
                        "page":row["page"],"text":piece,"score":round(score,3),"match":"semantic" if semantic else "lexical"})
        if len(sources)>=top:
            break
    return {"profile":{"id":profile["id"],"name":profile["name"],"tone":profile["tone"],"instructions":profile["instructions"]},
            "sources":sources,"conflicting":_conflict(sources),"mode":"hybrid" if vector else "lexical"}


def index_document(db,profile_id,filename,data,replace_id=None):
    pages=extract(filename,data)
    size,overlap,_,_,_=options()
    segments=list(chunks(pages,size,overlap))
    vectors=embeddings([text for _,text in segments])
    digest=hashlib.sha256(data).hexdigest()
    db.execute("SELECT id FROM knowledge_profiles WHERE id=%s FOR UPDATE",(profile_id,))
    duplicate=db.execute("SELECT id FROM knowledge_documents WHERE profile_id=%s AND digest=%s",(profile_id,digest)).fetchone()
    if duplicate:
        if replace_id and duplicate["id"]!=replace_id:
            raise KnowledgeError("This content is already indexed in the profile")
        return {"id":duplicate["id"],"duplicate":True}
    if replace_id:
        saved=db.execute("""UPDATE knowledge_documents SET filename=%s,digest=%s,indexed_at=now()
                            WHERE id=%s AND profile_id=%s RETURNING id""",(filename,digest,replace_id,profile_id)).fetchone()
        if not saved:
            raise KnowledgeError("Document not found in this profile")
        db.execute("DELETE FROM knowledge_chunks WHERE document_id=%s",(replace_id,))
    else:
        count=db.execute("SELECT count(*) AS n FROM knowledge_documents WHERE profile_id=%s",(profile_id,)).fetchone()["n"]
        if count>=MAX_DOCUMENTS:
            raise KnowledgeError("Document limit reached for this profile")
        saved=db.execute("INSERT INTO knowledge_documents(profile_id,filename,digest) VALUES (%s,%s,%s) RETURNING id",
                         (profile_id,filename,digest)).fetchone()
    with db.cursor() as cursor:
        cursor.executemany("""INSERT INTO knowledge_chunks(document_id,ordinal,page,body,embedding,embedding_model)
                             VALUES (%s,%s,%s,%s,%s,%s)""",
                           [(saved["id"],i,page,text,vectors[i] if vectors else None,MODEL if vectors else None)
                            for i,(page,text) in enumerate(segments)])
    return {"id":saved["id"],"duplicate":False,"chunks":len(segments),"mode":"hybrid" if vectors else "lexical"}
