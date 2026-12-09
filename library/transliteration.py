import re

from .embeddings import APOSTROPHES

CYRILLIC_RANGE = "\u0400-\u052f"
LATIN_RANGE = "A-Za-z"
CYRILLIC_LETTER = re.compile(f"[{CYRILLIC_RANGE}]")
LATIN_LETTER = re.compile(f"[{LATIN_RANGE}]")
LATIN_PART = re.compile(r"o'|g'|sh|ch|yo(?!')|yu|ya|ye|[a-z]|(?<=[a-z])'(?=[a-z])", re.I | re.ASCII)
LATIN_VOWELS = "aeiou"
CYRILLIC_VOWELS = "аеёиоуўэюя"

TO_CYRILLIC = {
    **dict(zip("abcdefghijklmnopqrstuvwxyz", "абцдефгҳижклмнопқрстувwхйз", strict=True)),
    "sh": "ш", "ch": "ч", "yo": "ё", "yu": "ю", "ya": "я", "ye": "е",
    "o'": "ў", "g'": "ғ", "'": "ъ",
}
TO_LATIN = {
    **dict(zip("абвгдежзийклмнопрстуфхцчшщъыьэюяўқғҳё", [
        "a", "b", "v", "g", "d", "e", "j", "z", "i", "y", "k", "l", "m", "n",
        "o", "p", "r", "s", "t", "u", "f", "x", "ts", "ch", "sh", "shch",
        "'", "i", "", "e", "yu", "ya", "o'", "q", "g'", "h", "yo",
    ], strict=True)),
}


def match_case(text, source):
    if len(source) > 1 and source.isupper():
        return text.upper()
    return text[:1].upper() + text[1:] if source[0].isupper() else text


def to_cyrillic(text):
    def replace(match):
        source = match.group()
        token = source.lower()
        index = match.start()
        previous = text[index - 1].lower() if index else ""
        if token == "e" and (not previous.isalpha() or previous in LATIN_VOWELS):
            return match_case("э", source)
        return match_case(TO_CYRILLIC[token], source)

    return LATIN_PART.sub(replace, text.translate(APOSTROPHES))


def to_latin(text):
    def replace(match):
        source = match.group()
        token = source.lower()
        index = match.start()
        previous = text[index - 1].lower() if index else ""
        if token == "е" and (not previous.isalpha() or previous in CYRILLIC_VOWELS + "ъь"):
            return match_case("ye", source)
        return match_case(TO_LATIN.get(token, source), source)

    return CYRILLIC_LETTER.sub(replace, text)


def query_variants(query):
    if len(CYRILLIC_LETTER.findall(query)) > len(LATIN_LETTER.findall(query)):
        return to_latin(query), query
    return query, to_cyrillic(query)
