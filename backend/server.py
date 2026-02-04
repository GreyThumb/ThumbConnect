from fastapi import FastAPI, APIRouter, Request, HTTPException, BackgroundTasks, Query
from fastapi.responses import RedirectResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import hashlib
import hmac
import base64
import json
import asyncio
import httpx
import stripe
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from enum import Enum
from urllib.parse import urlencode
import secrets

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Stripe config
STRIPE_SECRET_KEY = os.environ.get('STRIPE_SECRET_KEY', '')
STRIPE_PUBLISHABLE_KEY = os.environ.get('STRIPE_PUBLISHABLE_KEY', '')
stripe.api_key = STRIPE_SECRET_KEY

# Shopify config
SHOPIFY_API_KEY = os.environ.get('SHOPIFY_API_KEY', '')
SHOPIFY_API_SECRET = os.environ.get('SHOPIFY_API_SECRET', '')
SHOPIFY_SCOPES = os.environ.get('SHOPIFY_SCOPES', 'read_products,read_inventory,read_product_listings')
SHOPIFY_REDIRECT_URI = os.environ.get('SHOPIFY_REDIRECT_URI', '')
SHOPIFY_API_VERSION = '2024-01'

# Create the main app
app = FastAPI(title="Thumb Shopify Integration")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============== ENUMS ==============
class SyncStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class WebhookTopic(str, Enum):
    PRODUCTS_CREATE = "products/create"
    PRODUCTS_UPDATE = "products/update"
    PRODUCTS_DELETE = "products/delete"
    INVENTORY_UPDATE = "inventory_levels/update"
    COLLECTIONS_UPDATE = "collections/update"

# ============== CART ENUMS ==============
class SnapshotStatus(str, Enum):
    PENDING = "pending"
    LOCKED = "locked"
    EXPIRED = "expired"

# ============== SHIPPING ENUMS & MODELS ==============
class ShippingZone(str, Enum):
    LOCAL = "local"        # Same city/region
    REGIONAL = "regional"  # Same state/province
    NATIONAL = "national"  # Same country
    INTERNATIONAL = "international"

class ShippingMethod(str, Enum):
    STANDARD = "standard"
    EXPRESS = "express"
    OVERNIGHT = "overnight"
    FREE = "free"

class Address(BaseModel):
    """Shipping address model"""
    model_config = ConfigDict(extra="ignore")
    street: Optional[str] = None
    city: str
    state: Optional[str] = None
    postal_code: str
    country: str = "US"
    country_code: str = "US"

class StoreShippingConfig(BaseModel):
    """Store's shipping configuration - ship-from location and rates"""
    model_config = ConfigDict(extra="ignore")
    store_id: str
    shop_domain: str
    # Ship-from location
    ship_from_city: str
    ship_from_state: Optional[str] = None
    ship_from_postal_code: str
    ship_from_country: str = "US"
    ship_from_country_code: str = "US"
    # Zone-based pricing (per zone)
    zone_rates: Dict[str, Dict[str, float]] = {
        "local": {"standard": 5.99, "express": 12.99, "overnight": 24.99},
        "regional": {"standard": 8.99, "express": 18.99, "overnight": 34.99},
        "national": {"standard": 12.99, "express": 24.99, "overnight": 49.99},
        "international": {"standard": 29.99, "express": 59.99, "overnight": 99.99}
    }
    # Weight-based surcharge (per kg/lb)
    weight_surcharge_per_unit: float = 1.50
    weight_unit: str = "kg"
    # Free shipping threshold (0 = disabled)
    free_shipping_threshold: float = 0.0
    # Flat rate option (overrides zone if set)
    flat_rate: Optional[float] = None
    # Active status
    is_active: bool = True

class ShippingCalculation(BaseModel):
    """Calculated shipping for a single store"""
    model_config = ConfigDict(extra="ignore")
    store_id: str
    shop_domain: str
    # Determined zone
    shipping_zone: ShippingZone
    shipping_method: ShippingMethod
    # Costs breakdown
    base_cost: float
    weight_surcharge: float
    total_shipping_cost: float
    # Display
    shipping_label: str
    estimated_days: Optional[str] = None
    # Flags
    is_free_shipping: bool = False
    free_shipping_reason: Optional[str] = None

class StoreCheckoutTotals(BaseModel):
    """Complete totals for a single store checkout"""
    model_config = ConfigDict(extra="ignore")
    store_id: str
    shop_domain: str
    subtotal: float
    shipping_cost: float
    shipping_label: str
    shipping_zone: str
    shipping_method: str
    total: float
    currency: str = "USD"
    item_count: int
    total_weight: Optional[float] = None

# ============== CART MODELS (STORE-ISOLATED) ==============
class CartItem(BaseModel):
    """A single item in the cart - MUST belong to exactly one store"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    # REQUIRED: Store identification (hard boundary)
    store_id: str  # Internal store ID
    shop_domain: str  # e.g., "store-name.myshopify.com"
    # Product identification
    shopify_product_id: str
    shopify_variant_id: str
    # Product details (denormalized for cart display)
    product_title: str
    variant_title: Optional[str] = None
    variant_options: Dict[str, str] = {}  # e.g., {"Size": "M", "Color": "Blue"}
    image_url: Optional[str] = None
    # Pricing
    quantity: int = Field(ge=1, default=1)
    unit_price: str  # Price per unit as string for precision
    currency: str = "USD"
    # Shipping info
    weight: Optional[float] = None
    weight_unit: Optional[str] = None
    requires_shipping: bool = True
    # Metadata
    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoreCart(BaseModel):
    """Cart items grouped by a single store - enforces store boundary"""
    model_config = ConfigDict(extra="ignore")
    store_id: str
    shop_domain: str
    items: List[CartItem] = []
    item_count: int = 0
    subtotal: str = "0.00"
    currency: str = "USD"

class Cart(BaseModel):
    """User's full cart - grouped by stores, NEVER mixed"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    user_id: str
    # Cart is organized as a dict of store_id -> StoreCart
    # This structure makes it IMPOSSIBLE to mix stores
    stores: Dict[str, StoreCart] = {}
    total_items: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class CartSnapshot(BaseModel):
    """Immutable snapshot of a SINGLE store's cart for checkout
    HARD RULE: A snapshot contains items from exactly ONE store
    HARD RULE: Shipping MUST be calculated and locked before payment"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    user_id: str
    cart_id: str
    # SINGLE STORE - enforced at creation, immutable
    store_id: str
    shop_domain: str
    # Snapshot of items (immutable copy)
    items: List[CartItem] = []
    item_count: int = 0
    subtotal: str = "0.00"
    currency: str = "USD"
    # SHIPPING - calculated per store, immutable once locked
    shipping_address: Optional[Dict[str, Any]] = None
    shipping_cost: Optional[str] = None
    shipping_label: Optional[str] = None
    shipping_zone: Optional[str] = None
    shipping_method: Optional[str] = None
    total_weight: Optional[float] = None
    # Combined total (subtotal + shipping)
    total: Optional[str] = None
    # Status
    status: SnapshotStatus = SnapshotStatus.PENDING
    shipping_calculated: bool = False
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None

# ============== CART REQUEST MODELS ==============
class AddToCartRequest(BaseModel):
    user_id: str
    store_id: str
    shop_domain: str
    shopify_product_id: str
    shopify_variant_id: str
    product_title: str
    variant_title: Optional[str] = None
    variant_options: Dict[str, str] = {}
    image_url: Optional[str] = None
    quantity: int = Field(ge=1, default=1)
    unit_price: str
    currency: str = "USD"
    weight: Optional[float] = None
    weight_unit: Optional[str] = None
    requires_shipping: bool = True

class UpdateQuantityRequest(BaseModel):
    user_id: str
    store_id: str  # REQUIRED: Updates are store-scoped
    item_id: str
    quantity: int = Field(ge=0)  # 0 = remove item

class RemoveStoreRequest(BaseModel):
    user_id: str
    store_id: str  # Remove all items from this store only

class CreateSnapshotRequest(BaseModel):
    user_id: str
    store_id: str  # REQUIRED: Snapshot is for ONE store only

# ============== SHIPPING REQUEST MODELS ==============
class SetStoreShippingConfigRequest(BaseModel):
    store_id: str
    shop_domain: str
    ship_from_city: str
    ship_from_state: Optional[str] = None
    ship_from_postal_code: str
    ship_from_country: str = "US"
    ship_from_country_code: str = "US"
    zone_rates: Optional[Dict[str, Dict[str, float]]] = None
    weight_surcharge_per_unit: float = 1.50
    weight_unit: str = "kg"
    free_shipping_threshold: float = 0.0
    flat_rate: Optional[float] = None

class CalculateShippingRequest(BaseModel):
    """Calculate shipping for a single store's cart"""
    user_id: str
    store_id: str  # REQUIRED: Shipping is PER STORE
    shipping_address: Address
    shipping_method: ShippingMethod = ShippingMethod.STANDARD

class CalculateAllShippingRequest(BaseModel):
    """Calculate shipping for all stores in cart"""
    user_id: str
    shipping_address: Address
    shipping_method: ShippingMethod = ShippingMethod.STANDARD

class LockShippingRequest(BaseModel):
    """Lock shipping into snapshot before payment"""
    snapshot_id: str
    shipping_address: Address
    shipping_method: ShippingMethod = ShippingMethod.STANDARD

# ============== CHECKOUT ENUMS & MODELS ==============
class CheckoutStatus(str, Enum):
    PENDING = "pending"
    PAYMENT_STARTED = "payment_started"
    PAYMENT_CONFIRMED = "payment_confirmed"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class PaymentMethod(str, Enum):
    APPLE_PAY = "apple_pay"
    GOOGLE_PAY = "google_pay"
    CARD = "card"

class CheckoutSession(BaseModel):
    """Checkout session - combines all store snapshots for single payment"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    user_id: str
    # Snapshots included (one per store, already locked)
    snapshot_ids: List[str] = []
    store_ids: List[str] = []
    # Shipping address (confirmed, immutable)
    shipping_address: Dict[str, Any] = {}
    # Totals (calculated from snapshots, immutable once payment starts)
    combined_subtotal: str = "0.00"
    combined_shipping: str = "0.00"
    combined_total: str = "0.00"
    currency: str = "USD"
    # Stripe payment
    stripe_payment_intent_id: Optional[str] = None
    stripe_client_secret: Optional[str] = None
    payment_method: Optional[str] = None
    # Status
    status: CheckoutStatus = CheckoutStatus.PENDING
    payment_confirmed: bool = False
    payment_confirmed_at: Optional[datetime] = None
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None

class PaymentTransaction(BaseModel):
    """Record of payment transaction"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    checkout_session_id: str
    user_id: str
    stripe_payment_intent_id: str
    amount: float
    currency: str = "USD"
    payment_method: Optional[str] = None
    status: str = "pending"
    payment_status: str = "pending"
    metadata: Dict[str, Any] = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# ============== SHOPIFY ORDER MODELS ==============
class OrderStatus(str, Enum):
    PENDING = "pending"
    CREATED = "created"
    FAILED = "failed"
    PARTIALLY_FULFILLED = "partially_fulfilled"
    FULFILLED = "fulfilled"
    SHIPPED = "shipped"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"
    CANCELLED = "cancelled"

class FulfillmentStatus(str, Enum):
    UNFULFILLED = "unfulfilled"
    PARTIAL = "partial"
    FULFILLED = "fulfilled"

class RefundStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"

