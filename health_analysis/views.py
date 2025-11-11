import os
import tempfile
import logging
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional
from decimal import Decimal

from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from django.db import transaction
from django.conf import settings
from django.http import FileResponse, Http404
from django.db.models import Q, Max
from django.shortcuts import get_object_or_404

from .models import AnalysisType, HealthDocument, AnalysisResult, UserAnalysisHistory, UserFavoriteAnalysisType
from .serializers import (
    AnalysisTypeSerializer,
    HealthDocumentSerializer,
    AnalysisResultSerializer,
    DocumentUploadSerializer,
    UserAnalysisHistorySerializer,
    ManualAnalysisEntrySerializer,
    AnalysisTypeSuggestionSerializer
)
from .utils import DocumentParser, GeminiVerifier, get_file_type

logger = logging.getLogger(__name__)
@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def add_favorite_analysis_type(request):
    """Mark an analysis type as favorite for the current user"""
    analysis_type_id = request.data.get('analysis_type_id')
    if not analysis_type_id:
        return Response({'error': 'analysis_type_id is required'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        analysis_type = AnalysisType.objects.get(id=analysis_type_id)
        UserFavoriteAnalysisType.objects.get_or_create(user=request.user, analysis_type=analysis_type)
        return Response({'message': 'Added to favorites', 'analysis_type_id': analysis_type_id})
    except AnalysisType.DoesNotExist:
        return Response({'error': 'Analysis type not found'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['DELETE'])
@permission_classes([permissions.IsAuthenticated])
def remove_favorite_analysis_type(request, analysis_type_id):
    """Remove an analysis type from user favorites"""
    deleted, _ = UserFavoriteAnalysisType.objects.filter(user=request.user, analysis_type_id=analysis_type_id).delete()
    if deleted:
        return Response({'message': 'Removed from favorites', 'analysis_type_id': analysis_type_id})
    return Response({'error': 'Favorite not found'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def list_favorite_analysis_types(request):
    """List user's favorite analysis types"""
    favorites = UserFavoriteAnalysisType.objects.filter(user=request.user).select_related('analysis_type')
    data = [
        {
            'analysis_type': AnalysisTypeSerializer(f.analysis_type).data,
            'created_at': f.created_at
        } for f in favorites
    ]
    return Response({'favorites': data, 'total': len(data)})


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


@api_view(['GET', 'PATCH', 'DELETE'])
@permission_classes([permissions.IsAuthenticated])
def analysis_result_detail(request, result_id):
    """
    Retrieve, update, or delete a single AnalysisResult owned by the current user
    """
    # Ensure the object belongs to the requesting user
    analysis_result = get_object_or_404(AnalysisResult, id=result_id, user=request.user)

    if request.method == 'GET':
        serializer = AnalysisResultSerializer(analysis_result, context={'request': request})
        return Response(serializer.data)

    if request.method == 'PATCH':
        try:
            updated_fields = []

            # Validate and apply updates
            if 'analysis_name' in request.data:
                analysis_result.analysis_name = request.data.get('analysis_name') or analysis_result.analysis_name
                updated_fields.append('analysis_name')

            if 'analysis_type_id' in request.data:
                analysis_type_id = request.data.get('analysis_type_id')
                if analysis_type_id is None or analysis_type_id == '':
                    analysis_result.analysis_type = None
                else:
                    try:
                        analysis_type = AnalysisType.objects.get(id=int(analysis_type_id))
                        analysis_result.analysis_type = analysis_type
                    except (AnalysisType.DoesNotExist, ValueError):
                        return Response({'error': 'Invalid analysis_type_id'}, status=status.HTTP_400_BAD_REQUEST)
                updated_fields.append('analysis_type')

            value_changed = False
            unit_changed = False
            date_changed = False

            if 'value' in request.data:
                try:
                    value = float(request.data.get('value'))
                    if value < 0:
                        return Response({'error': 'Value cannot be negative'}, status=status.HTTP_400_BAD_REQUEST)
                    analysis_result.value = value
                    value_changed = True
                    updated_fields.append('value')
                except (TypeError, ValueError):
                    return Response({'error': 'Value must be a number'}, status=status.HTTP_400_BAD_REQUEST)

            if 'unit' in request.data:
                analysis_result.unit = request.data.get('unit') or analysis_result.unit
                unit_changed = True
                updated_fields.append('unit')

            if 'reference_range' in request.data:
                analysis_result.reference_range = request.data.get('reference_range') or ''
                updated_fields.append('reference_range')

            if 'test_date' in request.data:
                raw_date = request.data.get('test_date')
                if raw_date in [None, '', 'null']:
                    analysis_result.test_date = None
                else:
                    try:
                        parsed_date = datetime.strptime(raw_date, '%Y-%m-%d').date()
                        if parsed_date > date.today():
                            return Response({'error': 'Test date cannot be in the future'}, status=status.HTTP_400_BAD_REQUEST)
                        analysis_result.test_date = parsed_date
                    except ValueError:
                        return Response({'error': 'Invalid date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)
                date_changed = True
                updated_fields.append('test_date')

            if 'notes' in request.data:
                analysis_result.notes = request.data.get('notes') or ''
                updated_fields.append('notes')

            # Persist changes
            analysis_result.save(update_fields=['updated_at'] + list(set(updated_fields)))

            # Sync UserAnalysisHistory if relevant fields changed
            if value_changed or unit_changed or date_changed or ('analysis_type_id' in request.data):
                related_histories = UserAnalysisHistory.objects.filter(user=request.user, analysis_result=analysis_result)
                for history in related_histories:
                    if value_changed:
                        history.value = analysis_result.value
                    if unit_changed:
                        history.unit = analysis_result.unit
                    if date_changed:
                        history.test_date = analysis_result.test_date or history.test_date
                    # Recompute within-range if analysis_type present
                    if analysis_result.analysis_type:
                        history.is_within_range = check_if_within_range(analysis_result.value, analysis_result.analysis_type)
                    history.notes = analysis_result.notes
                    history.save()

            serializer = AnalysisResultSerializer(analysis_result, context={'request': request})
            return Response(serializer.data)
        except Exception as e:
            logger.error(f"Error updating analysis result {result_id}: {e}")
            return Response({'error': 'Failed to update analysis result', 'details': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # DELETE
    try:
        # Keep reference to document for potential cleanup
        related_document = analysis_result.document
        entry_type = analysis_result.entry_type

        analysis_result.delete()

        # If this was a manual entry and document is now orphaned, remove it
        removed_orphan_document = False
        try:
            if entry_type == 'manual' and related_document and related_document.analysis_results.count() == 0:
                related_document.delete()
                removed_orphan_document = True
        except Exception:
            pass

        return Response({
            'message': 'ok',
            'deleted_id': result_id,
            'removed_orphan_document': removed_orphan_document
        }, status=status.HTTP_200_OK)
    except Exception as e:
        logger.error(f"Error deleting analysis result {result_id}: {e}")
        return Response({'error': 'Failed to delete analysis result', 'details': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
                    entry_type='document',
                    entry_source='ai_parsed',
                    notes=analysis_item.get('notes', ''),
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
    favorites_only = request.GET.get('favorites_only') in ['1', 'true', 'True']
    
    # Build query
    queryset = AnalysisResult.objects.filter(user=request.user)
    
    if analysis_type_id:
        queryset = queryset.filter(analysis_type_id=analysis_type_id)
    
    if status_filter:
        queryset = queryset.filter(verification_status=status_filter)
    
    # Filter favorites only if requested
    if favorites_only:
        favorite_type_ids = UserFavoriteAnalysisType.objects.filter(user=request.user).values_list('analysis_type_id', flat=True)
        queryset = queryset.filter(analysis_type_id__in=list(favorite_type_ids))

    # Order by favorites first, then by created_at desc
    favorite_type_ids = list(UserFavoriteAnalysisType.objects.filter(user=request.user).values_list('analysis_type_id', flat=True))
    queryset = queryset.order_by('-created_at')
    results = list(queryset[:limit])
    # Stable sort: favorites first
    results.sort(key=lambda r: (0 if (r.analysis_type_id in favorite_type_ids) else 1, ),)
    
    serializer = AnalysisResultSerializer(results, many=True, context={'request': request})
    
    return Response({
        'analysis_results': serializer.data,
        'total': len(serializer.data),
        'filters': {
            'analysis_type': analysis_type_id,
            'status': status_filter,
            'limit': limit,
            'favorites_only': favorites_only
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


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def add_manual_analysis(request):
    """
    Add analysis data manually without uploading a document
    """
    serializer = ManualAnalysisEntrySerializer(data=request.data)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        with transaction.atomic():
            # Get validated data
            data = serializer.validated_data
            analysis_name = data.get('analysis_name', '')
            value = data['value']
            unit = data['unit']
            reference_range = data.get('reference_range', '')
            test_date = data.get('test_date') or date.today()
            analysis_type_id = data.get('analysis_type_id')
            notes = data.get('notes', '')
            
            # Find or create analysis type
            analysis_type = None
            if analysis_type_id:
                try:
                    analysis_type = AnalysisType.objects.get(id=analysis_type_id)
                except AnalysisType.DoesNotExist:
                    pass
            
            # If no analysis type provided, try to find a match using analysis_name
            if not analysis_type and analysis_name:
                analysis_type = find_matching_analysis_type(analysis_name)
            
            # If still no analysis type and no analysis_name, use a default name
            if not analysis_name:
                analysis_name = f"Manual Entry - {value} {unit}"
            
            # Create a virtual document for manual entries
            virtual_document = HealthDocument.objects.create(
                user=request.user,
                file=None,  # No file for manual entries
                document_type='manual',
                original_filename='Manual Entry',
                file_size=0,
                processing_status='completed',
                ai_verification_status='completed',
                extracted_text=f"Manual entry: {analysis_name} = {value} {unit}",
                processed_at=datetime.now()
            )
            
            # Create AnalysisResult
            analysis_result = AnalysisResult.objects.create(
                document=virtual_document,
                user=request.user,
                analysis_type=analysis_type,
                analysis_name=analysis_name,
                value=value,
                unit=unit,
                reference_range=reference_range,
                test_date=test_date,
                entry_type='manual',
                entry_source='user_manual',
                notes=notes,
                verification_status='verified',  # Manual entries are considered verified
                ai_confidence_score=1.0,  # Full confidence for manual entries
                ai_suggested_name=analysis_name,
                ai_suggested_unit=unit,
                ai_notes=notes,
                raw_extracted_text=f"Manual entry: {analysis_name} = {value} {unit}"
            )
            
            # Add to user's analysis history
            if analysis_type:
                UserAnalysisHistory.objects.create(
                    user=request.user,
                    analysis_type=analysis_type,
                    analysis_result=analysis_result,
                    value=value,
                    unit=unit,
                    test_date=test_date,
                    is_within_range=check_if_within_range(value, analysis_type),
                    notes=notes
                )
            
            # Prepare response
            response_data = {
                'message': 'Analysis data added successfully',
                'analysis_result': AnalysisResultSerializer(analysis_result).data,
                'analysis_type_matched': analysis_type is not None,
                'analysis_type': AnalysisTypeSerializer(analysis_type).data if analysis_type else None
            }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
    
    except Exception as e:
        logger.error(f"Error adding manual analysis: {e}")
        return Response({
            'error': 'Failed to add analysis data',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def suggest_analysis_types(request):
    """
    Get analysis type suggestions based on search query
    """
    query = request.GET.get('q', '').strip()
    
    if not query:
        return Response({
            'suggestions': [],
            'message': 'Please provide a search query'
        }, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        # Get all analysis types
        all_types = AnalysisType.objects.all()
        suggestions = []
        
        query_lower = query.lower()
        
        for analysis_type in all_types:
            match_score = 0.0
            
            # Exact name match (highest priority)
            if analysis_type.name.lower() == query_lower:
                match_score = 1.0
            # Partial name match
            elif query_lower in analysis_type.name.lower():
                match_score = 0.8
            # Common names match
            elif any(query_lower in common_name.lower() or common_name.lower() in query_lower 
                    for common_name in analysis_type.common_names):
                match_score = 0.6
            # Description match
            elif query_lower in analysis_type.description.lower():
                match_score = 0.4
            
            if match_score > 0:
                # Add match score to the object
                analysis_type.match_score = match_score
                suggestions.append(analysis_type)
        
        # Sort by match score (highest first)
        suggestions.sort(key=lambda x: x.match_score, reverse=True)
        
        # Limit to top 10 suggestions
        suggestions = suggestions[:10]
        
        serializer = AnalysisTypeSuggestionSerializer(suggestions, many=True)
        
        return Response({
            'suggestions': serializer.data,
            'query': query,
            'total': len(suggestions)
        })
    
    except Exception as e:
        logger.error(f"Error getting analysis type suggestions: {e}")
        return Response({
            'error': 'Failed to get suggestions',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


def calculate_trend_data(user, analysis_type_id: int) -> Optional[Dict]:
    """
    Calculate 6-month trend data for a specific analysis type
    Returns trend information including percentage change and direction
    """
    try:
        analysis_type = AnalysisType.objects.get(id=analysis_type_id)
    except AnalysisType.DoesNotExist:
        return None
    
    # Get the most recent result for this analysis type
    current_result = AnalysisResult.objects.filter(
        user=user,
        analysis_type=analysis_type,
        verification_status='verified'
    ).order_by('-test_date', '-created_at').first()
    
    if not current_result:
        return None
    
    # Calculate 6 months ago date
    six_months_ago = current_result.test_date - timedelta(days=180) if current_result.test_date else date.today() - timedelta(days=180)
    
    # Find the closest result from approximately 6 months ago (within 30 days window)
    previous_result = AnalysisResult.objects.filter(
        user=user,
        analysis_type=analysis_type,
        verification_status='verified',
        test_date__gte=six_months_ago - timedelta(days=30),
        test_date__lte=six_months_ago + timedelta(days=30)
    ).order_by('-test_date', '-created_at').first()
    
    # If no result in the 6-month window, try to find the closest older result
    if not previous_result:
        previous_result = AnalysisResult.objects.filter(
            user=user,
            analysis_type=analysis_type,
            verification_status='verified',
            test_date__lt=six_months_ago
        ).order_by('-test_date', '-created_at').first()
    
    if not previous_result:
        return {
            'analysis_type_id': analysis_type_id,
            'current_value': current_result.value,
            'current_unit': current_result.unit,
            'current_date': current_result.test_date.isoformat() if current_result.test_date else None,
            'previous_value': None,
            'previous_date': None,
            'percentage_change': None,
            'direction': 'insufficient_data',
            'trend_period': '6_months',
            'message': 'Insufficient historical data for trend calculation'
        }
    
    # Calculate percentage change
    if previous_result.value == 0:
        percentage_change = 100.0 if current_result.value > 0 else 0.0
    else:
        percentage_change = ((current_result.value - previous_result.value) / previous_result.value) * 100
    
    # Determine direction
    if abs(percentage_change) < 1.0:  # Less than 1% change
        direction = 'stable'
    elif percentage_change > 0:
        direction = 'up'
    else:
        direction = 'down'
    
    return {
        'analysis_type_id': analysis_type_id,
        'current_value': current_result.value,
        'current_unit': current_result.unit,
        'current_date': current_result.test_date.isoformat() if current_result.test_date else None,
        'previous_value': previous_result.value,
        'previous_date': previous_result.test_date.isoformat() if previous_result.test_date else None,
        'percentage_change': round(percentage_change, 2),
        'direction': direction,
        'trend_period': '6_months'
    }


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_analysis_trend(request, analysis_type_id):
    """
    Get 6-month trend data for a specific analysis type
    """
    try:
        trend_data = calculate_trend_data(request.user, analysis_type_id)
        
        if trend_data is None:
            return Response({
                'error': 'Analysis type not found or no data available',
                'code': 'NO_DATA'
            }, status=status.HTTP_404_NOT_FOUND)
        
        return Response(trend_data)
    
    except Exception as e:
        logger.error(f"Error calculating trend for analysis type {analysis_type_id}: {e}")
        return Response({
            'error': 'Failed to calculate trend data',
            'code': 'CALCULATION_ERROR',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def add_manual_analysis_result(request):
    """
    Add manual analysis data entry
    """
    try:
        # Validate required fields
        required_fields = ['analysis_type_id', 'value', 'unit', 'test_date']
        for field in required_fields:
            if field not in request.data:
                return Response({
                    'error': f'Missing required field: {field}',
                    'code': 'MISSING_FIELD'
                }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate analysis_type_id
        try:
            analysis_type = AnalysisType.objects.get(id=request.data['analysis_type_id'])
        except AnalysisType.DoesNotExist:
            return Response({
                'error': 'Invalid analysis_type_id',
                'code': 'INVALID_ANALYSIS_TYPE'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate value
        try:
            value = float(request.data['value'])
            if value < 0:
                return Response({
                    'error': 'Value cannot be negative',
                    'code': 'INVALID_VALUE'
                }, status=status.HTTP_400_BAD_REQUEST)
        except (ValueError, TypeError):
            return Response({
                'error': 'Value must be a valid number',
                'code': 'INVALID_VALUE'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate test_date
        try:
            test_date = datetime.strptime(request.data['test_date'], '%Y-%m-%d').date()
            if test_date > date.today():
                return Response({
                    'error': 'Test date cannot be in the future',
                    'code': 'INVALID_DATE'
                }, status=status.HTTP_400_BAD_REQUEST)
        except ValueError:
            return Response({
                'error': 'Invalid date format. Use YYYY-MM-DD',
                'code': 'INVALID_DATE'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        with transaction.atomic():
            # Create a virtual document for manual entries
            virtual_document = HealthDocument.objects.create(
                user=request.user,
                file=None,
                document_type='manual',
                original_filename='Manual Entry',
                file_size=0,
                processing_status='completed',
                ai_verification_status='completed',
                extracted_text=f"Manual entry: {analysis_type.name} = {value} {request.data['unit']}",
                processed_at=datetime.now()
            )
            
            # Create AnalysisResult
            analysis_result = AnalysisResult.objects.create(
                document=virtual_document,
                user=request.user,
                analysis_type=analysis_type,
                analysis_name=analysis_type.name,
                value=value,
                unit=request.data['unit'],
                reference_range=f"{analysis_type.reference_range_min}-{analysis_type.reference_range_max} {analysis_type.standard_unit}" if analysis_type.reference_range_min and analysis_type.reference_range_max else '',
                test_date=test_date,
                entry_type='manual',
                entry_source='user_manual',
                notes=request.data.get('notes', ''),
                verification_status='verified',
                ai_confidence_score=1.0,
                ai_suggested_name=analysis_type.name,
                ai_suggested_unit=request.data['unit'],
                ai_notes=request.data.get('notes', ''),
                raw_extracted_text=f"Manual entry: {analysis_type.name} = {value} {request.data['unit']}"
            )
            
            # Add to user's analysis history
            UserAnalysisHistory.objects.create(
                user=request.user,
                analysis_type=analysis_type,
                analysis_result=analysis_result,
                value=value,
                unit=request.data['unit'],
                test_date=test_date,
                is_within_range=check_if_within_range(value, analysis_type),
                notes=request.data.get('notes', '')
            )
            
            # Prepare response
            response_data = {
                'message': 'Data point added successfully',
                'analysis_result': {
                    'id': analysis_result.id,
                    'analysis_name': analysis_result.analysis_name,
                    'value': analysis_result.value,
                    'unit': analysis_result.unit,
                    'test_date': analysis_result.test_date.isoformat(),
                    'verification_status': analysis_result.verification_status,
                    'is_verified': analysis_result.is_verified,
                    'needs_attention': analysis_result.needs_attention,
                    'analysis_type_details': {
                        'id': analysis_type.id,
                        'name': analysis_type.name,
                        'standard_unit': analysis_type.standard_unit,
                        'reference_range_min': analysis_type.reference_range_min,
                        'reference_range_max': analysis_type.reference_range_max
                    },
                    'created_at': analysis_result.created_at.isoformat()
                }
            }
            
            return Response(response_data, status=status.HTTP_201_CREATED)
    
    except Exception as e:
        logger.error(f"Error adding manual analysis result: {e}")
        return Response({
            'error': 'Failed to add data point',
            'code': 'SAVE_ERROR',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def get_latest_analysis_results(request):
    """
    Get only the most recent result for each analysis type
    
    Query Parameters:
    - limit: Number of results to return (default: 50)
    - analysis_type: Filter by specific analysis type ID (optional)
    - favorites_only: If '1' or 'true', return only favorite analysis types (optional)
    - sort_by: Sort by 'test_date' or 'created_at' (default: 'test_date')
    - sort_order: Sort order 'asc' or 'desc' (default: 'desc')
    """
    try:
        # Get query parameters
        limit = int(request.GET.get('limit', 50))
        analysis_type_id = request.GET.get('analysis_type')
        favorites_only = request.GET.get('favorites_only') in ['1', 'true', 'True']
        
        # Sorting parameters
        sort_by = request.GET.get('sort_by', 'test_date')  # 'test_date' or 'created_at'
        sort_order = request.GET.get('sort_order', 'desc')  # 'asc' or 'desc'
        
        # Validate sorting parameters
        if sort_by not in ['test_date', 'created_at']:
            return Response({
                'error': 'Invalid sort_by parameter. Must be "test_date" or "created_at"',
                'code': 'INVALID_SORT_BY'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if sort_order not in ['asc', 'desc']:
            return Response({
                'error': 'Invalid sort_order parameter. Must be "asc" or "desc"',
                'code': 'INVALID_SORT_ORDER'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Build base query
        queryset = AnalysisResult.objects.filter(
            user=request.user,
            verification_status='verified'
        )
        
        # Filter by analysis type if specified
        if analysis_type_id:
            try:
                analysis_type = AnalysisType.objects.get(id=analysis_type_id)
                queryset = queryset.filter(analysis_type=analysis_type)
            except AnalysisType.DoesNotExist:
                return Response({
                    'error': 'Analysis type not found',
                    'code': 'INVALID_ANALYSIS_TYPE'
                }, status=status.HTTP_404_NOT_FOUND)

        # Favorites filter
        favorite_type_ids = list(UserFavoriteAnalysisType.objects.filter(user=request.user).values_list('analysis_type_id', flat=True))
        if favorites_only:
            queryset = queryset.filter(analysis_type_id__in=favorite_type_ids)
        
        # Get the latest result for each analysis type
        latest_results = []
        seen_analysis_types = set()
        
        # Build order_by clause based on user parameters
        order_prefix = '-' if sort_order == 'desc' else ''
        primary_sort = f"{order_prefix}{sort_by}"
        
        # Secondary sort: if sorting by test_date, also sort by created_at; if sorting by created_at, also sort by test_date
        if sort_by == 'test_date':
            secondary_sort = f"{order_prefix}created_at"
        else:  # sort_by == 'created_at'
            secondary_sort = f"{order_prefix}test_date"
        
        # Order results based on user preferences
        ordered_results = queryset.order_by(primary_sort, secondary_sort)
        
        for result in ordered_results:
            if result.analysis_type and result.analysis_type.id not in seen_analysis_types:
                latest_results.append(result)
                seen_analysis_types.add(result.analysis_type.id)
                
                # Stop when we have enough results
                if len(latest_results) >= limit:
                    break
        
        # Sort favorites first by stable sort
        latest_results.sort(key=lambda r: (0 if (r.analysis_type_id in favorite_type_ids) else 1, ))

        # Serialize results
        serialized_results = []
        for result in latest_results:
            serialized_result = {
                'id': result.id,
                'analysis_name': result.analysis_name,
                'value': result.value,
                'unit': result.unit,
                'reference_range': result.reference_range,
                'test_date': result.test_date.isoformat() if result.test_date else None,
                'verification_status': result.verification_status,
                'ai_confidence_score': result.ai_confidence_score,
                'is_verified': result.is_verified,
                'needs_attention': result.needs_attention,
                'is_favorite': result.analysis_type_id in favorite_type_ids,
                'analysis_type_details': {
                    'id': result.analysis_type.id,
                    'name': result.analysis_type.name,
                    'standard_unit': result.analysis_type.standard_unit,
                    'reference_range_min': result.analysis_type.reference_range_min,
                    'reference_range_max': result.analysis_type.reference_range_max
                } if result.analysis_type else None,
                'created_at': result.created_at.isoformat()
            }
            serialized_results.append(serialized_result)
        
        return Response({
            'analysis_results': serialized_results,
            'total': len(serialized_results),
            'filters': {
                'limit': limit,
                'analysis_type': analysis_type_id,
                'favorites_only': favorites_only,
                'sort_by': sort_by,
                'sort_order': sort_order
            }
        })
    
    except Exception as e:
        logger.error(f"Error getting latest analysis results: {e}")
        return Response({
            'error': 'Failed to get latest results',
            'code': 'QUERY_ERROR',
            'details': str(e)
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
