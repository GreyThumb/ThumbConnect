# Thumb Shopify Integration - PRD

## Original Problem Statement
Build a production-ready "Connect Shopify" integration for Thumb. Create a Shopify app (OAuth) so sellers can connect their store, install/approve access, and we securely store the shop domain + access token server-side. Use Shopify Admin API (GraphQL preferred) to import the seller's catalog: products, variants, images, pricing, inventory levels, collections, tags, product type, vendor/brand, options (size/color), and any shipping-related fields that exist in Shopify; for reviews/ratings, support ingestion via metafields and a plug-in adapter for common review apps.

## Architecture Clarification (CRITICAL)

**This Emergent app is a MERCHANT INTEGRATION CONSOLE ONLY.**

### What This App Does:
- Shopify OAuth connection for merchants
- Product/inventory sync from Shopify
- Read-only order visibility (orders placed through Thumb)
- Sync status, activity logs, error monitoring
- Click-through links to Shopify admin for fulfillment/refunds

### What This App Does NOT Do:
- No consumer shopping UI
- No cart page (backend-only headless module)
- No checkout page
- No user-facing product browsing
- No purchasing flows

### AliExpress-Style Architecture:
- Merchants already have Shopify as their admin
- Thumb syncs product data and pushes orders INTO Shopify
- Merchants fulfill orders entirely inside Shopify
- The Thumb CONSUMER app (browsing, cart, checkout, Apple Pay/Google Pay) is a SEPARATE frontend

## User Personas
1. **E-commerce Sellers** - Shopify store owners who want to sync their product catalog with Thumb
2. **Platform Administrators** - Manage connected stores and monitor sync health

## Core Requirements (Static)
- Shopify OAuth 2.0 integration for secure store connection
- Bulk product import with pagination and rate limiting
- Webhook-based real-time sync (products/create, products/update, products/delete, inventory_levels/update, collections/update)
- HMAC signature verification for webhooks
- Idempotency and deduplication for webhook processing
- Review app adapters (Judge.me, Yotpo, Loox)
- Seller dashboard with connection status, sync progress, error logs

## User Choices
- Database: MongoDB (default)
- Queue: In-memory queue solution
- UI: Clean minimal dashboard, professional, fast and easy to use

## Architecture
- **Backend**: FastAPI (Python) with MongoDB
- **Frontend**: React with Shadcn/UI components (Merchant Console ONLY)
- **Queue**: In-memory job queue for background imports
- **API**: RESTful endpoints with /api prefix
- **Cart/Checkout**: HEADLESS BACKEND ONLY (no UI in this app)

## What's Been Implemented (2026-01-24)

### Backend API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/shopify/connect | POST | Start OAuth flow |
| /api/shopify/callback | GET | Handle OAuth callback |
| /api/shopify/import | POST | Trigger bulk import |
| /api/shopify/webhook | POST | Receive webhooks |
| /api/shopify/status | GET | Connection status & stats |
| /api/shopify/products | GET | List products (paginated) |
| /api/shopify/collections | GET | List collections |
| /api/shopify/jobs | GET | List sync jobs |
| /api/shopify/logs | GET | Error logs |
| /api/shopify/activity | GET | Recent webhook events |
| /api/shopify/disconnect | POST | Disconnect store |
| /api/shopify/collections/{id}/toggle-sync | POST | Toggle collection sync |

### Data Models
- **Shop**: Connection details, tokens, sync state
- **Product**: Full product data with variants, images, options
- **ProductVariant**: SKU, price, inventory, options
- **ProductImage**: Image URLs and metadata
- **Collection**: Collection metadata with sync toggle
- **SyncJob**: Import job tracking
- **ErrorLog**: Error details for debugging
- **WebhookEvent**: Webhook deduplication records

### Features
- ✅ Shopify OAuth flow (connect/callback)
- ✅ GraphQL-based product/collection fetching
- ✅ Paginated bulk import with rate limiting
- ✅ Webhook HMAC verification
- ✅ Idempotency via payload hashing
- ✅ Review adapters for Judge.me, Yotpo, Loox
- ✅ Product schema mapping layer
- ✅ Background job queue
- ✅ Error logging
- ✅ Dashboard UI with tabs (Products, Collections, Activity, Logs)
- ✅ Product search and pagination
- ✅ Collection sync toggles
- ✅ Real-time sync status

## Prioritized Backlog

### P0 - Critical (Required for Production)
- [ ] Set up Shopify Partner account and get API credentials
- [ ] Configure SHOPIFY_REDIRECT_URI and WEBHOOK_CALLBACK_URL
- [ ] Test full OAuth flow with real Shopify store
- [ ] Deploy to production environment

