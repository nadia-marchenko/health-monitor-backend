from django.contrib import admin
from django.utils.html import format_html
from .models import AnalysisType, HealthDocument, AnalysisResult, UserAnalysisHistory


@admin.register(AnalysisType)
class AnalysisTypeAdmin(admin.ModelAdmin):
    """Admin configuration for AnalysisType"""
    list_display = [
        'name', 'standard_unit', 'reference_range_display', 
        'common_names_count', 'created_at'
    ]
    search_fields = ['name', 'standard_unit', 'description']
    list_filter = ['standard_unit', 'created_at']
    readonly_fields = ['created_at', 'updated_at']
    
    fieldsets = (
        (None, {
            'fields': ('name', 'standard_unit', 'description')
        }),
        ('Reference Range', {
            'fields': ('reference_range_min', 'reference_range_max')
        }),
        ('Alternative Names', {
            'fields': ('common_names',),
            'description': 'JSON array of alternative names for this analysis'
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def reference_range_display(self, obj):
        if obj.reference_range_min is not None and obj.reference_range_max is not None:
            return f"{obj.reference_range_min} - {obj.reference_range_max} {obj.standard_unit}"
        return "Not specified"
    reference_range_display.short_description = "Reference Range"
    
    def common_names_count(self, obj):
        return len(obj.common_names) if obj.common_names else 0
    common_names_count.short_description = "Alt Names"


@admin.register(HealthDocument)
class HealthDocumentAdmin(admin.ModelAdmin):
    """Admin configuration for HealthDocument"""
    list_display = [
        'user', 'original_filename', 'document_type', 
        'processing_status', 'file_size_display', 'uploaded_at'
    ]
    list_filter = [
        'document_type', 'processing_status', 
        'ai_verification_status', 'uploaded_at'
    ]
    search_fields = ['user__email', 'original_filename']
    readonly_fields = [
        'file_size', 'uploaded_at', 'processed_at',
        'extracted_text_preview'
    ]
    
    fieldsets = (
        (None, {
            'fields': ('user', 'file', 'original_filename', 'document_type')
        }),
        ('Processing Status', {
            'fields': (
                'processing_status', 'processing_error',
                'ai_verification_status', 'ai_verification_notes'
            )
        }),
        ('File Information', {
            'fields': ('file_size', 'uploaded_at', 'processed_at')
        }),
        ('Extracted Content', {
            'fields': ('extracted_text_preview',),
            'classes': ('collapse',)
        }),
    )
    
    def file_size_display(self, obj):
        if obj.file_size:
            if obj.file_size < 1024:
                return f"{obj.file_size} B"
            elif obj.file_size < 1024 * 1024:
                return f"{obj.file_size // 1024} KB"
            else:
                return f"{obj.file_size // (1024 * 1024)} MB"
        return "Unknown"
    file_size_display.short_description = "File Size"
    
    def extracted_text_preview(self, obj):
        if obj.extracted_text:
            preview = obj.extracted_text[:500]
            if len(obj.extracted_text) > 500:
                preview += "..."
            return format_html('<pre style="white-space: pre-wrap;">{}</pre>', preview)
        return "No text extracted"
    extracted_text_preview.short_description = "Extracted Text (Preview)"


@admin.register(AnalysisResult)
class AnalysisResultAdmin(admin.ModelAdmin):
    """Admin configuration for AnalysisResult"""
    list_display = [
        'user', 'analysis_name', 'value_with_unit', 
        'verification_status', 'ai_confidence_score', 
        'test_date', 'created_at'
    ]
    list_filter = [
        'verification_status', 'analysis_type', 
        'test_date', 'created_at'
    ]
    search_fields = [
        'user__email', 'analysis_name', 
        'ai_suggested_name'
    ]
    readonly_fields = [
        'ai_confidence_score', 'ai_suggested_name', 
        'ai_suggested_unit', 'ai_notes', 
        'created_at', 'updated_at'
    ]
    
    fieldsets = (
        (None, {
            'fields': (
                'user', 'document', 'analysis_type', 
                'analysis_name', 'value', 'unit'
            )
        }),
        ('Additional Information', {
            'fields': ('reference_range', 'test_date', 'raw_extracted_text')
        }),
        ('AI Verification', {
            'fields': (
                'verification_status', 'ai_confidence_score',
                'ai_suggested_name', 'ai_suggested_unit', 'ai_notes'
            ),
            'classes': ('collapse',)
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    actions = ['mark_as_verified', 'mark_as_needs_review']
    
    def value_with_unit(self, obj):
        return f"{obj.value} {obj.unit}"
    value_with_unit.short_description = "Value"
    
    def mark_as_verified(self, request, queryset):
        updated = queryset.update(verification_status='verified')
        self.message_user(
            request, 
            f'Successfully marked {updated} result(s) as verified.'
        )
    mark_as_verified.short_description = "Mark selected results as verified"
    
    def mark_as_needs_review(self, request, queryset):
        updated = queryset.update(verification_status='needs_review')
        self.message_user(
            request, 
            f'Successfully marked {updated} result(s) as needing review.'
        )
    mark_as_needs_review.short_description = "Mark selected results as needing review"


@admin.register(UserAnalysisHistory)
class UserAnalysisHistoryAdmin(admin.ModelAdmin):
    """Admin configuration for UserAnalysisHistory"""
    list_display = [
        'user', 'analysis_type', 'value_with_unit',
        'test_date', 'is_within_range', 'created_at'
    ]
    list_filter = [
        'analysis_type', 'is_within_range', 
        'test_date', 'created_at'
    ]
    search_fields = ['user__email', 'analysis_type__name']
    readonly_fields = ['created_at']
    
    fieldsets = (
        (None, {
            'fields': (
                'user', 'analysis_type', 'analysis_result',
                'value', 'unit', 'test_date'
            )
        }),
        ('Analysis', {
            'fields': ('is_within_range', 'notes')
        }),
        ('Metadata', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )
    
    def value_with_unit(self, obj):
        return f"{obj.value} {obj.unit}"
    value_with_unit.short_description = "Value"
