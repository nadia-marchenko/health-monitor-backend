import os
import tempfile
import logging
from datetime import datetime, date
from typing import List, Dict

from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from django.db import transaction
from django.conf import settings

from .models import AnalysisType, HealthDocument, AnalysisResult, UserAnalysisHistory
from .serializers import (
    AnalysisTypeSerializer,
    HealthDocumentSerializer,
    AnalysisResultSerializer,
    DocumentUploadSerializer,
    UserAnalysisHistorySerializer
)
from .utils import DocumentParser, GeminiVerifier, get_file_type

logger = logging.getLogger(__name__)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
@parser_classes([MultiPartParser, FormParser])
def upload_health_document(request):
    """
    Upload and parse health document (PDF or image)
    Returns parsed analysis results after AI verification
    """
    serializer = DocumentUploadSerializer(data=request.data, context={'request': request})
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        with transaction.atomic():
            # Save the document
            document = serializer.save()
            
            # Process the document
            results = process_health_document(document)
            
            response_data = {
                'message': 'Document uploaded and processed successfully',
                'document': HealthDocumentSerializer(document, context={'request': request}).data,
                'analysis_results': results,
                'total_results': len(results)
            }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
    
    except Exception as e:
        logger.error(f"Error processing document: {e}")
        return Response({
            'error': 'Failed to process document',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def process_health_document(document: HealthDocument) -> List[Dict]:
    """Process uploaded health document and extract analysis results"""
    parser = DocumentParser()
    verifier = GeminiVerifier()
    
    try:
        # Update processing status
        document.processing_status = 'processing'
        document.save()
        
        # Create temporary file for processing
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{document.file.name.split('.')[-1]}") as temp_file:
            # Copy uploaded file to temp location
            for chunk in document.file.chunks():
                temp_file.write(chunk)
            temp_file_path = temp_file.name
        
        try:
            # Extract text based on file type
            if document.document_type == 'pdf':
                extracted_text = parser.extract_text_from_pdf(temp_file_path)
            else:
                extracted_text = parser.extract_text_from_image(temp_file_path)
            
            # Save extracted text
            document.extracted_text = extracted_text
            
            if not extracted_text.strip():
                raise Exception("No text could be extracted from the document")
            
            # Parse analysis results
            parsed_results = parser.parse_analysis_results(extracted_text)
            
            if not parsed_results:
                document.processing_status = 'completed'
                document.processing_error = 'No health analysis results found in document'
                document.processed_at = datetime.now()
                document.save()
                return []
            
            # Process each result
            analysis_results = []
            for parsed_result in parsed_results:
                # AI verification
                ai_verification = verifier.verify_analysis_result(parsed_result)
                
                # Try to match with existing analysis type
                analysis_type = find_matching_analysis_type(
                    ai_verification.get('suggested_name', parsed_result['analysis_name'])
                )
                
                # Create AnalysisResult
                analysis_result = AnalysisResult.objects.create(
                    document=document,
                    user=document.user,
                    analysis_type=analysis_type,
                    analysis_name=parsed_result['analysis_name'],
                    value=parsed_result['value'],
                    unit=parsed_result['unit'],
                    reference_range=parsed_result.get('reference_range', ''),
                    test_date=extract_test_date(extracted_text),
                    verification_status='verified' if ai_verification['verified'] else 'needs_review',
                    ai_confidence_score=ai_verification['confidence'],
                    ai_suggested_name=ai_verification['suggested_name'],
                    ai_suggested_unit=ai_verification['suggested_unit'],
                    ai_notes=ai_verification['notes'],
                    raw_extracted_text=parsed_result.get('raw_text', '')
                )
                
                # Add to user's analysis history if verified
                if ai_verification['verified'] and analysis_type:
                    UserAnalysisHistory.objects.create(
                        user=document.user,
                        analysis_type=analysis_type,
                        analysis_result=analysis_result,
                        value=parsed_result['value'],
                        unit=ai_verification['suggested_unit'] or parsed_result['unit'],
                        test_date=analysis_result.test_date or date.today(),
                        is_within_range=check_if_within_range(
                            parsed_result['value'], 
                            analysis_type
                        ) if analysis_type else None
                    )
                
                analysis_results.append(
                    AnalysisResultSerializer(analysis_result).data
                )
            
            # Update document status
            document.processing_status = 'completed'
            document.ai_verification_status = 'completed'
            document.processed_at = datetime.now()
            document.save()
            
            return analysis_results
        
        finally:
            # Clean up temporary file
            if os.path.exists(temp_file_path):
                os.remove(temp_file_path)
    
    except Exception as e:
        # Update document with error
        document.processing_status = 'failed'
        document.processing_error = str(e)
        document.processed_at = datetime.now()
        document.save()
        logger.error(f"Error processing document {document.id}: {e}")
        raise


def find_matching_analysis_type(analysis_name: str) -> AnalysisType:
    """Find matching analysis type from database"""
    if not analysis_name:
        return None
    
    analysis_name_lower = analysis_name.lower().strip()
    
    # Try exact match first
    try:
        return AnalysisType.objects.get(name__iexact=analysis_name)
    except AnalysisType.DoesNotExist:
        pass
    
    # Try partial match with name
    for analysis_type in AnalysisType.objects.all():
        if analysis_name_lower in analysis_type.name.lower():
            return analysis_type
        
        # Check common names
        for common_name in analysis_type.common_names:
            if analysis_name_lower in common_name.lower() or common_name.lower() in analysis_name_lower:
                return analysis_type
    
    return None


def extract_test_date(text: str) -> date:
    """Extract test date from document text"""
    import re
    from datetime import datetime
    
    # Common date patterns
    date_patterns = [
        r'(\d{1,2}[/-]\d{1,2}[/-]\d{4})',
        r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})',
        r'(\d{1,2}\s+\w+\s+\d{4})',
    ]
    
    for pattern in date_patterns:
        matches = re.findall(pattern, text)
        for match in matches:
            try:
                # Try different date formats
                for fmt in ['%m/%d/%Y', '%d/%m/%Y', '%Y-%m-%d', '%Y/%m/%d', '%d %B %Y', '%d %b %Y']:
                    try:
                        parsed_date = datetime.strptime(match, fmt).date()
                        # Only return recent dates (within last 5 years)
                        if (date.today() - parsed_date).days < 1825:
                            return parsed_date
                    except ValueError:
                        continue
            except:
                continue
    
    # If no date found, return today's date
    return date.today()


