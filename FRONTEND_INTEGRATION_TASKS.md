# Frontend Integration Tasks for Health Monitor Backend

This document provides a comprehensive list of tasks for integrating a frontend application with the Health Monitor Django backend API.

## Prerequisites
- Backend server running at `http://localhost:8000`
- Frontend can make HTTP requests with cookies
- Understanding of JWT authentication flow

## 1. Environment & Initial Setup

### Task 1.1: Configure API Base URL
- Set up environment variable for API base URL
- **Development**: `http://localhost:8000`
- **Production**: Your deployed backend URL
- Create constants file with API endpoints

```javascript
// config/api.js
export const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000';
export const API_ENDPOINTS = {
  AUTH: {
    REGISTER: '/api/auth/register/',
    LOGIN: '/api/auth/login/',
    LOGOUT: '/api/auth/logout/',
    REFRESH: '/api/auth/refresh/',
    PROFILE: '/api/auth/profile/',
    CHANGE_PASSWORD: '/api/auth/change-password/',
    CSRF: '/api/auth/csrf/',
  }
};
```

### Task 1.2: HTTP Client Configuration
- Configure HTTP client (axios/fetch) to include cookies
- Set up request/response interceptors
- Handle automatic token refresh

```javascript
// services/api.js
import axios from 'axios';

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true, // Important: Include cookies in requests
  headers: {
    'Content-Type': 'application/json',
  },
});
```

## 2. Authentication State Management

### Task 2.1: Create Authentication Context
- Set up React Context or Redux store for auth state
- Track: `user`, `isAuthenticated`, `isLoading`
- Provide auth methods: `login`, `logout`, `register`, `checkAuth`

### Task 2.2: Implement Auth Service
- Create service functions for all auth endpoints
- Handle HTTP responses and errors
- Parse user data from responses

```javascript
// services/authService.js
export const authService = {
  register: async (userData) => {
    const response = await api.post('/api/auth/register/', userData);
    return response.data;
  },
  
  login: async (credentials) => {
    const response = await api.post('/api/auth/login/', credentials);
    return response.data;
  },
  
  logout: async () => {
    await api.post('/api/auth/logout/');
  },
  
  getProfile: async () => {
    const response = await api.get('/api/auth/profile/');
    return response.data;
  },
  
  refreshToken: async () => {
    await api.post('/api/auth/refresh/');
  }
};
```

## 3. Authentication Flow Implementation

### Task 3.1: Login Component
- Create login form with email and password fields
- Implement form validation
- Handle login success/error states
- Redirect after successful login

**Required fields:**
- `email` (string, required)
- `password` (string, required)

**Response handling:**
- Success: User object + automatic cookie setting
- Error: Display validation errors

### Task 3.2: Registration Component  
- Create registration form with all required fields
- Implement password confirmation validation
- Handle registration success/error states
- Auto-login after successful registration

**Required fields:**
- `username` (string, required)
- `email` (string, required)
- `first_name` (string, required)
- `last_name` (string, required)
- `password` (string, required)
- `password_confirm` (string, required)

### Task 3.3: Logout Functionality
- Implement logout button/function
- Clear local auth state
- Redirect to login page
- Handle logout API call

### Task 3.4: Protected Routes
- Create route protection wrapper/guard
- Check authentication status
- Redirect unauthenticated users to login
- Handle loading states during auth checks

## 4. Token Management

### Task 4.1: Automatic Token Refresh
- Implement axios interceptor for 401 responses
- Automatically call refresh endpoint
- Retry original request after refresh
- Handle refresh failures (logout user)

```javascript
// Response interceptor for token refresh
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401) {
      try {
        await authService.refreshToken();
        // Retry original request
        return api.request(error.config);
      } catch (refreshError) {
        // Refresh failed - logout user
        authContext.logout();
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);
```

### Task 4.2: Auth State Persistence
- Check authentication status on app load
- Call `/api/auth/profile/` to verify auth
- Handle cases where cookies exist but are invalid
- Implement loading states during auth check

## 5. User Profile Management

### Task 5.1: Profile Display Component
- Show user information (name, email, username)
- Display account creation date
- Show email verification status

### Task 5.2: Profile Edit Component
- Create form to update profile information
- Handle partial updates (PATCH requests)
- Validate email format and uniqueness
- Update local auth state after successful edit

**Editable fields:**
- `first_name`
- `last_name`
- `username`
- `email`

