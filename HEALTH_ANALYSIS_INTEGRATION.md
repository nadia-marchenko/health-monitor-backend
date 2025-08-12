# Health Analysis API - Frontend Integration Guide

This document provides comprehensive instructions for integrating the Health Analysis API with your frontend application.

## Overview

The Health Analysis API allows users to:
- Upload health documents (PDF or images)
- Automatically parse health analysis results (Vitamin D, B12, Iron, etc.)
- AI verification using Google Gemini
- Track analysis history and trends
- View analysis types and reference ranges

## Prerequisites

- Backend server running at `http://localhost:8000`
- User authentication setup (see `FRONTEND_INTEGRATION_TASKS.md`)
- Frontend capable of file uploads and multipart forms

## API Endpoints

### Base URL
```
http://localhost:8000/api/health-analysis/
```

### Authentication
All endpoints except health check require JWT authentication via cookies (same as auth endpoints).

## 1. Document Upload and Processing

### Endpoint: `POST /api/health-analysis/upload/`

Upload and automatically process health documents.

**Request:**
```javascript
// Form data with file upload
const formData = new FormData();
formData.append('file', selectedFile);

const response = await fetch('/api/health-analysis/upload/', {
  method: 'POST',
  credentials: 'include',  // Important: include cookies
  body: formData
  // Don't set Content-Type - let browser set it for multipart/form-data
});
```

**Supported File Types:**
- PDF documents (`.pdf`)
- Images: JPEG (`.jpg`, `.jpeg`), PNG (`.png`), TIFF (`.tiff`), BMP (`.bmp`)
- Maximum file size: 10MB

**Success Response (201):**
```json
{
  "message": "Document uploaded and processed successfully",
  "document": {
    "id": 1,
    "file_url": "http://localhost:8000/media/health_documents/1/uuid.pdf",
    "original_filename": "lab_results.pdf",
    "document_type": "pdf",
    "file_size": 245760,
    "processing_status": "completed",
    "ai_verification_status": "completed",
    "uploaded_at": "2024-01-15T10:30:00Z",
    "processed_at": "2024-01-15T10:30:15Z"
  },
  "analysis_results": [
    {
      "id": 1,
      "analysis_name": "Vitamin D",
      "value": 45.5,
      "unit": "ng/ml",
      "reference_range": "30-100",
      "test_date": "2024-01-10",
      "verification_status": "verified",
      "ai_confidence_score": 0.95,
      "ai_suggested_name": "Vitamin D (25-OH)",
      "ai_suggested_unit": "ng/ml",
      "is_verified": true,
      "needs_attention": false,
      "analysis_type_details": {
        "id": 1,
        "name": "Vitamin D",
        "standard_unit": "ng/ml",
        "reference_range_min": 30.0,
        "reference_range_max": 100.0
      },
      "created_at": "2024-01-15T10:30:15Z"
    }
  ],
  "total_results": 1
}
```

**Error Response (400):**
```json
{
  "file": ["File size cannot exceed 10MB"]
}
```

## 2. Get Analysis Types

### Endpoint: `GET /api/health-analysis/types/`

Retrieve all available analysis types with reference ranges.

**Request:**
```javascript
const response = await fetch('/api/health-analysis/types/', {
  credentials: 'include'
});
```

**Response (200):**
```json
{
  "analysis_types": [
    {
      "id": 1,
      "name": "Vitamin D",
      "common_names": ["25(OH)D", "25-Hydroxyvitamin D", "Calcidiol"],
      "standard_unit": "ng/ml",
      "reference_range_min": 30.0,
      "reference_range_max": 100.0,
      "description": "Measures vitamin D level. Important for bone health.",
      "created_at": "2024-01-01T00:00:00Z"
    },
    {
      "id": 2,
      "name": "Vitamin B12",
      "common_names": ["Cobalamin", "B12"],
      "standard_unit": "pg/ml",
      "reference_range_min": 300.0,
      "reference_range_max": 900.0,
      "description": "Essential for red blood cell formation.",
      "created_at": "2024-01-01T00:00:00Z"
    }
  ],
  "total": 2
}
```

## 3. Get User's Analysis Results

### Endpoint: `GET /api/health-analysis/results/`

Retrieve user's analysis results with optional filtering.

**Query Parameters:**
- `analysis_type` (optional): Filter by analysis type ID
- `status` (optional): Filter by verification status (`verified`, `needs_review`, `pending`)
- `limit` (optional): Limit number of results (default: 50)