def check_if_within_range(value: float, analysis_type: AnalysisType) -> bool:
    """Check if value is within normal reference range"""
    if not analysis_type or not analysis_type.reference_range_min or not analysis_type.reference_range_max:
        return None
    
    return analysis_type.reference_range_min <= value <= analysis_type.reference_range_max


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def list_analysis_types(request):
    """Get list of all available analysis types"""
    analysis_types = AnalysisType.objects.all()
    serializer = AnalysisTypeSerializer(analysis_types, many=True)
    
    return Response({
        'analysis_types': serializer.data,
        'total': len(serializer.data)
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def list_user_analyses(request):
    """Get list of user's analysis results"""
    # Get query parameters
    analysis_type_id = request.GET.get('analysis_type')
    status_filter = request.GET.get('status')  # verified, needs_review, pending
    limit = int(request.GET.get('limit', 50))
    
    # Build query
    queryset = AnalysisResult.objects.filter(user=request.user)
    
    if analysis_type_id:
        queryset = queryset.filter(analysis_type_id=analysis_type_id)
    
    if status_filter:
        queryset = queryset.filter(verification_status=status_filter)
    
    # Limit results
    queryset = queryset.order_by('-created_at')[:limit]
    
    serializer = AnalysisResultSerializer(queryset, many=True)
    
    return Response({
        'analysis_results': serializer.data,
        'total': len(serializer.data),
        'filters': {
            'analysis_type': analysis_type_id,
            'status': status_filter,
            'limit': limit
        }
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def list_user_documents(request):
    """Get list of user's uploaded documents"""
    documents = HealthDocument.objects.filter(user=request.user).order_by('-uploaded_at')
    serializer = HealthDocumentSerializer(documents, many=True, context={'request': request})
    
    return Response({
        'documents': serializer.data,
        'total': len(serializer.data)
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def analysis_history(request, analysis_type_id):
    """Get user's history for a specific analysis type"""
    try:
        analysis_type = AnalysisType.objects.get(id=analysis_type_id)
    except AnalysisType.DoesNotExist:
        return Response({
            'error': 'Analysis type not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    history = UserAnalysisHistory.objects.filter(
        user=request.user,
        analysis_type=analysis_type
    ).order_by('-test_date')
    
    serializer = UserAnalysisHistorySerializer(history, many=True)
    
    return Response({
        'analysis_type': AnalysisTypeSerializer(analysis_type).data,
        'history': serializer.data,
        'total': len(serializer.data)
    })


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def health_check(request):
    """Health check endpoint for the health analysis service"""
    return Response({
        'status': 'healthy',
        'service': 'health_analysis',
        'message': 'Health Analysis API is running',
        'features': {
            'document_parsing': True,
            'ai_verification': hasattr(settings, 'GEMINI_API_KEY') and bool(settings.GEMINI_API_KEY),
            'supported_formats': ['PDF', 'JPEG', 'PNG', 'TIFF', 'BMP']
        }
    })


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def check_gemini_api(request):
    """Check Gemini API status and available models"""
    verifier = GeminiVerifier()
    api_status = verifier.check_api_status()
    
    return Response({
        'gemini_api_status': api_status,
        'api_key_configured': bool(getattr(settings, 'GEMINI_API_KEY', None)),
        'model_initialized': verifier.model is not None
    })
