# Frontend Integration Tasks - Updated Health Analysis API

This document provides comprehensive instructions for integrating the updated Health Analysis API with your frontend application.

## Overview of Changes

The API has been updated with the following improvements:

1. **Two-step upload process**: Upload → Parse → Verify → Save
2. **Editable analysis names**: Users can modify analysis names before saving
3. **Improved parsing**: Better handling of decimal values and analysis names
4. **Iframe document viewing**: PDFs and images can be displayed in iframes
5. **Enhanced security**: Proper headers for iframe embedding

## Prerequisites

- Backend server running at `http://localhost:8000`
- User authentication setup
- Frontend capable of file uploads, multipart forms, and iframe embedding

## API Endpoints

### Base URL
```
http://localhost:8000/api/health-analysis/
```

### Authentication
All endpoints require JWT authentication via cookies.

## 1. Two-Step Document Upload Process

### Step 1: Upload and Parse Document

**Endpoint**: `POST /api/health-analysis/upload/`

Upload document and get parsed results for verification.

```javascript
const uploadAndParseDocument = async (file) => {
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch('/api/health-analysis/upload/', {
    method: 'POST',
    credentials: 'include',
    body: formData
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.file?.[0] || 'Upload failed');
  }

  const data = await response.json();
  return {
    documentId: data.document_id,
    parsedResults: data.parsed_results,
    document: data.document
  };
};
```

**Success Response (200)**:
```json
{
  "message": "Document uploaded and parsed successfully. Please verify the data before saving.",
  "document_id": 123,
  "document": {
    "id": 123,
    "original_filename": "lab_results.pdf",
    "document_type": "pdf",
    "file_size": 1024000,
    "processing_status": "completed",
    "uploaded_at": "2024-01-15T10:30:00Z"
  },
  "parsed_results": [
    {
      "analysis_name": "Vitamin D 25-Hydroxy",
      "value": 0.69,
      "unit": "ng/ml",
      "reference_range": "30-100",
      "raw_text": "Vitamin D 25-Hydroxy: 0.69 ng/ml (30-100)",
      "ai_verification": {
        "verified": true,
        "confidence": 0.95,
        "suggested_name": "Vitamin D 25-Hydroxy",
        "suggested_unit": "ng/ml",
        "notes": "Value appears correct but is below normal range"
      },
      "editable": true
    }
  ],
  "total_results": 1,
  "next_step": "Verify the parsed data and use /save-analysis/ endpoint to save to database"
}
```

### Step 2: Save Verified Analysis Results

**Endpoint**: `POST /api/health-analysis/save-analysis/`

Save verified and optionally modified analysis results to database.

```javascript
const saveVerifiedAnalysis = async (documentId, analysisResults) => {
  const response = await fetch('/api/health-analysis/save-analysis/', {
    method: 'POST',
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      document_id: documentId,
      analysis_results: analysisResults
    })
  });

  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.error || 'Save failed');
  }

  return await response.json();
};
```

**Request Body**:
```json
{
  "document_id": 123,
  "analysis_results": [
    {
      "analysis_name": "Vitamin D 25-Hydroxy Total",
      "value": 0.69,
      "unit": "ng/ml",
      "reference_range": "30-100",
      "ai_confidence_score": 0.95,
      "ai_suggested_name": "Vitamin D 25-Hydroxy",
      "ai_suggested_unit": "ng/ml",
      "ai_notes": "Value appears correct but is below normal range",
      "raw_text": "Vitamin D 25-Hydroxy: 0.69 ng/ml (30-100)"
    }
  ]
}
```

**Success Response (201)**:
```json
{
  "message": "Analysis results saved successfully",
  "saved_results": [...],
  "total_saved": 1
}
```

## 2. Document Viewing in Iframe

### Serve Document for Iframe

**Endpoint**: `GET /api/health-analysis/document/{document_id}/`

Get document with proper headers for iframe embedding.

```javascript
const getDocumentUrl = (documentId) => {
  return `/api/health-analysis/document/${documentId}/`;
};

// Use in iframe
const DocumentViewer = ({ documentId, documentType }) => {
  const documentUrl = getDocumentUrl(documentId);
  
  if (documentType === 'pdf') {
    return (
      <iframe
        src={documentUrl}
        width="100%"
        height="600px"
        title="Document Viewer"
        style={{ border: '1px solid #ccc' }}
      />
    );
  } else {
    return (
      <img
        src={documentUrl}
        alt="Document"
        style={{ maxWidth: '100%', height: 'auto' }}
      />
    );
  }
};
```

