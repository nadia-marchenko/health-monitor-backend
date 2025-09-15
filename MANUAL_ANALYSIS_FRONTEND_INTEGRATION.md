# Manual Analysis Data Entry - Frontend Integration Guide

## Overview

This guide describes how to implement the frontend interface for manually adding health analysis data. The backend now provides two new endpoints for this functionality:

1. **`POST /api/health-analysis/add-manual/`** - Add analysis data manually
2. **`GET /api/health-analysis/suggest-types/`** - Get analysis type suggestions

## API Endpoints

### 1. Add Manual Analysis Data

**Endpoint:** `POST /api/health-analysis/add-manual/`  
**Authentication:** Required (JWT token)  
**Content-Type:** `application/json`

#### Request Body
```json
{
  "analysis_name": "Vitamin D",
  "value": 45.2,
  "unit": "ng/mL",
  "reference_range": "30-100 ng/mL",
  "test_date": "2024-01-15",
  "analysis_type_id": 5,
  "notes": "Morning blood test"
}
```

#### Minimal Request Body (analysis_name optional)
```json
{
  "value": 45.2,
  "unit": "ng/mL"
}
```

#### Field Descriptions
- **`analysis_name`** (optional): Name of the analysis (e.g., "Vitamin D", "Cholesterol"). If not provided, a default name will be generated.
- **`value`** (required): Numeric value of the analysis
- **`unit`** (required): Unit of measurement (e.g., "ng/mL", "mg/dL", "mmol/L")
- **`reference_range`** (optional): Normal range for the analysis
- **`test_date`** (optional): Date of the test (defaults to today if not provided)
- **`analysis_type_id`** (optional): ID of existing analysis type for automatic matching
- **`notes`** (optional): Additional notes about the analysis

#### Success Response (201 Created)
```json
{
  "message": "Analysis data added successfully",
  "analysis_result": {
    "id": 123,
    "analysis_name": "Vitamin D",
    "value": 45.2,
    "unit": "ng/mL",
    "reference_range": "30-100 ng/mL",
    "test_date": "2024-01-15",
    "verification_status": "verified",
    "ai_confidence_score": 1.0,
    "analysis_type_details": {
      "id": 5,
      "name": "Vitamin D",
      "standard_unit": "ng/mL",
      "reference_range_min": 30.0,
      "reference_range_max": 100.0
    },
    "created_at": "2024-01-15T10:30:00Z"
  },
  "analysis_type_matched": true,
  "analysis_type": {
    "id": 5,
    "name": "Vitamin D",
    "common_names": ["25-OH Vitamin D", "25-Hydroxyvitamin D"],
    "standard_unit": "ng/mL",
    "reference_range_min": 30.0,
    "reference_range_max": 100.0,
    "description": "Vitamin D level measurement"
  }
}
```

#### Error Response (400 Bad Request)
```json
{
  "analysis_name": ["This field is required."],
  "value": ["Value cannot be negative."]
}
```

### 2. Get Analysis Type Suggestions

**Endpoint:** `GET /api/health-analysis/suggest-types/?q={query}`  
**Authentication:** Required (JWT token)

#### Query Parameters
- **`q`** (required): Search query string

#### Example Request
```
GET /api/health-analysis/suggest-types/?q=vitamin
```

#### Success Response (200 OK)
```json
{
  "suggestions": [
    {
      "id": 5,
      "name": "Vitamin D",
      "common_names": ["25-OH Vitamin D", "25-Hydroxyvitamin D"],
      "standard_unit": "ng/mL",
      "reference_range_min": 30.0,
      "reference_range_max": 100.0,
      "description": "Vitamin D level measurement",
      "match_score": 1.0
    },
    {
      "id": 6,
      "name": "Vitamin B12",
      "common_names": ["Cobalamin"],
      "standard_unit": "pg/mL",
      "reference_range_min": 200.0,
      "reference_range_max": 900.0,
      "description": "Vitamin B12 level measurement",
      "match_score": 0.8
    }
  ],
  "query": "vitamin",
  "total": 2
}
```

