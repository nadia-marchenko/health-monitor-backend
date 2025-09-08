# Iframe Integration Guide - Health Analysis Document Viewer

This guide provides solutions for the iframe integration issues you're experiencing with the Health Analysis document viewer.

## Issues Fixed

### 1. 405 Method Not Allowed for HEAD Requests

**Problem**: Frontend was making HEAD requests to `/api/health-analysis/document/{id}/` but the endpoint only supported GET and OPTIONS.

**Solution**: Added HEAD method support to the `serve_document` view.

**Code Changes**:
```python
# Before
@api_view(['GET', 'OPTIONS'])

# After  
@api_view(['GET', 'HEAD', 'OPTIONS'])
```

### 2. CORS/SecurityError for Cross-Origin Iframe

**Problem**: Iframe was being blocked due to cross-origin restrictions between `http://localhost:3000` (frontend) and `http://localhost:8000` (backend).

**Solutions Applied**:

1. **Enhanced CORS Configuration**:
   ```python
   CORS_ALLOW_ALL_ORIGINS = DEBUG
   CORS_ALLOW_METHODS = ['GET', 'HEAD', 'OPTIONS', ...]
   CORS_EXPOSE_HEADERS = ['Content-Disposition', 'Content-Length', 'Content-Type']
   ```

2. **Custom Middleware for Iframe Headers**:
   ```python
   class IframeDocumentMiddleware(MiddlewareMixin):
       def process_response(self, request, response):
           if '/api/health-analysis/document/' in request.path:
               if settings.DEBUG:
                   response['X-Frame-Options'] = 'ALLOWALL'
                   response['Access-Control-Allow-Origin'] = 'http://localhost:3000'
                   # ... other CORS headers
   ```

3. **Updated X-Frame-Options**:
   ```python
   X_FRAME_OPTIONS = 'ALLOWALL' if DEBUG else 'SAMEORIGIN'
   ```

## Frontend Integration Best Practices

### 1. Document Viewer Component

```jsx
import React, { useState, useEffect } from 'react';

const DocumentViewer = ({ documentId, documentType }) => {
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  
  useEffect(() => {
    // Pre-check if document is accessible
    const checkDocument = async () => {
      try {
        const response = await fetch(documentUrl, {
          method: 'HEAD',
          credentials: 'include'
        });
        
        if (!response.ok) {
          throw new Error(`Document not accessible: ${response.status}`);
        }
        
        setIsLoading(false);
      } catch (err) {
        setError(err.message);
        setIsLoading(false);
      }
    };
    
    checkDocument();
  }, [documentId]);
  
  if (isLoading) {
    return <div>Loading document...</div>;
  }
  
  if (error) {
    return <div>Error: {error}</div>;
  }
  
  if (documentType === 'pdf') {
    return (
      <iframe
        src={documentUrl}
        width="100%"
        height="600px"
        title="Document Viewer"
        style={{ border: '1px solid #ccc' }}
        onLoad={() => setIsLoading(false)}
        onError={() => setError('Failed to load document')}
      />
    );
  } else {
    return (
      <img
        src={documentUrl}
        alt="Document"
        style={{ maxWidth: '100%', height: 'auto' }}
        onLoad={() => setIsLoading(false)}
        onError={() => setError('Failed to load image')}
      />
    );
  }
};

export default DocumentViewer;
```

### 2. Error Handling for Iframe Issues

```jsx
const DocumentViewerWithFallback = ({ documentId, documentType }) => {
  const [iframeError, setIframeError] = useState(false);
  
  const handleIframeError = () => {
    setIframeError(true);
  };
  
  if (iframeError) {
    return (
      <div>
        <p>Unable to display document in iframe. This may be due to:</p>
        <ul>
          <li>Cross-origin restrictions</li>
          <li>Document not found</li>
          <li>Authentication required</li>
        </ul>
        <a 
          href={`/api/health-analysis/document/${documentId}/`}
          target="_blank"
          rel="noopener noreferrer"
        >
          Open document in new tab
        </a>
      </div>
    );
  }
  
  return (
    <iframe
      src={`/api/health-analysis/document/${documentId}/`}
      width="100%"
      height="600px"
      title="Document Viewer"
      style={{ border: '1px solid #ccc' }}
      onError={handleIframeError}
    />
  );
};
```

### 3. Authentication Handling

```jsx
const useDocumentAccess = (documentId) => {
  const [hasAccess, setHasAccess] = useState(null);
  
  useEffect(() => {
    const checkAccess = async () => {
      try {
        const response = await fetch(`/api/health-analysis/document/${documentId}/`, {
          method: 'HEAD',
          credentials: 'include'
        });
        
        setHasAccess(response.ok);
      } catch (error) {
        setHasAccess(false);
      }
    };
    
    checkAccess();
  }, [documentId]);
  
  return hasAccess;
};
```

## Testing Your Integration

### 1. Test HEAD Requests

```bash
# Test HEAD request (should return 200 or 401, not 405)
curl -I http://localhost:8000/api/health-analysis/document/11/
```

### 2. Test CORS Headers

```bash
# Test OPTIONS request for CORS preflight
curl -X OPTIONS http://localhost:8000/api/health-analysis/document/11/ \
  -H "Origin: http://localhost:3000" \
  -H "Access-Control-Request-Method: GET" \
  -H "Access-Control-Request-Headers: Content-Type"
```

### 3. Test Iframe Embedding

Create a simple HTML test file:

```html
<!DOCTYPE html>
<html>
<head>
    <title>Iframe Test</title>
</head>
<body>
    <h1>Document Viewer Test</h1>
    <iframe 
        src="http://localhost:8000/api/health-analysis/document/11/"
        width="800" 
        height="600"
        style="border: 1px solid #ccc;">
    </iframe>
</body>
</html>
```

## Common Issues and Solutions

### Issue: "Blocked a frame with origin from accessing a cross-origin frame"

**Solution**: Ensure your backend has the correct CORS headers:
- `Access-Control-Allow-Origin: http://localhost:3000`
- `X-Frame-Options: ALLOWALL` (in development)
- `Access-Control-Allow-Credentials: true`

### Issue: "405 Method Not Allowed"

**Solution**: The endpoint now supports HEAD requests. If you still get this error, restart your Django server.

### Issue: "Failed to read a named property 'document' from 'Window'"

**Solution**: This is a cross-origin iframe access issue. The fixes above should resolve this.

## Security Considerations

1. **Development vs Production**: 
   - Development: `X-Frame-Options: ALLOWALL`
   - Production: `X-Frame-Options: SAMEORIGIN`

2. **CORS Origins**: 
   - Development: Allow `http://localhost:3000`
   - Production: Restrict to your actual frontend domain

3. **Authentication**: All document endpoints require authentication

## Next Steps

1. Restart your Django server to apply the changes
2. Test the document endpoint with HEAD requests
3. Update your frontend to handle iframe errors gracefully
4. Test the complete document viewing flow

The backend changes are now complete and should resolve both the 405 error and the iframe security issues.
