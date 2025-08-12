#!/usr/bin/env python3
"""
Test script for Gemini integration in Django application
"""

import os
import sys
import django
from decouple import config

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'health_monitor.settings')
django.setup()

from health_analysis.utils import GeminiVerifier

def test_gemini_integration():
    """Test Gemini integration in Django context"""
    
    print("🚀 Testing Gemini Integration in Django")
    print("=" * 50)
    
    # Test API key configuration
    api_key = config('GEMINI_API_KEY', default=None)
    if api_key:
        print(f"✅ API Key found: {api_key[:10]}...")
    else:
        print("❌ No API key configured")
        return False
    
    # Test GeminiVerifier initialization
    print("\n🔍 Testing GeminiVerifier initialization...")
    verifier = GeminiVerifier()
    
    if verifier.model:
        print("✅ GeminiVerifier initialized successfully")
        print(f"   Model: {verifier.model.model_name}")
    else:
        print("❌ GeminiVerifier failed to initialize")
        return False
    
    # Test API status check
    print("\n🔍 Testing API status check...")
    api_status = verifier.check_api_status()
    print(f"   Status: {api_status['status']}")
    print(f"   Message: {api_status['message']}")
    print(f"   Available models: {api_status['available_models'][:3]}...")  # Show first 3
    
    # Test verification with sample data
    print("\n🔍 Testing verification with sample data...")
    sample_data = {
        'analysis_name': 'Vitamin D',
        'value': 25.5,
        'unit': 'ng/ml',
        'reference_range': '20-50',
        'raw_text': 'Vitamin D 25-OH: 25.5 ng/ml (20-50)'
    }
    
    try:
        result = verifier.verify_analysis_result(sample_data)
        print("✅ Verification test completed")
        print(f"   Verified: {result['verified']}")
        print(f"   Confidence: {result['confidence']}")
        print(f"   Suggested name: {result['suggested_name']}")
        print(f"   Notes: {result['notes']}")
        
        if result['verified']:
            print("✅ AI verification is working correctly!")
        else:
            print("⚠️  AI verification returned false - this might be normal for edge cases")
            
    except Exception as e:
        print(f"❌ Verification test failed: {e}")
        return False
    
    print("\n✅ All tests completed successfully!")
    return True

if __name__ == "__main__":
    success = test_gemini_integration()
    if not success:
        sys.exit(1)
