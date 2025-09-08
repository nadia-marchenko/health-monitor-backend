from django.utils.deprecation import MiddlewareMixin
from django.conf import settings


class IframeDocumentMiddleware(MiddlewareMixin):
    """
    Middleware to handle iframe headers for document serving
    """
    
    def process_response(self, request, response):
        # Check if this is a document serving request
        if '/api/health-analysis/document/' in request.path:
            # Set headers to allow iframe embedding
            if settings.DEBUG:
                response['X-Frame-Options'] = 'ALLOWALL'
                # Add CORS headers for cross-origin requests
                response['Access-Control-Allow-Origin'] = 'http://localhost:3000'
                response['Access-Control-Allow-Credentials'] = 'true'
                response['Access-Control-Allow-Methods'] = 'GET, HEAD, OPTIONS'
                response['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
                response['Access-Control-Expose-Headers'] = 'Content-Disposition, Content-Length, Content-Type'
                
                # Additional security headers for better iframe support
                response['Cross-Origin-Embedder-Policy'] = 'unsafe-none'
                response['Cross-Origin-Opener-Policy'] = 'same-origin'
                response['Cross-Origin-Resource-Policy'] = 'cross-origin'
            else:
                response['X-Frame-Options'] = 'SAMEORIGIN'
        
        return response
