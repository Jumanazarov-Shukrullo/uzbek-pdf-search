import logging
from contextlib import contextmanager
from itertools import batched

from django.db import InterfaceError, OperationalError, connection, transaction
from django.utils import timezone

from .embeddings import get_encoder
from .models import Document, DocumentPdf, Passage
from .pdf_text import PdfIndexError, read_passages

logger = logging.getLogger(__name__)
BATCH_SIZE = 12


@contextmanager
def index_lock(document_id):
    # The lock lives on this PostgreSQL session and is released if the worker exits.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [document_id])
        (acquired,) = cursor.fetchone()
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [document_id])


def index_document(document_id, started_at):
    active = Document.objects.filter(
        pk=document_id, status=Document.Status.INDEXING, indexing_started_at=started_at
    )
    try:
        data = DocumentPdf.objects.values_list("data", flat=True).filter(pk=document_id).first()
        if data is None:
            return
        encoder = get_encoder()
        page_count, chunks = read_passages(data, encoder)
        passages = []
        for batch in batched(chunks, BATCH_SIZE):
            if not active.exists():
                return
            vectors = encoder.encode([text for _, _, text in batch], kind="passage")
            passages.extend(
                Passage(
                    document_id=document_id,
                    page_number=page,
                    position=position,
                    text=text,
                    embedding=vector,
                )
                for (page, position, text), vector in zip(batch, vectors, strict=True)
            )
        with transaction.atomic():
            # Deletion takes the same row lock, so a deleted document cannot reappear.
            document = active.select_for_update().first()
            if document is None:
                return
            Passage.objects.bulk_create(passages, batch_size=200)
            active.update(
                status=Document.Status.READY,
                page_count=page_count,
                searchable_pages=len({passage.page_number for passage in passages}),
                indexing_started_at=None,
            )
    except (OperationalError, InterfaceError):
        raise
    except PdfIndexError as exc:
        active.update(status=Document.Status.FAILED, error=str(exc), indexing_started_at=None)
    except Exception:
        logger.exception("Indexing failed for document %s", document_id)
        active.update(
            status=Document.Status.FAILED,
            error="PDFni tayyorlashda xatolik yuz berdi. Faylni qayta yuklab ko‘ring.",
            indexing_started_at=None,
        )


def index_next():
    pending = Document.objects.filter(status__in=[Document.Status.QUEUED, Document.Status.INDEXING])
    for document_id in pending.order_by("created_at", "pk").values_list("pk", flat=True):
        with index_lock(document_id) as acquired:
            if not acquired:
                continue
            started_at = timezone.now()
            if pending.filter(pk=document_id).update(
                status=Document.Status.INDEXING, indexing_started_at=started_at
            ):
                index_document(document_id, started_at)
                return True
    return False
