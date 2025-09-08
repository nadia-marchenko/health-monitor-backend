# Frontend Iframe Solution - Cross-Origin Access Fix

## The Problem

The error you're seeing:
```
SecurityError: Failed to read a named property 'document' from 'Window': Blocked a frame with origin "http://localhost:3000" from accessing a cross-origin frame.
```

This happens when your React code tries to access the iframe's content programmatically (like `iframe.contentDocument`, `iframe.contentWindow.document`, etc.). Even with proper CORS headers, browsers block this for security reasons.

## Solution 1: Avoid Programmatic Access (Recommended)

### Safe Document Viewer Component

```jsx
import React, { useState, useRef } from 'react';

const DocumentViewer = ({ documentId, documentType }) => {
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  const iframeRef = useRef(null);
  
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  
  const handleIframeLoad = () => {
    setIsLoading(false);
  };
  
  const handleIframeError = () => {
    setError('Failed to load document');
    setIsLoading(false);
  };
  
  // NEVER try to access iframe.contentDocument or iframe.contentWindow
  // This will cause the security error you're seeing
  
  if (error) {
    return (
      <div className="document-error">
        <p>Unable to display document: {error}</p>
        <a 
          href={documentUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="btn btn-primary"
        >
          Open in New Tab
        </a>
      </div>
    );
  }
  
  if (documentType === 'pdf') {
    return (
      <div className="document-viewer">
        {isLoading && <div className="loading">Loading document...</div>}
        <iframe
          ref={iframeRef}
          src={documentUrl}
          width="100%"
          height="600px"
          title="Document Viewer"
          style={{ 
            border: '1px solid #ccc',
            display: isLoading ? 'none' : 'block'
          }}
          onLoad={handleIframeLoad}
          onError={handleIframeError}
          // Important: Don't try to access content programmatically
        />
      </div>
    );
  } else {
    return (
      <div className="document-viewer">
        {isLoading && <div className="loading">Loading image...</div>}
        <img
          src={documentUrl}
          alt="Document"
          style={{ 
            maxWidth: '100%', 
            height: 'auto',
            display: isLoading ? 'none' : 'block'
          }}
          onLoad={handleIframeLoad}
          onError={handleIframeError}
        />
      </div>
    );
  }
};

export default DocumentViewer;
```

### Enhanced Document Viewer with Fallback

```jsx
import React, { useState, useEffect } from 'react';

const DocumentViewerWithFallback = ({ documentId, documentType }) => {
  const [viewMode, setViewMode] = useState('iframe'); // 'iframe', 'new-tab', 'download'
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState(null);
  
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  
  useEffect(() => {
    // Pre-check if document is accessible
    const checkDocumentAccess = async () => {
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
        setViewMode('new-tab'); // Fallback to new tab
      }
    };
    
    checkDocumentAccess();
  }, [documentId]);
  
  const handleIframeError = () => {
    setError('Iframe failed to load');
    setViewMode('new-tab');
  };
  
  const renderContent = () => {
    switch (viewMode) {
      case 'iframe':
        if (documentType === 'pdf') {
          return (
            <iframe
              src={documentUrl}
              width="100%"
              height="600px"
              title="Document Viewer"
              style={{ border: '1px solid #ccc' }}
              onError={handleIframeError}
            />
          );
        } else {
          return (
            <img
              src={documentUrl}
              alt="Document"
              style={{ maxWidth: '100%', height: 'auto' }}
              onError={handleIframeError}
            />
          );
        }
        
      case 'new-tab':
        return (
          <div className="fallback-viewer">
            <p>Document opened in new tab</p>
            <a 
              href={documentUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary"
            >
              Open Document
            </a>
          </div>
        );
        
      case 'download':
        return (
          <div className="download-viewer">
            <p>Download the document to view it</p>
            <a 
              href={documentUrl}
              download
              className="btn btn-secondary"
            >
              Download Document
            </a>
          </div>
        );
        
      default:
        return <div>Unknown view mode</div>;
    }
  };
  
  if (isLoading) {
    return <div className="loading">Loading document...</div>;
  }
  
  if (error) {
    return (
      <div className="error">
        <p>Error: {error}</p>
        <div className="view-options">
          <button 
            onClick={() => setViewMode('new-tab')}
            className="btn btn-primary"
          >
            Open in New Tab
          </button>
          <button 
            onClick={() => setViewMode('download')}
            className="btn btn-secondary"
          >
            Download
          </button>
        </div>
      </div>
    );
  }
  
  return (
    <div className="document-viewer-container">
      <div className="view-controls">
        <button 
          onClick={() => setViewMode('iframe')}
          className={`btn ${viewMode === 'iframe' ? 'btn-primary' : 'btn-outline'}`}
        >
          Embed View
        </button>
        <button 
          onClick={() => setViewMode('new-tab')}
          className={`btn ${viewMode === 'new-tab' ? 'btn-primary' : 'btn-outline'}`}
        >
          New Tab
        </button>
        <button 
          onClick={() => setViewMode('download')}
          className={`btn ${viewMode === 'download' ? 'btn-primary' : 'btn-outline'}`}
        >
          Download
        </button>
      </div>
      
      <div className="document-content">
        {renderContent()}
      </div>
    </div>
  );
};

export default DocumentViewerWithFallback;
```

