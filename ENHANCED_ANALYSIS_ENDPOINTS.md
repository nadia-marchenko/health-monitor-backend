# Enhanced Analysis Endpoints Documentation

## Overview

This document describes the new enhanced analysis endpoints that support the frontend's enhanced all results view with trend data, expandable sections, and manual data entry features.

## New Endpoints

### 1. Trend Data for Analysis Cards

**Endpoint:** `GET /api/health-analysis/analysis-results/{analysis_type_id}/trend/`

**Purpose:** Provide 6-month trend data for each analysis type to show percentage changes and direction.

**Authentication:** Required (JWT Bearer token)

**Parameters:**
- `analysis_type_id` (path parameter): ID of the analysis type

**Response Format:**
```json
{
  "analysis_type_id": 1,
  "current_value": 120.5,
  "current_unit": "mg/dL",
  "current_date": "2024-01-15",
  "previous_value": 115.2,
  "previous_date": "2023-07-15",
  "percentage_change": 4.6,
  "direction": "up",
  "trend_period": "6_months"
}
```

**Error Responses:**
- `404 Not Found`: Analysis type not found or no data available
- `500 Internal Server Error`: Calculation error

**Example Usage:**
```bash
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     http://localhost:8000/api/health-analysis/analysis-results/1/trend/
```

### 2. Manual Data Entry

**Endpoint:** `POST /api/health-analysis/analysis-results/manual/`

**Purpose:** Allow users to manually add new data points for analysis types.

**Authentication:** Required (JWT Bearer token)

**Request Format:**
```json
{
  "analysis_type_id": 1,
  "value": 125.0,
  "unit": "mg/dL",
  "test_date": "2024-01-20",
  "notes": "Optional notes about the measurement"
}
```

**Required Fields:**
- `analysis_type_id`: ID of the analysis type
- `value`: Numeric value (must be non-negative)
- `unit`: Unit of measurement
- `test_date`: Date in YYYY-MM-DD format (cannot be in the future)

**Optional Fields:**
- `notes`: Additional notes about the measurement

**Response Format:**
```json
{
  "message": "Data point added successfully",
  "analysis_result": {
    "id": 123,
    "analysis_name": "Total Cholesterol",
    "value": 125.0,
    "unit": "mg/dL",
    "test_date": "2024-01-20",
    "verification_status": "verified",
    "is_verified": true,
    "needs_attention": false,
    "analysis_type_details": {
      "id": 1,
      "name": "Total Cholesterol",
      "standard_unit": "mg/dL",
      "reference_range_min": 100,
      "reference_range_max": 200
    },
    "created_at": "2024-01-20T10:30:00Z"
  }
}
```

**Error Responses:**
- `400 Bad Request`: Missing required fields, invalid values, or validation errors
- `500 Internal Server Error`: Save error

**Example Usage:**
```bash
curl -X POST \
     -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "analysis_type_id": 1,
       "value": 125.0,
       "unit": "mg/dL",
       "test_date": "2024-01-20",
       "notes": "Morning fasting test"
     }' \
     http://localhost:8000/api/health-analysis/analysis-results/manual/
```

### 3. Latest Results Only (with Favorites)

**Endpoint:** `GET /api/health-analysis/results/latest/`

**Purpose:** Get only the most recent result for each analysis type (instead of all results).

**Authentication:** Required (JWT Bearer token)

**Query Parameters:**
- `limit`: Number of results to return (optional, default: 50)
- `analysis_type`: Filter by specific analysis type ID (optional)
- `favorites_only`: If `1` or `true`, return only favorite analysis types (optional)
- `sort_by`: Sort by `test_date` or `created_at` (optional, default: `test_date`)
- `sort_order`: Sort order `asc` or `desc` (optional, default: `desc`)

**Response Format:**
```json
{
  "analysis_results": [
    {
      "id": 123,
      "analysis_name": "Total Cholesterol",
      "value": 125.0,
      "unit": "mg/dL",
      "reference_range": "100-200 mg/dL",
      "test_date": "2024-01-15",
      "verification_status": "verified",
      "ai_confidence_score": 0.95,
      "is_verified": true,
      "needs_attention": false,
      "is_favorite": true,
      "analysis_type_details": {
        "id": 1,
        "name": "Total Cholesterol",
        "standard_unit": "mg/dL",
        "reference_range_min": 100,
        "reference_range_max": 200
      },
      "created_at": "2024-01-15T10:30:00Z"
    }
  ],
  "total": 1,
  "filters": {
    "limit": 50,
    "analysis_type": null,
    "favorites_only": false,
    "sort_by": "test_date",
    "sort_order": "desc"
  }
}
```

