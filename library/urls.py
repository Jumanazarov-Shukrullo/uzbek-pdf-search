from django.urls import path

from .views import DocumentDetail, DocumentList, Search, home, open_pdf

urlpatterns = [
    path("", home, name="home"),
    path("api/documents/", DocumentList.as_view(), name="document-list"),
    path("api/documents/<int:pk>/", DocumentDetail.as_view(), name="document-detail"),
    path("documents/<int:pk>/pdf/", open_pdf, name="document-pdf"),
    path("api/search/", Search.as_view(), name="search"),
]
