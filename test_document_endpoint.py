#!/usr/bin/env python3
"""
Test script to verify document endpoint supports HEAD requests
"""

import requests
import json

# Test configuration
BASE_URL = "http://localhost:8000"
DOCUMENT_ENDPOINT = f"{BASE_URL}/api/health-analysis/document/11/"

def test_head_request():
    """Test HEAD request to document endpoint"""
    print("Testing HEAD request to document endpoint...")
    
    try:
        # Test HEAD request
        response = requests.head(DOCUMENT_ENDPOINT)
        
        print(f"Status Code: {response.status_code}")
        print(f"Headers:")
        for key, value in response.headers.items():
            print(f"  {key}: {value}")
        
        if response.status_code == 200:
            print("✅ HEAD request successful!")
        else:
            print(f"❌ HEAD request failed with status {response.status_code}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")

def test_options_request():
    """Test OPTIONS request to document endpoint"""
    print("\nTesting OPTIONS request to document endpoint...")
    
    try:
        # Test OPTIONS request
        response = requests.options(DOCUMENT_ENDPOINT)
        
        print(f"Status Code: {response.status_code}")
        print(f"Headers:")
        for key, value in response.headers.items():
            print(f"  {key}: {value}")
        
        if response.status_code == 200:
            print("✅ OPTIONS request successful!")
        else:
            print(f"❌ OPTIONS request failed with status {response.status_code}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")

def test_cors_headers():
    """Test CORS headers for iframe embedding"""
    print("\nTesting CORS headers for iframe embedding...")
    
    try:
        # Test GET request to check CORS headers
        response = requests.get(DOCUMENT_ENDPOINT)
        
        print(f"Status Code: {response.status_code}")
        
        # Check for CORS headers
        cors_headers = [
            'Access-Control-Allow-Origin',
            'Access-Control-Allow-Credentials',
            'Access-Control-Allow-Methods',
            'Access-Control-Allow-Headers',
            'X-Frame-Options'
        ]
        
        print("CORS Headers:")
        for header in cors_headers:
            value = response.headers.get(header)
            if value:
                print(f"  ✅ {header}: {value}")
            else:
                print(f"  ❌ {header}: Not found")
        
        # Check if iframe embedding is allowed
        x_frame_options = response.headers.get('X-Frame-Options')
        if x_frame_options == 'ALLOWALL':
            print("✅ Iframe embedding is allowed!")
        else:
            print(f"⚠️  Iframe embedding: {x_frame_options}")
            
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")

if __name__ == "__main__":
    print("Document Endpoint Test")
    print("=" * 50)
    
    test_head_request()
    test_options_request()
    test_cors_headers()
    
    print("\n" + "=" * 50)
    print("Test completed!")

