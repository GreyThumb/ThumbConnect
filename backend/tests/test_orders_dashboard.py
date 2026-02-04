"""
Test suite for Orders Dashboard + Merchant-Led Refund Execution
Tests the new endpoints:
- GET /api/orders/shop/{shop_id} - Returns paginated orders for a specific shop
- GET /api/refunds/shop/{shop_id} - Returns refunds for a specific shop
- Webhook handlers for refunds/create, orders/updated, fulfillments/create
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test shop credentials
TEST_SHOP_ID = "820ad759e6ab6abaaf77ac3dfd98f626"
TEST_SHOP_DOMAIN = "demo-store.myshopify.com"


class TestOrdersShopEndpoint:
    """Test GET /api/orders/shop/{shop_id} endpoint"""
    
    def test_get_shop_orders_success(self):
        """Test fetching orders for a valid shop"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert "shop_id" in data
        assert data["shop_id"] == TEST_SHOP_ID
        assert "shop_domain" in data
        assert data["shop_domain"] == TEST_SHOP_DOMAIN
        assert "orders" in data
        assert isinstance(data["orders"], list)
        assert "total" in data
        assert "page" in data
        assert "pages" in data
        
        print(f"✓ Found {data['total']} orders for shop {TEST_SHOP_ID}")
    
    def test_get_shop_orders_pagination(self):
        """Test pagination parameters"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}?page=1&limit=2")
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == 1
        assert len(data["orders"]) <= 2
        
        print(f"✓ Pagination working: page {data['page']} of {data['pages']}")
    
    def test_get_shop_orders_status_filter(self):
        """Test filtering orders by status"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}?status=refunded")
        
        assert response.status_code == 200
        data = response.json()
        
        # All returned orders should have refunded status
        for order in data["orders"]:
            assert order["status"] == "refunded", f"Expected refunded status, got {order['status']}"
        
        print(f"✓ Status filter working: found {len(data['orders'])} refunded orders")
    
    def test_get_shop_orders_nonexistent_shop(self):
        """Test fetching orders for a non-existent shop"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/nonexistent_shop_id")
        
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
        
        print("✓ Non-existent shop returns 404")
    
    def test_order_structure(self):
        """Test that orders have all required fields"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        if len(data["orders"]) > 0:
            order = data["orders"][0]
            
            # Required fields for Orders Dashboard
            required_fields = [
                "id",  # thumb_order_id
                "shopify_order_id",
                "customer_name",
                "customer_email",
                "item_count",
                "shipping_amount",
                "order_total",
                "status",
                "shop_domain",
                "store_id"
            ]
            
            for field in required_fields:
                assert field in order, f"Missing required field: {field}"
            
            # Verify refund tracking fields
            assert "refunded_amount" in order
            assert "refund_count" in order
            
            print(f"✓ Order structure valid with all required fields")
    
    def test_store_isolation(self):
        """Test that orders are isolated by store"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        # All orders should belong to the requested shop
        for order in data["orders"]:
            assert order["store_id"] == TEST_SHOP_ID, f"Order {order['id']} belongs to wrong store"
            assert order["shop_domain"] == TEST_SHOP_DOMAIN
        
        print(f"✓ Store isolation verified: all {len(data['orders'])} orders belong to {TEST_SHOP_ID}")


class TestRefundsShopEndpoint:
    """Test GET /api/refunds/shop/{shop_id} endpoint"""
    
    def test_get_shop_refunds_success(self):
        """Test fetching refunds for a valid shop"""
        response = requests.get(f"{BASE_URL}/api/refunds/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        
        data = response.json()
        assert "shop_id" in data
        assert data["shop_id"] == TEST_SHOP_ID
        assert "refund_count" in data
        assert "refunds" in data
        assert isinstance(data["refunds"], list)
        
        print(f"✓ Found {data['refund_count']} refunds for shop {TEST_SHOP_ID}")
    
    def test_get_shop_refunds_limit(self):
        """Test limit parameter for refunds"""
        response = requests.get(f"{BASE_URL}/api/refunds/shop/{TEST_SHOP_ID}?limit=10")
        
        assert response.status_code == 200
        data = response.json()
        
        assert len(data["refunds"]) <= 10
        
        print(f"✓ Refunds limit working")


class TestOrderStatusBadges:
    """Test that order statuses are correctly set for badge display"""
    
    def test_order_statuses(self):
        """Verify orders have valid status values"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        valid_statuses = ["pending", "created", "fulfilled", "shipped", "refunded", "partially_refunded", "failed", "cancelled"]
        
        status_counts = {}
        for order in data["orders"]:
            status = order["status"]
            assert status in valid_statuses, f"Invalid status: {status}"
            status_counts[status] = status_counts.get(status, 0) + 1
        
        print(f"✓ Order status distribution: {status_counts}")
    
    def test_refunded_order_has_refund_amount(self):
        """Verify refunded orders have refund amount > 0"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}?status=refunded")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            refunded_amount = float(order.get("refunded_amount", "0"))
            assert refunded_amount > 0, f"Refunded order {order['id']} has no refund amount"
            
            print(f"✓ Order {order['id'][:12]}... refunded ${refunded_amount}")


class TestShopifyLinkGeneration:
    """Test that Shopify links are correctly generated"""
    
    def test_shopify_order_id_present(self):
        """Verify orders have shopify_order_id for link generation"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            assert "shopify_order_id" in order
            assert "shop_domain" in order
            
            # Verify link can be constructed
            expected_link = f"https://{order['shop_domain']}/admin/orders/{order['shopify_order_id']}"
            print(f"✓ Shopify link: {expected_link}")