class ThumbOrder(BaseModel):
    """Thumb order - maps ONE payment to MANY Shopify orders
    HARD RULE: Each ThumbOrder belongs to exactly ONE store"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    # Payment reference (ONE payment maps to MANY orders)
    payment_id: str
    checkout_session_id: str
    # Store identification (exactly ONE store per order)
    store_id: str
    shop_domain: str
    # Shopify order reference
    shopify_order_id: Optional[str] = None
    shopify_order_number: Optional[str] = None
    shopify_order_name: Optional[str] = None
    # Financial
    order_subtotal: str
    shipping_amount: str
    order_total: str
    currency: str = "USD"
    # Refund tracking
    refunded_amount: str = "0.00"
    refund_count: int = 0
    # Line items (snapshot of items for this store only)
    line_items: List[Dict[str, Any]] = []
    item_count: int = 0
    # Customer info
    customer_email: str
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    # Shipping
    shipping_address: Dict[str, Any] = {}
    shipping_method: Optional[str] = None
    shipping_label: Optional[str] = None
    # Status
    status: OrderStatus = OrderStatus.PENDING
    fulfillment_status: FulfillmentStatus = FulfillmentStatus.UNFULFILLED
    # Idempotency (payment_id + store_id)
    idempotency_key: str = ""
    # Error tracking
    error_message: Optional[str] = None
    error_count: int = 0
    last_error_at: Optional[datetime] = None
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    shopify_created_at: Optional[datetime] = None

class RefundRecord(BaseModel):
    """Record of a refund processed from Shopify webhook
    HARD RULES:
    - Refund MUST be store-scoped
    - Refund amount MUST NOT exceed store order total
    - Refund execution MUST be idempotent (shopify_refund_id)
    - Duplicate webhooks MUST NOT create duplicate refunds
    """
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    # Shopify identifiers
    shopify_refund_id: str  # Primary idempotency key
    shopify_order_id: str
    shop_domain: str
    store_id: str
    # Thumb references
    thumb_order_id: str
    payment_id: str
    # Refund details
    refund_amount: str  # Amount for THIS store only
    currency: str = "USD"
    reason: Optional[str] = None
    note: Optional[str] = None
    # Line items refunded
    refunded_line_items: List[Dict[str, Any]] = []
    # Stripe refund
    stripe_refund_id: Optional[str] = None
    stripe_refund_status: Optional[str] = None
    # Status
    status: RefundStatus = RefundStatus.PENDING
    error_message: Optional[str] = None
    # Timestamps
    shopify_created_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    processed_at: Optional[datetime] = None

class OrderCreationLog(BaseModel):
    """Log of order creation attempts for debugging"""
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    payment_id: str
    store_id: str
    thumb_order_id: str
    idempotency_key: str
    action: str  # create, retry, success, failure
    shopify_order_id: Optional[str] = None
    error_message: Optional[str] = None
    error_details: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# ============== ORDER REQUEST MODELS ==============
class CustomerInfo(BaseModel):
    email: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None

class CreateOrdersRequest(BaseModel):
    """Request to fan-out orders from a confirmed payment"""
    payment_id: str
    customer: CustomerInfo

class RetryOrderRequest(BaseModel):
    """Retry failed order creation for a specific store"""
    thumb_order_id: str

# ============== CHECKOUT REQUEST MODELS ==============
class CreateCheckoutRequest(BaseModel):
    user_id: str
    shipping_address: Address
    shipping_method: ShippingMethod = ShippingMethod.STANDARD

class ConfirmPaymentRequest(BaseModel):
    checkout_session_id: str
    payment_method: PaymentMethod

# ============== PYDANTIC MODELS ==============
class ShopConnection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_domain: str
    access_token: str
    scopes: str
    connected_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    is_active: bool = True
    last_sync_at: Optional[datetime] = None

class ProductVariant(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    shopify_id: str
    product_id: str
    title: str
    sku: Optional[str] = None
    barcode: Optional[str] = None
    price: str
    compare_at_price: Optional[str] = None
    inventory_quantity: int = 0
    inventory_item_id: Optional[str] = None
    weight: Optional[float] = None
    weight_unit: Optional[str] = None
    option1: Optional[str] = None
    option2: Optional[str] = None
    option3: Optional[str] = None
    requires_shipping: bool = True
    taxable: bool = True

class ProductImage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    shopify_id: str
    product_id: str
    src: str
    alt: Optional[str] = None
    position: int = 0
    width: Optional[int] = None
    height: Optional[int] = None

class Product(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_id: str
    shopify_id: str
    title: str
    handle: str
    description: Optional[str] = None
    vendor: Optional[str] = None
    product_type: Optional[str] = None
    tags: List[str] = []
    status: str = "active"
    variants: List[ProductVariant] = []
    images: List[ProductImage] = []
    options: List[Dict[str, Any]] = []
    collections: List[str] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Review fields from metafields
    average_rating: Optional[float] = None
    review_count: Optional[int] = None
    reviews_source: Optional[str] = None

class Collection(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_id: str
    shopify_id: str
    title: str
    handle: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    products_count: int = 0
    is_synced: bool = False
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class SyncJob(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_id: str
    job_type: str
    status: SyncStatus = SyncStatus.PENDING
    total_items: int = 0
    processed_items: int = 0
    error_count: int = 0
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ErrorLog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_id: str
    job_id: Optional[str] = None
    error_type: str
    message: str
    details: Optional[Dict[str, Any]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class WebhookEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: secrets.token_hex(16))
    shop_id: str
    topic: str
    shopify_id: str
    payload_hash: str
    processed: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# ============== REQUEST/RESPONSE MODELS ==============
class ConnectRequest(BaseModel):
    shop_domain: str

class ImportRequest(BaseModel):
    shop_id: str
    collection_ids: Optional[List[str]] = None

class ConnectionStatus(BaseModel):
    connected: bool
    shop_domain: Optional[str] = None
    connected_at: Optional[str] = None
    last_sync_at: Optional[str] = None
    stats: Dict[str, int] = {}

# ============== IN-MEMORY JOB QUEUE ==============
class JobQueue:
    def __init__(self):
        self.jobs: Dict[str, Dict] = {}
        self.processing = False
    
    async def add_job(self, job_id: str, job_type: str, data: Dict):
        self.jobs[job_id] = {"type": job_type, "data": data, "status": "pending"}
        logger.info(f"Job {job_id} added to queue")
    
    def get_job(self, job_id: str) -> Optional[Dict]:
        return self.jobs.get(job_id)
    
    def update_job(self, job_id: str, updates: Dict):
        if job_id in self.jobs:
            self.jobs[job_id].update(updates)

job_queue = JobQueue()

# ============== SHOPIFY API CLIENT ==============
class ShopifyClient:
    def __init__(self, shop_domain: str, access_token: str):
        self.shop_domain = shop_domain
        self.access_token = access_token
        self.base_url = f"https://{shop_domain}/admin/api/{SHOPIFY_API_VERSION}"
        self.graphql_url = f"https://{shop_domain}/admin/api/{SHOPIFY_API_VERSION}/graphql.json"
        self.headers = {
            "X-Shopify-Access-Token": access_token,
            "Content-Type": "application/json"
        }
        self.rate_limit_remaining = 40
        self.rate_limit_max = 40
    
    async def _check_rate_limit(self, response: httpx.Response):
        """Check and handle rate limiting"""
        limit_header = response.headers.get("X-Shopify-Shop-Api-Call-Limit", "0/40")
        current, max_limit = map(int, limit_header.split("/"))
        self.rate_limit_remaining = max_limit - current
        
        if self.rate_limit_remaining < 5:
            logger.warning(f"Rate limit low: {self.rate_limit_remaining} remaining")
            await asyncio.sleep(1)
        
        if response.status_code == 429:
            retry_after = float(response.headers.get("Retry-After", "2"))
            logger.warning(f"Rate limited, waiting {retry_after}s")
            await asyncio.sleep(retry_after)
            return True
        return False
    
    async def graphql_query(self, query: str, variables: Optional[Dict] = None) -> Dict:
        """Execute GraphQL query with rate limiting"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            for attempt in range(3):
                response = await client.post(
                    self.graphql_url,
                    headers=self.headers,
                    json={"query": query, "variables": variables or {}}
                )
                
                if await self._check_rate_limit(response):
                    continue
                
                if response.status_code == 200:
                    return response.json()
                
                logger.error(f"GraphQL error: {response.status_code} - {response.text}")
                raise HTTPException(status_code=response.status_code, detail="Shopify API error")
            
            raise HTTPException(status_code=429, detail="Rate limit exceeded")
    
    async def get_products(self, cursor: Optional[str] = None, limit: int = 50) -> Dict:
        """Fetch products with pagination"""
        query = """
        query getProducts($first: Int!, $after: String) {
            products(first: $first, after: $after) {
                pageInfo {
                    hasNextPage
                    endCursor
                }
                edges {
                    node {
                        id
                        title
                        handle
                        descriptionHtml
                        vendor
                        productType
                        tags
                        status
                        createdAt
                        updatedAt
                        options {
                            id
                            name
                            values
                        }
                        images(first: 10) {
                            edges {
                                node {
                                    id
                                    src
                                    altText
                                    width
                                    height
                                }
                            }
                        }
                        variants(first: 100) {
                            edges {
                                node {
                                    id
                                    title
                                    sku
                                    barcode
                                    price
                                    compareAtPrice
                                    inventoryQuantity
                                    inventoryItem {
                                        id
                                    }
                                    weight
                                    weightUnit
                                    selectedOptions {
                                        name
                                        value
                                    }
                                    requiresShipping
                                    taxable
                                }
                            }
                        }
                        metafields(first: 10) {
                            edges {
                                node {
                                    namespace
                                    key
                                    value
                                }
                            }
                        }
                    }
                }
            }
        }
        """
        variables = {"first": limit, "after": cursor}
        return await self.graphql_query(query, variables)
    
    async def get_collections(self, cursor: Optional[str] = None, limit: int = 50) -> Dict:
        """Fetch collections with pagination"""
        query = """
        query getCollections($first: Int!, $after: String) {
            collections(first: $first, after: $after) {
                pageInfo {
                    hasNextPage
                    endCursor
                }
                edges {
                    node {
                        id
                        title
                        handle
                        descriptionHtml
                        productsCount
                        image {
                            src
                        }
                    }
                }
            }
        }
        """
        variables = {"first": limit, "after": cursor}
        return await self.graphql_query(query, variables)
    
    async def register_webhooks(self) -> bool:
        """Register webhooks for sync"""
        topics = [
            "PRODUCTS_CREATE",
            "PRODUCTS_UPDATE", 
            "PRODUCTS_DELETE",
            "INVENTORY_LEVELS_UPDATE",
            "COLLECTIONS_UPDATE"
        ]
        
        callback_url = os.environ.get('WEBHOOK_CALLBACK_URL', '')
        if not callback_url:
            logger.warning("WEBHOOK_CALLBACK_URL not set, skipping webhook registration")
            return False
        
        for topic in topics:
            mutation = """
            mutation webhookSubscriptionCreate($topic: WebhookSubscriptionTopic!, $callbackUrl: URL!) {
                webhookSubscriptionCreate(topic: $topic, webhookSubscription: {callbackUrl: $callbackUrl, format: JSON}) {
                    webhookSubscription {
                        id
                    }
                    userErrors {
                        field
                        message
                    }
                }
            }
            """
            try:
                await self.graphql_query(mutation, {
                    "topic": topic,
                    "callbackUrl": callback_url
                })
                logger.info(f"Registered webhook for {topic}")
            except Exception as e:
                logger.error(f"Failed to register webhook {topic}: {e}")
        
        return True

# ============== REVIEW ADAPTERS ==============
class ReviewAdapter:
    """Base adapter for review apps"""
    def parse_reviews(self, metafields: List[Dict]) -> Dict:
        return {"average_rating": None, "review_count": None, "source": None}

class JudgeMeAdapter(ReviewAdapter):
    def parse_reviews(self, metafields: List[Dict]) -> Dict:
        for mf in metafields:
            if mf.get("namespace") == "judgeme" or "judge" in mf.get("namespace", "").lower():
                try:
                    data = json.loads(mf.get("value", "{}"))
                    return {
                        "average_rating": data.get("rating"),
                        "review_count": data.get("reviewCount"),
                        "source": "judge.me"
                    }
                except:
                    pass
        return {"average_rating": None, "review_count": None, "source": None}

class YotpoAdapter(ReviewAdapter):
    def parse_reviews(self, metafields: List[Dict]) -> Dict:
        for mf in metafields:
            if mf.get("namespace") == "yotpo" or "yotpo" in mf.get("key", "").lower():
                try:
                    data = json.loads(mf.get("value", "{}"))
                    return {
                        "average_rating": data.get("average_score"),
                        "review_count": data.get("reviews_count"),
                        "source": "yotpo"
                    }
                except:
                    pass
        return {"average_rating": None, "review_count": None, "source": None}

class LooxAdapter(ReviewAdapter):
    def parse_reviews(self, metafields: List[Dict]) -> Dict:
        for mf in metafields:
            if mf.get("namespace") == "loox" or "loox" in mf.get("key", "").lower():
                try:
                    data = json.loads(mf.get("value", "{}"))
                    return {
                        "average_rating": data.get("rating"),
                        "review_count": data.get("num_reviews"),
                        "source": "loox"
                    }
                except:
                    pass
        return {"average_rating": None, "review_count": None, "source": None}

def get_reviews_from_metafields(metafields: List[Dict]) -> Dict:
    """Try all review adapters"""
    adapters = [JudgeMeAdapter(), YotpoAdapter(), LooxAdapter()]
    for adapter in adapters:
        result = adapter.parse_reviews(metafields)
        if result.get("average_rating") is not None:
            return result
    return {"average_rating": None, "review_count": None, "source": None}

# ============== PRODUCT MAPPING ==============
def map_shopify_product_to_thumb(shop_id: str, shopify_product: Dict) -> Product:
    """Map Shopify product to Thumb's internal schema"""
    node = shopify_product
    shopify_id = node["id"].split("/")[-1]
    
    # Map variants
    variants = []
    for v_edge in node.get("variants", {}).get("edges", []):
        v = v_edge["node"]
        variant_id = v["id"].split("/")[-1]
        options = v.get("selectedOptions", [])
        variants.append(ProductVariant(
            id=secrets.token_hex(8),
            shopify_id=variant_id,
            product_id=shopify_id,
            title=v["title"],
            sku=v.get("sku"),
            barcode=v.get("barcode"),
            price=v["price"],
            compare_at_price=v.get("compareAtPrice"),
            inventory_quantity=v.get("inventoryQuantity", 0),
            inventory_item_id=v.get("inventoryItem", {}).get("id", "").split("/")[-1] if v.get("inventoryItem") else None,
            weight=v.get("weight"),
            weight_unit=v.get("weightUnit"),
            option1=options[0]["value"] if len(options) > 0 else None,
            option2=options[1]["value"] if len(options) > 1 else None,
            option3=options[2]["value"] if len(options) > 2 else None,
            requires_shipping=v.get("requiresShipping", True),
            taxable=v.get("taxable", True)
        ))
    
    # Map images
    images = []
    for idx, i_edge in enumerate(node.get("images", {}).get("edges", [])):
        i = i_edge["node"]
        image_id = i["id"].split("/")[-1]
        images.append(ProductImage(
            id=secrets.token_hex(8),
            shopify_id=image_id,
            product_id=shopify_id,
            src=i["src"],
            alt=i.get("altText"),
            position=idx,
            width=i.get("width"),
            height=i.get("height")
        ))
    
    # Map options
    options = []
    for opt in node.get("options", []):
        options.append({
            "id": opt["id"].split("/")[-1],
            "name": opt["name"],
            "values": opt["values"]
        })
    
    # Parse reviews from metafields
    metafields = [m["node"] for m in node.get("metafields", {}).get("edges", [])]
    reviews = get_reviews_from_metafields(metafields)
    
    # Handle tags
    tags = node.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    
    return Product(
        shop_id=shop_id,
        shopify_id=shopify_id,
        title=node["title"],
        handle=node["handle"],
        description=node.get("descriptionHtml"),
        vendor=node.get("vendor"),
        product_type=node.get("productType"),
        tags=tags,
        status=node.get("status", "active").lower(),
        variants=variants,
        images=images,
        options=options,
        average_rating=reviews.get("average_rating"),
        review_count=reviews.get("review_count"),
        reviews_source=reviews.get("source")
    )

# ============== WEBHOOK VERIFICATION ==============
def verify_shopify_webhook(data: bytes, hmac_header: str) -> bool:
    """Verify webhook HMAC signature"""
    if not hmac_header:
        return False
    
    if not SHOPIFY_API_SECRET:
        logger.warning("SHOPIFY_API_SECRET not set, skipping HMAC verification")
        return True
    
    computed_hmac = base64.b64encode(
        hmac.new(SHOPIFY_API_SECRET.encode(), data, hashlib.sha256).digest()
    ).decode()
    
    return hmac.compare_digest(computed_hmac, hmac_header)

def compute_payload_hash(payload: Dict) -> str:
    """Compute hash for deduplication"""
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]

