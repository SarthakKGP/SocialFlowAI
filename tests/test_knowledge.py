from pathlib import Path

import pytest
from pypdf import PdfWriter

from backend.conversation_ai import LeadFields,ReplyDecision,render
from backend.knowledge import KnowledgeError,chunks,extract


def test_text_csv_and_chunk_overlap():
    assert extract("brief.md",b"  A  fact\r\n\r\nOther fact")==[(None,"A fact\nOther fact")]
    assert extract("items.csv",b"Code,Price\nX-9,USD 20")==[(None,"Code: X-9; Price: USD 20")]
    text="x"*400
    result=list(chunks([(2,text)],160,20))
    assert [len(value) for _,value in result]==[160,160,120]
    assert all(page==2 for page,_ in result)


@pytest.mark.parametrize(("filename","data"),[("script.exe",b"bad"),("file.txt",b"\0binary"),("file.csv",b"Code,Price\nX-9"),("file.pdf",b"not pdf")])
def test_invalid_upload(filename,data):
    with pytest.raises(KnowledgeError):
        extract(filename,data)


def test_pdf_pages_and_ocr_error():
    sample=Path(__file__).resolve().parents[1]/"examples"/"knowledge_hub"/"hours.pdf"
    assert extract("hours.pdf",sample.read_bytes())==[(1,"Operating hours: Tuesday to Saturday, 10 AM to 5 PM.")]
    import io
    buffer=io.BytesIO()
    writer=PdfWriter()
    writer.add_blank_page(width=300,height=300)
    writer.write(buffer)
    with pytest.raises(KnowledgeError,match="OCR"):
        extract("scan.pdf",buffer.getvalue())


def test_model_can_select_only_retrieved_business_evidence():
    result=ReplyDecision(intent="course_question",needs_human=False,facts=[],lead=LeadFields(),evidence_ref=1)
    sources=[{"ref":1,"text":"Pickup is available on Friday."}]
    assert render(result,{},retrieval={"sources":sources})==("Pickup is available on Friday.",False)
    assert render(result,{},retrieval={"sources":[]})[1]
    assert "conflicting" in render(result,{},retrieval={"sources":sources,"conflicting":True})[0]