## Frontend Implementation Guide

### 1. Form Structure

Create a form with the following fields:

```html
<form id="manual-analysis-form">
  <!-- Analysis Name with Auto-suggestions -->
  <div class="form-group">
    <label for="analysis_name">Analysis Name *</label>
    <input 
      type="text" 
      id="analysis_name" 
      name="analysis_name" 
      required 
      autocomplete="off"
      placeholder="e.g., Vitamin D, Cholesterol"
    />
    <div id="suggestions-dropdown" class="suggestions-dropdown"></div>
  </div>

  <!-- Value -->
  <div class="form-group">
    <label for="value">Value *</label>
    <input 
      type="number" 
      id="value" 
      name="value" 
      step="0.01" 
      required 
      min="0"
      placeholder="e.g., 45.2"
    />
  </div>

  <!-- Unit -->
  <div class="form-group">
    <label for="unit">Unit of Measurement *</label>
    <input 
      type="text" 
      id="unit" 
      name="unit" 
      required 
      placeholder="e.g., ng/mL, mg/dL"
    />
  </div>

  <!-- Reference Range -->
  <div class="form-group">
    <label for="reference_range">Normal Range (Optional)</label>
    <input 
      type="text" 
      id="reference_range" 
      name="reference_range" 
      placeholder="e.g., 30-100 ng/mL"
    />
  </div>

  <!-- Test Date -->
  <div class="form-group">
    <label for="test_date">Test Date</label>
    <input 
      type="date" 
      id="test_date" 
      name="test_date"
    />
  </div>

  <!-- Notes -->
  <div class="form-group">
    <label for="notes">Notes (Optional)</label>
    <textarea 
      id="notes" 
      name="notes" 
      rows="3"
      placeholder="Additional notes about this analysis..."
    ></textarea>
  </div>

  <!-- Hidden field for selected analysis type -->
  <input type="hidden" id="analysis_type_id" name="analysis_type_id" />

  <button type="submit">Add Analysis</button>
</form>
```

### 2. JavaScript Implementation

#### Auto-suggestion Functionality