### Task 5.3: Password Change Component
- Create form with old and new password fields
- Implement password confirmation
- Handle password validation errors
- Show success message after change

**Required fields:**
- `old_password`
- `new_password`
- `new_password_confirm`

## 6. Error Handling & User Experience

### Task 6.1: Error Message Display
- Create reusable error component
- Handle field-specific validation errors
- Display general API errors
- Style error messages appropriately

### Task 6.2: Loading States
- Implement loading indicators for API calls
- Disable forms during submission
- Show skeleton loaders where appropriate
- Handle slow network conditions

### Task 6.3: Success Feedback
- Show success messages for actions
- Implement toast notifications
- Provide clear feedback for user actions
- Auto-dismiss messages after timeout

## 7. Security Implementation

### Task 7.1: Input Validation
- Validate all form inputs on frontend
- Sanitize user inputs
- Implement email format validation
- Add password strength requirements

### Task 7.2: CSRF Protection (Optional)
- Fetch CSRF token from `/api/auth/csrf/`
- Include in forms if needed
- Generally not required for API-only usage

### Task 7.3: Secure Headers
- Ensure your frontend sets proper headers
- Handle CORS properly
- Don't expose sensitive data in localStorage

## 8. Testing & Development

### Task 8.1: API Integration Tests
- Test all authentication endpoints
- Verify cookie handling works correctly
- Test token refresh flow
- Test error scenarios (network failures, invalid data)

### Task 8.2: User Flow Testing
- Test complete registration → login → logout flow
- Test profile updates and password changes
- Test automatic logout on token expiry
- Test navigation with protected routes

### Task 8.3: Development Tools
- Set up API debugging tools
- Log authentication state changes
- Monitor network requests for debugging
- Create development auth bypass (optional)

## 9. Production Considerations

### Task 9.1: Environment Configuration
- Set production API URLs
- Configure proper CORS origins in backend
- Update cookie settings for HTTPS
- Set up error monitoring

### Task 9.2: Performance Optimization
- Implement request caching where appropriate
- Optimize bundle size for auth components
- Lazy load authentication pages
- Minimize unnecessary API calls

## 10. Advanced Features (Optional)

### Task 10.1: Remember Me Functionality
- The backend already handles long-lived refresh tokens
- No additional frontend implementation needed
- Tokens automatically refresh for 7 days

### Task 10.2: Multi-tab Synchronization
- Sync auth state across browser tabs
- Use localStorage events or BroadcastChannel
- Handle logout from one tab affecting others

### Task 10.3: OAuth Integration Preparation
- Design auth flow to support multiple providers
- Create provider selection UI
- Structure code for easy OAuth addition

## Common Pitfalls to Avoid

1. **Not including credentials**: Always set `withCredentials: true` or `credentials: 'include'`
2. **Ignoring CORS**: Ensure backend CORS_ALLOWED_ORIGINS includes your frontend URL
3. **No error handling**: Always handle network and API errors gracefully
4. **Exposing tokens**: Don't try to access httpOnly cookies from JavaScript
5. **No loading states**: Always show loading indicators during API calls
6. **Infinite refresh loops**: Prevent refresh endpoint from triggering itself in interceptors

## Testing Endpoints

Use these curl commands to test backend functionality:

```bash
# Health check
curl http://localhost:8000/api/auth/health/

# Register user
curl -X POST http://localhost:8000/api/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{"username":"test","email":"test@example.com","first_name":"Test","last_name":"User","password":"testpass123","password_confirm":"testpass123"}' \
  -c cookies.txt

# Login
curl -X POST http://localhost:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"testpass123"}' \
  -c cookies.txt

# Get profile (using cookies)
curl http://localhost:8000/api/auth/profile/ \
  -b cookies.txt

# Refresh token
curl -X POST http://localhost:8000/api/auth/refresh/ \
  -b cookies.txt

# Logout
curl -X POST http://localhost:8000/api/auth/logout/ \
  -b cookies.txt
```

## Summary

This backend provides a complete authentication system with:
- ✅ JWT tokens in secure httpOnly cookies
- ✅ Automatic token refresh
- ✅ bcrypt password hashing
- ✅ CORS configured for frontend integration
- ✅ Comprehensive user management
- ✅ Production-ready security settings

The frontend primarily needs to:
1. Configure HTTP client with credentials
2. Implement auth state management
3. Create UI components for auth flows
4. Handle errors and loading states
5. Set up automatic token refresh

The backend handles all the complex security aspects automatically!
