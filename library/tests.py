from io import BytesIO
from math import sqrt
from unittest.mock import call, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from pypdf import PdfWriter

from .indexing import index_next
from .models import Document, DocumentPdf, Passage
from .transliteration import query_variants, to_cyrillic, to_latin


def blank_pdf(password=None):
    pdf = PdfWriter()
    pdf.add_blank_page(width=200, height=200)
    if password:
        pdf.encrypt(password)
    buffer = BytesIO()
    pdf.write(buffer)
    return buffer.getvalue()


def vector(similarity):
    return [similarity, sqrt(1 - similarity**2), *([0.0] * 382)]


class DocumentTests(TestCase):
    def test_upload_and_delete_require_csrf_and_keep_the_original(self):
        client = Client(enforce_csrf_checks=True)
        listing = reverse("document-list")
        self.assertEqual(client.post(listing, {}).status_code, 403)
        client.get(reverse("home"))
        headers = {"x-csrftoken": client.cookies["csrftoken"].value}
        data = blank_pdf()
        result = client.post(
            listing, {"file": SimpleUploadedFile("namuna.pdf", data)}, headers=headers
        )
        self.assertEqual(result.status_code, 202)
        self.assertEqual(result.json()["status"], "queued")

        pk = result.json()["id"]
        original = client.get(reverse("document-pdf", args=[pk]))
        self.assertEqual(original.content, data)
        self.assertEqual(original["Content-Type"], "application/pdf")
        self.assertEqual(original["Content-Disposition"], 'inline; filename="namuna.pdf"')
        detail = reverse("document-detail", args=[pk])
        self.assertEqual(client.delete(detail).status_code, 403)
        self.assertEqual(client.delete(detail, headers=headers).status_code, 204)
        self.assertEqual(client.get(reverse("document-pdf", args=[pk])).status_code, 404)
        self.assertFalse(DocumentPdf.objects.filter(pk=pk).exists())

    def test_invalid_upload_does_not_create_a_job(self):
        result = self.client.post(
            reverse("document-list"), {"file": SimpleUploadedFile("x.pdf", b"not a PDF")}
        )
        self.assertEqual(result.status_code, 400)
        self.assertFalse(Document.objects.exists())

    @override_settings(PDF_MAX_BYTES=100)
    def test_rejects_an_oversized_pdf(self):
        result = self.client.post(
            reverse("document-list"), {"file": SimpleUploadedFile("x.pdf", blank_pdf())}
        )
        self.assertEqual(result.status_code, 400)
        self.assertFalse(Document.objects.exists())

    @patch("library.indexing.get_encoder")
    def test_image_only_and_password_protected_files_have_actionable_failures(self, encoder):
        encoder.return_value.offsets.return_value = []
        for data, expected_error in [(blank_pdf(), "OCR"), (blank_pdf("locked"), "parol")]:
            with self.subTest(expected_error=expected_error):
                document = Document.objects.create(name="sample.pdf")
                DocumentPdf.objects.create(document=document, data=data)
                self.assertTrue(index_next())
                document.refresh_from_db()
                self.assertEqual(document.status, Document.Status.FAILED)
                self.assertIn(expected_error, document.error)
        self.assertFalse(Passage.objects.exists())
        self.assertFalse(index_next())

    @patch("library.indexing.read_passages")
    @patch("library.indexing.get_encoder")
    def test_recovered_job_publishes_once_and_deletion_removes_vectors(self, encoder, read):
        document = Document.objects.create(name="namuna.pdf", status=Document.Status.INDEXING)
        DocumentPdf.objects.create(document=document, data=blank_pdf())
        read.return_value = (3, [(1, 0, "birinchi sahifa"), (3, 0, "uchinchi sahifa")])
        encoder.return_value.encode.return_value = [vector(0.9), vector(0.8)]
        self.assertTrue(index_next())
        self.assertFalse(index_next())
        document.refresh_from_db()
        self.assertEqual(document.status, Document.Status.READY)
        self.assertEqual((document.page_count, document.searchable_pages), (3, 2))
        self.assertEqual(
            list(document.passages.order_by("page_number").values_list("page_number", flat=True)),
            [1, 3],
        )
        response = self.client.delete(reverse("document-detail", args=[document.pk]))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Passage.objects.exists())