## Solution 2: Use Message Passing (Advanced)

If you need to communicate with the iframe content, use `postMessage`:

```jsx
import React, { useEffect, useRef } from 'react';

const DocumentViewerWithMessaging = ({ documentId, documentType }) => {
  const iframeRef = useRef(null);
  
  useEffect(() => {
    const handleMessage = (event) => {
      // Only accept messages from our document server
      if (event.origin !== 'http://localhost:8000') {
        return;
      }
      
      // Handle messages from iframe
      console.log('Message from iframe:', event.data);
    };
    
    window.addEventListener('message', handleMessage);
    
    return () => {
      window.removeEventListener('message', handleMessage);
    };
  }, []);
  
  const sendMessageToIframe = (message) => {
    if (iframeRef.current) {
      iframeRef.current.contentWindow.postMessage(message, 'http://localhost:8000');
    }
  };
  
  return (
    <div>
      <iframe
        ref={iframeRef}
        src={`/api/health-analysis/document/${documentId}/`}
        width="100%"
        height="600px"
        title="Document Viewer"
        style={{ border: '1px solid #ccc' }}
      />
      
      {/* Example: Send message to iframe */}
      <button onClick={() => sendMessageToIframe({ type: 'zoom', level: 1.5 })}>
        Zoom In
      </button>
    </div>
  );
};
```

## Solution 3: Proxy the Document (Server-Side)

If you absolutely need programmatic access, create a proxy endpoint:

```jsx
// In your Django views.py
@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def proxy_document(request, document_id):
    """Proxy document content for programmatic access"""
    try:
        document = HealthDocument.objects.get(id=document_id, user=request.user)
        
        # Return document metadata instead of direct file access
        return Response({
            'id': document.id,
            'filename': document.original_filename,
            'type': document.document_type,
            'size': document.file_size,
            'url': request.build_absolute_uri(document.file.url),
            'extracted_text': document.extracted_text,  # If you need the text content
        })
    except HealthDocument.DoesNotExist:
        raise Http404("Document not found")
```

## Common Mistakes to Avoid

### ❌ Don't do this:
```jsx
// This will cause the security error
const iframe = document.querySelector('iframe');
const iframeDoc = iframe.contentDocument; // ❌ SecurityError
const iframeWindow = iframe.contentWindow.document; // ❌ SecurityError
```

### ✅ Do this instead:
```jsx
// Use postMessage for communication
iframe.contentWindow.postMessage({ type: 'action' }, 'http://localhost:8000');

// Or use the iframe as a simple viewer without programmatic access
<iframe src={documentUrl} onLoad={handleLoad} />
```

## Testing Your Solution

1. **Test iframe loading**:
```jsx
const testIframe = () => {
  const iframe = document.querySelector('iframe');
  if (iframe) {
    console.log('Iframe loaded successfully');
    // Don't try to access iframe.contentDocument
  }
};
```

2. **Test error handling**:
```jsx
const handleIframeError = () => {
  console.log('Iframe failed to load, falling back to new tab');
  setViewMode('new-tab');
};
```

## Summary

The key is to **avoid programmatic access to iframe content** when dealing with cross-origin iframes. Use the iframe as a simple viewer and provide alternative viewing options (new tab, download) for better user experience.

The backend changes I made should resolve the CORS issues, but the frontend needs to respect the Same-Origin Policy restrictions.
