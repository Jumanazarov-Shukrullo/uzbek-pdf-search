from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import content_disposition_header
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_safe
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Document, DocumentPdf
from .search import find_passages
from .serializers import MAX_QUERY_LENGTH, DocumentSerializer, QuerySerializer, UploadSerializer


@require_safe
def home(request):
    return render(request, "library/home.html", {"max_query_length": MAX_QUERY_LENGTH})


@method_decorator(csrf_protect, name="dispatch")
class DocumentList(APIView):
    parser_classes = [MultiPartParser]

    def get(self, request):
        documents = Document.objects.order_by("-created_at", "-pk")
        return Response(
            DocumentSerializer(documents, many=True).data,
            headers={"Cache-Control": "private, no-store"},
        )

    def post(self, request):
        upload = UploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        document = upload.save()
        return Response(DocumentSerializer(document).data, status=status.HTTP_202_ACCEPTED)


@method_decorator(csrf_protect, name="dispatch")
class DocumentDetail(APIView):
    @transaction.atomic
    def delete(self, request, pk):
        document = Document.objects.select_for_update().filter(pk=pk).first()
        if document is None:
            return Response({"detail": "Hujjat topilmadi."}, status=status.HTTP_404_NOT_FOUND)
        document.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@require_safe
def open_pdf(request, pk):
    pdf = get_object_or_404(DocumentPdf.objects.select_related("document"), pk=pk)
    return HttpResponse(
        b"" if request.method == "HEAD" else bytes(pdf.data),
        content_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition_header(False, pdf.document.name),
            "Content-Length": len(pdf.data),
            "Cache-Control": "private, no-store",
        },
    )


class Search(APIView):
    def get(self, request):
        form = QuerySerializer(data=request.query_params)
        form.is_valid(raise_exception=True)
        if not Document.objects.filter(status=Document.Status.READY).exists():
            return Response({"results": []})
        results = find_passages(form.validated_data["q"])
        for hit in results:
            hit["pdf_url"] = (
                reverse("document-pdf", args=[hit["document_id"]]) + f"#page={hit['page_number']}"
            )
        return Response({"results": results}, headers={"Cache-Control": "private, no-store"})
