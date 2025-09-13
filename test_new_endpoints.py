#!/usr/bin/env python3
"""
Test script for the new enhanced analysis endpoints
"""

import requests
import json
from datetime import date, timedelta

# Configuration
BASE_URL = "http://localhost:8000/api/health-analysis"
TEST_USER_TOKEN = "your_jwt_token_here"  # Replace with actual token

def test_trend_endpoint():
    """Test the trend calculation endpoint"""
    print("Testing trend endpoint...")
    
    headers = {
        'Authorization': f'Bearer {TEST_USER_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    # Test with a valid analysis type ID
    response = requests.get(f"{BASE_URL}/analysis-results/1/trend/", headers=headers)
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()

def test_manual_entry_endpoint():
    """Test the manual data entry endpoint"""
    print("Testing manual entry endpoint...")
    
    headers = {
        'Authorization': f'Bearer {TEST_USER_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    # Test data
    test_data = {
        "analysis_type_id": 1,
        "value": 125.0,
        "unit": "mg/dL",
        "test_date": "2024-01-20",
        "notes": "Test manual entry"
    }
    
    response = requests.post(f"{BASE_URL}/analysis-results/manual/", 
                           headers=headers, 
                           data=json.dumps(test_data))
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()

def test_latest_results_endpoint():
    """Test the latest results endpoint"""
    print("Testing latest results endpoint...")
    
    headers = {
        'Authorization': f'Bearer {TEST_USER_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    # Test with default parameters
    response = requests.get(f"{BASE_URL}/analysis-results/latest/", headers=headers)
    
    print(f"Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()
    
    # Test with limit parameter
    response = requests.get(f"{BASE_URL}/analysis-results/latest/?limit=5", headers=headers)
    
    print(f"Status Code (with limit): {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()

def test_error_handling():
    """Test error handling for invalid requests"""
    print("Testing error handling...")
    
    headers = {
        'Authorization': f'Bearer {TEST_USER_TOKEN}',
        'Content-Type': 'application/json'
    }
    
    # Test invalid analysis type ID for trend
    response = requests.get(f"{BASE_URL}/analysis-results/99999/trend/", headers=headers)
    print(f"Invalid trend ID - Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()
    
    # Test invalid manual entry data
    invalid_data = {
        "analysis_type_id": 99999,
        "value": -10,  # Invalid negative value
        "unit": "mg/dL",
        "test_date": "2025-01-01"  # Future date
    }
    
    response = requests.post(f"{BASE_URL}/analysis-results/manual/", 
                           headers=headers, 
                           data=json.dumps(invalid_data))
    
    print(f"Invalid manual entry - Status Code: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")
    print()

if __name__ == "__main__":
    print("Testing Enhanced Analysis Endpoints")
    print("=" * 50)
    
    # Note: These tests require a running server and valid authentication
    print("Note: Make sure the Django server is running and you have a valid JWT token")
    print("Update TEST_USER_TOKEN variable with your actual token")
    print()
    
    # Uncomment these when you have a valid token and running server
    # test_trend_endpoint()
    # test_manual_entry_endpoint()
    # test_latest_results_endpoint()
    # test_error_handling()
    
    print("Test script ready. Update TEST_USER_TOKEN and uncomment test functions to run.")