**Request:**
```javascript
// Get all results
const response = await fetch('/api/health-analysis/results/', {
  credentials: 'include'
});

// Get only verified Vitamin D results
const filteredResponse = await fetch('/api/health-analysis/results/?analysis_type=1&status=verified', {
  credentials: 'include'
});
```

**Response (200):**
```json
{
  "analysis_results": [
    {
      "id": 1,
      "analysis_name": "Vitamin D",
      "value": 45.5,
      "unit": "ng/ml",
      "reference_range": "30-100",
      "test_date": "2024-01-10",
      "verification_status": "verified",
      "ai_confidence_score": 0.95,
      "is_verified": true,
      "needs_attention": false,
      "analysis_type_details": {
        "id": 1,
        "name": "Vitamin D",
        "standard_unit": "ng/ml"
      },
      "document_details": {
        "id": 1,
        "original_filename": "lab_results.pdf",
        "uploaded_at": "2024-01-15T10:30:00Z"
      },
      "created_at": "2024-01-15T10:30:15Z"
    }
  ],
  "total": 1,
  "filters": {
    "analysis_type": null,
    "status": null,
    "limit": 50
  }
}
```

## 4. Get User's Documents

### Endpoint: `GET /api/health-analysis/documents/`

Retrieve user's uploaded documents.

**Request:**
```javascript
const response = await fetch('/api/health-analysis/documents/', {
  credentials: 'include'
});
```

**Response (200):**
```json
{
  "documents": [
    {
      "id": 1,
      "file_url": "http://localhost:8000/media/health_documents/1/uuid.pdf",
      "original_filename": "lab_results.pdf",
      "document_type": "pdf",
      "file_size": 245760,
      "processing_status": "completed",
      "ai_verification_status": "completed",
      "uploaded_at": "2024-01-15T10:30:00Z",
      "processed_at": "2024-01-15T10:30:15Z"
    }
  ],
  "total": 1
}
```

## 5. Get Analysis History

### Endpoint: `GET /api/health-analysis/history/{analysis_type_id}/`

Get user's historical data for a specific analysis type.

**Request:**
```javascript
const analysisTypeId = 1; // Vitamin D
const response = await fetch(`/api/health-analysis/history/${analysisTypeId}/`, {
  credentials: 'include'
});
```

**Response (200):**
```json
{
  "analysis_type": {
    "id": 1,
    "name": "Vitamin D",
    "standard_unit": "ng/ml",
    "reference_range_min": 30.0,
    "reference_range_max": 100.0
  },
  "history": [
    {
      "id": 1,
      "value": 45.5,
      "unit": "ng/ml",
      "test_date": "2024-01-10",
      "is_within_range": true,
      "notes": "",
      "analysis_result_details": {
        "id": 1,
        "verification_status": "verified",
        "ai_confidence_score": 0.95
      },
      "created_at": "2024-01-15T10:30:15Z"
    },
    {
      "id": 2,
      "value": 25.2,
      "unit": "ng/ml",
      "test_date": "2023-12-10",
      "is_within_range": false,
      "notes": "Below normal range",
      "created_at": "2023-12-15T14:20:00Z"
    }
  ],
  "total": 2
}
```

## 6. Health Check

### Endpoint: `GET /api/health-analysis/health/`

Check service status and available features.

**Request:**
```javascript
const response = await fetch('/api/health-analysis/health/');
```

**Response (200):**
```json
{
  "status": "healthy",
  "service": "health_analysis",
  "message": "Health Analysis API is running",
  "features": {
    "document_parsing": true,
    "ai_verification": true,
    "supported_formats": ["PDF", "JPEG", "PNG", "TIFF", "BMP"]
  }
}
```

## Frontend Implementation Examples

### 1. File Upload Component (React)

```jsx
import React, { useState } from 'react';

const HealthDocumentUpload = () => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState(null);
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
      setResults(data.analysis_results);
      setFile(null);
      
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="upload-container">
      <div className="file-input">
        <input
          type="file"
          accept=".pdf,.jpg,.jpeg,.png,.tiff,.bmp"
          onChange={handleFileChange}
          disabled={uploading}
        />
        {file && (
          <div className="file-info">
            <p>Selected: {file.name}</p>
            <p>Size: {(file.size / 1024 / 1024).toFixed(2)} MB</p>
          </div>
        )}
      </div>
      
      <button 
        onClick={handleUpload} 
        disabled={!file || uploading}
        className="upload-btn"
      >
        {uploading ? 'Processing...' : 'Upload & Analyze'}
      </button>
      
      {error && (
        <div className="error-message">{error}</div>
      )}
      
      {results && (
        <div className="results">
          <h3>Analysis Results</h3>
          {results.map(result => (
            <div key={result.id} className="result-item">
              <h4>{result.analysis_name}</h4>
              <p>Value: {result.value} {result.unit}</p>
              <p>Reference: {result.reference_range}</p>
              <p>Status: {result.verification_status}</p>
              {result.ai_confidence_score && (
                <p>AI Confidence: {(result.ai_confidence_score * 100).toFixed(1)}%</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default HealthDocumentUpload;
```

