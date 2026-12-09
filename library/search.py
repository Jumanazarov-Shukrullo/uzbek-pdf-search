from django.db.models import F, Window
from django.db.models.functions import RowNumber
from pgvector.django import CosineDistance

from .embeddings import get_encoder
from .models import Document, Passage

RESULT_LIMIT = 10


def similarity_percent(distance):
    return round(100 * min(1.0, max(0.0, 1.0 - distance)), 1)


def find_passages(query):
    (query_embedding,) = get_encoder().encode([query], kind="query")
    ranked = (
        Passage.objects.filter(document__status=Document.Status.READY)
        .annotate(distance=CosineDistance("embedding", query_embedding))
        .annotate(
            page_rank=Window(
                expression=RowNumber(),
                partition_by=[F("document_id"), F("page_number")],
                order_by=[F("distance").asc(), F("position").asc()],
            )
        )
        .filter(page_rank=1)
        .order_by("distance", "document_id", "page_number")
        .values("document_id", "document__name", "page_number", "text", "distance")[:RESULT_LIMIT]
    )
    return [
        {
            "document_id": row["document_id"],
            "file_name": row["document__name"],
            "page_number": row["page_number"],
            "text": row["text"],
            "similarity": similarity_percent(row["distance"]),
        }
        for row in ranked
    ]
