#!/usr/bin/env python3
"""
Comprehensive backend API testing for Shopify Integration
Tests all endpoints without requiring real Shopify credentials
"""

import requests
import json
import sys
import time
from datetime import datetime
from typing import Dict, Any, Optional

class ShopifyIntegrationTester:
    def __init__(self, base_url: str = "https://catalog-bridge-2.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []
        self.shop_id = None
        
    def log_test(self, name: str, success: bool, details: str = "", response_data: Any = None):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            
        result = {
            "test_name": name,
            "success": success,
            "details": details,
            "response_data": response_data,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} - {name}")
        if details:
            print(f"    {details}")
        if not success and response_data:
            print(f"    Response: {response_data}")
        print()

    def make_request(self, method: str, endpoint: str, data: Optional[Dict] = None, 
                    expected_status: int = 200, timeout: int = 30) -> tuple[bool, Any]:
        """Make HTTP request and return success status and response data"""
        url = f"{self.api_url}{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        try:
            if method.upper() == 'GET':
                response = requests.get(url, headers=headers, timeout=timeout)
            elif method.upper() == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=timeout)
            else:
                return False, f"Unsupported method: {method}"
            
            success = response.status_code == expected_status
            try:
                response_data = response.json()
            except:
                response_data = {"status_code": response.status_code, "text": response.text[:200]}
                
            return success, response_data
            
        except requests.exceptions.Timeout:
            return False, "Request timeout"
        except requests.exceptions.ConnectionError:
            return False, "Connection error"
        except Exception as e:
            return False, f"Request error: {str(e)}"

    def test_root_endpoint(self):
        """Test API root endpoint"""
        success, data = self.make_request('GET', '/')
        
        if success and isinstance(data, dict):
            has_message = 'message' in data
            has_version = 'version' in data
            if has_message and has_version:
                self.log_test("Root endpoint returns version info", True, 
                            f"Message: {data.get('message')}, Version: {data.get('version')}")
            else:
                self.log_test("Root endpoint returns version info", False, 
                            "Missing message or version field", data)
        else:
            self.log_test("Root endpoint returns version info", False, 
                        "Invalid response format", data)

    def test_shopify_status(self):
        """Test Shopify connection status endpoint"""
        success, data = self.make_request('GET', '/shopify/status')
        
        if success and isinstance(data, dict):
            has_connected = 'connected' in data
            has_stats = 'stats' in data
            if has_connected and has_stats:
                self.log_test("GET /shopify/status returns connection status", True,
                            f"Connected: {data.get('connected')}, Stats: {data.get('stats')}")
            else:
                self.log_test("GET /shopify/status returns connection status", False,
                            "Missing connected or stats field", data)
        else:
            self.log_test("GET /shopify/status returns connection status", False,
                        "Invalid response format", data)

    def test_shopify_connect_no_credentials(self):
        """Test Shopify connect endpoint without API credentials (should return error)"""
        test_data = {"shop_domain": "test-shop.myshopify.com"}
        # Try both 500 and 422 as valid error codes
        success_500, data_500 = self.make_request('POST', '/shopify/connect', test_data, expected_status=500)
        success_422, data_422 = self.make_request('POST', '/shopify/connect', test_data, expected_status=422)
        
        success = success_500 or success_422
        data = data_500 if success_500 else data_422
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'credentials' in detail.lower() or 'api' in detail.lower():
                self.log_test("POST /shopify/connect returns error without credentials", True,
                            f"Proper error: {detail}")
            else:
                self.log_test("POST /shopify/connect returns error without credentials", False,
                            f"Unexpected error message: {detail}", data)
        else:
            self.log_test("POST /shopify/connect returns error without credentials", False,
                        "Expected error status with credentials message", data)

    def test_shopify_import_no_shop(self):
        """Test import endpoint with non-existent shop"""
        test_data = {"shop_id": "non-existent-shop-id"}
        success, data = self.make_request('POST', '/shopify/import', test_data, expected_status=404)
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'not found' in detail.lower():
                self.log_test("POST /shopify/import returns 404 for non-existent shop", True,
                            f"Proper error: {detail}")
            else:
                self.log_test("POST /shopify/import returns 404 for non-existent shop", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("POST /shopify/import returns 404 for non-existent shop", False,
                        "Expected 404 status", data)

    def test_webhook_endpoint_no_hmac(self):
        """Test webhook endpoint without proper HMAC (should return 401)"""
        test_payload = {"id": 123, "title": "Test Product"}
        
        # Make request without proper headers
        url = f"{self.api_url}/shopify/webhook"
        headers = {'Content-Type': 'application/json'}
        
        try:
            response = requests.post(url, json=test_payload, headers=headers, timeout=30)
            success = response.status_code == 401
            
            if success:
                try:
                    data = response.json()
                    detail = data.get('detail', '')
                    if 'hmac' in detail.lower() or 'invalid' in detail.lower():
                        self.log_test("POST /shopify/webhook verifies HMAC", True,
                                    f"Proper HMAC validation: {detail}")
                    else:
                        self.log_test("POST /shopify/webhook verifies HMAC", False,
                                    f"Unexpected error: {detail}")
                except:
                    self.log_test("POST /shopify/webhook verifies HMAC", True,
                                "Returns 401 for invalid HMAC")
            else:
                self.log_test("POST /shopify/webhook verifies HMAC", False,
                            f"Expected 401, got {response.status_code}")
                
        except Exception as e:
            self.log_test("POST /shopify/webhook verifies HMAC", False,
                        f"Request error: {str(e)}")

    def test_products_endpoint_no_shop(self):
        """Test products endpoint without shop_id parameter"""
        success, data = self.make_request('GET', '/shopify/products', expected_status=422)
        
        if success:
            self.log_test("GET /shopify/products requires shop_id parameter", True,
                        "Returns 422 for missing shop_id")
        else:
            self.log_test("GET /shopify/products requires shop_id parameter", False,
                        "Should return 422 for missing required parameter", data)

    def test_products_endpoint_with_shop_id(self):
        """Test products endpoint with shop_id parameter"""
        success, data = self.make_request('GET', '/shopify/products?shop_id=test-shop-id')
        
        if success and isinstance(data, dict):
            has_products = 'products' in data
            has_total = 'total' in data
            has_page = 'page' in data
            
            if has_products and has_total and has_page:
                self.log_test("GET /shopify/products returns paginated products", True,
                            f"Products: {len(data.get('products', []))}, Total: {data.get('total')}")
            else:
                self.log_test("GET /shopify/products returns paginated products", False,
                            "Missing required pagination fields", data)
        else:
            self.log_test("GET /shopify/products returns paginated products", False,
                        "Invalid response format", data)

    def test_collections_endpoint(self):
        """Test collections endpoint"""
        success, data = self.make_request('GET', '/shopify/collections?shop_id=test-shop-id')
        
        if success and isinstance(data, dict):
            has_collections = 'collections' in data
            if has_collections:
                self.log_test("GET /shopify/collections returns collections list", True,
                            f"Collections: {len(data.get('collections', []))}")
            else:
                self.log_test("GET /shopify/collections returns collections list", False,
                            "Missing collections field", data)
        else:
            self.log_test("GET /shopify/collections returns collections list", False,
                        "Invalid response format", data)

    def test_jobs_endpoint(self):
        """Test sync jobs endpoint"""
        success, data = self.make_request('GET', '/shopify/jobs?shop_id=test-shop-id')
        
        if success and isinstance(data, dict):
            has_jobs = 'jobs' in data
            if has_jobs:
                self.log_test("GET /shopify/jobs returns sync jobs", True,
                            f"Jobs: {len(data.get('jobs', []))}")
            else:
                self.log_test("GET /shopify/jobs returns sync jobs", False,
                            "Missing jobs field", data)
        else:
            self.log_test("GET /shopify/jobs returns sync jobs", False,
                        "Invalid response format", data)

    def test_logs_endpoint(self):
        """Test error logs endpoint"""
        success, data = self.make_request('GET', '/shopify/logs?shop_id=test-shop-id')
        
        if success and isinstance(data, dict):
            has_logs = 'logs' in data
            if has_logs:
                self.log_test("GET /shopify/logs returns error logs", True,
                            f"Logs: {len(data.get('logs', []))}")
            else:
                self.log_test("GET /shopify/logs returns error logs", False,
                            "Missing logs field", data)
        else:
            self.log_test("GET /shopify/logs returns error logs", False,
                        "Invalid response format", data)

    def test_activity_endpoint(self):
        """Test webhook activity endpoint"""
        success, data = self.make_request('GET', '/shopify/activity?shop_id=test-shop-id')
        
        if success and isinstance(data, dict):
            has_events = 'events' in data
            if has_events:
                self.log_test("GET /shopify/activity returns webhook events", True,
                            f"Events: {len(data.get('events', []))}")
            else:
                self.log_test("GET /shopify/activity returns webhook events", False,
                            "Missing events field", data)
        else:
            self.log_test("GET /shopify/activity returns webhook events", False,
                        "Invalid response format", data)

    def test_disconnect_endpoint(self):
        """Test disconnect endpoint"""
        success, data = self.make_request('POST', '/shopify/disconnect?shop_id=test-shop-id', 
                                        expected_status=404)
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'not found' in detail.lower():
                self.log_test("POST /shopify/disconnect handles non-existent shop", True,
                            f"Proper error: {detail}")
            else:
                self.log_test("POST /shopify/disconnect handles non-existent shop", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("POST /shopify/disconnect handles non-existent shop", False,
                        "Expected 404 status", data)

    def test_shops_endpoint(self):
        """Test list shops endpoint"""
        success, data = self.make_request('GET', '/shopify/shops')
        
        if success and isinstance(data, dict):
            has_shops = 'shops' in data
            if has_shops:
                self.log_test("GET /shopify/shops returns shops list", True,
                            f"Shops: {len(data.get('shops', []))}")
            else:
                self.log_test("GET /shopify/shops returns shops list", False,
                            "Missing shops field", data)
        else:
            self.log_test("GET /shopify/shops returns shops list", False,
                        "Invalid response format", data)

    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting Shopify Integration Backend API Tests")
        print(f"Testing against: {self.base_url}")
        print("=" * 60)
        
        # Test all endpoints
        self.test_root_endpoint()
        self.test_shopify_status()
        self.test_shopify_connect_no_credentials()
        self.test_shopify_import_no_shop()
        self.test_webhook_endpoint_no_hmac()
        self.test_products_endpoint_no_shop()
        self.test_products_endpoint_with_shop_id()
        self.test_collections_endpoint()
        self.test_jobs_endpoint()
        self.test_logs_endpoint()
        self.test_activity_endpoint()
        self.test_disconnect_endpoint()
        self.test_shops_endpoint()
        
        # Print summary
        print("=" * 60)
        print(f"📊 Test Summary: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print(f"⚠️  {self.tests_run - self.tests_passed} tests failed")
            return 1

def main():
    """Main test runner"""
    tester = ShopifyIntegrationTester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())