class SearchTests(TestCase):
    def test_validates_queries_before_model_inference(self):
        for query in ["", "???", "x" * 281]:
            with self.subTest(query=query):
                self.assertEqual(self.client.get(reverse("search"), {"q": query}).status_code, 400)
        self.assertEqual(
            self.client.get(reverse("search"), {"q": "Ta’til"}).json(), {"results": []}
        )

    @patch("library.search.get_encoder")
    def test_ranked_results_use_best_passage_per_ready_page_and_limit_to_ten(self, encoder):
        encoder.return_value.encode.return_value = [vector(1)]
        ready = Document.objects.create(name="asosiy.pdf", status=Document.Status.READY)
        other = Document.objects.create(name="boshqa.pdf", status=Document.Status.READY)
        queued = Document.objects.create(name="navbatdagi.pdf", status=Document.Status.QUEUED)
        Passage.objects.bulk_create(
            [
                Passage(document=ready, page_number=1, position=0, text="zaif", embedding=vector(0.8)),
                Passage(document=ready, page_number=1, position=1, text="eng yaxshi", embedding=vector(0.96)),
                Passage(document=other, page_number=1, position=0, text="ikkinchi", embedding=vector(0.95)),
                Passage(document=queued, page_number=1, position=0, text="navbatda", embedding=vector(0.99)),
                *[
                    Passage(
                        document=ready, page_number=page, position=0, text="parcha",
                        embedding=vector(0.92 - page / 100),
                    )
                    for page in range(2, 13)
                ],
            ]
        )
        response = self.client.get(reverse("search"), {"q": "  zzxx  "})
        encoder.return_value.encode.assert_has_calls(
            [call(["zzxx"], kind="query"), call(["ззхх"], kind="query")]
        )
        self.assertEqual(response.status_code, 200)
        results = response.json()["results"]
        self.assertEqual(len(results), 10)
        for hit, semantic in zip(results, [96, 95, 90, 89, 88, 87, 86, 85, 84, 83], strict=True):
            self.assertAlmostEqual(hit["similarity"], semantic * 0.65, delta=0.051)
        self.assertEqual(results[0]["text"], "eng yaxshi")
        self.assertEqual(results[0]["file_name"], "asosiy.pdf")
        self.assertEqual(results[0]["pdf_url"], reverse("document-pdf", args=[ready.pk]) + "#page=1")
        self.assertEqual(results[1]["file_name"], "boshqa.pdf")
        self.assertEqual([hit["page_number"] for hit in results[2:]], list(range(2, 10)))

    @patch("library.search.get_encoder")
    def test_word_similarity_handles_apostrophe_variants(self, encoder):
        encoder.return_value.encode.return_value = [vector(1)]
        document = Document.objects.create(name="namuna.pdf", status=Document.Status.READY)
        Passage.objects.bulk_create(
            [
                Passage(document=document, page_number=1, position=0, text="ish haqi", embedding=vector(0.9)),
                Passage(document=document, page_number=2, position=0, text="mehnat taʼtili", embedding=vector(0.9)),
            ]
        )
        results = self.client.get(reverse("search"), {"q": "ta’tili"}).json()["results"]
        self.assertEqual([hit["page_number"] for hit in results], [2, 1])
        self.assertEqual([hit["similarity"] for hit in results], [93.5, 58.5])

    @patch("library.search.get_encoder")
    def test_both_query_scripts_find_original_passages_in_a_mixed_library(self, encoder):
        encoder.return_value.encode.return_value = [vector(1)]
        document = Document.objects.create(name="namuna.pdf", status=Document.Status.READY)
        texts = ["mehnat ta’tili", "меҳнат таътили", "иш ҳақи"]
        Passage.objects.bulk_create(
            [
                Passage(document=document, page_number=page, position=0, text=text, embedding=vector(0.9))
                for page, text in enumerate(texts, 1)
            ]
        )

        cases = [
            ("ta’tili", [texts[0], texts[1], texts[2]], [93.5, 91.6, 57.3]),
            ("таътили", [texts[1], texts[0], texts[2]], [93.5, 91.6, 58.5]),
        ]
        for query, expected_texts, expected_scores in cases:
            with self.subTest(query=query):
                results = self.client.get(reverse("search"), {"q": query}).json()["results"]
                self.assertEqual([hit["text"] for hit in results], expected_texts)
                self.assertEqual([hit["similarity"] for hit in results], expected_scores)


class TransliterationTests(SimpleTestCase):
    def test_uzbek_letters_digraphs_and_word_initial_e(self):
        self.assertEqual(
            to_cyrillic("G‘oya, yo‘nalish, yosh, e’tibor va choy"),
            "Ғоя, йўналиш, ёш, эътибор ва чой",
        )
        self.assertEqual(
            to_latin("Ғоя, йўналиш, ёш, эътибор ва чой"),
            "G'oya, yo'nalish, yosh, e'tibor va choy",
        )

    def test_mixed_query_uses_its_dominant_script_for_the_original(self):
        query = "Boeing 787 қаердан учади?"
        self.assertEqual(query_variants(query), ("Boeing 787 qayerdan uchadi?", query))

    def test_non_uzbek_latin_letters_survive_transliteration(self):
        self.assertEqual(to_cyrillic("İ, ı, ſ, K"), "İ, ı, ſ, K")