**Example Usage:**
```bash
# Get latest results for all analysis types
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     http://localhost:8000/api/health-analysis/results/latest/

# Get latest results with limit
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?limit=10"

# Get latest result for specific analysis type
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?analysis_type=1"

# Get only favorites (sorted favorites first by default)
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?favorites_only=1"

# Sort by test_date in ascending order (oldest first)
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?sort_by=test_date&sort_order=asc"

# Sort by created_at in descending order (newest entries first)
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?sort_by=created_at&sort_order=desc"

# Combine sorting with other filters
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     "http://localhost:8000/api/health-analysis/results/latest/?limit=10&sort_by=test_date&sort_order=asc&favorites_only=1"
```

## Database Schema Updates

### New Fields in AnalysisResult Model

The following fields have been added to the `AnalysisResult` model:

1. **`entry_type`**: ENUM field with choices:
   - `'document'`: Data parsed from uploaded documents
   - `'manual'`: Manually entered data

2. **`entry_source`**: VARCHAR field to track the source of data entry:
   - `'ai_parsed'`: Data extracted by AI from documents
   - `'user_manual'`: Data entered manually by user

3. **`notes`**: TEXT field for additional notes, especially useful for manual entries

### Migration

The database migration has been created and applied:
- Migration file: `health_analysis/migrations/0003_analysisresult_entry_source_and_more.py`
- Adds the three new fields to the `AnalysisResult` table

## Implementation Details

### Trend Calculation Logic

The trend calculation uses the following approach:

1. **Current Value**: Most recent verified result for the analysis type
2. **Previous Value**: Closest result from approximately 6 months ago (±30 days window)
3. **Fallback**: If no result in the 6-month window, uses the closest older result
4. **Percentage Change**: `((current - previous) / previous) * 100`
5. **Direction**: 
   - `'up'`: Positive change > 1%
   - `'down'`: Negative change > 1%
   - `'stable'`: Change < 1%
   - `'insufficient_data'`: No historical data available

### Manual Data Entry Validation

The manual data entry endpoint includes comprehensive validation:

1. **Required Fields**: All required fields must be present
2. **Analysis Type**: Must exist in the database
3. **Value**: Must be a valid non-negative number
4. **Date**: Must be in YYYY-MM-DD format and not in the future
5. **Unit**: Must be provided (no specific validation on unit format)

### Latest Results Logic

The latest results endpoint:

1. **Filters**: Only returns verified results
2. **Deduplication**: Returns only the most recent result per analysis type
3. **Ordering**: Orders by test_date (desc), then created_at (desc)
4. **Pagination**: Supports limit parameter for performance

## Error Handling

All endpoints follow a consistent error response format:

```json
{
  "error": "Error message",
  "code": "ERROR_CODE",
  "details": "Additional error details if applicable"
}
```

### Common Error Codes

- `NO_DATA`: No data available for the request
- `INVALID_ANALYSIS_TYPE`: Analysis type not found
- `MISSING_FIELD`: Required field missing
- `INVALID_VALUE`: Invalid value provided
- `INVALID_DATE`: Invalid date format or future date
- `CALCULATION_ERROR`: Error in trend calculation
- `SAVE_ERROR`: Error saving data
- `QUERY_ERROR`: Error querying data

## Performance Considerations

### Database Indexes

Consider adding the following indexes for better performance:

```sql
-- Index for trend calculations
CREATE INDEX idx_analysis_result_user_type_date ON health_analysis_analysisresult (user_id, analysis_type_id, test_date DESC);

-- Index for latest results queries
CREATE INDEX idx_analysis_result_user_verified_date ON health_analysis_analysisresult (user_id, verification_status, test_date DESC, created_at DESC);
```

### Caching

For frequently accessed trend data, consider implementing caching:

1. **Trend Data**: Cache trend calculations for 1 hour
2. **Latest Results**: Cache for 15 minutes
3. **Analysis Types**: Cache for 24 hours

## Testing

A test script is provided at `test_new_endpoints.py` that demonstrates how to test all the new endpoints. Update the `TEST_USER_TOKEN` variable with a valid JWT token and run the tests.

## Security Considerations

1. **Authentication**: All endpoints require valid JWT authentication
2. **Authorization**: Users can only access their own data
3. **Input Validation**: All input is validated before processing
4. **Rate Limiting**: Consider implementing rate limiting for manual data entry
5. **Data Sanitization**: All user input is properly sanitized

## Migration Strategy

The implementation follows a phased approach:

1. ✅ **Phase 1**: Database schema updates and migrations
2. ✅ **Phase 2**: Trend calculation endpoint implementation
3. ✅ **Phase 3**: Manual data entry endpoint implementation
4. ✅ **Phase 4**: Latest results endpoint implementation
5. ✅ **Phase 5**: URL routing and error handling
6. 🔄 **Phase 6**: Performance optimization and caching (future)

## Frontend Integration

These endpoints are designed to work seamlessly with the enhanced frontend features:

1. **Analysis Cards**: Use trend endpoint to show percentage changes and direction indicators
2. **Manual Entry**: Use manual entry endpoint for the expandable manual data entry sections
3. **Latest Results**: Use latest results endpoint to show only the most recent data points

The response formats match exactly what the frontend expects, ensuring smooth integration.
