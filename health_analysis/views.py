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
from django.http import FileResponse, Http404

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
    Returns parsed analysis results for user verification
    Does NOT save to database - use /save-analysis/ endpoint to save verified data
    """
    serializer = DocumentUploadSerializer(data=request.data, context={'request': request})
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        # Save the document temporarily
        document = serializer.save()
        
        # Process the document and get parsed results
        parsed_results = parse_health_document_only(document)
        
        response_data = {
            'message': 'Document uploaded and parsed successfully. Please verify the data before saving.',
            'document_id': document.id,
            'document': HealthDocumentSerializer(document, context={'request': request}).data,
            'parsed_results': parsed_results,
            'total_results': len(parsed_results),
            'next_step': 'Verify the parsed data and use /save-analysis/ endpoint to save to database'
        }
        
        return Response(response_data, status=status.HTTP_200_OK)
    
    except Exception as e:
        logger.error(f"Error processing document: {e}")
        return Response({
            'error': 'Failed to process document',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def save_verified_analysis(request):
    """
    Save verified analysis results to database
    Requires document_id and verified analysis data
    """
    try:
        document_id = request.data.get('document_id')
        analysis_data = request.data.get('analysis_results', [])
        
        if not document_id:
            return Response({
                'error': 'document_id is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if not analysis_data:
            return Response({
                'error': 'analysis_results array is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Get the document
        try:
            document = HealthDocument.objects.get(id=document_id, user=request.user)
        except HealthDocument.DoesNotExist:
            return Response({
                'error': 'Document not found or access denied'
            }, status=status.HTTP_404_NOT_FOUND)
        
        with transaction.atomic():
            saved_results = []
            
            for analysis_item in analysis_data:
                # Validate required fields
                required_fields = ['analysis_name', 'value', 'unit']
                for field in required_fields:
                    if field not in analysis_item:
                        return Response({
                            'error': f'Missing required field: {field}'
                        }, status=status.HTTP_400_BAD_REQUEST)
                
                # Try to match with existing analysis type
                analysis_type = find_matching_analysis_type(analysis_item['analysis_name'])
                
                # Create AnalysisResult
                analysis_result = AnalysisResult.objects.create(
                    document=document,
                    user=request.user,
                    analysis_type=analysis_type,
                    analysis_name=analysis_item['analysis_name'],
                    value=float(analysis_item['value']),
                    unit=analysis_item['unit'],
                    reference_range=analysis_item.get('reference_range', ''),
                    test_date=analysis_item.get('test_date') or extract_test_date(document.extracted_text),
                    verification_status='verified',  # User verified
                    ai_confidence_score=analysis_item.get('ai_confidence_score', 1.0),
                    ai_suggested_name=analysis_item.get('ai_suggested_name', ''),
                    ai_suggested_unit=analysis_item.get('ai_suggested_unit', ''),
                    ai_notes=analysis_item.get('ai_notes', ''),
                    raw_extracted_text=analysis_item.get('raw_text', '')
                )
                
                # Add to user's analysis history
                if analysis_type:
                    UserAnalysisHistory.objects.create(
                        user=request.user,
                        analysis_type=analysis_type,
                        analysis_result=analysis_result,
                        value=float(analysis_item['value']),
                        unit=analysis_item['unit'],
                        test_date=analysis_result.test_date or date.today(),
                        is_within_range=check_if_within_range(
                            float(analysis_item['value']), 
                            analysis_type
                        ) if analysis_type else None
                    )
                
                saved_results.append(
                    AnalysisResultSerializer(analysis_result).data
                )
            
            # Update document status
            document.processing_status = 'completed'
            document.ai_verification_status = 'completed'
            document.processed_at = datetime.now()
            document.save()
            
            return Response({
                'message': 'Analysis results saved successfully',
                'saved_results': saved_results,
                'total_saved': len(saved_results)
            }, status=status.HTTP_201_CREATED)
    
    except Exception as e:
        logger.error(f"Error saving analysis results: {e}")
        return Response({
            'error': 'Failed to save analysis results',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def parse_health_document_only(document: HealthDocument) -> List[Dict]:
    """Parse uploaded health document and return results without saving to DB"""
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
                document.processing_status = 'completed'
                document.processing_error = 'No text could be extracted from the document'
                document.processed_at = datetime.now()
                document.save()
                return []
            
            # Parse analysis results
            parsed_results = parser.parse_analysis_results(extracted_text)
            
            if not parsed_results:
                document.processing_status = 'completed'
                document.processing_error = 'No health analysis results found in document'
                document.processed_at = datetime.now()
                document.save()
                return []
            
            # Process each result with AI verification
            analysis_results = []
            for parsed_result in parsed_results:
                # AI verification
                ai_verification = verifier.verify_analysis_result(parsed_result)
                
                # Prepare result for frontend
                result = {
                    'analysis_name': parsed_result['analysis_name'],
                    'value': parsed_result['value'],
                    'unit': parsed_result['unit'],
                    'reference_range': parsed_result.get('reference_range', ''),
                    'raw_text': parsed_result.get('raw_text', ''),
                    'ai_verification': {
                        'verified': ai_verification['verified'],
                        'confidence': ai_verification['confidence'],
                        'suggested_name': ai_verification['suggested_name'],
                        'suggested_unit': ai_verification['suggested_unit'],
                        'notes': ai_verification['notes']
                    },
                    'editable': True  # Allow user to modify
                }
                
                analysis_results.append(result)
            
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


@api_view(['GET', 'HEAD', 'OPTIONS'])
@permission_classes([permissions.IsAuthenticated])
def serve_document(request, document_id):
    """
    Serve uploaded document with proper headers for iframe embedding
    """
    # Handle OPTIONS request for CORS preflight
    if request.method == 'OPTIONS':
        response = Response()
        return response
    
    try:
        document = HealthDocument.objects.get(id=document_id, user=request.user)
    except HealthDocument.DoesNotExist:
        raise Http404("Document not found or access denied")
    
    file_path = document.file.path
    
    if not os.path.exists(file_path):
        raise Http404("File not found")
    
    # Determine content type
    content_type = 'application/pdf' if document.document_type == 'pdf' else 'image/jpeg'
    
    # For HEAD requests, return headers only
    if request.method == 'HEAD':
        response = Response()
        response['Content-Type'] = content_type
        response['Content-Length'] = os.path.getsize(file_path)
        response['Content-Disposition'] = f'inline; filename="{document.original_filename}"'
        
        return response
    
    # Open file and return with proper headers
    file_handle = open(file_path, 'rb')
    response = FileResponse(file_handle, content_type=content_type)
    
    response['Content-Disposition'] = f'inline; filename="{document.original_filename}"'
    
    # Add additional security headers for better iframe support
    response['Cross-Origin-Embedder-Policy'] = 'unsafe-none'
    response['Cross-Origin-Opener-Policy'] = 'same-origin'
    response['Cross-Origin-Resource-Policy'] = 'cross-origin'
    
    return response