### 2. Analysis History Chart (React + Chart.js)

```jsx
import React, { useEffect, useState } from 'react';
import { Line } from 'react-chartjs-2';

const AnalysisHistoryChart = ({ analysisTypeId }) => {
  const [historyData, setHistoryData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchAnalysisHistory();
  }, [analysisTypeId]);

  const fetchAnalysisHistory = async () => {
    try {
      const response = await fetch(`/api/health-analysis/history/${analysisTypeId}/`, {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setHistoryData(data);
      }
    } catch (error) {
      console.error('Error fetching history:', error);
    } finally {
      setLoading(false);
    }
  };

  if (loading) return <div>Loading chart...</div>;
  if (!historyData || !historyData.history.length) return <div>No data available</div>;

  const chartData = {
    labels: historyData.history.map(item => item.test_date),
    datasets: [
      {
        label: `${historyData.analysis_type.name} (${historyData.analysis_type.standard_unit})`,
        data: historyData.history.map(item => item.value),
        borderColor: 'rgb(75, 192, 192)',
        backgroundColor: 'rgba(75, 192, 192, 0.2)',
        tension: 0.1
      },
      // Reference range lines
      {
        label: 'Reference Range Min',
        data: Array(historyData.history.length).fill(historyData.analysis_type.reference_range_min),
        borderColor: 'rgba(255, 99, 132, 0.5)',
        borderDash: [5, 5],
        pointRadius: 0
      },
      {
        label: 'Reference Range Max',
        data: Array(historyData.history.length).fill(historyData.analysis_type.reference_range_max),
        borderColor: 'rgba(255, 99, 132, 0.5)',
        borderDash: [5, 5],
        pointRadius: 0
      }
    ]
  };

  const options = {
    responsive: true,
    plugins: {
      title: {
        display: true,
        text: `${historyData.analysis_type.name} History`
      }
    },
    scales: {
      y: {
        beginAtZero: false,
        title: {
          display: true,
          text: historyData.analysis_type.standard_unit
        }
      }
    }
  };

  return <Line data={chartData} options={options} />;
};

export default AnalysisHistoryChart;
```

### 3. Analysis Results List

```jsx
import React, { useEffect, useState } from 'react';

const AnalysisResultsList = () => {
  const [results, setResults] = useState([]);
  const [analysisTypes, setAnalysisTypes] = useState([]);
  const [filters, setFilters] = useState({
    analysis_type: '',
    status: ''
  });

  useEffect(() => {
    fetchAnalysisTypes();
    fetchResults();
  }, []);

  useEffect(() => {
    fetchResults();
  }, [filters]);

  const fetchAnalysisTypes = async () => {
    try {
      const response = await fetch('/api/health-analysis/types/', {
        credentials: 'include'
      });
      if (response.ok) {
        const data = await response.json();
        setAnalysisTypes(data.analysis_types);
      }
    } catch (error) {
      console.error('Error fetching analysis types:', error);
    }
  };

  const fetchResults = async () => {
    const params = new URLSearchParams();
    if (filters.analysis_type) params.append('analysis_type', filters.analysis_type);
    if (filters.status) params.append('status', filters.status);
    
    try {
      const response = await fetch(`/api/health-analysis/results/?${params}`, {
        credentials: 'include'
      });
      
      if (response.ok) {
        const data = await response.json();
        setResults(data.analysis_results);
      }
    } catch (error) {
      console.error('Error fetching results:', error);
    }
  };

  const getStatusColor = (status) => {
    switch (status) {
      case 'verified': return 'green';
      case 'needs_review': return 'orange';
      case 'pending': return 'gray';
      default: return 'gray';
    }
  };

  return (
    <div className="analysis-results">
      <div className="filters">
        <select 
          value={filters.analysis_type}
          onChange={(e) => setFilters({...filters, analysis_type: e.target.value})}
        >
          <option value="">All Analysis Types</option>
          {analysisTypes.map(type => (
            <option key={type.id} value={type.id}>{type.name}</option>
          ))}
        </select>
        
        <select
          value={filters.status}
          onChange={(e) => setFilters({...filters, status: e.target.value})}
        >
          <option value="">All Statuses</option>
          <option value="verified">Verified</option>
          <option value="needs_review">Needs Review</option>
          <option value="pending">Pending</option>
        </select>
      </div>

      <div className="results-list">
        {results.map(result => (
          <div key={result.id} className="result-card">
            <div className="result-header">
              <h3>{result.analysis_name}</h3>
              <span 
                className="status-badge"
                style={{ color: getStatusColor(result.verification_status) }}
              >
                {result.verification_status}
              </span>
            </div>
            
            <div className="result-details">
              <p><strong>Value:</strong> {result.value} {result.unit}</p>
              {result.reference_range && (
                <p><strong>Reference Range:</strong> {result.reference_range}</p>
              )}
              <p><strong>Test Date:</strong> {result.test_date}</p>
              {result.ai_confidence_score && (
                <p><strong>AI Confidence:</strong> {(result.ai_confidence_score * 100).toFixed(1)}%</p>
              )}
            </div>
            
            {result.document_details && (
              <div className="document-info">
                <p><small>From: {result.document_details.original_filename}</small></p>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export default AnalysisResultsList;
```