```javascript
class ManualAnalysisForm {
  constructor() {
    this.form = document.getElementById('manual-analysis-form');
    this.analysisNameInput = document.getElementById('analysis_name');
    this.unitInput = document.getElementById('unit');
    this.referenceRangeInput = document.getElementById('reference_range');
    this.suggestionsDropdown = document.getElementById('suggestions-dropdown');
    this.analysisTypeIdInput = document.getElementById('analysis_type_id');
    
    this.setupEventListeners();
  }

  setupEventListeners() {
    // Auto-suggestions on analysis name input
    this.analysisNameInput.addEventListener('input', this.debounce((e) => {
      this.getSuggestions(e.target.value);
    }, 300));

    // Hide suggestions when clicking outside
    document.addEventListener('click', (e) => {
      if (!this.suggestionsDropdown.contains(e.target) && 
          !this.analysisNameInput.contains(e.target)) {
        this.hideSuggestions();
      }
    });

    // Form submission
    this.form.addEventListener('submit', (e) => {
      e.preventDefault();
      this.submitForm();
    });
  }

  async getSuggestions(query) {
    if (query.length < 2) {
      this.hideSuggestions();
      return;
    }

    try {
      const response = await fetch(`/api/health-analysis/suggest-types/?q=${encodeURIComponent(query)}`, {
        headers: {
          'Authorization': `Bearer ${this.getAuthToken()}`,
          'Content-Type': 'application/json'
        }
      });

      if (response.ok) {
        const data = await response.json();
        this.showSuggestions(data.suggestions);
      }
    } catch (error) {
      console.error('Error fetching suggestions:', error);
    }
  }

  showSuggestions(suggestions) {
    if (suggestions.length === 0) {
      this.hideSuggestions();
      return;
    }

    this.suggestionsDropdown.innerHTML = suggestions.map(suggestion => `
      <div class="suggestion-item" data-type-id="${suggestion.id}">
        <div class="suggestion-name">${suggestion.name}</div>
        <div class="suggestion-details">
          <span class="suggestion-unit">${suggestion.standard_unit}</span>
          ${suggestion.reference_range_min && suggestion.reference_range_max ? 
            `<span class="suggestion-range">${suggestion.reference_range_min}-${suggestion.reference_range_max}</span>` : 
            ''
          }
        </div>
        <div class="suggestion-common-names">
          ${suggestion.common_names.length > 0 ? 
            `Also known as: ${suggestion.common_names.join(', ')}` : 
            ''
          }
        </div>
      </div>
    `).join('');

    // Add click handlers to suggestions
    this.suggestionsDropdown.querySelectorAll('.suggestion-item').forEach(item => {
      item.addEventListener('click', () => {
        const typeId = item.dataset.typeId;
        const suggestion = suggestions.find(s => s.id == typeId);
        this.selectSuggestion(suggestion);
      });
    });

    this.suggestionsDropdown.style.display = 'block';
  }

  selectSuggestion(suggestion) {
    // Fill form fields with suggestion data
    this.analysisNameInput.value = suggestion.name;
    this.unitInput.value = suggestion.standard_unit;
    this.analysisTypeIdInput.value = suggestion.id;
    
    // Fill reference range if available
    if (suggestion.reference_range_min && suggestion.reference_range_max) {
      this.referenceRangeInput.value = `${suggestion.reference_range_min}-${suggestion.reference_range_max}`;
    }

    this.hideSuggestions();
  }

  hideSuggestions() {
    this.suggestionsDropdown.style.display = 'none';
    this.suggestionsDropdown.innerHTML = '';
  }

  async submitForm() {
    const formData = new FormData(this.form);
    const data = {
      analysis_name: formData.get('analysis_name'),
      value: parseFloat(formData.get('value')),
      unit: formData.get('unit'),
      reference_range: formData.get('reference_range') || '',
      test_date: formData.get('test_date') || new Date().toISOString().split('T')[0],
      analysis_type_id: formData.get('analysis_type_id') || null,
      notes: formData.get('notes') || ''
    };

    try {
      const response = await fetch('/api/health-analysis/add-manual/', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${this.getAuthToken()}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
      });

      if (response.ok) {
        const result = await response.json();
        this.showSuccess(result);
        this.resetForm();
      } else {
        const error = await response.json();
        this.showError(error);
      }
    } catch (error) {
      console.error('Error submitting form:', error);
      this.showError({ error: 'Network error occurred' });
    }
  }

  showSuccess(result) {
    // Show success message
    alert(`Analysis added successfully! ${result.analysis_type_matched ? 'Matched with existing analysis type.' : ''}`);
    
    // Optionally redirect or refresh data
    // window.location.reload();
  }

  showError(error) {
    // Show error message
    if (error.error) {
      alert(`Error: ${error.error}`);
    } else {
      // Handle field validation errors
      const errorMessages = Object.entries(error)
        .map(([field, messages]) => `${field}: ${messages.join(', ')}`)
        .join('\n');
      alert(`Validation errors:\n${errorMessages}`);
    }
  }

  resetForm() {
    this.form.reset();
    this.analysisTypeIdInput.value = '';
    this.hideSuggestions();
  }

  getAuthToken() {
    // Get JWT token from localStorage, cookies, or wherever you store it
    return localStorage.getItem('authToken');
  }

  debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
      const later = () => {
        clearTimeout(timeout);
        func(...args);
      };
      clearTimeout(timeout);
      timeout = setTimeout(later, wait);
    };
  }
}

// Initialize the form when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
  new ManualAnalysisForm();
});
```

### 3. CSS Styling

