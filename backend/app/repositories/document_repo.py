from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.db.models.document import Document, DocumentChunk


class DocumentRepository:
    """Data-access layer for user-scoped PDF documents and extracted chunks."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def count_for_user(self, user_id: int) -> int:
        stmt = select(func.count(Document.id)).where(Document.user_id == user_id)
        return int(self.db.execute(stmt).scalar_one())

    def list_for_user(self, user_id: int) -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(desc(Document.created_at), desc(Document.id))
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_for_user(self, user_id: int, document_id: int) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_chunks_for_user(
        self,
        user_id: int,
        document_id: int | None = None,
    ) -> list[tuple[DocumentChunk, str]]:
        """Return (chunk, filename) tuples strictly scoped to `user_id`."""
        stmt = (
            select(DocumentChunk, Document.filename)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.user_id == user_id, Document.user_id == user_id)
        )
        if document_id is not None:
            stmt = stmt.where(DocumentChunk.document_id == document_id)
        stmt = stmt.order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def create_with_chunks(
        self,
        document: Document,
        chunks: list[DocumentChunk],
    ) -> Document:
        self.db.add(document)
        self.db.flush()
        for chunk in chunks:
            chunk.document_id = document.id
        self.db.add_all(chunks)
        self.db.commit()
        self.db.refresh(document)
        return document

    def delete(self, document: Document) -> None:
        self.db.delete(document)
        self.db.commit()
