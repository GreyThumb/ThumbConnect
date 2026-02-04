# Thumb Shopify Integration - PRD

## Original Problem Statement
Build a production-ready "Connect Shopify" integration for Thumb. Create a Shopify app (OAuth) so sellers can connect their store, install/approve access, and we securely store the shop domain + access token server-side. Use Shopify Admin API (GraphQL preferred) to import the seller's catalog: products, variants, images, pricing, inventory levels, collections, tags, product type, vendor/brand, options (size/color), and any shipping-related fields that exist in Shopify; for reviews/ratings, support ingestion via metafields and a plug-in adapter for common review apps.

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
- **Frontend**: React with Shadcn/UI components
- **Queue**: In-memory job queue for background imports
- **API**: RESTful endpoints with /api prefix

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
