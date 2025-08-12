# Gemini API Troubleshooting Guide

## Error: "404 models/gemini-pro is not found for API version v1beta"

This error occurs because the `gemini-pro` model has been deprecated by Google. The current Gemini models have different names.

## Quick Fix

The code has been updated to automatically try different model versions:

1. `gemini-1.5-pro` (recommended)
2. `gemini-1.0-pro` 
3. `gemini-pro` (fallback)

## Testing Your API Configuration

### Option 1: Use the Test Script

Run the provided test script to check your API configuration:

```bash
python test_gemini_api.py
```

This script will:
- Test your API key
- Try different model names
- Show which models work
- Provide recommendations

### Option 2: Use the Django API Endpoint

After starting your Django server, visit:

```
GET /api/health-analysis/api-status/
```

This endpoint will show:
- API key configuration status
- Available models
- Model initialization status

## Common Issues and Solutions

### 1. API Key Issues

**Problem**: "No API key configured"
**Solution**: 
- Set your Gemini API key in `.env` file:
  ```
  GEMINI_API_KEY=your_api_key_here
  ```
- Or set it as an environment variable:
  ```bash
  export GEMINI_API_KEY=your_api_key_here
  ```

### 2. Model Not Found

**Problem**: "404 models/gemini-pro is not found"
**Solution**: The code now automatically tries newer model versions. If you still get errors:

1. Check your API key permissions
2. Ensure you have access to Gemini models
3. Try the test script to see which models work

### 3. Rate Limiting

**Problem**: "429 Rate limit exceeded"
**Solution**: 
- Wait a few minutes before trying again
- Check your API quota in Google AI Studio

### 4. Access Denied

**Problem**: "403 Access denied"
**Solution**:
- Verify your API key is correct
- Check if your account has access to Gemini models
- Ensure billing is set up if required

## Current Model Names

As of 2024, the available Gemini models are:

- `gemini-1.5-pro` - Latest and most capable
- `gemini-1.0-pro` - Stable version
- `gemini-1.5-flash` - Faster, lighter version
- `gemini-pro` - Legacy (deprecated)

## Debugging Steps

1. **Check API Key**: Ensure your API key is valid and has proper permissions
2. **Test Models**: Use the test script to see which models work
3. **Check Logs**: Look at Django logs for detailed error messages
4. **Verify Billing**: Ensure your Google Cloud project has billing enabled
5. **API Quotas**: Check if you've exceeded API quotas

## Environment Setup

Make sure you have the required packages:

```bash
pip install google-generativeai python-decouple
```

## Getting a Gemini API Key

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Add it to your `.env` file:
   ```
   GEMINI_API_KEY=your_api_key_here
   ```

## Fallback Behavior

If AI verification fails, the system will:
- Continue processing without AI verification
- Store the original parsed results
- Log the error for debugging
- Return a user-friendly error message

This ensures your application continues to work even if the AI service is unavailable.
