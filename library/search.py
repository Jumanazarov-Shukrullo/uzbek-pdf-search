from django.contrib.postgres.search import TrigramStrictWordSimilarity
from django.db.models import Case, F, FloatField, Func, TextField, Value, When, Window
from django.db.models.functions import Greatest, Least, Length, Lower, RowNumber
from django.db.models.lookups import GreaterThan
from pgvector.django import CosineDistance

from .embeddings import APOSTROPHE_VARIANTS, APOSTROPHES, get_encoder
from .models import Document, Passage
from .transliteration import CYRILLIC_RANGE, LATIN_RANGE, query_variants

RESULT_LIMIT = 10
SEMANTIC_WEIGHT = 0.65
WORD_WEIGHT = 0.35
TRANSLITERATED_WEIGHT = 0.98


def search_score(query, normalized_text):
    (query_embedding,) = get_encoder().encode([query], kind="query")
    cosine = 1.0 - CosineDistance("embedding", query_embedding)
    semantic = Greatest(Value(0.0), Least(Value(1.0), cosine))
    words = TrigramStrictWordSimilarity(query.lower().translate(APOSTROPHES), normalized_text)
    return SEMANTIC_WEIGHT * semantic + WORD_WEIGHT * words


def letter_count(alphabet):
    letters = Func(
        F("text"), Value(f"[^{alphabet}]"), Value(""), Value("g"),
        function="REGEXP_REPLACE", output_field=TextField(),
    )
    return Length(letters)


def score_for_scripts(query, normalized_text):
    latin_query, cyrillic_query = query_variants(query)
    latin_score = search_score(latin_query, normalized_text)
    if cyrillic_query == latin_query:
        return latin_score

    cyrillic_score = search_score(cyrillic_query, normalized_text)
    if latin_query == query:
        cyrillic_score *= TRANSLITERATED_WEIGHT
    else:
        latin_score *= TRANSLITERATED_WEIGHT

    return Case(
        When(
            GreaterThan(letter_count(CYRILLIC_RANGE), letter_count(LATIN_RANGE)),
            then=cyrillic_score,
        ),
        default=latin_score,
        output_field=FloatField(),
    )


def find_passages(query):
    normalized_text = Func(
        Lower("text"),
        Value(APOSTROPHE_VARIANTS),
        Value("'" * len(APOSTROPHE_VARIANTS)),
        function="TRANSLATE",
        output_field=TextField(),
    )
    ranked = (
        Passage.objects.filter(document__status=Document.Status.READY)
        .annotate(score=score_for_scripts(query, normalized_text))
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