## Error Handling

### Common Error Responses

1. **File too large (400)**:
```json
{
  "file": ["File size cannot exceed 10MB"]
}
```

2. **Invalid file type (400)**:
```json
{
  "file": ["Only PDF and image files (JPEG, PNG, TIFF, BMP) are allowed"]
}
```

3. **Processing failed (500)**:
```json
{
  "error": "Failed to process document",
  "details": "No text could be extracted from the document"
}
```

4. **Authentication required (401)**:
```json
{
  "detail": "Authentication credentials were not provided."
}
```

### Error Handling Best Practices

```javascript
const handleApiError = async (response) => {
  if (!response.ok) {
    const errorData = await response.json();
    
    switch (response.status) {
      case 400:
        // Validation errors
        const message = errorData.file?.[0] || errorData.detail || 'Invalid request';
        throw new Error(message);
      
      case 401:
        // Authentication required
        window.location.href = '/login';
        break;
      
      case 500:
        // Server error
        throw new Error(errorData.details || 'Server error occurred');
      
      default:
        throw new Error('An unexpected error occurred');
    }
  }
  
  return response.json();
};

// Usage
try {
  const response = await fetch('/api/health-analysis/upload/', options);
  const data = await handleApiError(response);
  // Handle success
} catch (error) {
  // Handle error
  setError(error.message);
}
```

## Setup Instructions

### 1. Environment Configuration

Add to your `.env` file:
```env
# Required for AI verification
GEMINI_API_KEY=your_gemini_api_key_here
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run Migrations

```bash
python manage.py makemigrations health_analysis
python manage.py migrate
```

### 4. Populate Analysis Types

```bash
python manage.py populate_analysis_types
```

### 5. Install OCR Dependencies (if using images)

**For Ubuntu/Debian:**
```bash
sudo apt-get install tesseract-ocr
```

**For macOS:**
```bash
brew install tesseract
```

**For Windows:**
Download and install from: https://github.com/UB-Mannheim/tesseract/wiki

## Performance Considerations

1. **File Processing**: Large files may take time to process. Consider implementing progress indicators.

2. **Concurrent Uploads**: Limit simultaneous uploads to prevent server overload.

3. **Caching**: Cache analysis types and user results for better performance.

4. **Optimistic Updates**: Show uploaded documents immediately and update status when processing completes.

## Security Notes

1. **File Validation**: Server validates file types and sizes, but frontend should also validate for better UX.

2. **Content Security**: Uploaded files are stored securely and only accessible to the uploading user.

3. **AI Data**: Text extracted from documents is sent to Gemini AI for verification. Ensure compliance with data privacy requirements.

4. **Authentication**: All endpoints require valid JWT authentication.

## Testing Endpoints with cURL

```bash
# Health check
curl http://localhost:8000/api/health-analysis/health/

# Upload document (after login)
curl -X POST http://localhost:8000/api/health-analysis/upload/ \
  -H "Content-Type: multipart/form-data" \
  -F "file=@lab_results.pdf" \
  -b cookies.txt

# Get analysis types
curl http://localhost:8000/api/health-analysis/types/ \
  -b cookies.txt

# Get user results
curl http://localhost:8000/api/health-analysis/results/ \
  -b cookies.txt

# Get analysis history
curl http://localhost:8000/api/health-analysis/history/1/ \
  -b cookies.txt
```

This API provides a complete health analysis solution with document parsing, AI verification, and historical tracking. The frontend integration examples show how to build a comprehensive health monitoring interface.
