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