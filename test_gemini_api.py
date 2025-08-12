#!/usr/bin/env python3
"""
Test script for Gemini API configuration
This script helps debug Gemini API issues by testing different model names and configurations.
"""

import os
import sys
import google.generativeai as genai
from decouple import config

def test_gemini_api():
    """Test Gemini API with different configurations"""
    
    # Get API key
    api_key = config('GEMINI_API_KEY', default=None)
    if not api_key:
        print("❌ No GEMINI_API_KEY found in environment variables")
        print("Please set your Gemini API key in .env file or environment")
        return False
    
    print(f"✅ API Key found: {api_key[:10]}...")
    
    # Configure the API
    try:
        genai.configure(api_key=api_key)
        print("✅ API configured successfully")
    except Exception as e:
        print(f"❌ Failed to configure API: {e}")
        return False
    
    # Test different model names
    model_names = [
        'gemini-1.5-pro',
        'gemini-1.0-pro', 
        'gemini-pro',
        'gemini-1.5-flash',
        'gemini-1.0-pro-001'
    ]
    
    working_models = []
    
    for model_name in model_names:
        print(f"\n🔍 Testing model: {model_name}")
        try:
            model = genai.GenerativeModel(model_name)
            response = model.generate_content("Hello, this is a test message.")
            print(f"✅ {model_name} - SUCCESS")
            print(f"   Response: {response.text[:100]}...")
            working_models.append(model_name)
        except Exception as e:
            print(f"❌ {model_name} - FAILED")
            print(f"   Error: {str(e)}")
    
    # Summary
    print(f"\n📊 Summary:")
    print(f"   Working models: {working_models}")
    print(f"   Failed models: {[m for m in model_names if m not in working_models]}")
    
    if working_models:
        print(f"\n✅ Recommendation: Use '{working_models[0]}' as your primary model")
        return True
    else:
        print(f"\n❌ No working models found. Please check your API key and permissions.")
        return False

def test_model_listing():
    """Test if we can list available models"""
    print("\n🔍 Testing model listing...")
    try:
        models = genai.list_models()
        gemini_models = [model.name for model in models if 'gemini' in model.name.lower()]
        print(f"✅ Available Gemini models: {gemini_models}")
        return gemini_models
    except Exception as e:
        print(f"❌ Failed to list models: {e}")
        return []

if __name__ == "__main__":
    print("🚀 Gemini API Test Script")
    print("=" * 50)
    
    success = test_gemini_api()
    test_model_listing()
    
    if success:
        print("\n✅ Tests completed successfully!")
        print("You can now use the working model in your Django application.")
    else:
        print("\n❌ Tests failed. Please check your configuration.")
        sys.exit(1)