# ============== IMPORT JOBS ==============
async def run_import_job(shop_id: str, job_id: str, collection_ids: Optional[List[str]] = None):
    """Background job to import products"""
    try:
        # Get shop connection
        shop_doc = await db.shops.find_one({"id": shop_id}, {"_id": 0})
        if not shop_doc:
            raise Exception("Shop not found")
        
        shop = ShopConnection(**shop_doc)
        shopify = ShopifyClient(shop.shop_domain, shop.access_token)
        
        # Update job status
        await db.sync_jobs.update_one(
            {"id": job_id},
            {"$set": {"status": SyncStatus.IN_PROGRESS, "started_at": datetime.now(timezone.utc).isoformat()}}
        )
        
        # Import products with pagination
        cursor = None
        total_imported = 0
        error_count = 0
        
        while True:
            try:
                result = await shopify.get_products(cursor=cursor, limit=50)
                products_data = result.get("data", {}).get("products", {})
                edges = products_data.get("edges", [])
                
                for edge in edges:
                    try:
                        product = map_shopify_product_to_thumb(shop_id, edge["node"])
                        product_dict = product.model_dump()
                        product_dict["created_at"] = product_dict["created_at"].isoformat()
                        product_dict["updated_at"] = product_dict["updated_at"].isoformat()
                        
                        # Upsert product
                        await db.products.update_one(
                            {"shop_id": shop_id, "shopify_id": product.shopify_id},
                            {"$set": product_dict},
                            upsert=True
                        )
                        total_imported += 1
                    except Exception as e:
                        error_count += 1
                        await log_error(shop_id, job_id, "product_import", str(e), {"product_id": edge.get("node", {}).get("id")})
                
                # Update progress
                await db.sync_jobs.update_one(
                    {"id": job_id},
                    {"$set": {"processed_items": total_imported, "error_count": error_count}}
                )
                
                # Check for more pages
                page_info = products_data.get("pageInfo", {})
                if not page_info.get("hasNextPage"):
                    break
                cursor = page_info.get("endCursor")
                
                # Small delay between batches
                await asyncio.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Import batch error: {e}")
                error_count += 1
                await log_error(shop_id, job_id, "batch_import", str(e))
                break
        
        # Import collections
        cursor = None
        while True:
            try:
                result = await shopify.get_collections(cursor=cursor, limit=50)
                collections_data = result.get("data", {}).get("collections", {})
                edges = collections_data.get("edges", [])
                
                for edge in edges:
                    node = edge["node"]
                    collection_id = node["id"].split("/")[-1]
                    collection = Collection(
                        shop_id=shop_id,
                        shopify_id=collection_id,
                        title=node["title"],
                        handle=node["handle"],
                        description=node.get("descriptionHtml"),
                        image_url=node.get("image", {}).get("src") if node.get("image") else None,
                        products_count=node.get("productsCount", 0)
                    )
                    collection_dict = collection.model_dump()
                    collection_dict["updated_at"] = collection_dict["updated_at"].isoformat()
                    
                    await db.collections.update_one(
                        {"shop_id": shop_id, "shopify_id": collection_id},
                        {"$set": collection_dict},
                        upsert=True
                    )
                
                page_info = collections_data.get("pageInfo", {})
                if not page_info.get("hasNextPage"):
                    break
                cursor = page_info.get("endCursor")
                
            except Exception as e:
                logger.error(f"Collection import error: {e}")
                await log_error(shop_id, job_id, "collection_import", str(e))
                break
        
        # Update job as completed
        await db.sync_jobs.update_one(
            {"id": job_id},
            {"$set": {
                "status": SyncStatus.COMPLETED,
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "total_items": total_imported,
                "processed_items": total_imported,
                "error_count": error_count
            }}
        )
        
        # Update shop last_sync_at
        await db.shops.update_one(
            {"id": shop_id},
            {"$set": {"last_sync_at": datetime.now(timezone.utc).isoformat()}}
        )
        
        logger.info(f"Import completed: {total_imported} products, {error_count} errors")
        
    except Exception as e:
        logger.error(f"Import job failed: {e}")
        await db.sync_jobs.update_one(
            {"id": job_id},
            {"$set": {"status": SyncStatus.FAILED, "completed_at": datetime.now(timezone.utc).isoformat()}}
        )
        await log_error(shop_id, job_id, "import_job", str(e))

async def log_error(shop_id: str, job_id: Optional[str], error_type: str, message: str, details: Optional[Dict] = None):
    """Log error to database"""
    error = ErrorLog(
        shop_id=shop_id,
        job_id=job_id,
        error_type=error_type,
        message=message,
        details=details
    )
    error_dict = error.model_dump()
    error_dict["created_at"] = error_dict["created_at"].isoformat()
    await db.error_logs.insert_one(error_dict)

# ============== API ENDPOINTS ==============

@api_router.get("/")
async def root():
    return {"message": "Thumb Shopify Integration API", "version": "1.0.0"}

@api_router.post("/shopify/connect")
async def connect_shopify(request: ConnectRequest):
    """Start OAuth flow - returns redirect URL"""
    shop_domain = request.shop_domain.strip()
    if not shop_domain.endswith(".myshopify.com"):
        shop_domain = f"{shop_domain}.myshopify.com"
    
    if not SHOPIFY_API_KEY:
        raise HTTPException(status_code=500, detail="Shopify API credentials not configured")
    
    # Generate state for CSRF protection
    state = secrets.token_hex(16)
    await db.oauth_states.insert_one({
        "state": state,
        "shop_domain": shop_domain,
        "created_at": datetime.now(timezone.utc).isoformat()
    })
    
    # Build OAuth URL
    params = {
        "client_id": SHOPIFY_API_KEY,
        "scope": SHOPIFY_SCOPES,
        "redirect_uri": SHOPIFY_REDIRECT_URI,
        "state": state
    }
    auth_url = f"https://{shop_domain}/admin/oauth/authorize?{urlencode(params)}"
    
    return {"redirect_url": auth_url, "state": state}

@api_router.get("/shopify/callback")
async def shopify_callback(
    request: Request,
    code: str = Query(...),
    shop: str = Query(...),
    state: str = Query(...),
    hmac: str = Query(None)
):
    """Handle OAuth callback - exchange code for token"""
    # Verify state
    state_doc = await db.oauth_states.find_one_and_delete({"state": state})
    if not state_doc:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    # Exchange code for access token
    token_url = f"https://{shop}/admin/oauth/access_token"
    async with httpx.AsyncClient() as client:
        response = await client.post(token_url, json={
            "client_id": SHOPIFY_API_KEY,
            "client_secret": SHOPIFY_API_SECRET,
            "code": code
        })
        
        if response.status_code != 200:
            logger.error(f"Token exchange failed: {response.text}")
            raise HTTPException(status_code=400, detail="Failed to exchange authorization code")
        
        token_data = response.json()
    
    access_token = token_data.get("access_token")
    scopes = token_data.get("scope", "")
    
    # Store shop connection
    shop_connection = ShopConnection(
        shop_domain=shop,
        access_token=access_token,
        scopes=scopes
    )
    shop_dict = shop_connection.model_dump()
    shop_dict["connected_at"] = shop_dict["connected_at"].isoformat()
    if shop_dict.get("last_sync_at"):
        shop_dict["last_sync_at"] = shop_dict["last_sync_at"].isoformat()
    
    # Upsert shop
    await db.shops.update_one(
        {"shop_domain": shop},
        {"$set": shop_dict},
        upsert=True
    )
    
    # Register webhooks
    shopify_client = ShopifyClient(shop, access_token)
    await shopify_client.register_webhooks()
    
    logger.info(f"Shop connected: {shop}")
    
    # Redirect to frontend dashboard
    frontend_url = os.environ['FRONTEND_URL']
    return RedirectResponse(url=f"{frontend_url}/dashboard?connected=true&shop={shop}")

@api_router.post("/shopify/import")
async def trigger_import(request: ImportRequest, background_tasks: BackgroundTasks):
    """Trigger bulk product import"""
    # Verify shop exists
    shop_doc = await db.shops.find_one({"id": request.shop_id}, {"_id": 0})
    if not shop_doc:
        raise HTTPException(status_code=404, detail="Shop not found")
    
    # Check for existing in-progress job
    existing_job = await db.sync_jobs.find_one({
        "shop_id": request.shop_id,
        "status": SyncStatus.IN_PROGRESS
    })
    if existing_job:
        raise HTTPException(status_code=409, detail="Import already in progress")
    
    # Create sync job
    job = SyncJob(
        shop_id=request.shop_id,
        job_type="full_import"
    )
    job_dict = job.model_dump()
    job_dict["created_at"] = job_dict["created_at"].isoformat()
    await db.sync_jobs.insert_one(job_dict)
    
    # Start background import
    background_tasks.add_task(run_import_job, request.shop_id, job.id, request.collection_ids)
    
    return {"job_id": job.id, "status": "started"}

@api_router.post("/shopify/webhook")
async def receive_webhook(request: Request, background_tasks: BackgroundTasks):
    """Receive and process Shopify webhooks"""
    # Get raw body for HMAC verification
    body = await request.body()
    
    # Verify HMAC
    hmac_header = request.headers.get("X-Shopify-Hmac-Sha256", "")
    if not verify_shopify_webhook(body, hmac_header):
        logger.warning("Invalid webhook HMAC")
        raise HTTPException(status_code=401, detail="Invalid HMAC")
    
    # Parse payload
    payload = json.loads(body)
    topic = request.headers.get("X-Shopify-Topic", "")
    shop_domain = request.headers.get("X-Shopify-Shop-Domain", "")
    
    # Find shop
    shop_doc = await db.shops.find_one({"shop_domain": shop_domain}, {"_id": 0})
    if not shop_doc:
        logger.warning(f"Webhook for unknown shop: {shop_domain}")
        raise HTTPException(status_code=404, detail="Shop not found")
    
    shop_id = shop_doc["id"]
    shopify_id = str(payload.get("id", ""))
    payload_hash = compute_payload_hash(payload)
    
    # Check for duplicate (idempotency)
    existing = await db.webhook_events.find_one({
        "shop_id": shop_id,
        "topic": topic,
        "shopify_id": shopify_id,
        "payload_hash": payload_hash
    })
    if existing:
        logger.info(f"Duplicate webhook ignored: {topic} {shopify_id}")
        return {"status": "duplicate_ignored"}
    
    # Store webhook event
    event = WebhookEvent(
        shop_id=shop_id,
        topic=topic,
        shopify_id=shopify_id,
        payload_hash=payload_hash
    )
    event_dict = event.model_dump()
    event_dict["created_at"] = event_dict["created_at"].isoformat()
    await db.webhook_events.insert_one(event_dict)
    
    # Process webhook based on topic
    if topic in ["products/create", "products/update"]:
        await process_product_webhook(shop_id, payload)
    elif topic == "products/delete":
        await db.products.delete_one({"shop_id": shop_id, "shopify_id": shopify_id})
    elif topic == "inventory_levels/update":
        await process_inventory_webhook(shop_id, payload)
    elif topic == "collections/update":
        await process_collection_webhook(shop_id, payload)
    elif topic == "refunds/create":
        await process_refund_webhook(shop_id, shop_domain, payload, background_tasks)
    elif topic == "orders/updated":
        await process_order_updated_webhook(shop_id, shop_domain, payload)
    elif topic == "fulfillments/create":
        await process_fulfillment_webhook(shop_id, shop_domain, payload)
    
    # Mark as processed
    await db.webhook_events.update_one(
        {"id": event.id},
        {"$set": {"processed": True}}
    )
    
    logger.info(f"Webhook processed: {topic} for {shop_domain}")
    return {"status": "processed"}

async def process_product_webhook(shop_id: str, payload: Dict):
    """Process product create/update webhook"""
    # Transform REST webhook payload to GraphQL-like structure
    shopify_id = str(payload["id"])
    
    variants = []
    for v in payload.get("variants", []):
        variants.append(ProductVariant(
            id=secrets.token_hex(8),
            shopify_id=str(v["id"]),
            product_id=shopify_id,
            title=v.get("title", ""),
            sku=v.get("sku"),
            barcode=v.get("barcode"),
            price=str(v.get("price", "0")),
            compare_at_price=str(v.get("compare_at_price")) if v.get("compare_at_price") else None,
            inventory_quantity=v.get("inventory_quantity", 0),
            inventory_item_id=str(v.get("inventory_item_id")) if v.get("inventory_item_id") else None,
            weight=v.get("weight"),
            weight_unit=v.get("weight_unit"),
            option1=v.get("option1"),
            option2=v.get("option2"),
            option3=v.get("option3"),
            requires_shipping=v.get("requires_shipping", True),
            taxable=v.get("taxable", True)
        ))
    
    images = []
    for idx, img in enumerate(payload.get("images", [])):
        images.append(ProductImage(
            id=secrets.token_hex(8),
            shopify_id=str(img["id"]),
            product_id=shopify_id,
            src=img.get("src", ""),
            alt=img.get("alt"),
            position=idx,
            width=img.get("width"),
            height=img.get("height")
        ))
    
    options = []
    for opt in payload.get("options", []):
        options.append({
            "id": str(opt["id"]),
            "name": opt["name"],
            "values": opt["values"]
        })
    
    tags = payload.get("tags", "")
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    
    product = Product(
        shop_id=shop_id,
        shopify_id=shopify_id,
        title=payload.get("title", ""),
        handle=payload.get("handle", ""),
        description=payload.get("body_html"),
        vendor=payload.get("vendor"),
        product_type=payload.get("product_type"),
        tags=tags,
        status=payload.get("status", "active"),
        variants=[v.model_dump() for v in variants],
        images=[i.model_dump() for i in images],
        options=options
    )
    
    product_dict = product.model_dump()
    product_dict["created_at"] = product_dict["created_at"].isoformat()
    product_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.products.update_one(
        {"shop_id": shop_id, "shopify_id": shopify_id},
        {"$set": product_dict},
        upsert=True
    )