```css
.suggestions-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  right: 0;
  background: white;
  border: 1px solid #ddd;
  border-top: none;
  border-radius: 0 0 4px 4px;
  box-shadow: 0 2px 4px rgba(0,0,0,0.1);
  max-height: 200px;
  overflow-y: auto;
  z-index: 1000;
  display: none;
}

.suggestion-item {
  padding: 12px;
  cursor: pointer;
  border-bottom: 1px solid #f0f0f0;
}

.suggestion-item:hover {
  background-color: #f8f9fa;
}

.suggestion-item:last-child {
  border-bottom: none;
}

.suggestion-name {
  font-weight: bold;
  color: #333;
  margin-bottom: 4px;
}

.suggestion-details {
  font-size: 0.9em;
  color: #666;
  margin-bottom: 2px;
}

.suggestion-unit {
  background: #e3f2fd;
  padding: 2px 6px;
  border-radius: 3px;
  margin-right: 8px;
}

.suggestion-range {
  color: #4caf50;
}

.suggestion-common-names {
  font-size: 0.8em;
  color: #999;
  font-style: italic;
}

.form-group {
  position: relative;
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 5px;
  font-weight: bold;
}

.form-group input,
.form-group textarea {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 14px;
}

.form-group input:focus,
.form-group textarea:focus {
  outline: none;
  border-color: #007bff;
  box-shadow: 0 0 0 2px rgba(0,123,255,0.25);
}

button[type="submit"] {
  background: #007bff;
  color: white;
  padding: 10px 20px;
  border: none;
  border-radius: 4px;
  cursor: pointer;
  font-size: 16px;
}

button[type="submit"]:hover {
  background: #0056b3;
}
```

## User Experience Flow

1. **User starts typing** in the "Analysis Name" field
2. **Auto-suggestions appear** after 2+ characters with matching analysis types
3. **User can either:**
   - Click on a suggestion to auto-fill the form
   - Continue typing to enter a custom analysis name
4. **Form fields are filled** automatically when a suggestion is selected:
   - Analysis name
   - Unit of measurement
   - Reference range (if available)
   - Analysis type ID (hidden field)
5. **User fills remaining fields** (value, test date, notes)
6. **Form submission** sends data to the backend
7. **Success/error feedback** is shown to the user

## Features

- ✅ **Auto-suggestions** based on existing analysis types
- ✅ **Smart matching** with relevance scoring
- ✅ **Auto-fill functionality** when suggestion is selected
- ✅ **Validation** on both frontend and backend
- ✅ **Error handling** with user-friendly messages
- ✅ **Responsive design** for mobile and desktop
- ✅ **Accessibility** with proper labels and keyboard navigation

## Integration Notes

- The manual entries are stored as "virtual documents" with `document_type='manual'`
- All manual entries are automatically marked as "verified" with 100% confidence
- The system attempts to match manual entries with existing analysis types
- Manual entries are included in the user's analysis history for trend tracking
- The same data structure is used for both document-parsed and manual entries

## Latest Results and Favorites (Frontend)

Each latest result includes `is_favorite` and is ordered with favorites first.

Key endpoints:
- `GET /api/health-analysis/results/latest/?limit=50` — latest per type with `is_favorite`
- `GET /api/health-analysis/results/latest/?favorites_only=1` — only favorites
- `GET /api/health-analysis/favorites/` — list favorites
- `POST /api/health-analysis/favorites/add/` — body `{ "analysis_type_id": number }`
- `DELETE /api/health-analysis/favorites/{analysis_type_id}/remove/`

Example React snippet for toggling favorite:
```tsx
function FavoriteToggle({ analysisTypeId, initialFavorite }) {
  const [isFavorite, setIsFavorite] = React.useState(initialFavorite);
  const token = localStorage.getItem('authToken');

  const toggle = async () => {
    const url = isFavorite
      ? `/api/health-analysis/favorites/${analysisTypeId}/remove/`
      : `/api/health-analysis/favorites/add/`;
    const method = isFavorite ? 'DELETE' : 'POST';
    const body = isFavorite ? undefined : JSON.stringify({ analysis_type_id: analysisTypeId });
    const res = await fetch(url, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
      },
      body,
    });
    if (res.ok) setIsFavorite(!isFavorite);
  };

  return (
    <button onClick={toggle} aria-pressed={isFavorite}>
      {isFavorite ? '★' : '☆'}
    </button>
  );
}
```