## 3. Complete Upload Component with Verification

```jsx
import React, { useState } from 'react';

const HealthDocumentUpload = () => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [parsedResults, setParsedResults] = useState(null);
  const [documentId, setDocumentId] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const handleFileChange = (e) => {
    const selectedFile = e.target.files[0];
    
    // Validate file type
    const allowedTypes = ['application/pdf', 'image/jpeg', 'image/png', 'image/tiff', 'image/bmp'];
    if (selectedFile && !allowedTypes.includes(selectedFile.type)) {
      setError('Only PDF and image files are allowed');
      return;
    }
    
    // Validate file size (10MB)
    if (selectedFile && selectedFile.size > 10 * 1024 * 1024) {
      setError('File size cannot exceed 10MB');
      return;
    }
    
    setFile(selectedFile);
    setError('');
  };

  const handleUpload = async () => {
    if (!file) return;
    
    setUploading(true);
    setError('');
    
    try {
      const formData = new FormData();
      formData.append('file', file);
      
      const response = await fetch('/api/health-analysis/upload/', {
        method: 'POST',
        credentials: 'include',
        body: formData
      });
      
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.file?.[0] || 'Upload failed');
      }
      
      const data = await response.json();
      setParsedResults(data.parsed_results);
      setDocumentId(data.document_id);
      setFile(null);
      
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  const handleAnalysisNameChange = (index, newName) => {
    const updatedResults = [...parsedResults];
    updatedResults[index] = {
      ...updatedResults[index],
      analysis_name: newName
    };
    setParsedResults(updatedResults);
  };

  const handleSave = async () => {
    if (!documentId || !parsedResults) return;
    
    setSaving(true);
    setError('');
    
    try {
      const response = await fetch('/api/health-analysis/save-analysis/', {
        method: 'POST',
        credentials: 'include',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          document_id: documentId,
          analysis_results: parsedResults
        })
      });
      
      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.error || 'Save failed');
      }
      
      // Reset state after successful save
      setParsedResults(null);
      setDocumentId(null);
      alert('Analysis results saved successfully!');
      
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="upload-container">
      <h2>Upload Health Document</h2>
      
      {!parsedResults ? (
        <div className="upload-section">
          <input
            type="file"
            onChange={handleFileChange}
            accept=".pdf,.jpg,.jpeg,.png,.tiff,.bmp"
          />
          <button 
            onClick={handleUpload} 
            disabled={!file || uploading}
          >
            {uploading ? 'Uploading...' : 'Upload & Parse'}
          </button>
          {error && <div className="error">{error}</div>}
        </div>
      ) : (
        <div className="verification-section">
          <h3>Verify Parsed Results</h3>
          <p>Please review and edit the parsed analysis results before saving:</p>
          
          {parsedResults.map((result, index) => (
            <div key={index} className="analysis-result">
              <div className="result-header">
                <input
                  type="text"
                  value={result.analysis_name}
                  onChange={(e) => handleAnalysisNameChange(index, e.target.value)}
                  className="analysis-name-input"
                />
                <span className="confidence">
                  AI Confidence: {(result.ai_verification.confidence * 100).toFixed(1)}%
                </span>
              </div>
              
              <div className="result-details">
                <span>Value: {result.value} {result.unit}</span>
                {result.reference_range && (
                  <span>Reference: {result.reference_range}</span>
                )}
              </div>
              
              {result.ai_verification.notes && (
                <div className="ai-notes">
                  AI Notes: {result.ai_verification.notes}
                </div>
              )}
              
              <div className="raw-text">
                Raw Text: {result.raw_text}
              </div>
            </div>
          ))}
          
          <div className="action-buttons">
            <button onClick={() => setParsedResults(null)}>
              Cancel
            </button>
            <button 
              onClick={handleSave} 
              disabled={saving}
              className="save-button"
            >
              {saving ? 'Saving...' : 'Save to Database'}
            </button>
          </div>
          
          {error && <div className="error">{error}</div>}
        </div>
      )}
    </div>
  );
};

export default HealthDocumentUpload;
```

## 4. Document Viewer Component

