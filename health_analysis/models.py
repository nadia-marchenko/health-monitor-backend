from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import FileExtensionValidator
import uuid
import os

User = get_user_model()


def upload_to(instance, filename):
    """Generate upload path for health documents"""
    ext = filename.split('.')[-1]
    filename = f"{uuid.uuid4()}.{ext}"
    return os.path.join('health_documents', str(instance.user.id), filename)


class AnalysisType(models.Model):
    """Standard health analysis types (Vitamin D, Zinc, etc.)"""
    name = models.CharField(max_length=100, unique=True)
    common_names = models.JSONField(default=list, help_text="Alternative names for this analysis")
    standard_unit = models.CharField(max_length=50, help_text="Standard unit of measurement")
    reference_range_min = models.FloatField(null=True, blank=True)
    reference_range_max = models.FloatField(null=True, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class HealthDocument(models.Model):
    """Uploaded health documents (PDF, images)"""
    DOCUMENT_TYPES = [
        ('pdf', 'PDF Document'),
        ('image', 'Image'),
        ('manual', 'Manual Entry'),
    ]

    PROCESSING_STATUS = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='health_documents')
    file = models.FileField(
        upload_to=upload_to,
        validators=[FileExtensionValidator(allowed_extensions=['pdf', 'jpg', 'jpeg', 'png', 'tiff', 'bmp'])],
        null=True,
        blank=True,
        help_text="File for uploaded documents (null for manual entries)"
    )
    document_type = models.CharField(max_length=10, choices=DOCUMENT_TYPES)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField()
    processing_status = models.CharField(max_length=20, choices=PROCESSING_STATUS, default='pending')
    processing_error = models.TextField(blank=True)
    extracted_text = models.TextField(blank=True)
    ai_verification_status = models.CharField(max_length=20, default='pending')
    ai_verification_notes = models.TextField(blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f"{self.user.email} - {self.original_filename}"


class AnalysisResult(models.Model):
    """Parsed health analysis results from documents"""
    VERIFICATION_STATUS = [
        ('pending', 'Pending Verification'),
        ('verified', 'AI Verified'),
        ('needs_review', 'Needs Manual Review'),
        ('rejected', 'Rejected'),
    ]

    ENTRY_TYPE = [
        ('document', 'Document Parsed'),
        ('manual', 'Manual Entry'),
    ]

    document = models.ForeignKey(HealthDocument, on_delete=models.CASCADE, related_name='analysis_results')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='analysis_results')
    analysis_type = models.ForeignKey(AnalysisType, on_delete=models.CASCADE, null=True, blank=True)
    
    # Parsed data
    analysis_name = models.CharField(max_length=200)
    value = models.FloatField()
    unit = models.CharField(max_length=50)
    reference_range = models.CharField(max_length=100, blank=True)
    test_date = models.DateField(null=True, blank=True)
    
    # Entry tracking
    entry_type = models.CharField(max_length=10, choices=ENTRY_TYPE, default='document')
    entry_source = models.CharField(max_length=100, blank=True, help_text="Source of the data entry (e.g., 'user_manual', 'ai_parsed')")
    notes = models.TextField(blank=True, help_text="Additional notes for manual entries")
    
    # AI verification
    verification_status = models.CharField(max_length=20, choices=VERIFICATION_STATUS, default='pending')
    ai_confidence_score = models.FloatField(null=True, blank=True, help_text="AI confidence 0.0-1.0")
    ai_suggested_name = models.CharField(max_length=200, blank=True)
    ai_suggested_unit = models.CharField(max_length=50, blank=True)
    ai_notes = models.TextField(blank=True)
    
    # Metadata
    raw_extracted_text = models.TextField(blank=True, help_text="Raw text where this result was found")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ['document', 'analysis_name', 'value']

    def __str__(self):
        return f"{self.user.email} - {self.analysis_name}: {self.value} {self.unit}"

    @property
    def is_verified(self):
        return self.verification_status == 'verified'

    @property
    def needs_attention(self):
        return self.verification_status in ['needs_review', 'rejected']


class UserAnalysisHistory(models.Model):
    """User's historical analysis data for tracking trends"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='analysis_history')
    analysis_type = models.ForeignKey(AnalysisType, on_delete=models.CASCADE)
    analysis_result = models.ForeignKey(AnalysisResult, on_delete=models.CASCADE)
    value = models.FloatField()
    unit = models.CharField(max_length=50)
    test_date = models.DateField()
    is_within_range = models.BooleanField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-test_date', '-created_at']
        unique_together = ['user', 'analysis_type', 'test_date', 'value']

    def __str__(self):
        return f"{self.user.email} - {self.analysis_type.name} on {self.test_date}"


class UserFavoriteAnalysisType(models.Model):
    """User's favorite analysis types for quick access in lists"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='favorite_analysis_types')
    analysis_type = models.ForeignKey(AnalysisType, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['user', 'analysis_type']
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} -> {self.analysis_type.name}"
