from django.db import models
from pgvector.django import VectorField


class Document(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Navbatda"
        INDEXING = "indexing", "Tayyorlanmoqda"
        READY = "ready", "Qidiruvga tayyor"
        FAILED = "failed", "Tayyorlab bo‘lmadi"

    name = models.CharField(max_length=255)
    status = models.CharField(max_length=8, choices=Status, default=Status.QUEUED)
    page_count = models.PositiveIntegerField(default=0)
    searchable_pages = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    indexing_started_at = models.DateTimeField(null=True)


class DocumentPdf(models.Model):
    document = models.OneToOneField(Document, on_delete=models.CASCADE, primary_key=True)
    data = models.BinaryField()


class Passage(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="passages")
    page_number = models.PositiveIntegerField()
    position = models.PositiveIntegerField()
    text = models.TextField()
    embedding = VectorField(dimensions=384)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["document", "page_number", "position"],
                name="unique_passage_position",
            )
        ]