```jsx
import React from 'react';

const DocumentViewer = ({ documentId, documentType, originalFilename }) => {
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  
  return (
    <div className="document-viewer">
      <h3>Document: {originalFilename}</h3>
      
      {documentType === 'pdf' ? (
        <iframe
          src={documentUrl}
          width="100%"
          height="600px"
          title={`PDF Viewer - ${originalFilename}`}
          style={{ 
            border: '1px solid #ccc',
            borderRadius: '4px'
          }}
          // Add these attributes for better iframe handling
          allow="fullscreen"
          sandbox="allow-same-origin allow-scripts allow-forms"
        />
      ) : (
        <div className="image-viewer">
          <img
            src={documentUrl}
            alt={originalFilename}
            style={{ 
              maxWidth: '100%', 
              height: 'auto',
              borderRadius: '4px'
            }}
            // Add crossOrigin for CORS handling
            crossOrigin="anonymous"
          />
        </div>
      )}
    </div>
  );
};

export default DocumentViewer;
```

### Alternative: Using Object Tag for PDFs

If iframe still has issues, you can use the object tag as an alternative:

```jsx
const DocumentViewer = ({ documentId, documentType, originalFilename }) => {
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  
  return (
    <div className="document-viewer">
      <h3>Document: {originalFilename}</h3>
      
      {documentType === 'pdf' ? (
        <object
          data={documentUrl}
          type="application/pdf"
          width="100%"
          height="600px"
          style={{ 
            border: '1px solid #ccc',
            borderRadius: '4px'
          }}
        >
          <p>Your browser does not support PDF viewing. 
            <a href={documentUrl} target="_blank" rel="noopener noreferrer">
              Click here to download the PDF
            </a>
          </p>
        </object>
      ) : (
        <div className="image-viewer">
          <img
            src={documentUrl}
            alt={originalFilename}
            style={{ 
              maxWidth: '100%', 
              height: 'auto',
              borderRadius: '4px'
            }}
            crossOrigin="anonymous"
          />
        </div>
      )}
    </div>
  );
};
```

### Troubleshooting Iframe Issues

If you're still experiencing iframe issues, try these solutions:

1. **Check CORS Headers**: Ensure your backend is sending proper CORS headers
2. **Use Proxy**: Set up a proxy in your frontend development server
3. **Alternative Display**: Use a new window/tab to display documents

```jsx
// Alternative: Open document in new window
const openDocumentInNewWindow = (documentId) => {
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  window.open(documentUrl, '_blank', 'width=800,height=600');
};

// Alternative: Download document
const downloadDocument = (documentId, filename) => {
  const documentUrl = `/api/health-analysis/document/${documentId}/`;
  const link = document.createElement('a');
  link.href = documentUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
};
```

## 5. Complete Document Management Component

```jsx
import React, { useState, useEffect } from 'react';
import DocumentViewer from './DocumentViewer';

const DocumentManagement = () => {
  const [documents, setDocuments] = useState([]);
  const [selectedDocument, setSelectedDocument] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDocuments();
  }, []);

  const fetchDocuments = async () => {
    try {
      const response = await fetch('/api/health-analysis/documents/', {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setDocuments(data.documents);
      }
    } catch (error) {
      console.error('Error fetching documents:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) return <div>Loading documents...</div>;

  return (
    <div className="document-management">
      <h2>My Health Documents</h2>
      
      <div className="documents-grid">
        <div className="documents-list">
          {documents.map(doc => (
            <div 
              key={doc.id} 
              className={`document-item ${selectedDocument?.id === doc.id ? 'selected' : ''}`}
              onClick={() => setSelectedDocument(doc)}
            >
              <div className="document-info">
                <h4>{doc.original_filename}</h4>
                <p>Type: {doc.document_type.toUpperCase()}</p>
                <p>Size: {(doc.file_size / 1024 / 1024).toFixed(2)} MB</p>
                <p>Uploaded: {new Date(doc.uploaded_at).toLocaleDateString()}</p>
                <p>Status: {doc.processing_status}</p>
              </div>
            </div>
          ))}
        </div>
        
        {selectedDocument && (
          <div className="document-preview">
            <DocumentViewer
              documentId={selectedDocument.id}
              documentType={selectedDocument.document_type}
              originalFilename={selectedDocument.original_filename}
            />
          </div>
        )}
      </div>
    </div>
  );
};

export default DocumentManagement;
```

## 6. CSS Styles for Components

