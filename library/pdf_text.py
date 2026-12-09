import re
import unicodedata
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_PAGES = 400
MAX_PAGE_CHARACTERS = 160_000
MAX_PASSAGES = 4_000
PASSAGE_TOKENS = 180
MIN_BREAK_TOKENS = 125
OVERLAP_TOKENS = 30


class PdfIndexError(Exception):
    pass


def clean_page(text):
    text = unicodedata.normalize("NFKC", text).replace("\x00", "").replace("\u00ad", "")
    text = re.sub(r"(?<=\w)-[ \t]*\r?\n[ \t]*(?=[^\W\d_])", "", text)
    return " ".join(text.split())


def passage_end(text, offsets, start):
    limit = min(start + PASSAGE_TOKENS, len(offsets))
    if limit == len(offsets):
        return limit

    word_break = None
    for index in range(limit, start + MIN_BREAK_TOKENS, -1):
        stop = offsets[index - 1][1]
        if text[stop : stop + 1] == " ":
            if text[stop - 1 : stop] in (".", "!", "?"):
                return index
            if word_break is None:
                word_break = index
    return word_break or limit


def split_page(text, offsets):
    start = 0
    while start < len(offsets):
        end = passage_end(text, offsets, start)
        first_character = offsets[start][0]
        if start:
            space = text.rfind(" ", max(0, first_character - 24), first_character + 1)
            if space != -1:
                first_character = space + 1
        snippet = text[first_character : offsets[end - 1][1]].strip()
        if any(character.isalnum() for character in snippet):
            yield snippet
        if end == len(offsets):
            break
        start = end - OVERLAP_TOKENS


def read_passages(data, encoder):
    chunks = []
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise PdfIndexError("PDF parol bilan himoyalangan. Ochiq nusxasini yuklang.")
        page_count = len(reader.pages)
        if page_count > MAX_PAGES:
            raise PdfIndexError(f"PDF {MAX_PAGES} sahifadan oshmasligi kerak.")
        for page_number, page in enumerate(reader.pages, start=1):
            text = clean_page(page.extract_text() or "")
            if len(text) > MAX_PAGE_CHARACTERS:
                raise PdfIndexError("Sahifada matn juda ko‘p. PDF faylni qismlarga bo‘ling.")
            for position, snippet in enumerate(split_page(text, encoder.offsets(text))):
                chunks.append((page_number, position, snippet))
                if len(chunks) > MAX_PASSAGES:
                    raise PdfIndexError("Hujjatda matn juda ko‘p. PDF faylni qismlarga bo‘ling.")
    except PdfReadError as exc:
        raise PdfIndexError("PDF faylni o‘qib bo‘lmadi. Boshqa nusxasini yuklang.") from exc

    if not chunks:
        raise PdfIndexError("PDFdan matn ajratilmadi. Skaner nusxasi bo‘lsa, avval OCR qiling.")
    return page_count, chunks