### P1 - High Priority
- [ ] Add multi-store support (UI for switching between stores)
- [ ] Implement incremental sync (only changed products)
- [ ] Add webhook retry mechanism
- [ ] Rate limit monitoring dashboard

### P2 - Medium Priority
- [ ] Add product filtering by collection
- [ ] Implement collection-specific import
- [ ] Add export functionality
- [ ] Email notifications for sync failures

### P3 - Nice to Have
- [ ] Product diff viewer
- [ ] Sync scheduling
- [ ] Bulk operations UI
- [ ] Analytics dashboard

## Next Tasks
1. Create Shopify Partner account at https://partners.shopify.com/
2. Create a new app and get API Key and Secret
3. Configure environment variables:
   - SHOPIFY_API_KEY
   - SHOPIFY_API_SECRET
   - SHOPIFY_REDIRECT_URI (e.g., https://your-domain.com/api/shopify/callback)
   - WEBHOOK_CALLBACK_URL (e.g., https://your-domain.com/api/shopify/webhook)
4. Test OAuth flow with a development store
5. Register for webhook events in Shopify Partner Dashboard

---

## Multi-Store Cart System (2026-02-04)

### Overview
Added multi-store cart system with strict store boundary enforcement for marketplace compliance.

### Data Models Added
- **CartItem**: Single item bound to exactly one store
- **StoreCart**: Grouped cart items for a single store
- **Cart**: User's full cart organized by store_id
- **CartSnapshot**: Immutable copy of single store's cart for checkout

### Cart API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/cart | GET | Get cart grouped by stores |
| /api/cart/add | POST | Add item to cart (store-scoped) |
| /api/cart/quantity | PUT | Update quantity (store-scoped) |
| /api/cart/store | DELETE | Remove all items from one store |
| /api/cart/clear | DELETE | Clear entire cart |
| /api/cart/snapshot | POST | Create immutable single-store snapshot |
| /api/cart/snapshot/{id} | GET | Get snapshot details |
| /api/cart/snapshots | GET | List user's snapshots |
| /api/cart/snapshot/{id}/lock | PUT | Lock snapshot for checkout |
| /api/cart/snapshot/{id}/expire | PUT | Mark snapshot expired |

### Hard Rules Enforced
1. ✅ Cart items MUST belong to exactly one store
2. ✅ Checkout snapshots contain items from ONE store only
3. ✅ Quantity updates are store-scoped
4. ✅ Removing a store only removes that store's items
5. ✅ Store boundaries preserved in all operations

### Cart Item Fields
- store_id, shop_domain (store identification)
- shopify_product_id, shopify_variant_id
- product_title, variant_title, variant_options
- quantity, unit_price, currency
- weight, weight_unit, requires_shipping
- image_url, added_at

### Frontend Features
- Cart page at /cart with store-grouped display
- Store boundary notice explaining separate checkout
- Per-store subtotals and item counts
- Quantity +/- controls per item
- Create Snapshot button per store
- Remove Store button with confirmation
- Clear All cart button
- Checkout Snapshots section

### Not Implemented (Out of Scope)
- Checkout flow
- Payment processing
- Shipping calculation
- Shopify order creation

---

## Per-Store Shipping Calculation Engine (2026-02-04)

### Overview
Added per-store shipping calculation engine with zone-based pricing for marketplace compliance.

### Hard Rules Enforced
1. ✅ Shipping calculated PER STORE, never globally
2. ✅ Shipping calculated before payment
3. ✅ Shipping cost IMMUTABLE once locked to snapshot
4. ✅ Shipping values persisted in checkout snapshot

### Shipping API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/shipping/methods | GET | Available shipping methods |
| /api/shipping/zones | GET | Zone definitions & default rates |
| /api/shipping/config | POST | Set store shipping config |
| /api/shipping/config/{store_id} | GET | Get store shipping config |
| /api/shipping/calculate | POST | Calculate shipping for ONE store |
| /api/shipping/calculate-all | POST | Calculate for ALL stores separately |
| /api/shipping/lock-to-snapshot | POST | Lock shipping to snapshot (immutable) |

### Shipping Features
- **Zone-Based Pricing**: Local < Regional < National < International
- **Shipping Methods**: Standard, Express, Overnight
- **Free Shipping**: Automatic when order > $100 (configurable per store)
- **Weight Surcharge**: $1.50/kg for items over 2kg base weight
- **Flat Rate Option**: Optional per-store flat rate override

### Zone Determination
- **Local**: Same city/metro area (postal prefix match)
- **Regional**: Same state or region (US regions mapped)
- **National**: Same country, different regions
- **International**: Different countries

### Default Rates (USD)
| Zone | Standard | Express | Overnight |
|------|----------|---------|-----------|
| Local | $5.99 | $12.99 | $24.99 |
| Regional | $8.99 | $18.99 | $34.99 |
| National | $12.99 | $24.99 | $49.99 |
| International | $29.99 | $59.99 | $99.99 |

### Cart UI Shipping Features
- Shipping address form (City, State, ZIP)
- Shipping method selector
- Per-store shipping cost display
- Free shipping indicator with reason
- Estimated delivery days
- Combined order summary

### Snapshot Shipping Fields
- shipping_address
- shipping_cost (immutable once calculated)
- shipping_label
- shipping_zone
- shipping_method
- total_weight
- total (subtotal + shipping)
- shipping_calculated (boolean flag)

### Not Implemented (Out of Scope)
- Shopify carrier APIs
- Real-time carrier rate queries
- Address validation
- Checkout UI
- Payment processing

---

## Checkout + Apple Pay / Google Pay (2026-02-04)

### Overview
Built checkout flow with Apple Pay and Google Pay wallet support using Stripe Payment Request API.

### Hard Rules Enforced
1. ✅ ONE PaymentIntent for combined total across all stores
2. ✅ Payment MUST be confirmed before any order processing
3. ✅ No order creation if payment not confirmed
4. ✅ Shipping and cart snapshot IMMUTABLE after checkout starts
5. ✅ Cart cleared only after successful payment

### Checkout API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/checkout/config | GET | Stripe publishable key & config |
| /api/checkout/create | POST | Create session, lock snapshots, create PaymentIntent |
| /api/checkout/{id} | GET | Get checkout session details |
| /api/checkout/{id}/confirm | POST | Confirm payment after Stripe completion |
| /api/checkout/{id}/status | GET | Poll payment status |
| /api/checkout/{id}/cancel | POST | Cancel checkout |
| /api/payments/history | GET | User's payment history |

### Checkout Flow
1. User clicks "Proceed to Checkout" from cart
2. Backend creates locked snapshots for each store
3. Backend creates ONE Stripe PaymentIntent for combined total
4. Frontend shows order review by store
5. User pays with Apple Pay or Google Pay (or demo buttons)
6. Backend confirms payment with Stripe
7. On success: cart cleared, snapshots locked, transaction recorded

### Data Models
- **CheckoutSession**: Combines all store snapshots for single payment
- **PaymentTransaction**: Records payment details and status

### Frontend Features
- Order review showing items grouped by store
- Per-store subtotals and shipping costs
- Shipping address confirmation
- Apple Pay / Google Pay buttons (via Stripe Payment Request)
- Demo payment buttons (for testing without real Stripe)
- Payment success confirmation screen

### Mock Mode
When Stripe API key is invalid/test, system uses mock mode:
- Creates mock PaymentIntent IDs
- Demo Apple Pay / Google Pay buttons work
- Payment confirmation simulated
- All flows work for testing purposes

### Not Implemented (Out of Scope)
- Shopify order creation
- Refunds
- Seller dashboard for orders

---

## Shopify Order Fan-Out (2026-02-04)

### Overview
Built backend logic to create Shopify orders from a single Thumb payment with strict store isolation.

### Hard Rules Enforced
1. ✅ ONE payment_id maps to MANY Shopify orders
2. ✅ Each Shopify order belongs to exactly ONE store
3. ✅ Order creation is IDEMPOTENT per store (payment_id + store_id)
4. ✅ Failure in one store does NOT affect others
5. ✅ All failures logged with payment_id and store_id

### Order API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/orders/create | POST | Fan-out orders from confirmed payment |
| /api/orders/retry | POST | Retry failed order creation |
| /api/orders/by-payment/{id} | GET | Get all orders for a payment |
| /api/orders/by-store/{id} | GET | Get orders for a store |
| /api/orders/{id} | GET | Get single order |
| /api/orders/failed | GET | Get all failed orders |
| /api/orders/logs/{payment_id} | GET | Get creation logs |
| /api/orders/{id}/fulfillment | PUT | Update fulfillment status |

### Data Models

**ThumbOrder** - Maps ONE payment to MANY Shopify orders:
- payment_id (references single payment)
- checkout_session_id
- store_id, shop_domain (exactly ONE store)
- shopify_order_id, shopify_order_number, shopify_order_name
- order_subtotal, shipping_amount, order_total, currency
- line_items (snapshot of items for this store only)
- customer_email, customer_name, customer_phone
- shipping_address, shipping_method, shipping_label
- status: pending | created | failed | cancelled
- fulfillment_status: unfulfilled | partial | fulfilled
- idempotency_key (hash of payment_id + store_id)
- error_message, error_count, last_error_at

**OrderCreationLog** - Audit trail for debugging:
- payment_id, store_id, thumb_order_id
- idempotency_key, action, shopify_order_id
- error_message, error_details

### Shopify Order Creation

Each order sent to Shopify includes:
- Line items (only that store's items)
- Store-specific shipping line
- Customer info (email, name, phone)
- Shipping address
- financial_status: "paid" (external payment)
- Tags: source:thumb, payment_id:{id}, thumb_order_id:{id}
- send_receipt: true (triggers order notification)
- send_fulfillment_receipt: true (triggers shipping notification)

### Idempotency

Idempotency key = SHA256(payment_id + ":" + store_id)[:32]
- Safe to retry failed orders
- Prevents duplicate order creation
- Logged for all creation attempts

### Error Handling

- Failures isolated per store (other stores not affected)
- All failures logged with full context
- Retry mechanism for failed orders
- Error details preserved for debugging

---

## Seller Dashboard - Orders Tab + Refund Automation (2026-02-04)

### Overview
Built Orders tab in seller dashboard with order visibility and automatic refund execution from Shopify webhooks.

### Hard Rules Enforced
1. ✅ Seller NEVER sees another store's orders (store isolation)
2. ✅ Refunds are store-scoped
3. ✅ Refund amount MUST NOT exceed store order total
4. ✅ Refund execution MUST be idempotent (shopify_refund_id)
5. ✅ Duplicate webhooks MUST NOT create duplicate refunds

### Orders API Endpoints
| Endpoint | Method | Description |
|----------|--------|-------------|
| /api/orders/shop/{shop_id} | GET | Get orders for seller's shop (paginated) |
| /api/refunds/shop/{shop_id} | GET | Get refund records for shop |
| /api/refunds/{refund_id} | GET | Get single refund record |

### Webhook Handlers Added
| Topic | Handler | Description |
|-------|---------|-------------|
| refunds/create | process_refund_webhook | Detects refund, calculates amount, executes Stripe refund |
| orders/updated | process_order_updated_webhook | Syncs order status changes from Shopify |
| fulfillments/create | process_fulfillment_webhook | Updates fulfillment/shipping status |

### Data Models Added

**RefundRecord** - Records processed refunds from Shopify:
- shopify_refund_id (idempotency key)
- shopify_order_id, shop_domain, store_id
- thumb_order_id, payment_id
- refund_amount, currency, reason
- refunded_line_items
- stripe_refund_id, stripe_refund_status
- status: pending | completed | failed

**ThumbOrder Updated** - Added refund tracking:
- refunded_amount (total refunded for this order)
- refund_count

### Order Statuses
- pending, created, failed
- partially_fulfilled, fulfilled, shipped
- refunded, partially_refunded
- cancelled

### Frontend Features
- Orders tab in seller dashboard
- Paginated order list with headers: Order ID, Customer, Items, Shipping, Total, Status, Shopify
- Status badges with color coding:
  - Green: created, fulfilled, shipped
  - Orange: refunded, partially_refunded
  - Red: failed, cancelled
  - Yellow: pending
- Click order row to open Order Detail Dialog
- Order Detail Dialog shows:
  - Status badge with "View in Shopify" link
  - Order info grid (Shopify order, fulfillment, created, payment ID)
  - Customer section (name, email, phone)
  - Shipping section (address, method)
  - Line items table
  - Order totals with refund amount (if refunded)

### Refund Flow
1. Merchant initiates refund in Shopify Admin
2. Shopify sends `refunds/create` webhook
3. Thumb receives webhook, validates HMAC
4. Finds ThumbOrder by shopify_order_id
5. Checks idempotency (shopify_refund_id)
6. Calculates refund amount (capped at order total)
7. Creates RefundRecord with status=pending
8. Executes Stripe partial refund (background task)
9. Updates RefundRecord with stripe_refund_id
10. Updates ThumbOrder refunded_amount and status

### Not Implemented (Out of Scope)
- User-facing refund UI (merchants control refunds in Shopify)
- Full refund flow (only partial refunds supported)
- Real Stripe/Shopify API calls (MOCKED due to placeholder keys)