```css
.upload-container {
  max-width: 800px;
  margin: 0 auto;
  padding: 20px;
}

.upload-section {
  border: 2px dashed #ccc;
  padding: 20px;
  text-align: center;
  border-radius: 8px;
  margin-bottom: 20px;
}

.verification-section {
  background: #f9f9f9;
  padding: 20px;
  border-radius: 8px;
}

.analysis-result {
  background: white;
  padding: 15px;
  margin: 10px 0;
  border-radius: 6px;
  border: 1px solid #ddd;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.analysis-name-input {
  font-size: 16px;
  font-weight: bold;
  border: 1px solid #ddd;
  padding: 5px 10px;
  border-radius: 4px;
  width: 60%;
}

.confidence {
  background: #e3f2fd;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 12px;
}

.result-details {
  display: flex;
  gap: 20px;
  margin-bottom: 10px;
}

.ai-notes {
  background: #fff3e0;
  padding: 8px;
  border-radius: 4px;
  font-size: 14px;
  margin-bottom: 10px;
}

.raw-text {
  background: #f5f5f5;
  padding: 8px;
  border-radius: 4px;
  font-family: monospace;
  font-size: 12px;
}

.action-buttons {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
  margin-top: 20px;
}

.save-button {
  background: #4caf50;
  color: white;
  border: none;
  padding: 10px 20px;
  border-radius: 4px;
  cursor: pointer;
}

.save-button:hover {
  background: #45a049;
}

.error {
  color: #f44336;
  background: #ffebee;
  padding: 10px;
  border-radius: 4px;
  margin: 10px 0;
}

.document-management {
  max-width: 1200px;
  margin: 0 auto;
  padding: 20px;
}

.documents-grid {
  display: grid;
  grid-template-columns: 300px 1fr;
  gap: 20px;
  margin-top: 20px;
}

.documents-list {
  background: #f5f5f5;
  padding: 15px;
  border-radius: 8px;
  max-height: 600px;
  overflow-y: auto;
}

.document-item {
  background: white;
  padding: 15px;
  margin-bottom: 10px;
  border-radius: 6px;
  cursor: pointer;
  border: 1px solid #ddd;
  transition: all 0.2s;
}

.document-item:hover {
  border-color: #2196f3;
  box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.document-item.selected {
  border-color: #2196f3;
  background: #e3f2fd;
}

.document-preview {
  background: white;
  padding: 20px;
  border-radius: 8px;
  border: 1px solid #ddd;
}

.image-viewer {
  text-align: center;
}
```

## 7. Testing the Integration

### Test Upload Flow

```javascript
// Test the complete upload flow
const testUploadFlow = async () => {
  try {
    // Step 1: Upload and parse
    const file = new File(['test content'], 'test.pdf', { type: 'application/pdf' });
    const uploadResult = await uploadAndParseDocument(file);
    console.log('Upload result:', uploadResult);
    
    // Step 2: Modify analysis name
    const modifiedResults = uploadResult.parsedResults.map(result => ({
      ...result,
      analysis_name: 'Modified ' + result.analysis_name
    }));
    
    // Step 3: Save to database
    const saveResult = await saveVerifiedAnalysis(uploadResult.documentId, modifiedResults);
    console.log('Save result:', saveResult);
    
  } catch (error) {
    console.error('Test failed:', error);
  }
};
```

## 8. Error Handling

```javascript
const handleApiError = (error) => {
  if (error.message.includes('File size cannot exceed 10MB')) {
    return 'Please select a smaller file (maximum 10MB)';
  }
  
  if (error.message.includes('Only PDF and image files are allowed')) {
    return 'Please select a PDF or image file (JPEG, PNG, TIFF, BMP)';
  }
  
  if (error.message.includes('No text could be extracted')) {
    return 'The document could not be parsed. Please ensure it contains readable text.';
  }
  
  if (error.message.includes('No health analysis results found')) {
    return 'No health analysis results were found in the document. Please check the document content.';
  }
  
  return 'An error occurred. Please try again.';
};
```

## 9. Security Notes

1. **File Validation**: Both frontend and backend validate file types and sizes
2. **Authentication**: All endpoints require valid JWT authentication
3. **Iframe Security**: Documents are served with `X-Frame-Options: SAMEORIGIN` for security
4. **Content Security Policy**: Configured to allow iframe embedding for media files
5. **User Access Control**: Users can only access their own documents

## 10. Performance Considerations

1. **File Size Limits**: 10MB maximum file size
2. **Processing Time**: Large documents may take time to parse
3. **Memory Usage**: Images are preprocessed for better OCR results
4. **Caching**: Consider caching parsed results for better performance

This updated integration provides a complete two-step upload process with user verification, editable analysis names, and secure iframe document viewing capabilities.
