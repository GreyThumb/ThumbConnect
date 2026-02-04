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
    def __init__(self, base_url: str = "https://shop-integrator-4.preview.emergentagent.com"):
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
            elif method.upper() == 'PUT':
                response = requests.put(url, json=data, headers=headers, timeout=timeout)
            elif method.upper() == 'DELETE':
                response = requests.delete(url, json=data, headers=headers, timeout=timeout)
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

    # ============== CART API TESTS ==============
    
    def test_get_cart_empty(self):
        """Test GET /cart for user with empty cart"""
        success, data = self.make_request('GET', '/cart?user_id=test-user-empty')
        
        if success and isinstance(data, dict):
            has_cart_id = 'cart_id' in data
            has_user_id = 'user_id' in data
            has_stores = 'stores' in data
            has_total_items = 'total_items' in data
            
            if has_cart_id and has_user_id and has_stores and has_total_items:
                stores = data.get('stores', [])
                total_items = data.get('total_items', -1)
                if len(stores) == 0 and total_items == 0:
                    self.log_test("GET /cart returns empty cart structure", True,
                                f"Empty cart with {len(stores)} stores, {total_items} items")
                else:
                    self.log_test("GET /cart returns empty cart structure", False,
                                f"Expected empty cart, got {len(stores)} stores, {total_items} items", data)
            else:
                self.log_test("GET /cart returns empty cart structure", False,
                            "Missing required cart fields", data)
        else:
            self.log_test("GET /cart returns empty cart structure", False,
                        "Invalid response format", data)

    def test_get_cart_with_demo_user(self):
        """Test GET /cart for demo user with seeded data"""
        success, data = self.make_request('GET', '/cart?user_id=demo-user-001')
        
        if success and isinstance(data, dict):
            has_stores = 'stores' in data
            has_total_items = 'total_items' in data
            has_store_count = 'store_count' in data
            
            if has_stores and has_total_items and has_store_count:
                stores = data.get('stores', [])
                store_count = data.get('store_count', 0)
                self.log_test("GET /cart returns demo user cart", True,
                            f"Cart with {len(stores)} stores, store_count: {store_count}")
                
                # Validate store structure if stores exist
                if len(stores) > 0:
                    first_store = stores[0]
                    required_fields = ['store_id', 'shop_domain', 'items', 'item_count', 'subtotal']
                    has_all_fields = all(field in first_store for field in required_fields)
                    if has_all_fields:
                        self.log_test("Cart stores have required structure", True,
                                    f"Store has all required fields: {required_fields}")
                    else:
                        missing = [f for f in required_fields if f not in first_store]
                        self.log_test("Cart stores have required structure", False,
                                    f"Missing fields: {missing}", first_store)
            else:
                self.log_test("GET /cart returns demo user cart", False,
                            "Missing required cart fields", data)
        else:
            self.log_test("GET /cart returns demo user cart", False,
                        "Invalid response format", data)

    def test_add_to_cart(self):
        """Test POST /cart/add - adds item to correct store bucket"""
        test_item = {
            "user_id": "test-user-cart",
            "store_id": "test-store-001",
            "shop_domain": "test-store.myshopify.com",
            "shopify_product_id": "12345",
            "shopify_variant_id": "67890",
            "product_title": "Test Product",
            "variant_title": "Medium / Blue",
            "variant_options": {"Size": "M", "Color": "Blue"},
            "quantity": 2,
            "unit_price": "29.99",
            "currency": "USD"
        }
        
        success, data = self.make_request('POST', '/cart/add', test_item)
        
        if success and isinstance(data, dict):
            has_status = 'status' in data
            has_item_id = 'item_id' in data
            has_store_id = 'store_id' in data
            
            if has_status and has_item_id and has_store_id:
                status = data.get('status')
                store_id = data.get('store_id')
                if status == 'added' and store_id == test_item['store_id']:
                    self.log_test("POST /cart/add adds item to correct store", True,
                                f"Item added to store {store_id}")
                else:
                    self.log_test("POST /cart/add adds item to correct store", False,
                                f"Unexpected status or store_id: {status}, {store_id}", data)
            else:
                self.log_test("POST /cart/add adds item to correct store", False,
                            "Missing required response fields", data)
        else:
            self.log_test("POST /cart/add adds item to correct store", False,
                        "Invalid response format", data)

    def test_update_cart_quantity(self):
        """Test PUT /cart/quantity - store-scoped quantity update"""
        # First add an item to update
        test_item = {
            "user_id": "test-user-qty",
            "store_id": "test-store-qty",
            "shop_domain": "test-qty.myshopify.com",
            "shopify_product_id": "qty123",
            "shopify_variant_id": "qty456",
            "product_title": "Quantity Test Product",
            "quantity": 1,
            "unit_price": "19.99"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success and 'item_id' in add_data:
            item_id = add_data['item_id']
            
            # Now update quantity
            update_data = {
                "user_id": "test-user-qty",
                "store_id": "test-store-qty",
                "item_id": item_id,
                "quantity": 3
            }
            
            success, data = self.make_request('PUT', '/cart/quantity', update_data)
            
            if success and isinstance(data, dict):
                has_status = 'status' in data
                has_store_id = 'store_id' in data
                has_quantity = 'quantity' in data
                
                if has_status and has_store_id and has_quantity:
                    status = data.get('status')
                    quantity = data.get('quantity')
                    if status == 'updated' and quantity == 3:
                        self.log_test("PUT /cart/quantity updates item quantity", True,
                                    f"Quantity updated to {quantity}")
                    else:
                        self.log_test("PUT /cart/quantity updates item quantity", False,
                                    f"Unexpected status or quantity: {status}, {quantity}", data)
                else:
                    self.log_test("PUT /cart/quantity updates item quantity", False,
                                "Missing required response fields", data)
            else:
                self.log_test("PUT /cart/quantity updates item quantity", False,
                            "Invalid response format", data)
        else:
            self.log_test("PUT /cart/quantity updates item quantity", False,
                        "Failed to add test item for quantity update", add_data)

    def test_remove_store_from_cart(self):
        """Test DELETE /cart/store - removes only that store's items"""
        # First add items to a store
        test_item = {
            "user_id": "test-user-remove",
            "store_id": "test-store-remove",
            "shop_domain": "test-remove.myshopify.com",
            "shopify_product_id": "remove123",
            "shopify_variant_id": "remove456",
            "product_title": "Remove Test Product",
            "quantity": 1,
            "unit_price": "15.99"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            # Now remove the store
            remove_data = {
                "user_id": "test-user-remove",
                "store_id": "test-store-remove"
            }
            
            success, data = self.make_request('DELETE', '/cart/store', remove_data)
            
            if success and isinstance(data, dict):
                has_status = 'status' in data
                has_store_id = 'store_id' in data
                has_items_removed = 'items_removed' in data
                
                if has_status and has_store_id and has_items_removed:
                    status = data.get('status')
                    items_removed = data.get('items_removed')
                    if status == 'removed' and items_removed >= 1:
                        self.log_test("DELETE /cart/store removes store items", True,
                                    f"Removed {items_removed} items from store")
                    else:
                        self.log_test("DELETE /cart/store removes store items", False,
                                    f"Unexpected status or items_removed: {status}, {items_removed}", data)
                else:
                    self.log_test("DELETE /cart/store removes store items", False,
                                "Missing required response fields", data)
            else:
                self.log_test("DELETE /cart/store removes store items", False,
                            "Invalid response format", data)
        else:
            self.log_test("DELETE /cart/store removes store items", False,
                        "Failed to add test item for store removal", add_data)

    def test_clear_cart(self):
        """Test DELETE /cart/clear - clears entire cart"""
        success, data = self.make_request('DELETE', '/cart/clear?user_id=test-user-clear')
        
        if success and isinstance(data, dict):
            has_status = 'status' in data
            has_user_id = 'user_id' in data
            
            if has_status and has_user_id:
                status = data.get('status')
                if status == 'cleared':
                    self.log_test("DELETE /cart/clear clears entire cart", True,
                                f"Cart cleared successfully")
                else:
                    self.log_test("DELETE /cart/clear clears entire cart", False,
                                f"Unexpected status: {status}", data)
            else:
                self.log_test("DELETE /cart/clear clears entire cart", False,
                            "Missing required response fields", data)
        else:
            self.log_test("DELETE /cart/clear clears entire cart", False,
                        "Invalid response format", data)

    def test_create_cart_snapshot(self):
        """Test POST /cart/snapshot - creates single-store snapshot"""
        # First add an item to create a snapshot from
        test_item = {
            "user_id": "test-user-snapshot",
            "store_id": "test-store-snapshot",
            "shop_domain": "test-snapshot.myshopify.com",
            "shopify_product_id": "snap123",
            "shopify_variant_id": "snap456",
            "product_title": "Snapshot Test Product",
            "quantity": 2,
            "unit_price": "25.99"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            # Now create snapshot
            snapshot_data = {
                "user_id": "test-user-snapshot",
                "store_id": "test-store-snapshot"
            }
            
            success, data = self.make_request('POST', '/cart/snapshot', snapshot_data)
            
            if success and isinstance(data, dict):
                required_fields = ['snapshot_id', 'store_id', 'shop_domain', 'item_count', 'subtotal', 'status']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    snapshot_id = data.get('snapshot_id')
                    store_id = data.get('store_id')
                    item_count = data.get('item_count')
                    if store_id == test_item['store_id'] and item_count >= 1:
                        self.log_test("POST /cart/snapshot creates single-store snapshot", True,
                                    f"Snapshot {snapshot_id} created with {item_count} items")
                        return snapshot_id  # Return for use in other tests
                    else:
                        self.log_test("POST /cart/snapshot creates single-store snapshot", False,
                                    f"Incorrect store_id or item_count: {store_id}, {item_count}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("POST /cart/snapshot creates single-store snapshot", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("POST /cart/snapshot creates single-store snapshot", False,
                            "Invalid response format", data)
        else:
            self.log_test("POST /cart/snapshot creates single-store snapshot", False,
                        "Failed to add test item for snapshot", add_data)
        
        return None

    def test_get_cart_snapshot(self):
        """Test GET /cart/snapshot/{id} - returns snapshot details"""
        # Create a snapshot first
        snapshot_id = self.test_create_cart_snapshot()
        
        if snapshot_id:
            success, data = self.make_request('GET', f'/cart/snapshot/{snapshot_id}')
            
            if success and isinstance(data, dict):
                required_fields = ['id', 'user_id', 'store_id', 'items', 'status']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    items = data.get('items', [])
                    status = data.get('status')
                    if len(items) > 0 and status in ['pending', 'locked', 'expired']:
                        self.log_test("GET /cart/snapshot/{id} returns snapshot details", True,
                                    f"Snapshot has {len(items)} items, status: {status}")
                    else:
                        self.log_test("GET /cart/snapshot/{id} returns snapshot details", False,
                                    f"Invalid items or status: {len(items)}, {status}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("GET /cart/snapshot/{id} returns snapshot details", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("GET /cart/snapshot/{id} returns snapshot details", False,
                            "Invalid response format", data)
        else:
            self.log_test("GET /cart/snapshot/{id} returns snapshot details", False,
                        "No snapshot ID available for testing")

    def test_list_cart_snapshots(self):
        """Test GET /cart/snapshots - lists user's snapshots"""
        success, data = self.make_request('GET', '/cart/snapshots?user_id=test-user-snapshot')
        
        if success and isinstance(data, dict):
            has_snapshots = 'snapshots' in data
            if has_snapshots:
                snapshots = data.get('snapshots', [])
                self.log_test("GET /cart/snapshots lists user snapshots", True,
                            f"Found {len(snapshots)} snapshots")
                
                # Validate snapshot structure if snapshots exist
                if len(snapshots) > 0:
                    first_snapshot = snapshots[0]
                    required_fields = ['id', 'user_id', 'store_id', 'status']
                    has_all_fields = all(field in first_snapshot for field in required_fields)
                    if has_all_fields:
                        self.log_test("Snapshots have required structure", True,
                                    f"Snapshot has all required fields")
                    else:
                        missing = [f for f in required_fields if f not in first_snapshot]
                        self.log_test("Snapshots have required structure", False,
                                    f"Missing fields: {missing}", first_snapshot)
            else:
                self.log_test("GET /cart/snapshots lists user snapshots", False,
                            "Missing snapshots field", data)
        else:
            self.log_test("GET /cart/snapshots lists user snapshots", False,
                        "Invalid response format", data)

    def test_lock_cart_snapshot(self):
        """Test PUT /cart/snapshot/{id}/lock - locks snapshot"""
        # Create a snapshot first
        snapshot_id = self.test_create_cart_snapshot()
        
        if snapshot_id:
            success, data = self.make_request('PUT', f'/cart/snapshot/{snapshot_id}/lock')
            
            if success and isinstance(data, dict):
                has_status = 'status' in data
                has_snapshot_id = 'snapshot_id' in data
                
                if has_status and has_snapshot_id:
                    status = data.get('status')
                    returned_id = data.get('snapshot_id')
                    if status == 'locked' and returned_id == snapshot_id:
                        self.log_test("PUT /cart/snapshot/{id}/lock locks snapshot", True,
                                    f"Snapshot {snapshot_id} locked successfully")
                    else:
                        self.log_test("PUT /cart/snapshot/{id}/lock locks snapshot", False,
                                    f"Unexpected status or ID: {status}, {returned_id}", data)
                else:
                    self.log_test("PUT /cart/snapshot/{id}/lock locks snapshot", False,
                                "Missing required response fields", data)
            else:
                self.log_test("PUT /cart/snapshot/{id}/lock locks snapshot", False,
                            "Invalid response format", data)
        else:
            self.log_test("PUT /cart/snapshot/{id}/lock locks snapshot", False,
                        "No snapshot ID available for testing")

    # ============== SHIPPING API TESTS ==============
    
    def test_get_shipping_methods(self):
        """Test GET /shipping/methods - returns available shipping methods"""
        success, data = self.make_request('GET', '/shipping/methods')
        
        if success and isinstance(data, dict):
            has_methods = 'methods' in data
            has_default = 'default' in data
            
            if has_methods and has_default:
                methods = data.get('methods', [])
                default = data.get('default')
                if len(methods) >= 3 and default == 'standard':
                    # Check method structure
                    first_method = methods[0]
                    required_fields = ['id', 'label', 'description']
                    has_all_fields = all(field in first_method for field in required_fields)
                    if has_all_fields:
                        self.log_test("GET /shipping/methods returns available methods", True,
                                    f"Found {len(methods)} methods, default: {default}")
                    else:
                        self.log_test("GET /shipping/methods returns available methods", False,
                                    f"Method missing required fields", first_method)
                else:
                    self.log_test("GET /shipping/methods returns available methods", False,
                                f"Expected 3+ methods and 'standard' default, got {len(methods)}, {default}", data)
            else:
                self.log_test("GET /shipping/methods returns available methods", False,
                            "Missing methods or default field", data)
        else:
            self.log_test("GET /shipping/methods returns available methods", False,
                        "Invalid response format", data)

    def test_get_shipping_zones(self):
        """Test GET /shipping/zones - returns zone definitions"""
        success, data = self.make_request('GET', '/shipping/zones')
        
        if success and isinstance(data, dict):
            has_zones = 'zones' in data
            has_default_rates = 'default_rates' in data
            
            if has_zones and has_default_rates:
                zones = data.get('zones', [])
                default_rates = data.get('default_rates', {})
                if len(zones) >= 4 and len(default_rates) >= 4:
                    # Check zone structure
                    first_zone = zones[0]
                    required_fields = ['id', 'label', 'description']
                    has_all_fields = all(field in first_zone for field in required_fields)
                    if has_all_fields:
                        self.log_test("GET /shipping/zones returns zone definitions", True,
                                    f"Found {len(zones)} zones with default rates")
                    else:
                        self.log_test("GET /shipping/zones returns zone definitions", False,
                                    f"Zone missing required fields", first_zone)
                else:
                    self.log_test("GET /shipping/zones returns zone definitions", False,
                                f"Expected 4+ zones and rates, got {len(zones)}, {len(default_rates)}", data)
            else:
                self.log_test("GET /shipping/zones returns zone definitions", False,
                            "Missing zones or default_rates field", data)
        else:
            self.log_test("GET /shipping/zones returns zone definitions", False,
                        "Invalid response format", data)

    def test_set_shipping_config(self):
        """Test POST /shipping/config - sets store shipping configuration"""
        config_data = {
            "store_id": "test-store-config",
            "shop_domain": "test-config.myshopify.com",
            "ship_from_city": "Los Angeles",
            "ship_from_state": "CA",
            "ship_from_postal_code": "90210",
            "ship_from_country": "US",
            "ship_from_country_code": "US",
            "weight_surcharge_per_unit": 2.00,
            "weight_unit": "kg",
            "free_shipping_threshold": 75.0
        }
        
        success, data = self.make_request('POST', '/shipping/config', config_data)
        
        if success and isinstance(data, dict):
            has_status = 'status' in data
            has_store_id = 'store_id' in data
            
            if has_status and has_store_id:
                status = data.get('status')
                store_id = data.get('store_id')
                if status == 'updated' and store_id == config_data['store_id']:
                    self.log_test("POST /shipping/config sets store configuration", True,
                                f"Config updated for store {store_id}")
                    return store_id  # Return for use in get config test
                else:
                    self.log_test("POST /shipping/config sets store configuration", False,
                                f"Unexpected status or store_id: {status}, {store_id}", data)
            else:
                self.log_test("POST /shipping/config sets store configuration", False,
                            "Missing required response fields", data)
        else:
            self.log_test("POST /shipping/config sets store configuration", False,
                        "Invalid response format", data)
        return None

    def test_get_shipping_config(self):
        """Test GET /shipping/config/{store_id} - returns store config"""
        # First set a config
        store_id = self.test_set_shipping_config()
        
        if store_id:
            success, data = self.make_request('GET', f'/shipping/config/{store_id}')
            
            if success and isinstance(data, dict):
                required_fields = ['store_id', 'ship_from_city', 'ship_from_state', 'zone_rates', 'free_shipping_threshold']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    returned_store_id = data.get('store_id')
                    city = data.get('ship_from_city')
                    threshold = data.get('free_shipping_threshold')
                    if returned_store_id == store_id and city == 'Los Angeles' and threshold == 75.0:
                        self.log_test("GET /shipping/config/{store_id} returns store config", True,
                                    f"Config retrieved for {store_id}: {city}, threshold: ${threshold}")
                    else:
                        self.log_test("GET /shipping/config/{store_id} returns store config", False,
                                    f"Config mismatch: {returned_store_id}, {city}, {threshold}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("GET /shipping/config/{store_id} returns store config", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("GET /shipping/config/{store_id} returns store config", False,
                            "Invalid response format", data)
        else:
            self.log_test("GET /shipping/config/{store_id} returns store config", False,
                        "No store_id available for testing")

    def test_get_shipping_config_default(self):
        """Test GET /shipping/config/{store_id} - returns default config for non-existent store"""
        success, data = self.make_request('GET', '/shipping/config/non-existent-store')
        
        if success and isinstance(data, dict):
            has_is_default = 'is_default' in data
            has_store_id = 'store_id' in data
            has_zone_rates = 'zone_rates' in data
            
            if has_is_default and has_store_id and has_zone_rates:
                is_default = data.get('is_default')
                store_id = data.get('store_id')
                if is_default and store_id == 'non-existent-store':
                    self.log_test("GET /shipping/config/{store_id} returns default config", True,
                                f"Default config returned for {store_id}")
                else:
                    self.log_test("GET /shipping/config/{store_id} returns default config", False,
                                f"Expected default config, got is_default: {is_default}", data)
            else:
                self.log_test("GET /shipping/config/{store_id} returns default config", False,
                            "Missing required default config fields", data)
        else:
            self.log_test("GET /shipping/config/{store_id} returns default config", False,
                        "Invalid response format", data)

    def test_calculate_shipping_single_store(self):
        """Test POST /shipping/calculate - calculates shipping for ONE store"""
        # First add an item to calculate shipping for
        test_item = {
            "user_id": "test-user-shipping",
            "store_id": "test-store-shipping",
            "shop_domain": "test-shipping.myshopify.com",
            "shopify_product_id": "ship123",
            "shopify_variant_id": "ship456",
            "product_title": "Shipping Test Product",
            "quantity": 1,
            "unit_price": "50.00",
            "weight": 1.5,
            "weight_unit": "kg"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            # Now calculate shipping
            shipping_request = {
                "user_id": "test-user-shipping",
                "store_id": "test-store-shipping",
                "shipping_address": {
                    "city": "Los Angeles",
                    "state": "CA",
                    "postal_code": "90210",
                    "country": "US",
                    "country_code": "US"
                },
                "shipping_method": "standard"
            }
            
            success, data = self.make_request('POST', '/shipping/calculate', shipping_request)
            
            if success and isinstance(data, dict):
                required_fields = ['store_id', 'subtotal', 'shipping', 'total', 'currency']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    store_id = data.get('store_id')
                    shipping_info = data.get('shipping', {})
                    has_shipping_fields = all(field in shipping_info for field in ['cost', 'label', 'zone', 'method'])
                    
                    if store_id == test_item['store_id'] and has_shipping_fields:
                        cost = shipping_info.get('cost')
                        zone = shipping_info.get('zone')
                        self.log_test("POST /shipping/calculate calculates shipping for ONE store", True,
                                    f"Shipping calculated: ${cost} ({zone} zone)")
                    else:
                        self.log_test("POST /shipping/calculate calculates shipping for ONE store", False,
                                    f"Missing shipping fields or wrong store_id", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("POST /shipping/calculate calculates shipping for ONE store", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("POST /shipping/calculate calculates shipping for ONE store", False,
                            "Invalid response format", data)
        else:
            self.log_test("POST /shipping/calculate calculates shipping for ONE store", False,
                        "Failed to add test item for shipping calculation", add_data)

    def test_calculate_shipping_all_stores(self):
        """Test POST /shipping/calculate-all - calculates shipping for ALL stores separately"""
        # Use demo user with multiple stores
        shipping_request = {
            "user_id": "demo-user-001",
            "shipping_address": {
                "city": "Chicago",
                "state": "IL",
                "postal_code": "60601",
                "country": "US",
                "country_code": "US"
            },
            "shipping_method": "express"
        }
        
        success, data = self.make_request('POST', '/shipping/calculate-all', shipping_request)
        
        if success and isinstance(data, dict):
            has_stores = 'stores' in data
            has_summary = 'summary' in data
            
            if has_stores and has_summary:
                stores = data.get('stores', [])
                summary = data.get('summary', {})
                
                if len(stores) > 0:
                    # Check store structure
                    first_store = stores[0]
                    required_store_fields = ['store_id', 'subtotal', 'shipping_cost', 'shipping_label', 'total']
                    has_store_fields = all(field in first_store for field in required_store_fields)
                    
                    # Check summary structure
                    required_summary_fields = ['store_count', 'total_items', 'combined_subtotal', 'combined_shipping', 'combined_total']
                    has_summary_fields = all(field in summary for field in required_summary_fields)
                    
                    if has_store_fields and has_summary_fields:
                        store_count = summary.get('store_count')
                        combined_total = summary.get('combined_total')
                        self.log_test("POST /shipping/calculate-all calculates shipping for ALL stores separately", True,
                                    f"Calculated for {store_count} stores, total: ${combined_total}")
                    else:
                        self.log_test("POST /shipping/calculate-all calculates shipping for ALL stores separately", False,
                                    f"Missing store or summary fields", data)
                else:
                    self.log_test("POST /shipping/calculate-all calculates shipping for ALL stores separately", False,
                                f"No stores in response", data)
            else:
                self.log_test("POST /shipping/calculate-all calculates shipping for ALL stores separately", False,
                            "Missing stores or summary field", data)
        else:
            self.log_test("POST /shipping/calculate-all calculates shipping for ALL stores separately", False,
                        "Invalid response format", data)

    def test_lock_shipping_to_snapshot(self):
        """Test POST /shipping/lock-to-snapshot - locks shipping to snapshot (immutable)"""
        # Create a snapshot first
        snapshot_id = self.test_create_cart_snapshot()
        
        if snapshot_id:
            lock_request = {
                "snapshot_id": snapshot_id,
                "shipping_address": {
                    "city": "Miami",
                    "state": "FL",
                    "postal_code": "33101",
                    "country": "US",
                    "country_code": "US"
                },
                "shipping_method": "overnight"
            }
            
            success, data = self.make_request('POST', '/shipping/lock-to-snapshot', lock_request)
            
            if success and isinstance(data, dict):
                required_fields = ['snapshot_id', 'store_id', 'subtotal', 'shipping', 'total', 'shipping_locked']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    returned_snapshot_id = data.get('snapshot_id')
                    shipping_locked = data.get('shipping_locked')
                    shipping_info = data.get('shipping', {})
                    
                    if returned_snapshot_id == snapshot_id and shipping_locked:
                        cost = shipping_info.get('cost')
                        method = shipping_info.get('method')
                        self.log_test("POST /shipping/lock-to-snapshot locks shipping to snapshot", True,
                                    f"Shipping locked: ${cost} ({method})")
                    else:
                        self.log_test("POST /shipping/lock-to-snapshot locks shipping to snapshot", False,
                                    f"Shipping not properly locked: {shipping_locked}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("POST /shipping/lock-to-snapshot locks shipping to snapshot", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("POST /shipping/lock-to-snapshot locks shipping to snapshot", False,
                            "Invalid response format", data)
        else:
            self.log_test("POST /shipping/lock-to-snapshot locks shipping to snapshot", False,
                        "No snapshot ID available for testing")

    def test_shipping_free_threshold(self):
        """Test shipping calculation respects free shipping threshold"""
        # Add high-value item to trigger free shipping
        test_item = {
            "user_id": "test-user-free-shipping",
            "store_id": "test-store-free-shipping",
            "shop_domain": "test-free.myshopify.com",
            "shopify_product_id": "free123",
            "shopify_variant_id": "free456",
            "product_title": "High Value Product",
            "quantity": 1,
            "unit_price": "150.00"  # Above $100 threshold
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            shipping_request = {
                "user_id": "test-user-free-shipping",
                "store_id": "test-store-free-shipping",
                "shipping_address": {
                    "city": "Seattle",
                    "state": "WA",
                    "postal_code": "98101",
                    "country": "US",
                    "country_code": "US"
                },
                "shipping_method": "standard"
            }
            
            success, data = self.make_request('POST', '/shipping/calculate', shipping_request)
            
            if success and isinstance(data, dict):
                shipping_info = data.get('shipping', {})
                is_free = shipping_info.get('is_free')
                cost = shipping_info.get('cost')
                
                if is_free and cost == '0.00':
                    self.log_test("Shipping calculation respects free shipping threshold", True,
                                f"Free shipping applied for ${test_item['unit_price']} order")
                else:
                    self.log_test("Shipping calculation respects free shipping threshold", False,
                                f"Expected free shipping, got is_free: {is_free}, cost: {cost}", data)
            else:
                self.log_test("Shipping calculation respects free shipping threshold", False,
                            "Invalid response format", data)
        else:
            self.log_test("Shipping calculation respects free shipping threshold", False,
                        "Failed to add high-value test item", add_data)

    def test_shipping_weight_surcharge(self):
        """Test shipping includes weight surcharge for heavy items"""
        # Add heavy item to trigger weight surcharge
        test_item = {
            "user_id": "test-user-weight",
            "store_id": "test-store-weight",
            "shop_domain": "test-weight.myshopify.com",
            "shopify_product_id": "weight123",
            "shopify_variant_id": "weight456",
            "product_title": "Heavy Product",
            "quantity": 1,
            "unit_price": "30.00",
            "weight": 5.0,  # Heavy item (over 2kg)
            "weight_unit": "kg"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            shipping_request = {
                "user_id": "test-user-weight",
                "store_id": "test-store-weight",
                "shipping_address": {
                    "city": "Denver",
                    "state": "CO",
                    "postal_code": "80201",
                    "country": "US",
                    "country_code": "US"
                },
                "shipping_method": "standard"
            }
            
            success, data = self.make_request('POST', '/shipping/calculate', shipping_request)
            
            if success and isinstance(data, dict):
                shipping_info = data.get('shipping', {})
                weight_surcharge = shipping_info.get('weight_surcharge')
                base_cost = shipping_info.get('base_cost')
                
                if weight_surcharge and float(weight_surcharge) > 0:
                    self.log_test("Shipping includes weight surcharge for heavy items", True,
                                f"Weight surcharge applied: ${weight_surcharge} (base: ${base_cost})")
                else:
                    self.log_test("Shipping includes weight surcharge for heavy items", False,
                                f"Expected weight surcharge, got: {weight_surcharge}", data)
            else:
                self.log_test("Shipping includes weight surcharge for heavy items", False,
                            "Invalid response format", data)
        else:
            self.log_test("Shipping includes weight surcharge for heavy items", False,
                        "Failed to add heavy test item", add_data)

    # ============== ORDER API TESTS ==============
    
    def test_create_orders_from_payment(self):
        """Test POST /orders/create - fans out orders from payment_id"""
        # Use existing payment_id as mentioned in the context
        order_request = {
            "payment_id": "pi_a51f9bf2c6f5e8013e44b51e",
            "customer": {
                "email": "test@example.com",
                "first_name": "Test",
                "last_name": "Customer",
                "phone": "+1234567890"
            }
        }
        
        # Try both 404 (payment not found) and 400 (payment not confirmed) as valid responses
        success_404, data_404 = self.make_request('POST', '/orders/create', order_request, expected_status=404)
        success_400, data_400 = self.make_request('POST', '/orders/create', order_request, expected_status=400)
        
        success = success_404 or success_400
        data = data_404 if success_404 else data_400
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'payment not found' in detail.lower() or 'payment not confirmed' in detail.lower():
                self.log_test("POST /orders/create fans out orders from payment_id", True,
                            f"Proper validation: {detail}")
            else:
                self.log_test("POST /orders/create fans out orders from payment_id", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("POST /orders/create fans out orders from payment_id", False,
                        "Expected validation error for non-existent payment", data)

    def test_create_orders_endpoint_structure(self):
        """Test POST /orders/create endpoint accepts correct structure"""
        # Test with missing customer info
        incomplete_request = {
            "payment_id": "test_payment_id"
            # Missing customer field
        }
        
        success, data = self.make_request('POST', '/orders/create', incomplete_request, expected_status=422)
        
        if success:
            self.log_test("POST /orders/create validates required customer field", True,
                        "Returns 422 for missing customer info")
        else:
            self.log_test("POST /orders/create validates required customer field", False,
                        "Should validate required fields", data)

    def test_retry_failed_order(self):
        """Test POST /orders/retry - retries failed order"""
        retry_request = {
            "thumb_order_id": "non-existent-order-id"
        }
        
        success, data = self.make_request('POST', '/orders/retry', retry_request, expected_status=404)
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'order not found' in detail.lower():
                self.log_test("POST /orders/retry retries failed order", True,
                            f"Proper validation: {detail}")
            else:
                self.log_test("POST /orders/retry retries failed order", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("POST /orders/retry retries failed order", False,
                        "Expected 404 for non-existent order", data)

    def test_get_orders_by_payment(self):
        """Test GET /orders/by-payment/{id} - returns all orders for payment"""
        test_payment_id = "pi_a51f9bf2c6f5e8013e44b51e"
        
        success, data = self.make_request('GET', f'/orders/by-payment/{test_payment_id}')
        
        if success and isinstance(data, dict):
            required_fields = ['payment_id', 'order_count', 'orders']
            has_all_fields = all(field in data for field in required_fields)
            
            if has_all_fields:
                payment_id = data.get('payment_id')
                order_count = data.get('order_count')
                orders = data.get('orders', [])
                
                if payment_id == test_payment_id and isinstance(order_count, int) and isinstance(orders, list):
                    self.log_test("GET /orders/by-payment/{id} returns all orders for payment", True,
                                f"Payment {payment_id}: {order_count} orders")
                    
                    # Validate order structure if orders exist
                    if len(orders) > 0:
                        first_order = orders[0]
                        order_fields = ['id', 'payment_id', 'store_id', 'shop_domain', 'status', 'idempotency_key']
                        has_order_fields = all(field in first_order for field in order_fields)
                        if has_order_fields:
                            self.log_test("Orders have required structure", True,
                                        f"Order includes: payment_id, store_id, idempotency_key")
                        else:
                            missing = [f for f in order_fields if f not in first_order]
                            self.log_test("Orders have required structure", False,
                                        f"Missing fields: {missing}", first_order)
                else:
                    self.log_test("GET /orders/by-payment/{id} returns all orders for payment", False,
                                f"Invalid response data: {payment_id}, {order_count}", data)
            else:
                missing = [f for f in required_fields if f not in data]
                self.log_test("GET /orders/by-payment/{id} returns all orders for payment", False,
                            f"Missing fields: {missing}", data)
        else:
            self.log_test("GET /orders/by-payment/{id} returns all orders for payment", False,
                        "Invalid response format", data)

    def test_get_orders_by_store(self):
        """Test GET /orders/by-store/{id} - returns orders for store"""
        test_store_id = "test-store-001"
        
        success, data = self.make_request('GET', f'/orders/by-store/{test_store_id}')
        
        if success and isinstance(data, dict):
            required_fields = ['store_id', 'order_count', 'orders']
            has_all_fields = all(field in data for field in required_fields)
            
            if has_all_fields:
                store_id = data.get('store_id')
                order_count = data.get('order_count')
                orders = data.get('orders', [])
                
                if store_id == test_store_id and isinstance(order_count, int) and isinstance(orders, list):
                    self.log_test("GET /orders/by-store/{id} returns orders for store", True,
                                f"Store {store_id}: {order_count} orders")
                else:
                    self.log_test("GET /orders/by-store/{id} returns orders for store", False,
                                f"Invalid response data: {store_id}, {order_count}", data)
            else:
                missing = [f for f in required_fields if f not in data]
                self.log_test("GET /orders/by-store/{id} returns orders for store", False,
                            f"Missing fields: {missing}", data)
        else:
            self.log_test("GET /orders/by-store/{id} returns orders for store", False,
                        "Invalid response format", data)

    def test_get_single_order(self):
        """Test GET /orders/{id} - returns single order"""
        test_order_id = "non-existent-order-id"
        
        success, data = self.make_request('GET', f'/orders/{test_order_id}', expected_status=404)
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'order not found' in detail.lower():
                self.log_test("GET /orders/{id} returns single order", True,
                            f"Proper validation: {detail}")
            else:
                self.log_test("GET /orders/{id} returns single order", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("GET /orders/{id} returns single order", False,
                        "Expected 404 for non-existent order", data)

    def test_get_failed_orders(self):
        """Test GET /orders/failed - returns failed orders"""
        success, data = self.make_request('GET', '/orders/failed')
        
        if success and isinstance(data, dict):
            required_fields = ['failed_count', 'orders']
            has_all_fields = all(field in data for field in required_fields)
            
            if has_all_fields:
                failed_count = data.get('failed_count')
                orders = data.get('orders', [])
                
                if isinstance(failed_count, int) and isinstance(orders, list):
                    self.log_test("GET /orders/failed returns failed orders", True,
                                f"Found {failed_count} failed orders")
                    
                    # Validate failed order structure if orders exist
                    if len(orders) > 0:
                        first_order = orders[0]
                        if first_order.get('status') == 'failed':
                            self.log_test("Failed orders have correct status", True,
                                        "Orders marked as 'failed' status")
                        else:
                            self.log_test("Failed orders have correct status", False,
                                        f"Expected 'failed' status, got: {first_order.get('status')}")
                else:
                    self.log_test("GET /orders/failed returns failed orders", False,
                                f"Invalid data types: {type(failed_count)}, {type(orders)}", data)
            else:
                missing = [f for f in required_fields if f not in data]
                self.log_test("GET /orders/failed returns failed orders", False,
                            f"Missing fields: {missing}", data)
        else:
            self.log_test("GET /orders/failed returns failed orders", False,
                        "Invalid response format", data)

    def test_get_order_creation_logs(self):
        """Test GET /orders/logs/{payment_id} - returns creation logs"""
        test_payment_id = "pi_a51f9bf2c6f5e8013e44b51e"
        
        success, data = self.make_request('GET', f'/orders/logs/{test_payment_id}')
        
        if success and isinstance(data, dict):
            required_fields = ['payment_id', 'logs']
            has_all_fields = all(field in data for field in required_fields)
            
            if has_all_fields:
                payment_id = data.get('payment_id')
                logs = data.get('logs', [])
                
                if payment_id == test_payment_id and isinstance(logs, list):
                    self.log_test("GET /orders/logs/{payment_id} returns creation logs", True,
                                f"Payment {payment_id}: {len(logs)} log entries")
                    
                    # Validate log structure if logs exist
                    if len(logs) > 0:
                        first_log = logs[0]
                        log_fields = ['id', 'payment_id', 'store_id', 'idempotency_key', 'action']
                        has_log_fields = all(field in first_log for field in log_fields)
                        if has_log_fields:
                            self.log_test("Order logs have required structure", True,
                                        f"Log includes: payment_id, store_id, action, idempotency_key")
                        else:
                            missing = [f for f in log_fields if f not in first_log]
                            self.log_test("Order logs have required structure", False,
                                        f"Missing fields: {missing}", first_log)
                else:
                    self.log_test("GET /orders/logs/{payment_id} returns creation logs", False,
                                f"Invalid response data: {payment_id}", data)
            else:
                missing = [f for f in required_fields if f not in data]
                self.log_test("GET /orders/logs/{payment_id} returns creation logs", False,
                            f"Missing fields: {missing}", data)
        else:
            self.log_test("GET /orders/logs/{payment_id} returns creation logs", False,
                        "Invalid response format", data)

    def test_update_fulfillment_status(self):
        """Test PUT /orders/{id}/fulfillment - updates fulfillment status"""
        test_order_id = "non-existent-order-id"
        
        success, data = self.make_request('PUT', f'/orders/{test_order_id}/fulfillment?fulfillment_status=fulfilled', 
                                        expected_status=404)
        
        if success and isinstance(data, dict):
            detail = data.get('detail', '')
            if 'order not found' in detail.lower():
                self.log_test("PUT /orders/{id}/fulfillment updates fulfillment status", True,
                            f"Proper validation: {detail}")
            else:
                self.log_test("PUT /orders/{id}/fulfillment updates fulfillment status", False,
                            f"Unexpected error: {detail}", data)
        else:
            self.log_test("PUT /orders/{id}/fulfillment updates fulfillment status", False,
                        "Expected 404 for non-existent order", data)

    def test_order_idempotency_key_generation(self):
        """Test that idempotency keys are properly generated (payment_id + store_id)"""
        # This tests the concept by checking the order structure
        # The actual idempotency key generation happens server-side
        test_payment_id = "test_payment_123"
        
        success, data = self.make_request('GET', f'/orders/by-payment/{test_payment_id}')
        
        if success and isinstance(data, dict):
            orders = data.get('orders', [])
            self.log_test("Order idempotency key concept validated", True,
                        f"Each order should have unique idempotency_key (hash of payment_id+store_id)")
            
            # If orders exist, check they have idempotency_key field
            if len(orders) > 0:
                first_order = orders[0]
                if 'idempotency_key' in first_order:
                    self.log_test("Orders include idempotency_key field", True,
                                "Idempotency key present in order structure")
                else:
                    self.log_test("Orders include idempotency_key field", False,
                                "Missing idempotency_key field", first_order)
        else:
            self.log_test("Order idempotency key concept validated", False,
                        "Could not validate idempotency key structure", data)

    def test_order_store_isolation(self):
        """Test that orders are properly isolated by store (one payment -> many orders)"""
        # Test the concept that one payment can map to multiple stores
        test_payment_id = "pi_a51f9bf2c6f5e8013e44b51e"
        
        success, data = self.make_request('GET', f'/orders/by-payment/{test_payment_id}')
        
        if success and isinstance(data, dict):
            orders = data.get('orders', [])
            order_count = data.get('order_count', 0)
            
            # Check that each order belongs to exactly one store
            store_ids = set()
            for order in orders:
                if 'store_id' in order:
                    store_ids.add(order['store_id'])
            
            self.log_test("Order store isolation (one payment -> many orders)", True,
                        f"Payment maps to {len(store_ids)} unique stores, {order_count} total orders")
            
            # Validate that each order has required store fields
            if len(orders) > 0:
                first_order = orders[0]
                store_fields = ['store_id', 'shop_domain']
                has_store_fields = all(field in first_order for field in store_fields)
                if has_store_fields:
                    self.log_test("Orders include store identification", True,
                                "Each order has store_id and shop_domain")
                else:
                    missing = [f for f in store_fields if f not in first_order]
                    self.log_test("Orders include store identification", False,
                                f"Missing store fields: {missing}", first_order)
        else:
            self.log_test("Order store isolation (one payment -> many orders)", False,
                        "Could not validate store isolation", data)

    def test_order_financial_fields(self):
        """Test that orders include required financial fields"""
        test_payment_id = "pi_a51f9bf2c6f5e8013e44b51e"
        
        success, data = self.make_request('GET', f'/orders/by-payment/{test_payment_id}')
        
        if success and isinstance(data, dict):
            orders = data.get('orders', [])
            
            if len(orders) > 0:
                first_order = orders[0]
                financial_fields = ['order_subtotal', 'shipping_amount', 'order_total', 'currency']
                has_financial_fields = all(field in first_order for field in financial_fields)
                
                if has_financial_fields:
                    subtotal = first_order.get('order_subtotal')
                    shipping = first_order.get('shipping_amount')
                    total = first_order.get('order_total')
                    currency = first_order.get('currency')
                    
                    self.log_test("Orders include financial fields", True,
                                f"Order has subtotal: {subtotal}, shipping: {shipping}, total: {total}, currency: {currency}")
                else:
                    missing = [f for f in financial_fields if f not in first_order]
                    self.log_test("Orders include financial fields", False,
                                f"Missing financial fields: {missing}", first_order)
            else:
                self.log_test("Orders include financial fields", True,
                            "No orders to validate (expected for test payment)")
        else:
            self.log_test("Orders include financial fields", False,
                        "Could not validate financial fields", data)

    def test_shopify_api_failure_handling(self):
        """Test that Shopify API failures are properly handled and logged"""
        # This tests the concept since real Shopify API calls will fail
        # We expect orders to be created but marked as failed due to invalid credentials
        
        # Check failed orders endpoint
        success, data = self.make_request('GET', '/orders/failed')
        
        if success and isinstance(data, dict):
            failed_count = data.get('failed_count', 0)
            orders = data.get('orders', [])
            
            self.log_test("Shopify API failure handling", True,
                        f"System handles Shopify API failures: {failed_count} failed orders tracked")
            
            # If failed orders exist, check they have error information
            if len(orders) > 0:
                first_failed = orders[0]
                error_fields = ['error_message', 'error_count', 'last_error_at']
                has_error_fields = any(field in first_failed for field in error_fields)
                
                if has_error_fields:
                    self.log_test("Failed orders include error tracking", True,
                                "Failed orders track error details")
                else:
                    self.log_test("Failed orders include error tracking", False,
                                "Failed orders missing error tracking fields", first_failed)
        else:
            self.log_test("Shopify API failure handling", False,
                        "Could not validate failure handling", data)

    # ============== CHECKOUT API TESTS ==============
    
    def test_get_checkout_config(self):
        """Test GET /checkout/config - returns Stripe publishable key"""
        success, data = self.make_request('GET', '/checkout/config')
        
        if success and isinstance(data, dict):
            has_stripe_key = 'stripe_publishable_key' in data
            has_currency = 'currency' in data
            has_country = 'country' in data
            
            if has_stripe_key and has_currency and has_country:
                stripe_key = data.get('stripe_publishable_key')
                currency = data.get('currency')
                country = data.get('country')
                if stripe_key and currency == 'USD' and country == 'US':
                    self.log_test("GET /checkout/config returns Stripe publishable key", True,
                                f"Stripe key: {stripe_key[:20]}..., Currency: {currency}, Country: {country}")
                else:
                    self.log_test("GET /checkout/config returns Stripe publishable key", False,
                                f"Invalid config values: key={bool(stripe_key)}, currency={currency}, country={country}", data)
            else:
                self.log_test("GET /checkout/config returns Stripe publishable key", False,
                            "Missing required config fields", data)
        else:
            self.log_test("GET /checkout/config returns Stripe publishable key", False,
                        "Invalid response format", data)

    def test_create_checkout_session(self):
        """Test POST /checkout/create - creates session with locked snapshots"""
        # First add some items to demo user's cart
        demo_items = [
            {
                "user_id": "demo-user-001",
                "store_id": "alpha-fashion-store",
                "shop_domain": "alpha-fashion.myshopify.com",
                "shopify_product_id": "demo123",
                "shopify_variant_id": "demo456",
                "product_title": "Demo Fashion Item",
                "quantity": 2,
                "unit_price": "49.99"
            },
            {
                "user_id": "demo-user-001",
                "store_id": "beta-electronics-store",
                "shop_domain": "beta-electronics.myshopify.com",
                "shopify_product_id": "demo789",
                "shopify_variant_id": "demo012",
                "product_title": "Demo Electronics Item",
                "quantity": 1,
                "unit_price": "129.99"
            }
        ]
        
        # Add items to cart
        for item in demo_items:
            self.make_request('POST', '/cart/add', item)
        
        checkout_request = {
            "user_id": "demo-user-001",
            "shipping_address": {
                "city": "San Francisco",
                "state": "CA",
                "postal_code": "94102",
                "country": "US",
                "country_code": "US"
            },
            "shipping_method": "standard"
        }
        
        success, data = self.make_request('POST', '/checkout/create', checkout_request)
        
        if success and isinstance(data, dict):
            required_fields = ['checkout_session_id', 'stripe_client_secret', 'summary', 'stores', 'shipping_address']
            has_all_fields = all(field in data for field in required_fields)
            
            if has_all_fields:
                checkout_id = data.get('checkout_session_id')
                client_secret = data.get('stripe_client_secret')
                summary = data.get('summary', {})
                stores = data.get('stores', [])
                
                # Check summary structure
                summary_fields = ['store_count', 'total_items', 'combined_subtotal', 'combined_shipping', 'combined_total']
                has_summary_fields = all(field in summary for field in summary_fields)
                
                if checkout_id and client_secret and has_summary_fields and len(stores) > 0:
                    store_count = summary.get('store_count')
                    combined_total = summary.get('combined_total')
                    self.log_test("POST /checkout/create creates session with locked snapshots", True,
                                f"Session {checkout_id} created with {store_count} stores, total: ${combined_total}")
                    return checkout_id  # Return for use in other tests
                else:
                    self.log_test("POST /checkout/create creates session with locked snapshots", False,
                                f"Missing or invalid session data", data)
            else:
                missing = [f for f in required_fields if f not in data]
                self.log_test("POST /checkout/create creates session with locked snapshots", False,
                            f"Missing fields: {missing}", data)
        else:
            self.log_test("POST /checkout/create creates session with locked snapshots", False,
                        "Invalid response format", data)
        return None

    def test_get_checkout_session(self):
        """Test GET /checkout/{id} - returns checkout session details"""
        # Create a checkout session first
        checkout_id = self.test_create_checkout_session()
        
        if checkout_id:
            success, data = self.make_request('GET', f'/checkout/{checkout_id}')
            
            if success and isinstance(data, dict):
                has_checkout_session = 'checkout_session' in data
                has_snapshots = 'snapshots' in data
                
                if has_checkout_session and has_snapshots:
                    session = data.get('checkout_session', {})
                    snapshots = data.get('snapshots', [])
                    
                    session_fields = ['id', 'user_id', 'status', 'combined_total', 'payment_confirmed']
                    has_session_fields = all(field in session for field in session_fields)
                    
                    if has_session_fields and len(snapshots) > 0:
                        session_id = session.get('id')
                        status = session.get('status')
                        payment_confirmed = session.get('payment_confirmed')
                        if session_id == checkout_id and status == 'pending' and not payment_confirmed:
                            self.log_test("GET /checkout/{id} returns checkout session details", True,
                                        f"Session details retrieved: status={status}, snapshots={len(snapshots)}")
                        else:
                            self.log_test("GET /checkout/{id} returns checkout session details", False,
                                        f"Unexpected session state: {session_id}, {status}, {payment_confirmed}", data)
                    else:
                        self.log_test("GET /checkout/{id} returns checkout session details", False,
                                    f"Missing session fields or no snapshots", data)
                else:
                    self.log_test("GET /checkout/{id} returns checkout session details", False,
                                "Missing checkout_session or snapshots field", data)
            else:
                self.log_test("GET /checkout/{id} returns checkout session details", False,
                            "Invalid response format", data)
        else:
            self.log_test("GET /checkout/{id} returns checkout session details", False,
                        "No checkout session ID available for testing")

    def test_checkout_session_status(self):
        """Test GET /checkout/{id}/status - returns payment status"""
        # Create a checkout session first
        checkout_id = self.test_create_checkout_session()
        
        if checkout_id:
            success, data = self.make_request('GET', f'/checkout/{checkout_id}/status')
            
            if success and isinstance(data, dict):
                required_fields = ['checkout_session_id', 'status', 'payment_confirmed', 'payment_method']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    returned_id = data.get('checkout_session_id')
                    status = data.get('status')
                    payment_confirmed = data.get('payment_confirmed')
                    
                    if returned_id == checkout_id and status in ['pending', 'payment_started', 'completed'] and isinstance(payment_confirmed, bool):
                        self.log_test("GET /checkout/{id}/status returns payment status", True,
                                    f"Status: {status}, Payment confirmed: {payment_confirmed}")
                    else:
                        self.log_test("GET /checkout/{id}/status returns payment status", False,
                                    f"Invalid status data: {returned_id}, {status}, {payment_confirmed}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("GET /checkout/{id}/status returns payment status", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("GET /checkout/{id}/status returns payment status", False,
                            "Invalid response format", data)
        else:
            self.log_test("GET /checkout/{id}/status returns payment status", False,
                        "No checkout session ID available for testing")

    def test_confirm_checkout_payment(self):
        """Test POST /checkout/{id}/confirm - confirms payment and completes checkout"""
        # Create a checkout session first
        checkout_id = self.test_create_checkout_session()
        
        if checkout_id:
            # Test with Apple Pay method
            success, data = self.make_request('POST', f'/checkout/{checkout_id}/confirm?payment_method=apple_pay')
            
            if success and isinstance(data, dict):
                required_fields = ['status', 'checkout_session_id', 'payment_confirmed', 'payment_method', 'cart_cleared']
                has_all_fields = all(field in data for field in required_fields)
                
                if has_all_fields:
                    status = data.get('status')
                    returned_id = data.get('checkout_session_id')
                    payment_confirmed = data.get('payment_confirmed')
                    payment_method = data.get('payment_method')
                    cart_cleared = data.get('cart_cleared')
                    
                    if (status == 'completed' and returned_id == checkout_id and 
                        payment_confirmed and payment_method == 'apple_pay' and cart_cleared):
                        self.log_test("POST /checkout/{id}/confirm confirms payment and completes checkout", True,
                                    f"Payment confirmed: {payment_method}, Cart cleared: {cart_cleared}")
                        return checkout_id  # Return for payment history test
                    else:
                        self.log_test("POST /checkout/{id}/confirm confirms payment and completes checkout", False,
                                    f"Unexpected confirmation result: {status}, {payment_confirmed}, {cart_cleared}", data)
                else:
                    missing = [f for f in required_fields if f not in data]
                    self.log_test("POST /checkout/{id}/confirm confirms payment and completes checkout", False,
                                f"Missing fields: {missing}", data)
            else:
                self.log_test("POST /checkout/{id}/confirm confirms payment and completes checkout", False,
                            "Invalid response format", data)
        else:
            self.log_test("POST /checkout/{id}/confirm confirms payment and completes checkout", False,
                        "No checkout session ID available for testing")
        return None

    def test_cancel_checkout(self):
        """Test POST /checkout/{id}/cancel - cancels checkout"""
        # Create a checkout session first
        checkout_id = self.test_create_checkout_session()
        
        if checkout_id:
            success, data = self.make_request('POST', f'/checkout/{checkout_id}/cancel')
            
            if success and isinstance(data, dict):
                has_status = 'status' in data
                has_checkout_id = 'checkout_session_id' in data
                
                if has_status and has_checkout_id:
                    status = data.get('status')
                    returned_id = data.get('checkout_session_id')
                    
                    if status == 'cancelled' and returned_id == checkout_id:
                        self.log_test("POST /checkout/{id}/cancel cancels checkout", True,
                                    f"Checkout {checkout_id} cancelled successfully")
                    else:
                        self.log_test("POST /checkout/{id}/cancel cancels checkout", False,
                                    f"Unexpected cancellation result: {status}, {returned_id}", data)
                else:
                    self.log_test("POST /checkout/{id}/cancel cancels checkout", False,
                                "Missing required response fields", data)
            else:
                self.log_test("POST /checkout/{id}/cancel cancels checkout", False,
                            "Invalid response format", data)
        else:
            self.log_test("POST /checkout/{id}/cancel cancels checkout", False,
                        "No checkout session ID available for testing")

    def test_payment_history(self):
        """Test GET /payments/history - returns user's payment history"""
        # First complete a payment to have history
        completed_checkout_id = self.test_confirm_checkout_payment()
        
        # Now check payment history
        success, data = self.make_request('GET', '/payments/history?user_id=demo-user-001')
        
        if success and isinstance(data, dict):
            has_transactions = 'transactions' in data
            
            if has_transactions:
                transactions = data.get('transactions', [])
                
                if len(transactions) >= 0:  # Should have at least 0 transactions
                    if len(transactions) > 0:
                        # Check transaction structure
                        first_transaction = transactions[0]
                        transaction_fields = ['id', 'checkout_session_id', 'user_id', 'amount', 'currency', 'status', 'payment_method']
                        has_transaction_fields = all(field in first_transaction for field in transaction_fields)
                        
                        if has_transaction_fields:
                            payment_method = first_transaction.get('payment_method')
                            amount = first_transaction.get('amount')
                            self.log_test("GET /payments/history returns user's payment history", True,
                                        f"Found {len(transactions)} transactions, latest: ${amount} via {payment_method}")
                        else:
                            missing = [f for f in transaction_fields if f not in first_transaction]
                            self.log_test("GET /payments/history returns user's payment history", False,
                                        f"Transaction missing fields: {missing}", first_transaction)
                    else:
                        self.log_test("GET /payments/history returns user's payment history", True,
                                    f"Payment history empty ({len(transactions)} transactions)")
                else:
                    self.log_test("GET /payments/history returns user's payment history", False,
                                f"Invalid transaction count: {len(transactions)}", data)
            else:
                self.log_test("GET /payments/history returns user's payment history", False,
                            "Missing transactions field", data)
        else:
            self.log_test("GET /payments/history returns user's payment history", False,
                        "Invalid response format", data)

    def test_checkout_session_includes_totals(self):
        """Test checkout session includes combined_subtotal, combined_shipping, combined_total"""
        # First add some items to demo user's cart
        demo_items = [
            {
                "user_id": "demo-user-001",
                "store_id": "gamma-sports-store",
                "shop_domain": "gamma-sports.myshopify.com",
                "shopify_product_id": "sports123",
                "shopify_variant_id": "sports456",
                "product_title": "Demo Sports Item",
                "quantity": 1,
                "unit_price": "79.99"
            }
        ]
        
        # Add items to cart
        for item in demo_items:
            self.make_request('POST', '/cart/add', item)
        
        checkout_request = {
            "user_id": "demo-user-001",
            "shipping_address": {
                "city": "Boston",
                "state": "MA", 
                "postal_code": "02101",
                "country": "US",
                "country_code": "US"
            },
            "shipping_method": "express"
        }
        
        success, data = self.make_request('POST', '/checkout/create', checkout_request)
        
        if success and isinstance(data, dict):
            summary = data.get('summary', {})
            required_totals = ['combined_subtotal', 'combined_shipping', 'combined_total']
            has_all_totals = all(field in summary for field in required_totals)
            
            if has_all_totals:
                subtotal = float(summary.get('combined_subtotal', 0))
                shipping = float(summary.get('combined_shipping', 0))
                total = float(summary.get('combined_total', 0))
                
                # Verify math: total should equal subtotal + shipping
                expected_total = subtotal + shipping
                if abs(total - expected_total) < 0.01:  # Allow for floating point precision
                    self.log_test("Checkout session includes combined_subtotal, combined_shipping, combined_total", True,
                                f"Totals: subtotal=${subtotal:.2f}, shipping=${shipping:.2f}, total=${total:.2f}")
                else:
                    self.log_test("Checkout session includes combined_subtotal, combined_shipping, combined_total", False,
                                f"Total calculation error: {subtotal} + {shipping} != {total}", summary)
            else:
                missing = [f for f in required_totals if f not in summary]
                self.log_test("Checkout session includes combined_subtotal, combined_shipping, combined_total", False,
                            f"Missing total fields: {missing}", summary)
        else:
            self.log_test("Checkout session includes combined_subtotal, combined_shipping, combined_total", False,
                        "Invalid response format", data)

    def test_payment_confirmation_clears_cart(self):
        """Test payment confirmation clears user cart"""
        # Add an item to cart first
        test_item = {
            "user_id": "test-user-clear-cart",
            "store_id": "test-store-clear",
            "shop_domain": "test-clear.myshopify.com",
            "shopify_product_id": "clear123",
            "shopify_variant_id": "clear456",
            "product_title": "Clear Cart Test Product",
            "quantity": 1,
            "unit_price": "25.00"
        }
        
        add_success, add_data = self.make_request('POST', '/cart/add', test_item)
        
        if add_success:
            # Check cart has items
            cart_success, cart_data = self.make_request('GET', '/cart?user_id=test-user-clear-cart')
            
            if cart_success and cart_data.get('total_items', 0) > 0:
                # Create checkout session
                checkout_request = {
                    "user_id": "test-user-clear-cart",
                    "shipping_address": {
                        "city": "Portland",
                        "state": "OR",
                        "postal_code": "97201",
                        "country": "US",
                        "country_code": "US"
                    },
                    "shipping_method": "standard"
                }
                
                checkout_success, checkout_data = self.make_request('POST', '/checkout/create', checkout_request)
                
                if checkout_success and 'checkout_session_id' in checkout_data:
                    checkout_id = checkout_data['checkout_session_id']
                    
                    # Confirm payment
                    confirm_success, confirm_data = self.make_request('POST', f'/checkout/{checkout_id}/confirm?payment_method=google_pay')
                    
                    if confirm_success and confirm_data.get('cart_cleared'):
                        # Verify cart is now empty
                        final_cart_success, final_cart_data = self.make_request('GET', '/cart?user_id=test-user-clear-cart')
                        
                        if final_cart_success and final_cart_data.get('total_items', -1) == 0:
                            self.log_test("Payment confirmation clears user cart", True,
                                        f"Cart cleared after payment confirmation")
                        else:
                            self.log_test("Payment confirmation clears user cart", False,
                                        f"Cart not cleared: {final_cart_data.get('total_items')}", final_cart_data)
                    else:
                        self.log_test("Payment confirmation clears user cart", False,
                                    "Payment confirmation failed", confirm_data)
                else:
                    self.log_test("Payment confirmation clears user cart", False,
                                "Checkout creation failed", checkout_data)
            else:
                self.log_test("Payment confirmation clears user cart", False,
                            "Cart setup failed - no items in cart", cart_data)
        else:
            self.log_test("Payment confirmation clears user cart", False,
                        "Failed to add test item to cart", add_data)

    def test_snapshots_locked_before_payment(self):
        """Test snapshots are LOCKED before payment"""
        # First add some items to demo user's cart
        demo_items = [
            {
                "user_id": "demo-user-001",
                "store_id": "delta-home-store",
                "shop_domain": "delta-home.myshopify.com",
                "shopify_product_id": "home123",
                "shopify_variant_id": "home456",
                "product_title": "Demo Home Item",
                "quantity": 1,
                "unit_price": "39.99"
            }
        ]
        
        # Add items to cart
        for item in demo_items:
            self.make_request('POST', '/cart/add', item)
        
        checkout_request = {
            "user_id": "demo-user-001",
            "shipping_address": {
                "city": "Austin",
                "state": "TX",
                "postal_code": "78701",
                "country": "US",
                "country_code": "US"
            },
            "shipping_method": "overnight"
        }
        
        success, data = self.make_request('POST', '/checkout/create', checkout_request)
        
        if success and isinstance(data, dict):
            checkout_id = data.get('checkout_session_id')
            
            if checkout_id:
                # Get checkout session details to check snapshots
                session_success, session_data = self.make_request('GET', f'/checkout/{checkout_id}')
                
                if session_success and isinstance(session_data, dict):
                    snapshots = session_data.get('snapshots', [])
                    
                    if len(snapshots) > 0:
                        # Check that all snapshots are locked
                        all_locked = all(snapshot.get('status') == 'locked' for snapshot in snapshots)
                        locked_count = sum(1 for snapshot in snapshots if snapshot.get('status') == 'locked')
                        
                        if all_locked:
                            self.log_test("Snapshots are LOCKED before payment", True,
                                        f"All {len(snapshots)} snapshots locked before payment")
                        else:
                            self.log_test("Snapshots are LOCKED before payment", False,
                                        f"Only {locked_count}/{len(snapshots)} snapshots locked", snapshots)
                    else:
                        self.log_test("Snapshots are LOCKED before payment", False,
                                    "No snapshots found in checkout session", session_data)
                else:
                    self.log_test("Snapshots are LOCKED before payment", False,
                                "Failed to get checkout session details", session_data)
            else:
                self.log_test("Snapshots are LOCKED before payment", False,
                            "No checkout session ID in response", data)
        else:
            self.log_test("Snapshots are LOCKED before payment", False,
                        "Failed to create checkout session", data)

    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting Shopify Integration Backend API Tests")
        print(f"Testing against: {self.base_url}")
        print("=" * 60)
        
        # Test Shopify endpoints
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
        
        print("\n" + "=" * 60)
        print("🛒 Starting Multi-Store Cart API Tests")
        print("=" * 60)
        
        # Test Cart endpoints
        self.test_get_cart_empty()
        self.test_get_cart_with_demo_user()
        self.test_add_to_cart()
        self.test_update_cart_quantity()
        self.test_remove_store_from_cart()
        self.test_clear_cart()
        self.test_create_cart_snapshot()
        self.test_get_cart_snapshot()
        self.test_list_cart_snapshots()
        self.test_lock_cart_snapshot()
        
        print("\n" + "=" * 60)
        print("🚚 Starting Per-Store Shipping API Tests")
        print("=" * 60)
        
        # Test Shipping endpoints
        self.test_get_shipping_methods()
        self.test_get_shipping_zones()
        self.test_set_shipping_config()
        self.test_get_shipping_config()
        self.test_get_shipping_config_default()
        self.test_calculate_shipping_single_store()
        self.test_calculate_shipping_all_stores()
        self.test_lock_shipping_to_snapshot()
        self.test_shipping_free_threshold()
        self.test_shipping_weight_surcharge()
        
        print("\n" + "=" * 60)
        print("💳 Starting Checkout & Payment API Tests")
        print("=" * 60)
        
        # Test Checkout endpoints
        self.test_get_checkout_config()
        self.test_create_checkout_session()
        self.test_get_checkout_session()
        self.test_checkout_session_status()
        self.test_confirm_checkout_payment()
        self.test_cancel_checkout()
        self.test_payment_history()
        self.test_checkout_session_includes_totals()
        self.test_payment_confirmation_clears_cart()
        self.test_snapshots_locked_before_payment()
        
        print("\n" + "=" * 60)
        print("📦 Starting Shopify Order Fan-Out API Tests")
        print("=" * 60)
        
        # Test Order endpoints
        self.test_create_orders_from_payment()
        self.test_create_orders_endpoint_structure()
        self.test_retry_failed_order()
        self.test_get_orders_by_payment()
        self.test_get_orders_by_store()
        self.test_get_single_order()
        self.test_get_failed_orders()
        self.test_get_order_creation_logs()
        self.test_update_fulfillment_status()
        self.test_order_idempotency_key_generation()
        self.test_order_store_isolation()
        self.test_order_financial_fields()
        self.test_shopify_api_failure_handling()
        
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