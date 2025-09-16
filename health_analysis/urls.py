from django.urls import path
from . import views

urlpatterns = [
    # Document upload and processing
    path('upload/', views.upload_health_document, name='upload_health_document'),
    path('save-analysis/', views.save_verified_analysis, name='save_verified_analysis'),
    
    # Manual analysis entry
    path('add-manual/', views.add_manual_analysis, name='add_manual_analysis'),
    path('suggest-types/', views.suggest_analysis_types, name='suggest_analysis_types'),
    
    # New enhanced endpoints
    path('analysis-results/<int:analysis_type_id>/trend/', views.get_analysis_trend, name='get_analysis_trend'),
    path('analysis-results/manual/', views.add_manual_analysis_result, name='add_manual_analysis_result'),
    path('results/latest/', views.get_latest_analysis_results, name='get_latest_analysis_results'),
    path('results/<int:result_id>/', views.analysis_result_detail, name='analysis_result_detail'),
    # Favorites
    path('favorites/', views.list_favorite_analysis_types, name='list_favorite_analysis_types'),
    path('favorites/add/', views.add_favorite_analysis_type, name='add_favorite_analysis_type'),
    path('favorites/<int:analysis_type_id>/remove/', views.remove_favorite_analysis_type, name='remove_favorite_analysis_type'),
    
    # Document serving
    path('document/<int:document_id>/', views.serve_document, name='serve_document'),
    
    # Analysis types and results
    path('types/', views.list_analysis_types, name='list_analysis_types'),
    path('results/', views.list_user_analyses, name='list_user_analyses'),
    path('history/<int:analysis_type_id>/', views.analysis_history, name='analysis_history'),
    
    # Documents
    path('documents/', views.list_user_documents, name='list_user_documents'),
    
    # Health check
    path('health/', views.health_check, name='health_analysis_health_check'),
    
    # API status check
    path('api-status/', views.check_gemini_api, name='check_gemini_api'),
]
