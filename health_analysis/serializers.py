from rest_framework import serializers
from .models import AnalysisType, HealthDocument, AnalysisResult, UserAnalysisHistory, UserFavoriteAnalysisType


class AnalysisTypeSerializer(serializers.ModelSerializer):
    """Serializer for analysis types"""
    class Meta:
        model = AnalysisType
        fields = [
            'id', 'name', 'common_names', 'standard_unit', 
            'reference_range_min', 'reference_range_max', 
            'description', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class HealthDocumentSerializer(serializers.ModelSerializer):
    """Serializer for health documents"""
    file_url = serializers.SerializerMethodField()
    
    class Meta:
        model = HealthDocument
        fields = [
            'id', 'file', 'file_url', 'document_type', 'original_filename',
            'file_size', 'processing_status', 'processing_error',
            'ai_verification_status', 'ai_verification_notes',
            'uploaded_at', 'processed_at'
        ]
        read_only_fields = [
            'id', 'document_type', 'file_size', 'processing_status',
            'processing_error', 'ai_verification_status', 'ai_verification_notes',
            'uploaded_at', 'processed_at'
        ]

    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.file.url)
        return None


class AnalysisResultSerializer(serializers.ModelSerializer):
    """Serializer for analysis results"""
    analysis_type_details = AnalysisTypeSerializer(source='analysis_type', read_only=True)
    document_details = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    
    class Meta:
        model = AnalysisResult
        fields = [
            'id', 'analysis_name', 'value', 'unit', 'reference_range',
            'test_date', 'verification_status', 'ai_confidence_score',
            'ai_suggested_name', 'ai_suggested_unit', 'ai_notes',
            'is_verified', 'needs_attention', 'analysis_type_details', 'is_favorite',
            'document_details', 'entry_type', 'entry_source', 'notes',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'verification_status', 'ai_confidence_score',
            'ai_suggested_name', 'ai_suggested_unit', 'ai_notes',
            'is_verified', 'needs_attention', 'entry_type', 'entry_source',
            'created_at', 'updated_at'
        ]

    def get_document_details(self, obj):
        return {
            'id': obj.document.id,
            'original_filename': obj.document.original_filename,
            'uploaded_at': obj.document.uploaded_at
        }

    def get_is_favorite(self, obj):
        request = self.context.get('request')
        if not request or not obj.analysis_type:
            return False
        return UserFavoriteAnalysisType.objects.filter(
            user=request.user,
            analysis_type=obj.analysis_type
        ).exists()


class DocumentUploadSerializer(serializers.ModelSerializer):
    """Serializer for document upload"""
    class Meta:
        model = HealthDocument
        fields = ['file']

    def validate_file(self, value):
        # Check file size (max 10MB)
        if value.size > 10 * 1024 * 1024:
            raise serializers.ValidationError("File size cannot exceed 10MB")
        
        # Check file type
        allowed_types = ['application/pdf', 'image/jpeg', 'image/png', 'image/tiff', 'image/bmp']
        if value.content_type not in allowed_types:
            raise serializers.ValidationError(
                "Only PDF and image files (JPEG, PNG, TIFF, BMP) are allowed"
            )
        
        return value

    def create(self, validated_data):
        file = validated_data['file']
        
        # Determine document type
        document_type = 'pdf' if file.content_type == 'application/pdf' else 'image'
        
        return HealthDocument.objects.create(
            user=self.context['request'].user,
            file=file,
            document_type=document_type,
            original_filename=file.name,
            file_size=file.size
        )


class UserAnalysisHistorySerializer(serializers.ModelSerializer):
    """Serializer for user analysis history"""
    analysis_type_details = AnalysisTypeSerializer(source='analysis_type', read_only=True)
    analysis_result_details = serializers.SerializerMethodField()
    
    class Meta:
        model = UserAnalysisHistory
        fields = [
            'id', 'value', 'unit', 'test_date', 'is_within_range',
            'notes', 'analysis_type_details', 'analysis_result_details',
            'created_at'
        ]
        read_only_fields = ['id', 'created_at']

    def get_analysis_result_details(self, obj):
        return {
            'id': obj.analysis_result.id,
            'verification_status': obj.analysis_result.verification_status,
            'ai_confidence_score': obj.analysis_result.ai_confidence_score
        }


class ManualAnalysisEntrySerializer(serializers.Serializer):
    """Serializer for manual analysis data entry"""
    analysis_name = serializers.CharField(max_length=200, required=False, allow_blank=True, help_text="Name of the analysis (optional)")
    value = serializers.FloatField(help_text="Numeric value of the analysis")
    unit = serializers.CharField(max_length=50, help_text="Unit of measurement")
    reference_range = serializers.CharField(max_length=100, required=False, allow_blank=True, help_text="Normal range (optional)")
    test_date = serializers.DateField(required=False, help_text="Date of the test (defaults to today)")
    analysis_type_id = serializers.IntegerField(required=False, allow_null=True, help_text="ID of existing analysis type (optional)")
    notes = serializers.CharField(required=False, allow_blank=True, help_text="Additional notes (optional)")

    def validate_analysis_type_id(self, value):
        if value is not None:
            try:
                AnalysisType.objects.get(id=value)
            except AnalysisType.DoesNotExist:
                raise serializers.ValidationError("Analysis type not found")
        return value

    def validate_value(self, value):
        if value < 0:
            raise serializers.ValidationError("Value cannot be negative")
        return value


class AnalysisTypeSuggestionSerializer(serializers.ModelSerializer):
    """Serializer for analysis type suggestions"""
    match_score = serializers.FloatField(read_only=True, help_text="Relevance score (0.0-1.0)")
    
    class Meta:
        model = AnalysisType
        fields = [
            'id', 'name', 'common_names', 'standard_unit', 
            'reference_range_min', 'reference_range_max', 
            'description', 'match_score'
        ]
