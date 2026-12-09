from django.conf import settings
from django.db import transaction
from django.urls import reverse
from rest_framework import serializers

from .models import Document, DocumentPdf

MAX_QUERY_LENGTH = 280


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField(
        max_length=255,
        error_messages={
            "required": "PDF faylni tanlang.",
            "invalid": "PDF faylni tanlang.",
            "empty": "Fayl bo‘sh.",
            "max_length": "Fayl nomi 255 belgidan oshmasligi kerak.",
        },
    )

    def validate_file(self, file):
        if file.size > settings.PDF_MAX_BYTES:
            limit = settings.PDF_MAX_BYTES // (1024 * 1024)
            raise serializers.ValidationError(f"PDF fayl {limit} MB dan oshmasligi kerak.")
        if not file.name.lower().endswith(".pdf") or not file.read(1024).startswith(b"%PDF-"):
            raise serializers.ValidationError("Faqat PDF formatidagi fayllar qabul qilinadi.")
        file.seek(0)
        return file

    @transaction.atomic
    def create(self, validated_data):
        file = validated_data["file"]
        document = Document.objects.create(name=file.name)
        DocumentPdf.objects.create(document=document, data=file.read())
        return document


class DocumentSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display")
    pdf_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id", "name", "status", "status_label", "page_count", "searchable_pages", "error", "pdf_url"
        ]

    def get_pdf_url(self, document):
        return reverse("document-pdf", args=[document.pk])


class QuerySerializer(serializers.Serializer):
    q = serializers.CharField(
        max_length=MAX_QUERY_LENGTH,
        error_messages={
            "required": "Qidiruv uchun matn kiriting.",
            "blank": "Qidiruv uchun matn kiriting.",
            "max_length": f"So‘rov {MAX_QUERY_LENGTH} belgidan oshmasligi kerak.",
        },
    )

    def validate_q(self, value):
        if not any(character.isalnum() for character in value):
            raise serializers.ValidationError("Qidiruv uchun harf yoki raqam kiriting.")
        return value
