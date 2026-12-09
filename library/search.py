from django.contrib.postgres.search import TrigramStrictWordSimilarity
from django.db.models import F, Func, TextField, Value, Window
from django.db.models.functions import Greatest, Least, Lower, RowNumber
from pgvector.django import CosineDistance

from .embeddings import APOSTROPHE_VARIANTS, APOSTROPHES, get_encoder
from .models import Document, Passage

RESULT_LIMIT = 10
SEMANTIC_WEIGHT = 0.65
WORD_WEIGHT = 0.35


def find_passages(query):
    (query_embedding,) = get_encoder().encode([query], kind="query")
    cosine = 1.0 - CosineDistance("embedding", query_embedding)
    semantic = Greatest(Value(0.0), Least(Value(1.0), cosine))
    normalized_text = Func(
        Lower("text"),
        Value(APOSTROPHE_VARIANTS),
        Value("'" * len(APOSTROPHE_VARIANTS)),
        function="TRANSLATE",
        output_field=TextField(),
    )
    words = TrigramStrictWordSimilarity(query.lower().translate(APOSTROPHES), normalized_text)
    ranked = (
        Passage.objects.filter(document__status=Document.Status.READY)
        .annotate(score=SEMANTIC_WEIGHT * semantic + WORD_WEIGHT * words)
        .annotate(
            page_rank=Window(
                expression=RowNumber(),
                partition_by=[F("document_id"), F("page_number")],
                order_by=[F("score").desc(), F("position").asc()],
            )
        )
        .filter(page_rank=1)
        .order_by("-score", "document_id", "page_number")
        .values("document_id", "document__name", "page_number", "text", "score")[:RESULT_LIMIT]
    )
    return [
        {
            "document_id": row["document_id"],
            "file_name": row["document__name"],
            "page_number": row["page_number"],
            "text": row["text"],
            "similarity": round(row["score"] * 100, 1),
        }
        for row in ranked
    ]
