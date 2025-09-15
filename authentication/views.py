from rest_framework import status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from django.contrib.auth import logout
from django.conf import settings
from django.middleware.csrf import get_token
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from .serializers import (
    UserRegistrationSerializer, 
    UserLoginSerializer, 
    UserSerializer,
    PasswordChangeSerializer,
    DeleteAccountSerializer
)
from .models import User


def set_jwt_cookies(response, access_token, refresh_token):
    """Helper function to set JWT tokens in httpOnly cookies"""
    response.set_cookie(
        settings.JWT_AUTH_COOKIE,
        access_token,
        max_age=settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds(),
        httponly=settings.JWT_AUTH_COOKIE_HTTP_ONLY,
        secure=settings.JWT_AUTH_COOKIE_SECURE,
        samesite=settings.JWT_AUTH_COOKIE_SAMESITE,
    )
    response.set_cookie(
        settings.JWT_AUTH_REFRESH_COOKIE,
        refresh_token,
        max_age=settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds(),
        httponly=settings.JWT_AUTH_COOKIE_HTTP_ONLY,
        secure=settings.JWT_AUTH_COOKIE_SECURE,
        samesite=settings.JWT_AUTH_COOKIE_SAMESITE,
    )


def clear_jwt_cookies(response):
    """Helper function to clear JWT cookies"""
    response.delete_cookie(settings.JWT_AUTH_COOKIE)
    response.delete_cookie(settings.JWT_AUTH_REFRESH_COOKIE)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def register(request):
    """User registration endpoint"""
    serializer = UserRegistrationSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        
        # Generate tokens
        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)
        
        # Send welcome email (best-effort, non-blocking of response)
        try:
            context = {
                'user': user,
                'site_name': settings.SITE_NAME,
                'frontend_url': settings.FRONTEND_URL,
            }
            subject = f"Welcome to {settings.SITE_NAME}, {user.first_name}!"
            text_body = render_to_string('emails/welcome.txt', context)
            html_body = render_to_string('emails/welcome.html', context)
            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[user.email],
            )
            msg.attach_alternative(html_body, "text/html")
            msg.send(fail_silently=True)
        except Exception:
            # Do not fail registration if email sending fails
            pass

        # Prepare response
        response_data = {
            'message': 'User registered successfully',
            'user': UserSerializer(user).data
        }
        
        response = Response(response_data, status=status.HTTP_201_CREATED)
        
        # Set cookies
        set_jwt_cookies(response, access_token, refresh_token)
        
        return response
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def login(request):
    """User login endpoint"""
    serializer = UserLoginSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        user = serializer.validated_data['user']
        
        # Generate tokens
        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)
        
        # Prepare response
        response_data = {
            'message': 'Login successful',
            'user': UserSerializer(user).data
        }
        
        response = Response(response_data, status=status.HTTP_200_OK)
        
        # Set cookies
        set_jwt_cookies(response, access_token, refresh_token)
        
        return response
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def logout_view(request):
    """User logout endpoint"""
    try:
        refresh_token = request.COOKIES.get(settings.JWT_AUTH_REFRESH_COOKIE)
        if refresh_token:
            token = RefreshToken(refresh_token)
            token.blacklist()
        
        response = Response({
            'message': 'Logout successful'
        }, status=status.HTTP_200_OK)
        
        # Clear cookies
        clear_jwt_cookies(response)
        
        return response
    except Exception as e:
        response = Response({
            'message': 'Logout successful'
        }, status=status.HTTP_200_OK)
        clear_jwt_cookies(response)
        return response


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def profile(request):
    """Get user profile"""
    serializer = UserSerializer(request.user)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['PUT', 'PATCH'])
@permission_classes([permissions.IsAuthenticated])
def update_profile(request):
    """Update user profile"""
    serializer = UserSerializer(
        request.user, 
        data=request.data, 
        partial=request.method == 'PATCH'
    )
    if serializer.is_valid():
        serializer.save()
        return Response({
            'message': 'Profile updated successfully',
            'user': serializer.data
        }, status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def change_password(request):
    """Change user password"""
    serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
    if serializer.is_valid():
        serializer.save()
        return Response({
            'message': 'Password changed successfully'
        }, status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST', 'DELETE'])
@permission_classes([permissions.IsAuthenticated])
def delete_account(request):
    """Delete the authenticated user's account"""
    serializer = DeleteAccountSerializer(data=request.data or {}, context={'request': request})
    if request.method == 'POST':
        # Validate password when provided via POST
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    else:
        # For DELETE method, attempt to validate if body provided; ignore if no body
        serializer.is_valid(raise_exception=False)

    user = request.user

    # Blacklist refresh token if present
    try:
        refresh_token = request.COOKIES.get(settings.JWT_AUTH_REFRESH_COOKIE)
        if refresh_token:
            token = RefreshToken(refresh_token)
            token.blacklist()
    except Exception:
        pass

    # Delete user account
    user_id = user.id
    user.delete()

    response = Response({
        'message': 'Account deleted successfully',
        'user_id': user_id
    }, status=status.HTTP_200_OK)

    # Clear cookies
    clear_jwt_cookies(response)

    return response


class CustomTokenRefreshView(TokenRefreshView):
    """Custom token refresh view with cookie support"""
    
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get(settings.JWT_AUTH_REFRESH_COOKIE)
        
        if refresh_token:
            request.data['refresh'] = refresh_token
        
        response = super().post(request, *args, **kwargs)
        
        if response.status_code == 200:
            access_token = response.data['access']
            
            # If refresh token rotation is enabled, get new refresh token
            if 'refresh' in response.data:
                new_refresh_token = response.data['refresh']
                set_jwt_cookies(response, access_token, new_refresh_token)
            else:
                # Just update access token cookie
                response.set_cookie(
                    settings.JWT_AUTH_COOKIE,
                    access_token,
                    max_age=settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds(),
                    httponly=settings.JWT_AUTH_COOKIE_HTTP_ONLY,
                    secure=settings.JWT_AUTH_COOKIE_SECURE,
                    samesite=settings.JWT_AUTH_COOKIE_SAMESITE,
                )
            
            # Remove tokens from response body for security
            response.data = {'message': 'Token refreshed successfully'}
        
        return response


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def csrf_token(request):
    """Get CSRF token for frontend"""
    return Response({
        'csrfToken': get_token(request)
    })


@api_view(['GET'])
@permission_classes([permissions.AllowAny])
def health_check(request):
    """Health check endpoint"""
    return Response({
        'status': 'healthy',
        'message': 'Health Monitor API is running'
    }, status=status.HTTP_200_OK)