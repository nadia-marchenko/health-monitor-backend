from django.conf import settings
from django.utils.deprecation import MiddlewareMixin
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


class JWTAuthFromCookieMiddleware(MiddlewareMixin):
    """
    Middleware to extract JWT token from cookies and add it to the Authorization header
    This allows the rest_framework_simplejwt to authenticate users via cookies
    """
    
    def process_request(self, request):
        access_token = request.COOKIES.get(settings.JWT_AUTH_COOKIE)
        
        if access_token:
            # Add the token to the Authorization header
            request.META['HTTP_AUTHORIZATION'] = f'Bearer {access_token}'
        
        return None