class TestWebhookEndpoints:
    """Test webhook processing endpoints"""
    
    def test_webhook_endpoint_exists(self):
        """Verify webhook endpoint is accessible"""
        # Webhook endpoint requires HMAC verification, so we just check it exists
        response = requests.post(
            f"{BASE_URL}/api/shopify/webhook",
            headers={
                "X-Shopify-Topic": "refunds/create",
                "X-Shopify-Shop-Domain": TEST_SHOP_DOMAIN,
                "X-Shopify-Hmac-Sha256": "invalid_hmac"
            },
            json={}
        )
        
        # Should return 401 for invalid HMAC or 200 if HMAC verification is disabled
        assert response.status_code in [200, 401, 400]
        
        print(f"✓ Webhook endpoint accessible (status: {response.status_code})")


class TestOrderDetailFields:
    """Test that order detail dialog has all required fields"""
    
    def test_order_has_customer_info(self):
        """Verify orders have customer information"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            assert "customer_email" in order
            assert order["customer_email"] is not None
            
            # customer_name may be optional but should be present
            assert "customer_name" in order
        
        print("✓ Customer info present in orders")
    
    def test_order_has_shipping_info(self):
        """Verify orders have shipping information"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            assert "shipping_address" in order
            assert "shipping_amount" in order
            assert "shipping_method" in order or "shipping_label" in order
        
        print("✓ Shipping info present in orders")
    
    def test_order_has_line_items(self):
        """Verify orders have line items"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            assert "line_items" in order
            assert isinstance(order["line_items"], list)
            assert "item_count" in order
            
            # Verify item_count matches line_items
            total_qty = sum(item.get("quantity", 1) for item in order["line_items"])
            assert order["item_count"] == total_qty, f"Item count mismatch: {order['item_count']} vs {total_qty}"
        
        print("✓ Line items present and item_count matches")
    
    def test_order_has_totals(self):
        """Verify orders have financial totals"""
        response = requests.get(f"{BASE_URL}/api/orders/shop/{TEST_SHOP_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        for order in data["orders"]:
            assert "order_subtotal" in order
            assert "shipping_amount" in order
            assert "order_total" in order
            assert "refunded_amount" in order
            
            # Verify total = subtotal + shipping
            subtotal = float(order["order_subtotal"])
            shipping = float(order["shipping_amount"])
            total = float(order["order_total"])
            
            expected_total = subtotal + shipping
            assert abs(total - expected_total) < 0.01, f"Total mismatch: {total} vs {expected_total}"
        
        print("✓ Order totals are correct")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
