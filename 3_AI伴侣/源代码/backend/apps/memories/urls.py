from django.urls import path

from .views import MemoryDetailView, MemoryListView

urlpatterns = [
    path("", MemoryListView.as_view(), name="memory-list"),
    path("<int:pk>/", MemoryDetailView.as_view(), name="memory-detail"),
]
