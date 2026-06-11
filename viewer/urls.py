from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('upload/', views.upload_pdf, name='upload_pdf'),
    path('viewer/<int:sheet_id>/', views.pdf_viewer, name='pdf_viewer'),
    path('regions/<int:sheet_id>/', views.regions_summary, name='regions_summary'),
    path('process/<int:sheet_id>/', views.process_page, name='process_page'),


    path('roll-correction/<int:job_id>/', views.roll_correction_page, name='roll_correction'),
    path('api/roll-crop-image/<int:job_id>/', views.api_roll_crop_image, name='api_roll_crop_image'),
    path('api/correct-roll/<int:job_id>/', views.api_correct_roll, name='api_correct_roll'),

    # Existing APIs
    path('api/delete-sheet/<int:sheet_id>/', views.delete_sheet, name='delete_sheet'),
    path('api/get-page-image/', views.get_page_image, name='get_page_image'),
    path('api/compute-boundary/', views.compute_boundary, name='compute_boundary'),
    path('api/save-region/', views.save_region, name='save_region'),
    path('api/delete-region/<int:region_id>/', views.delete_region, name='delete_region'),
    path('api/get-regions/<int:sheet_id>/', views.get_regions, name='get_regions'),

    # New processing APIs
    path('api/extract-roll-numbers/<int:sheet_id>/', views.api_extract_roll_numbers, name='api_extract_roll_numbers'),
    path('api/get-images-and-csv/<int:sheet_id>/', views.api_get_images_and_csv, name='api_get_images_and_csv'),
    path('api/job-status/<int:job_id>/', views.api_job_status, name='api_job_status'),
    path('api/download-job/<int:job_id>/', views.api_download_job, name='api_download_job'),
]