async def process_inventory_webhook(shop_id: str, payload: Dict):
    """Process inventory level update webhook"""
    inventory_item_id = str(payload.get("inventory_item_id", ""))
    available = payload.get("available", 0)
    
    # Find and update variant with this inventory_item_id
    await db.products.update_one(
        {"shop_id": shop_id, "variants.inventory_item_id": inventory_item_id},
        {"$set": {"variants.$.inventory_quantity": available, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )

async def process_collection_webhook(shop_id: str, payload: Dict):
    """Process collection update webhook"""
    collection_id = str(payload.get("id", ""))
    
    collection = Collection(
        shop_id=shop_id,
        shopify_id=collection_id,
        title=payload.get("title", ""),
        handle=payload.get("handle", ""),
        description=payload.get("body_html"),
        image_url=payload.get("image", {}).get("src") if payload.get("image") else None
    )
    
    collection_dict = collection.model_dump()
    collection_dict["updated_at"] = datetime.now(timezone.utc).isoformat()
    
    await db.collections.update_one(
        {"shop_id": shop_id, "shopify_id": collection_id},
        {"$set": collection_dict},
        upsert=True
    )

async def process_refund_webhook(shop_id: str, shop_domain: str, payload: Dict, background_tasks: BackgroundTasks):
    """Process refunds/create webhook from Shopify
    HARD RULES:
    - Refunds MUST be store-scoped
    - Refund amount MUST NOT exceed store order total
    - Refund execution MUST be idempotent
    - Duplicate webhooks MUST NOT create duplicate refunds
    """
    shopify_refund_id = str(payload.get("id", ""))
    shopify_order_id = str(payload.get("order_id", ""))
    
    # Check idempotency - have we processed this refund already?
    existing_refund = await db.refund_records.find_one(
        {"shopify_refund_id": shopify_refund_id},
        {"_id": 0}
    )
    if existing_refund:
        logger.info(f"Refund {shopify_refund_id} already processed, skipping")
        return
    
    # Find our ThumbOrder by shopify_order_id
    thumb_order = await db.thumb_orders.find_one(
        {"shopify_order_id": shopify_order_id, "shop_domain": shop_domain},
        {"_id": 0}
    )
    if not thumb_order:
        logger.warning(f"No ThumbOrder found for Shopify order {shopify_order_id}")
        return
    
    # Calculate refund amount from webhook payload
    # Shopify sends refund_line_items and transactions
    refund_amount = 0.0
    refunded_line_items = []
    
    # Get refund line items
    for line_item in payload.get("refund_line_items", []):
        subtotal = float(line_item.get("subtotal", 0))
        refund_amount += subtotal
        refunded_line_items.append({
            "line_item_id": str(line_item.get("line_item_id", "")),
            "quantity": line_item.get("quantity", 0),
            "subtotal": str(subtotal),
            "restock_type": line_item.get("restock_type", "")
        })
    
    # Also check transactions for additional amounts (shipping refunds, adjustments)
    for transaction in payload.get("transactions", []):
        if transaction.get("kind") == "refund" and transaction.get("status") == "success":
            # Use the transaction amount if it's more accurate
            txn_amount = float(transaction.get("amount", 0))
            if txn_amount > refund_amount:
                refund_amount = txn_amount
    
    # HARD RULE: Refund amount MUST NOT exceed store order total
    order_total = float(thumb_order.get("order_total", "0"))
    already_refunded = float(thumb_order.get("refunded_amount", "0"))
    max_refundable = order_total - already_refunded
    
    if refund_amount > max_refundable:
        logger.warning(f"Refund amount {refund_amount} exceeds max refundable {max_refundable} for order {shopify_order_id}")
        refund_amount = max_refundable
    
    if refund_amount <= 0:
        logger.info(f"No refund amount to process for order {shopify_order_id}")
        return
    
    # Create RefundRecord
    refund_record = RefundRecord(
        shopify_refund_id=shopify_refund_id,
        shopify_order_id=shopify_order_id,
        shop_domain=shop_domain,
        store_id=shop_id,
        thumb_order_id=thumb_order["id"],
        payment_id=thumb_order["payment_id"],
        refund_amount=f"{refund_amount:.2f}",
        currency=thumb_order.get("currency", "USD"),
        reason=payload.get("note", "Merchant-initiated refund"),
        refunded_line_items=refunded_line_items,
        shopify_created_at=payload.get("created_at"),
        status=RefundStatus.PENDING
    )
    
    refund_dict = refund_record.model_dump()
    refund_dict["created_at"] = refund_dict["created_at"].isoformat()
    if refund_dict.get("processed_at"):
        refund_dict["processed_at"] = refund_dict["processed_at"].isoformat()
    await db.refund_records.insert_one(refund_dict)
    
    # Execute refund against Stripe (in background)
    background_tasks.add_task(execute_stripe_refund, refund_record.id, thumb_order["payment_id"], refund_amount)
    
    logger.info(f"Refund webhook processed: {shopify_refund_id} for ${refund_amount:.2f}")

async def execute_stripe_refund(refund_record_id: str, payment_id: str, amount: float):
    """Execute partial refund against original Stripe PaymentIntent
    HARD RULES:
    - Refund executed silently (no UI)
    - Amount is for THIS store only (store-scoped)
    - Idempotent execution
    """
    try:
        # Get the payment transaction
        payment = await db.payment_transactions.find_one(
            {"id": payment_id},
            {"_id": 0}
        )
        if not payment:
            logger.error(f"Payment {payment_id} not found for refund")
            await db.refund_records.update_one(
                {"id": refund_record_id},
                {"$set": {
                    "status": RefundStatus.FAILED,
                    "error_message": "Payment transaction not found"
                }}
            )
            return
        
        stripe_payment_intent_id = payment.get("stripe_payment_intent_id", "")
        
        # Check if we're in mock mode
        is_mock_mode = not STRIPE_SECRET_KEY or STRIPE_SECRET_KEY.startswith("sk_test_emergent")
        
        stripe_refund_id = None
        if is_mock_mode:
            # Mock refund
            stripe_refund_id = f"re_mock_{secrets.token_hex(12)}"
            logger.info(f"[MOCK] Stripe refund created: {stripe_refund_id} for ${amount:.2f}")
        else:
            # Real Stripe refund
            try:
                refund = stripe.Refund.create(
                    payment_intent=stripe_payment_intent_id,
                    amount=int(amount * 100),  # Stripe uses cents
                    reason="requested_by_customer"
                )
                stripe_refund_id = refund.id
                logger.info(f"Stripe refund created: {stripe_refund_id} for ${amount:.2f}")
            except stripe.error.StripeError as e:
                logger.error(f"Stripe refund failed: {e}")
                await db.refund_records.update_one(
                    {"id": refund_record_id},
                    {"$set": {
                        "status": RefundStatus.FAILED,
                        "error_message": str(e)
                    }}
                )
                return
        
        # Update refund record
        await db.refund_records.update_one(
            {"id": refund_record_id},
            {"$set": {
                "stripe_refund_id": stripe_refund_id,
                "stripe_refund_status": "succeeded",
                "status": RefundStatus.COMPLETED,
                "processed_at": datetime.now(timezone.utc).isoformat()
            }}
        )
        
        # Update ThumbOrder refund tracking
        refund_record = await db.refund_records.find_one({"id": refund_record_id}, {"_id": 0})
        if refund_record:
            thumb_order = await db.thumb_orders.find_one({"id": refund_record["thumb_order_id"]}, {"_id": 0})
            if thumb_order:
                current_refunded = float(thumb_order.get("refunded_amount", "0"))
                new_refunded = current_refunded + amount
                order_total = float(thumb_order.get("order_total", "0"))
                
                # Determine new status
                new_status = thumb_order.get("status", "created")
                if new_refunded >= order_total:
                    new_status = OrderStatus.REFUNDED
                elif new_refunded > 0:
                    new_status = OrderStatus.PARTIALLY_REFUNDED
                
                await db.thumb_orders.update_one(
                    {"id": refund_record["thumb_order_id"]},
                    {"$set": {
                        "refunded_amount": f"{new_refunded:.2f}",
                        "refund_count": thumb_order.get("refund_count", 0) + 1,
                        "status": new_status,
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
        
        logger.info(f"Refund {refund_record_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Error executing refund {refund_record_id}: {e}")
        await db.refund_records.update_one(
            {"id": refund_record_id},
            {"$set": {
                "status": RefundStatus.FAILED,
                "error_message": str(e)
            }}
        )

async def process_order_updated_webhook(shop_id: str, shop_domain: str, payload: Dict):
    """Process orders/updated webhook - sync order status changes"""
    shopify_order_id = str(payload.get("id", ""))
    
    # Find our ThumbOrder
    thumb_order = await db.thumb_orders.find_one(
        {"shopify_order_id": shopify_order_id, "shop_domain": shop_domain},
        {"_id": 0}
    )
    if not thumb_order:
        logger.info(f"No ThumbOrder found for order update: {shopify_order_id}")
        return
    
    # Extract status updates
    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    
    # Fulfillment status
    fulfillment_status = payload.get("fulfillment_status")
    if fulfillment_status:
        if fulfillment_status == "fulfilled":
            updates["fulfillment_status"] = FulfillmentStatus.FULFILLED
            updates["status"] = OrderStatus.FULFILLED
        elif fulfillment_status == "partial":
            updates["fulfillment_status"] = FulfillmentStatus.PARTIAL
            updates["status"] = OrderStatus.PARTIALLY_FULFILLED
    
    # Financial status (cancelled orders)
    financial_status = payload.get("financial_status")
    if payload.get("cancelled_at"):
        updates["status"] = OrderStatus.CANCELLED
    
    # Update our order
    if len(updates) > 1:  # More than just updated_at
        await db.thumb_orders.update_one(
            {"id": thumb_order["id"]},
            {"$set": updates}
        )
        logger.info(f"ThumbOrder {thumb_order['id']} updated from orders/updated webhook")

async def process_fulfillment_webhook(shop_id: str, shop_domain: str, payload: Dict):
    """Process fulfillments/create webhook - update shipping/fulfillment status"""
    shopify_order_id = str(payload.get("order_id", ""))
    
    # Find our ThumbOrder
    thumb_order = await db.thumb_orders.find_one(
        {"shopify_order_id": shopify_order_id, "shop_domain": shop_domain},
        {"_id": 0}
    )
    if not thumb_order:
        logger.info(f"No ThumbOrder found for fulfillment: {shopify_order_id}")
        return
    
    # Get fulfillment status
    fulfillment_status = payload.get("status", "")
    tracking_number = payload.get("tracking_number", "")
    tracking_company = payload.get("tracking_company", "")
    
    updates = {
        "updated_at": datetime.now(timezone.utc).isoformat()
    }
    
    if fulfillment_status == "success":
        # Check if this is a full or partial fulfillment
        # For simplicity, we'll mark as shipped when any fulfillment is created
        updates["status"] = OrderStatus.SHIPPED
        updates["fulfillment_status"] = FulfillmentStatus.FULFILLED
    
    # Store tracking info if available
    if tracking_number:
        updates["tracking_number"] = tracking_number
        updates["tracking_company"] = tracking_company
    
    await db.thumb_orders.update_one(
        {"id": thumb_order["id"]},
        {"$set": updates}
    )
    logger.info(f"ThumbOrder {thumb_order['id']} updated with fulfillment info")

@api_router.get("/shopify/status")
async def get_connection_status(shop_domain: Optional[str] = None):
    """Get connection status and sync stats"""
    query = {"is_active": True}
    if shop_domain:
        query["shop_domain"] = shop_domain
    
    shop_doc = await db.shops.find_one(query, {"_id": 0, "access_token": 0})
    
    if not shop_doc:
        return ConnectionStatus(connected=False)
    
    # Get stats
    product_count = await db.products.count_documents({"shop_id": shop_doc["id"]})
    variant_count = await db.products.aggregate([
        {"$match": {"shop_id": shop_doc["id"]}},
        {"$project": {"variant_count": {"$size": "$variants"}}},
        {"$group": {"_id": None, "total": {"$sum": "$variant_count"}}}
    ]).to_list(1)
    variant_total = variant_count[0]["total"] if variant_count else 0
    
    collection_count = await db.collections.count_documents({"shop_id": shop_doc["id"]})
    
    # Get image count
    image_count = await db.products.aggregate([
        {"$match": {"shop_id": shop_doc["id"]}},
        {"$project": {"image_count": {"$size": "$images"}}},
        {"$group": {"_id": None, "total": {"$sum": "$image_count"}}}
    ]).to_list(1)
    image_total = image_count[0]["total"] if image_count else 0
    
    return ConnectionStatus(
        connected=True,
        shop_domain=shop_doc["shop_domain"],
        connected_at=shop_doc.get("connected_at"),
        last_sync_at=shop_doc.get("last_sync_at"),
        stats={
            "products": product_count,
            "variants": variant_total,
            "images": image_total,
            "collections": collection_count
        }
    )

@api_router.get("/shopify/shops")
async def list_shops():
    """List all connected shops"""
    shops = await db.shops.find({"is_active": True}, {"_id": 0, "access_token": 0}).to_list(100)
    return {"shops": shops}

@api_router.get("/shopify/products")
async def list_products(
    shop_id: str = Query(...),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: Optional[str] = None
):
    """List imported products with pagination"""
    query = {"shop_id": shop_id}
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"vendor": {"$regex": search, "$options": "i"}},
            {"product_type": {"$regex": search, "$options": "i"}}
        ]
    
    skip = (page - 1) * limit
    total = await db.products.count_documents(query)
    products = await db.products.find(query, {"_id": 0}).skip(skip).limit(limit).to_list(limit)
    
    return {
        "products": products,
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit
    }

@api_router.get("/shopify/collections")
async def list_collections(shop_id: str = Query(...)):
    """List imported collections"""
    collections = await db.collections.find({"shop_id": shop_id}, {"_id": 0}).to_list(100)
    return {"collections": collections}

@api_router.post("/shopify/collections/{collection_id}/toggle-sync")
async def toggle_collection_sync(collection_id: str, shop_id: str = Query(...)):
    """Toggle collection sync status"""
    result = await db.collections.find_one_and_update(
        {"shop_id": shop_id, "shopify_id": collection_id},
        [{"$set": {"is_synced": {"$not": "$is_synced"}}}],
        return_document=True,
        projection={"_id": 0}
    )
    if not result:
        raise HTTPException(status_code=404, detail="Collection not found")
    return result

@api_router.get("/shopify/jobs")
async def list_sync_jobs(shop_id: str = Query(...), limit: int = Query(10, ge=1, le=50)):
    """List sync jobs"""
    jobs = await db.sync_jobs.find(
        {"shop_id": shop_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return {"jobs": jobs}

@api_router.get("/shopify/jobs/{job_id}")
async def get_job_status(job_id: str):
    """Get specific job status"""
    job = await db.sync_jobs.find_one({"id": job_id}, {"_id": 0})
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@api_router.get("/shopify/logs")
async def get_error_logs(
    shop_id: str = Query(...),
    limit: int = Query(50, ge=1, le=200)
):
    """Get error logs"""
    logs = await db.error_logs.find(
        {"shop_id": shop_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return {"logs": logs}

@api_router.get("/shopify/activity")
async def get_recent_activity(shop_id: str = Query(...), limit: int = Query(10, ge=1, le=50)):
    """Get recent webhook activity"""
    events = await db.webhook_events.find(
        {"shop_id": shop_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    return {"events": events}

@api_router.post("/shopify/disconnect")
async def disconnect_shop(shop_id: str = Query(...)):
    """Disconnect a shop"""
    result = await db.shops.update_one(
        {"id": shop_id},
        {"$set": {"is_active": False}}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Shop not found")
    return {"status": "disconnected"}

# ============== CART HELPER FUNCTIONS ==============
def calculate_store_subtotal(items: List[Dict]) -> str:
    """Calculate subtotal for a store's items"""
    total = sum(float(item["unit_price"]) * item["quantity"] for item in items)
    return f"{total:.2f}"

async def get_or_create_cart(user_id: str) -> Dict:
    """Get existing cart or create new one for user"""
    cart = await db.carts.find_one({"user_id": user_id}, {"_id": 0})
    if not cart:
        cart = Cart(user_id=user_id).model_dump()
        cart["created_at"] = cart["created_at"].isoformat()
        cart["updated_at"] = cart["updated_at"].isoformat()
        cart["stores"] = {}
        await db.carts.insert_one(cart)
    return cart

def serialize_cart_item(item: CartItem) -> Dict:
    """Serialize cart item for storage"""
    item_dict = item.model_dump()
    item_dict["added_at"] = item_dict["added_at"].isoformat()
    return item_dict

# ============== CART API ENDPOINTS ==============

@api_router.get("/cart")
async def get_cart(user_id: str = Query(...)):
    """Get user's cart grouped by store"""
    cart = await get_or_create_cart(user_id)
    
    # Calculate totals
    total_items = 0
    store_summaries = []
    
    for store_id, store_data in cart.get("stores", {}).items():
        items = store_data.get("items", [])
        item_count = sum(item["quantity"] for item in items)
        subtotal = calculate_store_subtotal(items)
        total_items += item_count
        
        store_summaries.append({
            "store_id": store_id,
            "shop_domain": store_data.get("shop_domain", ""),
            "items": items,
            "item_count": item_count,
            "subtotal": subtotal,
            "currency": store_data.get("currency", "USD")
        })
    
    return {
        "cart_id": cart.get("id", "unknown"),
        "user_id": user_id,
        "stores": store_summaries,
        "total_items": total_items,
        "store_count": len(store_summaries)
    }

@api_router.post("/cart/add")
async def add_to_cart(request: AddToCartRequest):
    """Add item to cart - item is bound to exactly one store"""
    cart = await get_or_create_cart(request.user_id)
    
    # Create cart item
    cart_item = CartItem(
        store_id=request.store_id,
        shop_domain=request.shop_domain,
        shopify_product_id=request.shopify_product_id,
        shopify_variant_id=request.shopify_variant_id,
        product_title=request.product_title,
        variant_title=request.variant_title,
        variant_options=request.variant_options,
        image_url=request.image_url,
        quantity=request.quantity,
        unit_price=request.unit_price,
        currency=request.currency,
        weight=request.weight,
        weight_unit=request.weight_unit,
        requires_shipping=request.requires_shipping
    )
    
    item_dict = serialize_cart_item(cart_item)
    stores = cart.get("stores", {})
    
    # Check if store bucket exists
    if request.store_id not in stores:
        stores[request.store_id] = {
            "store_id": request.store_id,
            "shop_domain": request.shop_domain,
            "items": [],
            "currency": request.currency
        }
    
    # Check if variant already exists in this store's cart
    store_items = stores[request.store_id]["items"]
    existing_item = None
    for idx, item in enumerate(store_items):
        if item["shopify_variant_id"] == request.shopify_variant_id:
            existing_item = (idx, item)
            break
    
    if existing_item:
        # Update quantity of existing item
        idx, item = existing_item
        new_quantity = item["quantity"] + request.quantity
        store_items[idx]["quantity"] = new_quantity
        store_items[idx]["unit_price"] = request.unit_price  # Update price
        logger.info(f"Updated cart item quantity: {request.shopify_variant_id} -> {new_quantity}")
    else:
        # Add new item
        store_items.append(item_dict)
        logger.info(f"Added new cart item: {request.shopify_variant_id}")
    
    # Update cart in database
    await db.carts.update_one(
        {"user_id": request.user_id},
        {
            "$set": {
                "stores": stores,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
        }
    )
    
    return {
        "status": "added",
        "item_id": cart_item.id,
        "store_id": request.store_id,
        "variant_id": request.shopify_variant_id,
        "quantity": request.quantity if not existing_item else store_items[existing_item[0]]["quantity"]
    }

@api_router.put("/cart/quantity")
async def update_cart_quantity(request: UpdateQuantityRequest):
    """Update item quantity - MUST specify store_id (store-scoped operation)"""
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if request.store_id not in stores:
        raise HTTPException(status_code=404, detail="Store not found in cart")
    
    store_items = stores[request.store_id]["items"]
    item_found = False
    
    for idx, item in enumerate(store_items):
        if item["id"] == request.item_id:
            item_found = True
            if request.quantity == 0:
                # Remove item
                store_items.pop(idx)
                logger.info(f"Removed cart item: {request.item_id}")
            else:
                # Update quantity
                store_items[idx]["quantity"] = request.quantity
                logger.info(f"Updated cart item quantity: {request.item_id} -> {request.quantity}")
            break
    
    if not item_found:
        raise HTTPException(status_code=404, detail="Item not found in store cart")
    
    # If store has no items, remove the store bucket
    if len(store_items) == 0:
        del stores[request.store_id]
        logger.info(f"Removed empty store from cart: {request.store_id}")
    
    # Update cart
    await db.carts.update_one(
        {"user_id": request.user_id},
        {
            "$set": {
                "stores": stores,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
        }
    )
    
    return {"status": "updated", "store_id": request.store_id, "quantity": request.quantity}

@api_router.delete("/cart/store")
async def remove_store_from_cart(request: RemoveStoreRequest):
    """Remove all items from a specific store - only affects that store"""
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if request.store_id not in stores:
        raise HTTPException(status_code=404, detail="Store not found in cart")
    
    # Get item count before removal for response
    removed_items = len(stores[request.store_id].get("items", []))
    shop_domain = stores[request.store_id].get("shop_domain", "")
    
    # Remove the store bucket entirely
    del stores[request.store_id]
    
    # Update cart
    await db.carts.update_one(
        {"user_id": request.user_id},
        {
            "$set": {
                "stores": stores,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
        }
    )
    
    logger.info(f"Removed store {request.store_id} from user {request.user_id} cart ({removed_items} items)")
    
    return {
        "status": "removed",
        "store_id": request.store_id,
        "shop_domain": shop_domain,
        "items_removed": removed_items
    }

@api_router.delete("/cart/clear")
async def clear_cart(user_id: str = Query(...)):
    """Clear entire cart for user"""
    result = await db.carts.update_one(
        {"user_id": user_id},
        {
            "$set": {
                "stores": {},
                "updated_at": datetime.now(timezone.utc).isoformat()
            }
        },
        upsert=True  # Create cart if it doesn't exist
    )
    
    return {"status": "cleared", "user_id": user_id}

@api_router.post("/cart/snapshot")
async def create_cart_snapshot(request: CreateSnapshotRequest):
    """Create immutable snapshot for a SINGLE store's cart items.
    HARD RULE: Snapshot contains items from exactly ONE store - never mixed."""
    
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if request.store_id not in stores:
        raise HTTPException(status_code=404, detail="Store not found in cart")
    
    store_data = stores[request.store_id]
    items = store_data.get("items", [])
    
    if len(items) == 0:
        raise HTTPException(status_code=400, detail="Cannot snapshot empty store cart")
    
    # VALIDATION: Ensure ALL items belong to the requested store (defense in depth)
    for item in items:
        if item.get("store_id") != request.store_id:
            logger.error(f"Store boundary violation detected! Item {item.get('id')} has store_id {item.get('store_id')} but expected {request.store_id}")
            raise HTTPException(
                status_code=500, 
                detail="Store boundary violation: cart data is corrupted"
            )
    
    # Calculate snapshot totals
    item_count = sum(item["quantity"] for item in items)
    subtotal = calculate_store_subtotal(items)
    
    # Create immutable snapshot
    from datetime import timedelta
    snapshot = CartSnapshot(
        user_id=request.user_id,
        cart_id=cart["id"],
        store_id=request.store_id,
        shop_domain=store_data.get("shop_domain", ""),
        items=items.copy(),  # Deep copy to make immutable
        item_count=item_count,
        subtotal=subtotal,
        currency=store_data.get("currency", "USD"),
        status=SnapshotStatus.PENDING,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24)  # 24h expiry
    )
    
    snapshot_dict = snapshot.model_dump()
    snapshot_dict["created_at"] = snapshot_dict["created_at"].isoformat()
    snapshot_dict["expires_at"] = snapshot_dict["expires_at"].isoformat() if snapshot_dict["expires_at"] else None
    
    await db.cart_snapshots.insert_one(snapshot_dict)
    
    logger.info(f"Created cart snapshot {snapshot.id} for store {request.store_id} with {item_count} items")
    
    return {
        "snapshot_id": snapshot.id,
        "store_id": request.store_id,
        "shop_domain": store_data.get("shop_domain", ""),
        "item_count": item_count,
        "subtotal": subtotal,
        "currency": store_data.get("currency", "USD"),
        "status": snapshot.status,
        "created_at": snapshot_dict["created_at"],
        "expires_at": snapshot_dict["expires_at"]
    }

@api_router.get("/cart/snapshot/{snapshot_id}")
async def get_cart_snapshot(snapshot_id: str):
    """Get a specific cart snapshot"""
    snapshot = await db.cart_snapshots.find_one({"id": snapshot_id}, {"_id": 0})
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    
    return snapshot

@api_router.get("/cart/snapshots")
async def list_cart_snapshots(
    user_id: str = Query(...),
    store_id: Optional[str] = None,
    status: Optional[SnapshotStatus] = None
):
    """List cart snapshots for user, optionally filtered by store or status"""
    query = {"user_id": user_id}
    if store_id:
        query["store_id"] = store_id
    if status:
        query["status"] = status
    
    snapshots = await db.cart_snapshots.find(query, {"_id": 0}).sort("created_at", -1).to_list(100)
    
    return {"snapshots": snapshots}

@api_router.put("/cart/snapshot/{snapshot_id}/lock")
async def lock_cart_snapshot(snapshot_id: str):
    """Lock a snapshot (typically when checkout begins)"""
    result = await db.cart_snapshots.update_one(
        {"id": snapshot_id, "status": SnapshotStatus.PENDING},
        {"$set": {"status": SnapshotStatus.LOCKED}}
    )
    
    if result.modified_count == 0:
        raise HTTPException(status_code=400, detail="Snapshot not found or already locked/expired")
    
    return {"status": "locked", "snapshot_id": snapshot_id}

@api_router.put("/cart/snapshot/{snapshot_id}/expire")
async def expire_cart_snapshot(snapshot_id: str):
    """Mark a snapshot as expired"""
    result = await db.cart_snapshots.update_one(
        {"id": snapshot_id},
        {"$set": {"status": SnapshotStatus.EXPIRED}}
    )
    
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    
    return {"status": "expired", "snapshot_id": snapshot_id}

# ============== SHIPPING CALCULATION ENGINE ==============

# Default zone rates (used when store has no custom config)
DEFAULT_ZONE_RATES = {
    "local": {"standard": 5.99, "express": 12.99, "overnight": 24.99, "free": 0.0},
    "regional": {"standard": 8.99, "express": 18.99, "overnight": 34.99, "free": 0.0},
    "national": {"standard": 12.99, "express": 24.99, "overnight": 49.99, "free": 0.0},
    "international": {"standard": 29.99, "express": 59.99, "overnight": 99.99, "free": 0.0}
}

# Estimated delivery days by zone and method
DELIVERY_ESTIMATES = {
    "local": {"standard": "2-3 days", "express": "1-2 days", "overnight": "Next day", "free": "3-5 days"},
    "regional": {"standard": "3-5 days", "express": "2-3 days", "overnight": "Next day", "free": "5-7 days"},
    "national": {"standard": "5-7 days", "express": "3-4 days", "overnight": "1-2 days", "free": "7-10 days"},
    "international": {"standard": "10-15 days", "express": "5-7 days", "overnight": "3-5 days", "free": "15-21 days"}
}

# US State to Region mapping for zone calculation
US_REGIONS = {
    "northeast": ["CT", "ME", "MA", "NH", "NJ", "NY", "PA", "RI", "VT"],
    "southeast": ["AL", "AR", "FL", "GA", "KY", "LA", "MS", "NC", "SC", "TN", "VA", "WV"],
    "midwest": ["IL", "IN", "IA", "KS", "MI", "MN", "MO", "NE", "ND", "OH", "SD", "WI"],
    "southwest": ["AZ", "NM", "OK", "TX"],
    "west": ["AK", "CA", "CO", "HI", "ID", "MT", "NV", "OR", "UT", "WA", "WY"]
}

def get_state_region(state_code: str) -> str:
    """Get region for a US state"""
    state_upper = state_code.upper() if state_code else ""
    for region, states in US_REGIONS.items():
        if state_upper in states:
            return region
    return "unknown"

def determine_shipping_zone(
    ship_from_postal: str,
    ship_from_state: Optional[str],
    ship_from_country: str,
    ship_to_postal: str,
    ship_to_state: Optional[str],
    ship_to_country: str
) -> ShippingZone:
    """Determine shipping zone based on origin and destination"""
    
    # International shipping
    if ship_from_country.upper() != ship_to_country.upper():
        return ShippingZone.INTERNATIONAL
    
    # Same country - check state/region
    if ship_from_state and ship_to_state:
        # Same state = local
        if ship_from_state.upper() == ship_to_state.upper():
            # Check postal code prefix for truly local
            if ship_from_postal[:3] == ship_to_postal[:3]:
                return ShippingZone.LOCAL
            return ShippingZone.LOCAL
        
        # Same region = regional
        from_region = get_state_region(ship_from_state)
        to_region = get_state_region(ship_to_state)
        if from_region == to_region and from_region != "unknown":
            return ShippingZone.REGIONAL
    
    # Different regions or no state info = national
    return ShippingZone.NATIONAL

def calculate_total_weight(items: List[Dict], default_weight: float = 0.5) -> float:
    """Calculate total weight from cart items"""
    total = 0.0
    for item in items:
        weight = item.get("weight") or default_weight
        quantity = item.get("quantity", 1)
        total += weight * quantity
    return round(total, 2)

async def get_store_shipping_config(store_id: str) -> Optional[Dict]:
    """Get store's shipping configuration"""
    config = await db.shipping_configs.find_one({"store_id": store_id}, {"_id": 0})
    return config

async def calculate_store_shipping(
    store_id: str,
    shop_domain: str,
    items: List[Dict],
    subtotal: float,
    shipping_address: Address,
    shipping_method: ShippingMethod
) -> ShippingCalculation:
    """Calculate shipping for a single store - NEVER mix stores"""
    
    # Get store shipping config (or use defaults)
    config = await get_store_shipping_config(store_id)
    
    if config:
        ship_from_postal = config.get("ship_from_postal_code", "10001")
        ship_from_state = config.get("ship_from_state")
        ship_from_country = config.get("ship_from_country", "US")
        zone_rates = config.get("zone_rates", DEFAULT_ZONE_RATES)
        weight_surcharge = config.get("weight_surcharge_per_unit", 1.50)
        free_threshold = config.get("free_shipping_threshold", 0.0)
        flat_rate = config.get("flat_rate")
    else:
        # Default config for stores without custom shipping
        ship_from_postal = "10001"  # Default NYC
        ship_from_state = "NY"
        ship_from_country = "US"
        zone_rates = DEFAULT_ZONE_RATES
        weight_surcharge = 1.50
        free_threshold = 100.0  # Default $100 free shipping
        flat_rate = None
    
    # Determine shipping zone
    zone = determine_shipping_zone(
        ship_from_postal, ship_from_state, ship_from_country,
        shipping_address.postal_code, shipping_address.state, shipping_address.country_code
    )
    
    # Calculate total weight
    total_weight = calculate_total_weight(items)
    
    # Check for free shipping
    is_free = False
    free_reason = None
    
    if shipping_method == ShippingMethod.FREE:
        is_free = True
        free_reason = "Free shipping selected"
    elif free_threshold > 0 and subtotal >= free_threshold:
        is_free = True
        free_reason = f"Order over ${free_threshold:.2f}"
    
    # Calculate base cost
    if is_free:
        base_cost = 0.0
        method_to_use = ShippingMethod.FREE
    elif flat_rate is not None:
        base_cost = flat_rate
        method_to_use = shipping_method
    else:
        zone_key = zone.value
        method_key = shipping_method.value
        base_cost = zone_rates.get(zone_key, {}).get(method_key, 12.99)
        method_to_use = shipping_method
    
    # Calculate weight surcharge (only for non-free shipping)
    weight_surcharge_total = 0.0
    if not is_free and total_weight > 2.0:  # Surcharge for weight over 2kg
        extra_weight = total_weight - 2.0
        weight_surcharge_total = round(extra_weight * weight_surcharge, 2)
    
    # Total shipping cost
    total_shipping = round(base_cost + weight_surcharge_total, 2)
    
    # Generate shipping label
    if is_free:
        label = "Free Shipping"
    elif flat_rate is not None:
        label = "Flat Rate Shipping"
    else:
        method_labels = {
            "standard": "Standard Shipping",
            "express": "Express Shipping",
            "overnight": "Overnight Shipping"
        }
        label = method_labels.get(method_to_use.value, "Shipping")
    
    # Get estimated delivery
    zone_key = zone.value
    method_key = method_to_use.value if not is_free else "free"
    estimated_days = DELIVERY_ESTIMATES.get(zone_key, {}).get(method_key, "5-10 days")
    
    return ShippingCalculation(
        store_id=store_id,
        shop_domain=shop_domain,
        shipping_zone=zone,
        shipping_method=method_to_use,
        base_cost=base_cost,
        weight_surcharge=weight_surcharge_total,
        total_shipping_cost=total_shipping,
        shipping_label=label,
        estimated_days=estimated_days,
        is_free_shipping=is_free,
        free_shipping_reason=free_reason
    )

# ============== SHIPPING API ENDPOINTS ==============

@api_router.post("/shipping/config")
async def set_store_shipping_config(request: SetStoreShippingConfigRequest):
    """Set shipping configuration for a store"""
    config = StoreShippingConfig(
        store_id=request.store_id,
        shop_domain=request.shop_domain,
        ship_from_city=request.ship_from_city,
        ship_from_state=request.ship_from_state,
        ship_from_postal_code=request.ship_from_postal_code,
        ship_from_country=request.ship_from_country,
        ship_from_country_code=request.ship_from_country_code,
        zone_rates=request.zone_rates or DEFAULT_ZONE_RATES,
        weight_surcharge_per_unit=request.weight_surcharge_per_unit,
        weight_unit=request.weight_unit,
        free_shipping_threshold=request.free_shipping_threshold,
        flat_rate=request.flat_rate
    )
    
    config_dict = config.model_dump()
    
    await db.shipping_configs.update_one(
        {"store_id": request.store_id},
        {"$set": config_dict},
        upsert=True
    )
    
    logger.info(f"Updated shipping config for store {request.store_id}")
    
    return {"status": "updated", "store_id": request.store_id}

@api_router.get("/shipping/config/{store_id}")
async def get_shipping_config(store_id: str):
    """Get shipping configuration for a store"""
    config = await db.shipping_configs.find_one({"store_id": store_id}, {"_id": 0})
    if not config:
        # Return default config
        return {
            "store_id": store_id,
            "is_default": True,
            "ship_from_city": "New York",
            "ship_from_state": "NY",
            "ship_from_postal_code": "10001",
            "ship_from_country": "US",
            "zone_rates": DEFAULT_ZONE_RATES,
            "weight_surcharge_per_unit": 1.50,
            "free_shipping_threshold": 100.0
        }
    return config

@api_router.post("/shipping/calculate")
async def calculate_shipping(request: CalculateShippingRequest):
    """Calculate shipping for a SINGLE store's cart items
    HARD RULE: Shipping is calculated PER STORE, never globally"""
    
    # Get user's cart
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if request.store_id not in stores:
        raise HTTPException(status_code=404, detail="Store not found in cart")
    
    store_data = stores[request.store_id]
    items = store_data.get("items", [])
    
    if not items:
        raise HTTPException(status_code=400, detail="No items in store cart")
    
    # Calculate subtotal
    subtotal = sum(float(item["unit_price"]) * item["quantity"] for item in items)
    
    # Calculate shipping for this store only
    shipping = await calculate_store_shipping(
        store_id=request.store_id,
        shop_domain=store_data.get("shop_domain", ""),
        items=items,
        subtotal=subtotal,
        shipping_address=request.shipping_address,
        shipping_method=request.shipping_method
    )
    
    # Build response with totals
    total_weight = calculate_total_weight(items)
    total = round(subtotal + shipping.total_shipping_cost, 2)
    
    return {
        "store_id": request.store_id,
        "shop_domain": store_data.get("shop_domain", ""),
        "subtotal": f"{subtotal:.2f}",
        "shipping": {
            "cost": f"{shipping.total_shipping_cost:.2f}",
            "label": shipping.shipping_label,
            "zone": shipping.shipping_zone.value,
            "method": shipping.shipping_method.value,
            "base_cost": f"{shipping.base_cost:.2f}",
            "weight_surcharge": f"{shipping.weight_surcharge:.2f}",
            "estimated_days": shipping.estimated_days,
            "is_free": shipping.is_free_shipping,
            "free_reason": shipping.free_shipping_reason
        },
        "total_weight": total_weight,
        "total": f"{total:.2f}",
        "currency": store_data.get("currency", "USD"),
        "item_count": sum(item["quantity"] for item in items)
    }

@api_router.post("/shipping/calculate-all")
async def calculate_all_shipping(request: CalculateAllShippingRequest):
    """Calculate shipping for ALL stores in cart - each store calculated separately
    HARD RULE: Each store's shipping is independent, never combined"""
    
    # Get user's cart
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if not stores:
        raise HTTPException(status_code=400, detail="Cart is empty")
    
    # Calculate shipping for each store INDEPENDENTLY
    store_calculations = []
    grand_subtotal = 0.0
    grand_shipping = 0.0
    grand_total = 0.0
    total_items = 0
    
    for store_id, store_data in stores.items():
        items = store_data.get("items", [])
        if not items:
            continue
        
        # Calculate subtotal for this store
        subtotal = sum(float(item["unit_price"]) * item["quantity"] for item in items)
        item_count = sum(item["quantity"] for item in items)
        
        # Calculate shipping for this store ONLY
        shipping = await calculate_store_shipping(
            store_id=store_id,
            shop_domain=store_data.get("shop_domain", ""),
            items=items,
            subtotal=subtotal,
            shipping_address=request.shipping_address,
            shipping_method=request.shipping_method
        )
        
        total_weight = calculate_total_weight(items)
        store_total = round(subtotal + shipping.total_shipping_cost, 2)
        
        store_calculations.append({
            "store_id": store_id,
            "shop_domain": store_data.get("shop_domain", ""),
            "subtotal": f"{subtotal:.2f}",
            "shipping_cost": f"{shipping.total_shipping_cost:.2f}",
            "shipping_label": shipping.shipping_label,
            "shipping_zone": shipping.shipping_zone.value,
            "shipping_method": shipping.shipping_method.value,
            "estimated_days": shipping.estimated_days,
            "is_free_shipping": shipping.is_free_shipping,
            "free_shipping_reason": shipping.free_shipping_reason,
            "total_weight": total_weight,
            "total": f"{store_total:.2f}",
            "currency": store_data.get("currency", "USD"),
            "item_count": item_count
        })
        
        grand_subtotal += subtotal
        grand_shipping += shipping.total_shipping_cost
        grand_total += store_total
        total_items += item_count
    
    return {
        "stores": store_calculations,
        "summary": {
            "store_count": len(store_calculations),
            "total_items": total_items,
            "combined_subtotal": f"{grand_subtotal:.2f}",
            "combined_shipping": f"{grand_shipping:.2f}",
            "combined_total": f"{grand_total:.2f}",
            "currency": "USD"
        },
        "shipping_address": request.shipping_address.model_dump(),
        "shipping_method": request.shipping_method.value
    }

@api_router.post("/shipping/lock-to-snapshot")
async def lock_shipping_to_snapshot(request: LockShippingRequest):
    """Lock shipping calculation into snapshot - MUST be called before payment
    HARD RULE: Shipping cost becomes IMMUTABLE once locked"""
    
    # Get snapshot
    snapshot = await db.cart_snapshots.find_one({"id": request.snapshot_id}, {"_id": 0})
    if not snapshot:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    
    if snapshot.get("status") == SnapshotStatus.LOCKED:
        raise HTTPException(status_code=400, detail="Snapshot already locked - shipping cannot be modified")
    
    if snapshot.get("shipping_calculated"):
        raise HTTPException(status_code=400, detail="Shipping already calculated for this snapshot")
    
    # Calculate shipping for this snapshot's store
    items = snapshot.get("items", [])
    subtotal = float(snapshot.get("subtotal", "0"))
    
    shipping = await calculate_store_shipping(
        store_id=snapshot["store_id"],
        shop_domain=snapshot["shop_domain"],
        items=items,
        subtotal=subtotal,
        shipping_address=request.shipping_address,
        shipping_method=request.shipping_method
    )
    
    total_weight = calculate_total_weight(items)
    total = round(subtotal + shipping.total_shipping_cost, 2)
    
    # Lock shipping into snapshot (IMMUTABLE)
    await db.cart_snapshots.update_one(
        {"id": request.snapshot_id},
        {"$set": {
            "shipping_address": request.shipping_address.model_dump(),
            "shipping_cost": f"{shipping.total_shipping_cost:.2f}",
            "shipping_label": shipping.shipping_label,
            "shipping_zone": shipping.shipping_zone.value,
            "shipping_method": shipping.shipping_method.value,
            "total_weight": total_weight,
            "total": f"{total:.2f}",
            "shipping_calculated": True
        }}
    )
    
    logger.info(f"Locked shipping to snapshot {request.snapshot_id}: ${shipping.total_shipping_cost:.2f}")
    
    return {
        "snapshot_id": request.snapshot_id,
        "store_id": snapshot["store_id"],
        "shop_domain": snapshot["shop_domain"],
        "subtotal": snapshot["subtotal"],
        "shipping": {
            "cost": f"{shipping.total_shipping_cost:.2f}",
            "label": shipping.shipping_label,
            "zone": shipping.shipping_zone.value,
            "method": shipping.shipping_method.value,
            "estimated_days": shipping.estimated_days,
            "is_free": shipping.is_free_shipping
        },
        "total_weight": total_weight,
        "total": f"{total:.2f}",
        "shipping_locked": True
    }

@api_router.get("/shipping/methods")
async def get_shipping_methods():
    """Get available shipping methods"""
    return {
        "methods": [
            {"id": "standard", "label": "Standard Shipping", "description": "Economical ground shipping"},
            {"id": "express", "label": "Express Shipping", "description": "Faster delivery"},
            {"id": "overnight", "label": "Overnight Shipping", "description": "Next-day delivery"}
        ],
        "default": "standard"
    }

@api_router.get("/shipping/zones")
async def get_shipping_zones():
    """Get shipping zone definitions"""
    return {
        "zones": [
            {"id": "local", "label": "Local", "description": "Same city/metro area"},
            {"id": "regional", "label": "Regional", "description": "Same state or region"},
            {"id": "national", "label": "National", "description": "Same country"},
            {"id": "international", "label": "International", "description": "Different country"}
        ],
        "default_rates": DEFAULT_ZONE_RATES
    }

# ============== CHECKOUT API ENDPOINTS ==============

@api_router.get("/checkout/config")
async def get_checkout_config():
    """Get Stripe publishable key and checkout configuration"""
    return {
        "stripe_publishable_key": STRIPE_PUBLISHABLE_KEY,
        "supported_wallets": ["apple_pay", "google_pay"],
        "currency": "USD",
        "country": "US"
    }

@api_router.post("/checkout/create")
async def create_checkout_session(request: CreateCheckoutRequest):
    """Create checkout session - locks all store snapshots and creates PaymentIntent
    HARD RULE: Shipping and cart MUST NOT change after this point"""
    
    # Get user's cart
    cart = await db.carts.find_one({"user_id": request.user_id}, {"_id": 0})
    if not cart:
        raise HTTPException(status_code=404, detail="Cart not found")
    
    stores = cart.get("stores", {})
    if not stores:
        raise HTTPException(status_code=400, detail="Cart is empty")
    
    # Create snapshots for each store and lock shipping
    snapshot_ids = []
    store_ids = []
    combined_subtotal = 0.0
    combined_shipping = 0.0
    store_details = []
    
    for store_id, store_data in stores.items():
        items = store_data.get("items", [])
        if not items:
            continue
        
        # Calculate subtotal
        subtotal = sum(float(item["unit_price"]) * item["quantity"] for item in items)
        item_count = sum(item["quantity"] for item in items)
        
        # Calculate shipping for this store
        shipping = await calculate_store_shipping(
            store_id=store_id,
            shop_domain=store_data.get("shop_domain", ""),
            items=items,
            subtotal=subtotal,
            shipping_address=request.shipping_address,
            shipping_method=request.shipping_method
        )
        
        total_weight = calculate_total_weight(items)
        store_total = round(subtotal + shipping.total_shipping_cost, 2)
        
        # Create immutable snapshot with shipping locked
        from datetime import timedelta
        snapshot = CartSnapshot(
            user_id=request.user_id,
            cart_id=cart.get("id", "unknown"),
            store_id=store_id,
            shop_domain=store_data.get("shop_domain", ""),
            items=items.copy(),
            item_count=item_count,
            subtotal=f"{subtotal:.2f}",
            currency=store_data.get("currency", "USD"),
            shipping_address=request.shipping_address.model_dump(),
            shipping_cost=f"{shipping.total_shipping_cost:.2f}",
            shipping_label=shipping.shipping_label,
            shipping_zone=shipping.shipping_zone.value,
            shipping_method=shipping.shipping_method.value,
            total_weight=total_weight,
            total=f"{store_total:.2f}",
            shipping_calculated=True,
            status=SnapshotStatus.LOCKED,  # Locked immediately for checkout
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1)  # 1h for checkout
        )
        
        snapshot_dict = snapshot.model_dump()
        snapshot_dict["created_at"] = snapshot_dict["created_at"].isoformat()
        snapshot_dict["expires_at"] = snapshot_dict["expires_at"].isoformat()
        
        await db.cart_snapshots.insert_one(snapshot_dict)
        
        snapshot_ids.append(snapshot.id)
        store_ids.append(store_id)
        combined_subtotal += subtotal
        combined_shipping += shipping.total_shipping_cost
        
        store_details.append({
            "store_id": store_id,
            "shop_domain": store_data.get("shop_domain", ""),
            "snapshot_id": snapshot.id,
            "subtotal": f"{subtotal:.2f}",
            "shipping_cost": f"{shipping.total_shipping_cost:.2f}",
            "shipping_label": shipping.shipping_label,
            "total": f"{store_total:.2f}",
            "item_count": item_count
        })
    
    if not snapshot_ids:
        raise HTTPException(status_code=400, detail="No valid items in cart")
    
    combined_total = round(combined_subtotal + combined_shipping, 2)
    
    # Create PaymentIntent - with mock fallback for demo
    checkout_session_id = secrets.token_hex(16)
    payment_intent_id = f"pi_{secrets.token_hex(12)}"
    client_secret = f"{payment_intent_id}_secret_{secrets.token_hex(12)}"
    
    # Try real Stripe, fallback to mock for demo
    is_mock = False
    try:
        # Amount must be in cents for Stripe
        amount_cents = int(combined_total * 100)
        
        payment_intent = stripe.PaymentIntent.create(
            amount=amount_cents,
            currency="usd",
            payment_method_types=["card"],  # card includes Apple Pay/Google Pay via Payment Request
            metadata={
                "checkout_session_id": checkout_session_id,
                "user_id": request.user_id,
                "store_count": str(len(store_ids)),
                "snapshot_ids": ",".join(snapshot_ids)
            }
        )
        
        payment_intent_id = payment_intent.id
        client_secret = payment_intent.client_secret
        
    except stripe.error.StripeError as e:
        logger.warning(f"Stripe error (using mock mode): {e}")
        is_mock = True
    
    # Create checkout session
    checkout_session = CheckoutSession(
        id=checkout_session_id,
        user_id=request.user_id,
        snapshot_ids=snapshot_ids,
        store_ids=store_ids,
        shipping_address=request.shipping_address.model_dump(),
        combined_subtotal=f"{combined_subtotal:.2f}",
        combined_shipping=f"{combined_shipping:.2f}",
        combined_total=f"{combined_total:.2f}",
        currency="USD",
        stripe_payment_intent_id=payment_intent_id,
        stripe_client_secret=client_secret,
        status=CheckoutStatus.PENDING,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
    )
    
    checkout_dict = checkout_session.model_dump()
    checkout_dict["created_at"] = checkout_dict["created_at"].isoformat()
    checkout_dict["expires_at"] = checkout_dict["expires_at"].isoformat() if checkout_dict["expires_at"] else None
    checkout_dict["is_mock"] = is_mock
    
    await db.checkout_sessions.insert_one(checkout_dict)
    
    # Create payment transaction record (PENDING)
    transaction = PaymentTransaction(
        checkout_session_id=checkout_session_id,
        user_id=request.user_id,
        stripe_payment_intent_id=payment_intent_id,
        amount=combined_total,
        currency="USD",
        status="pending",
        payment_status="pending",
        metadata={
            "store_count": len(store_ids),
            "snapshot_ids": snapshot_ids,
            "is_mock": is_mock
        }
    )
    
    transaction_dict = transaction.model_dump()
    transaction_dict["created_at"] = transaction_dict["created_at"].isoformat()
    transaction_dict["updated_at"] = transaction_dict["updated_at"].isoformat()
    
    await db.payment_transactions.insert_one(transaction_dict)
    
    logger.info(f"Created checkout session {checkout_session_id} with {len(store_ids)} stores, total ${combined_total:.2f}, mock={is_mock}")
    
    return {
        "checkout_session_id": checkout_session_id,
        "stripe_client_secret": client_secret,
        "is_mock": is_mock,
        "stores": store_details,
        "summary": {
            "combined_subtotal": f"{combined_subtotal:.2f}",
            "combined_shipping": f"{combined_shipping:.2f}",
            "combined_total": f"{combined_total:.2f}",
            "currency": "USD",
            "store_count": len(store_ids),
            "total_items": sum(s["item_count"] for s in store_details)
        },
        "shipping_address": request.shipping_address.model_dump()
    }

@api_router.get("/checkout/{checkout_session_id}")
async def get_checkout_session(checkout_session_id: str):
    """Get checkout session details"""
    session = await db.checkout_sessions.find_one({"id": checkout_session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    
    # Get store details from snapshots
    snapshots = await db.cart_snapshots.find(
        {"id": {"$in": session.get("snapshot_ids", [])}},
        {"_id": 0}
    ).to_list(100)
    
    return {
        "checkout_session": session,
        "snapshots": snapshots
    }

@api_router.post("/checkout/{checkout_session_id}/confirm")
async def confirm_payment(checkout_session_id: str, payment_method: Optional[str] = None):
    """Confirm payment was successful - called after Stripe payment completes
    HARD RULE: Payment MUST be confirmed before any order processing"""
    
    # Get checkout session
    session = await db.checkout_sessions.find_one({"id": checkout_session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    
    if session.get("status") == CheckoutStatus.COMPLETED:
        return {"status": "already_completed", "checkout_session_id": checkout_session_id}
    
    is_mock = session.get("is_mock", False)
    detected_method = payment_method or "card"
    
    # Verify payment with Stripe (skip for mock mode)
    if not is_mock:
        try:
            payment_intent = stripe.PaymentIntent.retrieve(session["stripe_payment_intent_id"])
            
            if payment_intent.status != "succeeded":
                # Update status to failed
                await db.checkout_sessions.update_one(
                    {"id": checkout_session_id},
                    {"$set": {"status": CheckoutStatus.FAILED}}
                )
                await db.payment_transactions.update_one(
                    {"checkout_session_id": checkout_session_id},
                    {"$set": {
                        "status": "failed",
                        "payment_status": payment_intent.status,
                        "updated_at": datetime.now(timezone.utc).isoformat()
                    }}
                )
                raise HTTPException(status_code=400, detail=f"Payment not confirmed: {payment_intent.status}")
            
            # Detect payment method (Apple Pay / Google Pay / Card)
            if payment_intent.payment_method:
                try:
                    pm = stripe.PaymentMethod.retrieve(payment_intent.payment_method)
                    if pm.type == "card" and pm.card:
                        wallet = pm.card.get("wallet")
                        if wallet:
                            wallet_type = wallet.get("type", "")
                            if "apple" in wallet_type.lower():
                                detected_method = "apple_pay"
                            elif "google" in wallet_type.lower():
                                detected_method = "google_pay"
                except:
                    pass
                
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error confirming payment: {e}")
            raise HTTPException(status_code=500, detail="Failed to verify payment")
    else:
        logger.info(f"Mock payment confirmation for session {checkout_session_id}")
    
    # Payment is confirmed! Update everything
    now = datetime.now(timezone.utc)
    await db.checkout_sessions.update_one(
        {"id": checkout_session_id},
        {"$set": {
            "status": CheckoutStatus.COMPLETED,
            "payment_confirmed": True,
            "payment_confirmed_at": now.isoformat(),
            "payment_method": payment_method or detected_method
        }}
    )
    
    # Update payment transaction
    await db.payment_transactions.update_one(
        {"checkout_session_id": checkout_session_id},
        {"$set": {
            "status": "completed",
            "payment_status": "paid",
            "payment_method": payment_method or detected_method,
            "updated_at": now.isoformat()
        }}
    )
    
    # Lock all snapshots as COMPLETED
    await db.cart_snapshots.update_many(
        {"id": {"$in": session.get("snapshot_ids", [])}},
        {"$set": {"status": SnapshotStatus.LOCKED}}
    )
    
    # Clear user's cart after successful payment
    await db.carts.update_one(
        {"user_id": session["user_id"]},
        {"$set": {"stores": {}, "updated_at": now.isoformat()}}
    )
    
    logger.info(f"Payment confirmed for checkout {checkout_session_id}, method: {detected_method}")
    
    return {
        "status": "completed",
        "checkout_session_id": checkout_session_id,
        "payment_id": session["stripe_payment_intent_id"],
        "payment_method": payment_method or detected_method,
        "amount": session["combined_total"],
        "currency": session["currency"],
        "confirmed_at": now.isoformat()
    }

@api_router.get("/checkout/{checkout_session_id}/status")
async def get_checkout_status(checkout_session_id: str):
    """Poll checkout status - used for payment confirmation"""
    session = await db.checkout_sessions.find_one({"id": checkout_session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    
    # Check Stripe payment status
    payment_status = "pending"
    try:
        payment_intent = stripe.PaymentIntent.retrieve(session["stripe_payment_intent_id"])
        payment_status = payment_intent.status
    except:
        pass
    
    return {
        "checkout_session_id": checkout_session_id,
        "status": session.get("status"),
        "payment_status": payment_status,
        "payment_confirmed": session.get("payment_confirmed", False),
        "amount": session.get("combined_total"),
        "currency": session.get("currency", "USD")
    }

@api_router.post("/checkout/{checkout_session_id}/cancel")
async def cancel_checkout(checkout_session_id: str):
    """Cancel checkout session"""
    session = await db.checkout_sessions.find_one({"id": checkout_session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    
    if session.get("payment_confirmed"):
        raise HTTPException(status_code=400, detail="Cannot cancel - payment already confirmed")
    
    # Cancel Stripe PaymentIntent
    try:
        stripe.PaymentIntent.cancel(session["stripe_payment_intent_id"])
    except:
        pass
    
    # Update checkout session
    await db.checkout_sessions.update_one(
        {"id": checkout_session_id},
        {"$set": {"status": CheckoutStatus.CANCELLED}}
    )
    
    # Expire snapshots
    await db.cart_snapshots.update_many(
        {"id": {"$in": session.get("snapshot_ids", [])}},
        {"$set": {"status": SnapshotStatus.EXPIRED}}
    )
    
    # Update transaction
    await db.payment_transactions.update_one(
        {"checkout_session_id": checkout_session_id},
        {"$set": {
            "status": "cancelled",
            "payment_status": "cancelled",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {"status": "cancelled", "checkout_session_id": checkout_session_id}

@api_router.get("/payments/history")
async def get_payment_history(user_id: str = Query(...), limit: int = Query(20)):
    """Get user's payment history"""
    transactions = await db.payment_transactions.find(
        {"user_id": user_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {"transactions": transactions}

# ============== SHOPIFY ORDER CREATION ENGINE ==============

def generate_idempotency_key(payment_id: str, store_id: str) -> str:
    """Generate idempotency key: payment_id + store_id
    HARD RULE: This ensures exactly ONE order per store per payment"""
    return hashlib.sha256(f"{payment_id}:{store_id}".encode()).hexdigest()[:32]

async def log_order_action(
    payment_id: str,
    store_id: str,
    thumb_order_id: str,
    idempotency_key: str,
    action: str,
    shopify_order_id: Optional[str] = None,
    error_message: Optional[str] = None,
    error_details: Optional[Dict] = None
):
    """Log all order creation actions for debugging"""
    log = OrderCreationLog(
        payment_id=payment_id,
        store_id=store_id,
        thumb_order_id=thumb_order_id,
        idempotency_key=idempotency_key,
        action=action,
        shopify_order_id=shopify_order_id,
        error_message=error_message,
        error_details=error_details
    )
    log_dict = log.model_dump()
    log_dict["created_at"] = log_dict["created_at"].isoformat()
    await db.order_creation_logs.insert_one(log_dict)
    
    if error_message:
        logger.error(f"Order action [{action}] failed - payment_id={payment_id}, store_id={store_id}: {error_message}")
    else:
        logger.info(f"Order action [{action}] - payment_id={payment_id}, store_id={store_id}, shopify_order_id={shopify_order_id}")

async def create_shopify_order(
    shop_domain: str,
    access_token: str,
    line_items: List[Dict],
    shipping_address: Dict,
    shipping_cost: float,
    shipping_label: str,
    customer: CustomerInfo,
    payment_id: str,
    thumb_order_id: str,
    order_total: float
) -> Dict:
    """Create a single Shopify order via Admin API
    HARD RULE: This creates an order for exactly ONE store"""
    
    # Build Shopify order payload
    shopify_line_items = []
    for item in line_items:
        shopify_line_items.append({
            "variant_id": int(item.get("shopify_variant_id", 0)),
            "quantity": item.get("quantity", 1),
            "price": item.get("unit_price", "0.00"),
            "title": item.get("product_title", "Product"),
            "name": item.get("variant_title") or item.get("product_title", "Product")
        })
    
    # Build shipping address for Shopify
    shopify_shipping = {
        "first_name": customer.first_name or "Customer",
        "last_name": customer.last_name or "",
        "address1": shipping_address.get("street") or "Address",
        "city": shipping_address.get("city", "City"),
        "province": shipping_address.get("state", ""),
        "country": shipping_address.get("country", "US"),
        "zip": shipping_address.get("postal_code", "00000"),
        "phone": customer.phone or ""
    }
    
    # Shopify order payload
    order_payload = {
        "order": {
            "line_items": shopify_line_items,
            "customer": {
                "email": customer.email,
                "first_name": customer.first_name or "",
                "last_name": customer.last_name or ""
            },
            "email": customer.email,  # Required for order notifications
            "phone": customer.phone or "",
            "shipping_address": shopify_shipping,
            "billing_address": shopify_shipping,
            "shipping_lines": [{
                "title": shipping_label,
                "price": f"{shipping_cost:.2f}",
                "code": "thumb_shipping"
            }],
            "financial_status": "paid",  # Mark as paid via external payment
            "fulfillment_status": None,  # Unfulfilled
            "tags": f"source:thumb, payment_id:{payment_id}, thumb_order_id:{thumb_order_id}",
            "note": f"Order placed via Thumb Marketplace. Payment ID: {payment_id}",
            "send_receipt": True,  # Trigger Shopify order notification
            "send_fulfillment_receipt": True,  # Trigger shipping notifications
            "transactions": [{
                "kind": "sale",
                "status": "success",
                "amount": f"{order_total:.2f}",
                "gateway": "Thumb Marketplace (Apple Pay / Google Pay)"
            }]
        }
    }
    
    # Call Shopify Admin API
    api_url = f"https://{shop_domain}/admin/api/{SHOPIFY_API_VERSION}/orders.json"
    headers = {
        "X-Shopify-Access-Token": access_token,
        "Content-Type": "application/json"
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(api_url, headers=headers, json=order_payload)
        
        if response.status_code == 201:
            order_data = response.json().get("order", {})
            return {
                "success": True,
                "shopify_order_id": str(order_data.get("id", "")),
                "shopify_order_number": str(order_data.get("order_number", "")),
                "shopify_order_name": order_data.get("name", ""),
                "shopify_created_at": order_data.get("created_at")
            }
        else:
            error_body = response.text
            try:
                error_json = response.json()
                error_body = json.dumps(error_json)
            except:
                pass
            return {
                "success": False,
                "error": f"Shopify API error ({response.status_code}): {error_body}"
            }

async def create_order_for_store(
    payment_id: str,
    checkout_session_id: str,
    snapshot: Dict,
    customer: CustomerInfo
) -> Dict:
    """Create Thumb order and corresponding Shopify order for ONE store
    HARD RULE: This is idempotent per payment_id + store_id"""
    
    store_id = snapshot["store_id"]
    shop_domain = snapshot["shop_domain"]
    idempotency_key = generate_idempotency_key(payment_id, store_id)
    
    # Check for existing order (idempotency)
    existing_order = await db.thumb_orders.find_one(
        {"idempotency_key": idempotency_key},
        {"_id": 0}
    )
    
    if existing_order:
        if existing_order.get("status") == OrderStatus.CREATED:
            logger.info(f"Order already exists for payment_id={payment_id}, store_id={store_id}")
            return {
                "success": True,
                "thumb_order_id": existing_order["id"],
                "shopify_order_id": existing_order.get("shopify_order_id"),
                "already_existed": True
            }
        elif existing_order.get("status") == OrderStatus.FAILED:
            # Allow retry for failed orders
            logger.info(f"Retrying failed order for payment_id={payment_id}, store_id={store_id}")
    
    # Get shop credentials
    shop_doc = await db.shops.find_one({"shop_domain": shop_domain}, {"_id": 0})
    if not shop_doc:
        error_msg = f"Shop not found: {shop_domain}"
        await log_order_action(payment_id, store_id, "", idempotency_key, "failure", error_message=error_msg)
        return {"success": False, "error": error_msg}
    
    access_token = shop_doc.get("access_token")
    if not access_token:
        error_msg = f"No access token for shop: {shop_domain}"
        await log_order_action(payment_id, store_id, "", idempotency_key, "failure", error_message=error_msg)
        return {"success": False, "error": error_msg}
    
    # Extract data from snapshot
    line_items = snapshot.get("items", [])
    shipping_address = snapshot.get("shipping_address", {})
    shipping_cost = float(snapshot.get("shipping_cost", "0"))
    shipping_label = snapshot.get("shipping_label", "Standard Shipping")
    order_subtotal = snapshot.get("subtotal", "0.00")
    order_total = float(snapshot.get("total", "0"))
    
    # Create ThumbOrder record
    thumb_order = ThumbOrder(
        payment_id=payment_id,
        checkout_session_id=checkout_session_id,
        store_id=store_id,
        shop_domain=shop_domain,
        order_subtotal=order_subtotal,
        shipping_amount=f"{shipping_cost:.2f}",
        order_total=f"{order_total:.2f}",
        currency=snapshot.get("currency", "USD"),
        line_items=line_items,
        item_count=snapshot.get("item_count", len(line_items)),
        customer_email=customer.email,
        customer_name=f"{customer.first_name or ''} {customer.last_name or ''}".strip() or None,
        customer_phone=customer.phone,
        shipping_address=shipping_address,
        shipping_method=snapshot.get("shipping_method"),
        shipping_label=shipping_label,
        idempotency_key=idempotency_key,
        status=OrderStatus.PENDING
    )
    
    thumb_order_id = thumb_order.id
    
    # Log order creation attempt
    await log_order_action(payment_id, store_id, thumb_order_id, idempotency_key, "create")
    
    # Try to create Shopify order
    try:
        shopify_result = await create_shopify_order(
            shop_domain=shop_domain,
            access_token=access_token,
            line_items=line_items,
            shipping_address=shipping_address,
            shipping_cost=shipping_cost,
            shipping_label=shipping_label,
            customer=customer,
            payment_id=payment_id,
            thumb_order_id=thumb_order_id,
            order_total=order_total
        )
        
        if shopify_result.get("success"):
            # Update order with Shopify details
            thumb_order.shopify_order_id = shopify_result["shopify_order_id"]
            thumb_order.shopify_order_number = shopify_result.get("shopify_order_number")
            thumb_order.shopify_order_name = shopify_result.get("shopify_order_name")
            thumb_order.status = OrderStatus.CREATED
            thumb_order.shopify_created_at = datetime.now(timezone.utc)
            
            await log_order_action(
                payment_id, store_id, thumb_order_id, idempotency_key, "success",
                shopify_order_id=thumb_order.shopify_order_id
            )
        else:
            # Mark as failed
            thumb_order.status = OrderStatus.FAILED
            thumb_order.error_message = shopify_result.get("error", "Unknown error")
            thumb_order.error_count = 1
            thumb_order.last_error_at = datetime.now(timezone.utc)
            
            await log_order_action(
                payment_id, store_id, thumb_order_id, idempotency_key, "failure",
                error_message=thumb_order.error_message
            )
            
    except Exception as e:
        thumb_order.status = OrderStatus.FAILED
        thumb_order.error_message = str(e)
        thumb_order.error_count = 1
        thumb_order.last_error_at = datetime.now(timezone.utc)
        
        await log_order_action(
            payment_id, store_id, thumb_order_id, idempotency_key, "failure",
            error_message=str(e),
            error_details={"exception_type": type(e).__name__}
        )
    
    # Save or update ThumbOrder
    thumb_order_dict = thumb_order.model_dump()
    thumb_order_dict["created_at"] = thumb_order_dict["created_at"].isoformat()
    thumb_order_dict["updated_at"] = thumb_order_dict["updated_at"].isoformat()
    if thumb_order_dict.get("last_error_at"):
        thumb_order_dict["last_error_at"] = thumb_order_dict["last_error_at"].isoformat()
    if thumb_order_dict.get("shopify_created_at"):
        thumb_order_dict["shopify_created_at"] = thumb_order_dict["shopify_created_at"].isoformat()
    
    if existing_order:
        await db.thumb_orders.update_one(
            {"idempotency_key": idempotency_key},
            {"$set": thumb_order_dict}
        )
    else:
        await db.thumb_orders.insert_one(thumb_order_dict)
    
    return {
        "success": thumb_order.status == OrderStatus.CREATED,
        "thumb_order_id": thumb_order_id,
        "shopify_order_id": thumb_order.shopify_order_id,
        "shopify_order_name": thumb_order.shopify_order_name,
        "store_id": store_id,
        "shop_domain": shop_domain,
        "error": thumb_order.error_message if thumb_order.status == OrderStatus.FAILED else None
    }

# ============== ORDER API ENDPOINTS ==============

@api_router.post("/orders/create")
async def create_orders_from_payment(request: CreateOrdersRequest):
    """Fan out Shopify orders from a confirmed payment
    HARD RULE: ONE payment_id maps to MANY Shopify orders (one per store)
    HARD RULE: Failure in one store does NOT affect others"""
    
    # Get payment transaction
    transaction = await db.payment_transactions.find_one(
        {"stripe_payment_intent_id": request.payment_id},
        {"_id": 0}
    )
    
    if not transaction:
        raise HTTPException(status_code=404, detail="Payment not found")
    
    if transaction.get("payment_status") != "paid":
        raise HTTPException(status_code=400, detail="Payment not confirmed")
    
    # Get checkout session
    checkout_session_id = transaction.get("checkout_session_id")
    session = await db.checkout_sessions.find_one(
        {"id": checkout_session_id},
        {"_id": 0}
    )
    
    if not session:
        raise HTTPException(status_code=404, detail="Checkout session not found")
    
    # Get all snapshots for this checkout
    snapshot_ids = session.get("snapshot_ids", [])
    snapshots = await db.cart_snapshots.find(
        {"id": {"$in": snapshot_ids}},
        {"_id": 0}
    ).to_list(100)
    
    if not snapshots:
        raise HTTPException(status_code=400, detail="No order snapshots found")
    
    # Create orders for each store INDEPENDENTLY
    # HARD RULE: Failure in one store does NOT affect others
    results = []
    successful_orders = 0
    failed_orders = 0
    
    for snapshot in snapshots:
        result = await create_order_for_store(
            payment_id=request.payment_id,
            checkout_session_id=checkout_session_id,
            snapshot=snapshot,
            customer=request.customer
        )
        
        results.append(result)
        
        if result.get("success"):
            successful_orders += 1
        else:
            failed_orders += 1
    
    logger.info(f"Order fan-out complete for payment_id={request.payment_id}: {successful_orders} success, {failed_orders} failed")
    
    return {
        "payment_id": request.payment_id,
        "total_stores": len(snapshots),
        "successful_orders": successful_orders,
        "failed_orders": failed_orders,
        "orders": results
    }

@api_router.post("/orders/retry")
async def retry_failed_order(request: RetryOrderRequest):
    """Retry a failed order creation
    HARD RULE: Uses same idempotency key, so safe to retry"""
    
    # Get existing order
    existing_order = await db.thumb_orders.find_one(
        {"id": request.thumb_order_id},
        {"_id": 0}
    )
    
    if not existing_order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if existing_order.get("status") == OrderStatus.CREATED:
        return {"status": "already_created", "shopify_order_id": existing_order.get("shopify_order_id")}
    
    # Get payment transaction
    transaction = await db.payment_transactions.find_one(
        {"stripe_payment_intent_id": existing_order["payment_id"]},
        {"_id": 0}
    )
    
    if not transaction:
        raise HTTPException(status_code=400, detail="Payment transaction not found")
    
    # Get snapshot
    checkout_session_id = existing_order["checkout_session_id"]
    session = await db.checkout_sessions.find_one({"id": checkout_session_id}, {"_id": 0})
    if not session:
        raise HTTPException(status_code=400, detail="Checkout session not found")
    
    # Find matching snapshot
    snapshot_ids = session.get("snapshot_ids", [])
    snapshot = await db.cart_snapshots.find_one(
        {"id": {"$in": snapshot_ids}, "store_id": existing_order["store_id"]},
        {"_id": 0}
    )
    
    if not snapshot:
        raise HTTPException(status_code=400, detail="Order snapshot not found")
    
    # Retry order creation
    customer = CustomerInfo(
        email=existing_order["customer_email"],
        first_name=existing_order.get("customer_name", "").split()[0] if existing_order.get("customer_name") else None,
        last_name=" ".join(existing_order.get("customer_name", "").split()[1:]) if existing_order.get("customer_name") else None,
        phone=existing_order.get("customer_phone")
    )
    
    result = await create_order_for_store(
        payment_id=existing_order["payment_id"],
        checkout_session_id=checkout_session_id,
        snapshot=snapshot,
        customer=customer
    )
    
    return result

@api_router.get("/orders/by-payment/{payment_id}")
async def get_orders_by_payment(payment_id: str):
    """Get all Thumb orders for a payment
    HARD RULE: ONE payment maps to MANY orders"""
    
    orders = await db.thumb_orders.find(
        {"payment_id": payment_id},
        {"_id": 0}
    ).to_list(100)
    
    return {
        "payment_id": payment_id,
        "order_count": len(orders),
        "orders": orders
    }

@api_router.get("/orders/by-store/{store_id}")
async def get_orders_by_store(store_id: str, limit: int = Query(50)):
    """Get orders for a specific store"""
    
    orders = await db.thumb_orders.find(
        {"store_id": store_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {
        "store_id": store_id,
        "order_count": len(orders),
        "orders": orders
    }

@api_router.get("/orders/logs/{payment_id}")
async def get_order_creation_logs(payment_id: str):
    """Get order creation logs for debugging"""
    
    logs = await db.order_creation_logs.find(
        {"payment_id": payment_id},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    return {"payment_id": payment_id, "logs": logs}

@api_router.get("/orders/failed")
async def get_failed_orders(limit: int = Query(50)):
    """Get all failed orders for admin review"""
    
    orders = await db.thumb_orders.find(
        {"status": OrderStatus.FAILED},
        {"_id": 0}
    ).to_list(limit)
    
    return {
        "failed_count": len(orders),
        "orders": orders
    }

@api_router.get("/orders/{thumb_order_id}")
async def get_order(thumb_order_id: str):
    """Get a single Thumb order"""
    
    order = await db.thumb_orders.find_one(
        {"id": thumb_order_id},
        {"_id": 0}
    )
    
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return order

@api_router.put("/orders/{thumb_order_id}/fulfillment")
async def update_fulfillment_status(
    thumb_order_id: str,
    fulfillment_status: FulfillmentStatus = Query(...)
):
    """Update fulfillment status of an order"""
    
    result = await db.thumb_orders.update_one(
        {"id": thumb_order_id},
        {"$set": {
            "fulfillment_status": fulfillment_status,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return {"status": "updated", "fulfillment_status": fulfillment_status}

@api_router.get("/orders/shop/{shop_id}")
async def get_shop_orders(
    shop_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[str] = None
):
    """Get orders for a specific shop (seller view)
    HARD RULE: A seller must NEVER see another store's orders.
    This endpoint enforces store isolation by shop_id.
    """
    # Verify the shop exists and belongs to user (in production would check auth)
    shop = await db.shops.find_one({"id": shop_id}, {"_id": 0})
    if not shop:
        raise HTTPException(status_code=404, detail="Shop not found")
    
    # Build query - always filter by store_id
    query = {"store_id": shop_id}
    if status:
        query["status"] = status
    
    # Get total count
    total = await db.thumb_orders.count_documents(query)
    
    # Paginate
    skip = (page - 1) * limit
    orders = await db.thumb_orders.find(
        query,
        {"_id": 0}
    ).sort("created_at", -1).skip(skip).limit(limit).to_list(limit)
    
    return {
        "shop_id": shop_id,
        "shop_domain": shop.get("shop_domain"),
        "orders": orders,
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit if total > 0 else 1
    }

@api_router.get("/refunds/shop/{shop_id}")
async def get_shop_refunds(
    shop_id: str,
    limit: int = Query(50, ge=1, le=100)
):
    """Get refund records for a specific shop"""
    refunds = await db.refund_records.find(
        {"store_id": shop_id},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return {
        "shop_id": shop_id,
        "refund_count": len(refunds),
        "refunds": refunds
    }

@api_router.get("/refunds/{refund_id}")
async def get_refund(refund_id: str):
    """Get a single refund record"""
    refund = await db.refund_records.find_one(
        {"id": refund_id},
        {"_id": 0}
    )
    
    if not refund:
        raise HTTPException(status_code=404, detail="Refund not found")
    
    return refund

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
