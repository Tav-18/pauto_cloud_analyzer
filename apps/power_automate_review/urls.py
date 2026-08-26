from django.urls import path

from . import views


app_name = "power_automate_review"

urlpatterns = [
    path("", views.upload_view, name="upload"),
    path(
        "select-jsons/<str:pick_id>/",
        views.select_jsons_view,
        name="select_jsons",
    ),
    path(
        "select-desktop-files/<str:pick_id>/",
        views.select_desktop_files_view,
        name="select_desktop_files",
    ),
    path(
        "desktop-evidence/<str:pick_id>/<str:file_id>/",
        views.desktop_evidence_preview_view,
        name="desktop_evidence_preview",
    ),
    path("result/<str:run_id>/", views.result_view, name="result"),
    path(
        "download/<str:run_id>/excel/",
        views.download_excel,
        name="download_excel",
    ),
]