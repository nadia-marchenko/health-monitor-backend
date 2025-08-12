# Health Monitor Backend

A Django REST API backend with JWT authentication, health analysis document parsing, and AI-powered verification.

## Features

### Authentication & Security
- **JWT Authentication**: Access and refresh tokens with automatic rotation
- **Secure Cookies**: httpOnly, Secure, SameSite=Strict cookies for token storage
- **bcrypt Password Hashing**: Industry-standard password security
- **CORS Support**: Configured for frontend integration
- **User Management**: Registration, login, profile management, password change
- **Django Built-in Auth**: Extensible authentication system ready for OAuth providers

### Health Analysis
- **Document Upload**: Support for PDF and image files (JPEG, PNG, TIFF, BMP)
- **OCR Processing**: Automatic text extraction from medical documents
- **AI Verification**: Google Gemini integration for data validation
- **Health Data Parsing**: Extract values for Vitamin D, B12, Iron, Zinc, and more
- **Analysis History**: Track health metrics over time
- **Reference Ranges**: Built-in normal ranges for common lab tests

## Quick Start

### 1. Setup Environment

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure Environment

Create `.env` file with:
```env
DEBUG=True
SECRET_KEY=your-secret-key-here-change-in-production
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
DATABASE_URL=sqlite:///db.sqlite3

# Health Analysis (Optional)
GEMINI_API_KEY=your-gemini-api-key-for-ai-verification
```

### 3. Run Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 4. Create Superuser (Optional)

```bash
python manage.py createsuperuser
```

### 5. Populate Analysis Types

```bash
python manage.py populate_analysis_types
```

### 6. Start Development Server

```bash
python manage.py runserver
```

The API will be available at: `http://127.0.0.1:8000/`

## API Endpoints

### Authentication

| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/auth/register/` | POST | User registration | No |
| `/api/auth/login/` | POST | User login | No |
| `/api/auth/logout/` | POST | User logout | Yes |
| `/api/auth/refresh/` | POST | Refresh access token | No* |
| `/api/auth/profile/` | GET | Get user profile | Yes |
| `/api/auth/profile/update/` | PUT/PATCH | Update user profile | Yes |
| `/api/auth/change-password/` | POST | Change password | Yes |
| `/api/auth/csrf/` | GET | Get CSRF token | No |
| `/api/auth/health/` | GET | Health check | No |

*Refresh endpoint uses httpOnly cookie, no Authorization header needed

### Health Analysis

| Endpoint | Method | Description | Auth Required |
|----------|--------|-------------|---------------|
| `/api/health-analysis/upload/` | POST | Upload and parse health document | Yes |
| `/api/health-analysis/types/` | GET | Get available analysis types | Yes |
| `/api/health-analysis/results/` | GET | Get user's analysis results | Yes |
| `/api/health-analysis/history/{id}/` | GET | Get history for analysis type | Yes |
| `/api/health-analysis/documents/` | GET | Get user's uploaded documents | Yes |
| `/api/health-analysis/health/` | GET | Service health check | No |

### Request/Response Examples

#### Registration
```bash
POST /api/auth/register/
Content-Type: application/json

{
  "username": "john_doe",
  "email": "john@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "password": "secure_password123",
  "password_confirm": "secure_password123"
}
```

#### Login
```bash
POST /api/auth/login/
Content-Type: application/json

{
  "email": "john@example.com",
  "password": "secure_password123"
}
```

#### Logout
```bash
POST /api/auth/logout/
Authorization: Bearer <access_token>
# OR just send request with cookies - middleware handles authentication
```

## Security Features

### JWT Configuration
- **Access Token Lifetime**: 15 minutes
- **Refresh Token Lifetime**: 7 days
- **Token Rotation**: Enabled (new refresh token on each refresh)
- **Blacklisting**: Tokens are blacklisted after rotation

### Cookie Security
- **httpOnly**: Tokens inaccessible to JavaScript
- **Secure**: Only sent over HTTPS in production
- **SameSite=Strict**: Maximum CSRF protection
- **Automatic Cleanup**: Cookies cleared on logout

### Password Security
- **bcrypt Hashing**: Industry-standard password security
- **Password Validation**: Django's built-in validators
- **Minimum Length**: 8 characters
- **Common Password Check**: Prevents common passwords

## Frontend Integration

### Authentication Flow
1. **Login/Register**: Frontend sends credentials to `/api/auth/login/` or `/api/auth/register/`
2. **Token Storage**: Backend sets httpOnly cookies automatically
3. **API Requests**: Include cookies in requests (browsers handle automatically)
4. **Token Refresh**: Frontend calls `/api/auth/refresh/` when needed
5. **Logout**: Frontend calls `/api/auth/logout/` to clear cookies

### CORS Configuration
The backend is configured to allow requests from:
- `http://localhost:3000` (React default)
- `http://127.0.0.1:3000`

Update `CORS_ALLOWED_ORIGINS` in settings for your frontend URL.

## Development

### Adding OAuth Providers
The authentication system is built on Django's built-in auth, making it easy to add OAuth providers:

1. Install `django-allauth` or `python-social-auth`
2. Configure OAuth providers in settings
3. Add OAuth URLs to `authentication/urls.py`
4. The existing JWT system will work seamlessly with social auth

### Database Configuration
Default uses SQLite. For production, configure PostgreSQL:

```env
DATABASE_URL=postgresql://user:password@localhost:5432/health_monitor
```

Then install: `pip install psycopg2-binary`

## Deployment

### Environment Variables
Set these in production:
```env
DEBUG=False
SECRET_KEY=your-production-secret-key
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
CORS_ALLOWED_ORIGINS=https://yourdomain.com
DATABASE_URL=postgresql://user:password@localhost:5432/health_monitor
```

### Security Checklist
- [ ] Set `DEBUG=False`
- [ ] Use strong `SECRET_KEY`
- [ ] Configure proper `ALLOWED_HOSTS`
- [ ] Use HTTPS in production
- [ ] Set up proper database with backups
- [ ] Configure logging and monitoring
- [ ] Review CORS settings

## Project Structure

```
health-monitor-backend/
├── health_monitor/          # Project settings
│   ├── settings.py         # Main configuration
│   ├── urls.py            # Root URL configuration
│   └── wsgi.py            # WSGI application
├── authentication/         # Authentication app
│   ├── models.py          # Custom User model
│   ├── views.py           # API endpoints
│   ├── serializers.py     # Data validation
│   ├── urls.py            # Authentication URLs
│   └── middleware.py      # JWT cookie middleware
├── requirements.txt        # Python dependencies
├── manage.py              # Django management script
└── README.md              # This file
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Submit a pull request

## License

This project is licensed under the MIT License.
