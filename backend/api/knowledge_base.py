from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from services.knowledge_base import KnowledgeBase, _get_kb
from services.knowledge_ingest import knowledge_ingestor
from models.schemas import KBDocumentInput

router = APIRouter()

class IngestUrlRequest(BaseModel):
    url: str
    selector: str = ""
    category: str = "general"


class IngestFileRequest(BaseModel):
    file_path: str
    category: str = "general"


class IngestReviewsRequest(BaseModel):
    platform: str = "all"
    min_rating: Optional[int] = None


class IngestChatsRequest(BaseModel):
    min_frequency: int = 3


class AddSourceRequest(BaseModel):
    source_type: str
    name: str
    config: dict = {}

@router.get("/api/knowledge-base")
async def list_knowledge_base():
    kb = _get_kb()
    docs = kb.get_all_documents()
    return {"total": len(docs), "documents": docs}

@router.post("/api/knowledge-base")
async def add_knowledge_document(doc: KBDocumentInput):
    kb = _get_kb()
    doc_id = kb.add_document(doc.title, doc.content, getattr(doc, 'category', 'general'), doc.tags)
    return {"id": doc_id, "message": "Document added"}

@router.get("/api/knowledge-base/search")
async def search_knowledge_base(q: str, top_k: int = 5, mode: str = "hybrid"):
    kb = _get_kb()
    results = kb.search(q, top_k=top_k, mode=mode)
    return {"query": q, "mode": mode, "total": len(results), "results": results}

@router.delete("/api/knowledge-base/{doc_id}")
async def delete_knowledge_document(doc_id: int):
    kb = _get_kb()
    kb.delete_document(doc_id)
    return {"message": f"Document {doc_id} deleted"}

@router.post("/api/knowledge-base/{doc_id}/rechunk")
async def rechunk_knowledge_document(doc_id: int):
    kb = _get_kb()
    chunk_count = kb.rechunk_document(doc_id)
    if chunk_count == 0:
        return {"doc_id": doc_id, "message": "Document not found or no chunks created", "chunk_count": 0}
    return {"doc_id": doc_id, "message": "Document rechunked", "chunk_count": chunk_count}


@router.post("/api/knowledge-base/ingest/url")
async def ingest_from_url(req: IngestUrlRequest):
    result = knowledge_ingestor.ingest_url(req.url, selector=req.selector, category=req.category)
    return result


@router.post("/api/knowledge-base/ingest/file")
async def ingest_from_file(req: IngestFileRequest):
    result = knowledge_ingestor.ingest_file(req.file_path, category=req.category)
    return result


@router.post("/api/knowledge-base/ingest/reviews")
async def ingest_from_reviews(req: IngestReviewsRequest):
    result = knowledge_ingestor.extract_from_reviews(platform=req.platform, min_rating=req.min_rating)
    return result


@router.post("/api/knowledge-base/ingest/chats")
async def ingest_from_chats(req: IngestChatsRequest):
    result = knowledge_ingestor.extract_from_chats(min_frequency=req.min_frequency)
    return result


@router.get("/api/knowledge-base/ingest/sources")
async def list_ingest_sources():
    sources = knowledge_ingestor.list_sources()
    return {"total": len(sources), "sources": sources}


@router.post("/api/knowledge-base/ingest/sources")
async def add_ingest_source(req: AddSourceRequest):
    source_id = knowledge_ingestor.add_source(req.source_type, req.name, req.config)
    return {"id": source_id, "message": "Source added"}


@router.get("/api/knowledge-base/ingest/history")
async def get_ingest_history(source_id: Optional[int] = None, limit: int = 20):
    history = knowledge_ingestor.get_ingest_history(source_id=source_id, limit=limit)
    return {"total": len(history), "history": history}
