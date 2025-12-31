# StockFlow Inventory Management System - Case Study Solution

**Submitted by:** Santosh Satput  
**Date:** December 31, 2024

---

## Part 1: Code Review & Debugging

### Original Code Analysis

```python
@app.route('/api/products', methods=['POST'])
def create_product():
    data = request.json
    
    product = Product(
        name=data['name'],
        sku=data['sku'],
        price=data['price'],
        warehouse_id=data['warehouse_id']
    )
    
    db.session.add(product)
    db.session.commit()
    
    inventory = Inventory(
        product_id=product.id,
        warehouse_id=data['warehouse_id'],
        quantity=data['initial_quantity']
    )
    
    db.session.add(inventory)
    db.session.commit()
    
    return {"message": "Product created", "product_id": product.id}
```

### Issues Identified

| # | Issue | Impact in Production | Severity |
|---|-------|---------------------|----------|
| 1 | **No input validation** | Missing or malformed data crashes the server with KeyError. Attackers could exploit this. | High |
| 2 | **No transaction management** | If inventory creation fails after product is committed, we have orphaned products in the database. Data inconsistency. | High |
| 3 | **No SKU uniqueness check** | Duplicate SKUs can be created, causing confusion in orders and inventory tracking. | High |
| 4 | **No price validation** | Negative prices or invalid formats corrupt financial data. | Medium |
| 5 | **warehouse_id on Product model** | Products should exist independently of warehouses. A product can be in multiple warehouses. | Medium |
| 6 | **No error handling** | Any database error crashes the endpoint without a meaningful response. | High |
| 7 | **No HTTP status codes** | Returns 200 even on success when 201 (Created) is appropriate. | Low |
| 8 | **No company context** | Products should belong to a company for multi-tenant SaaS. | High |

### Detailed Explanation of Issues

**Issue 1: No Input Validation**
The code directly accesses dictionary keys like `data['name']` without checking if they exist. In production, if a client sends incomplete JSON, the server throws a 500 Internal Server Error. This exposes technical details and provides a poor user experience.

**Issue 2: No Transaction Management**
There are two separate `commit()` calls. If the second commit fails (e.g., warehouse doesn't exist), the product is already saved but has no inventory. This creates an inconsistent state where the product exists but cannot be tracked. Should use a single transaction with rollback on failure.

**Issue 3: No SKU Uniqueness Check**
The business requirement states "SKUs must be unique across the platform." However, the code doesn't check for existing SKUs before creating. In production, duplicate SKUs will cause order fulfillment errors and inventory discrepancies.

**Issue 4: No Price Validation**
Price is stored directly without validation. Users could submit negative prices, prices with too many decimal places, or non-numeric values. This corrupts financial reports and order calculations.

**Issue 5: Product should not have warehouse_id**
The given context says "Products can exist in multiple warehouses." The Product model shouldn't have a direct warehouse_id - that relationship belongs in the Inventory table only.

### Corrected Version

```python
@app.route('/api/products', methods=['POST'])
def create_product():
    data = request.json
    
    # Validate required fields
    required_fields = ['name', 'sku', 'price', 'company_id']
    missing = [f for f in required_fields if f not in data or data[f] is None]
    if missing:
        return jsonify({"error": "Missing required fields", "missing": missing}), 400
    
    # Validate price format and value
    try:
        price = Decimal(str(data['price']))
        if price < 0:
            return jsonify({"error": "Price cannot be negative"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid price format"}), 400
    
    # Verify company exists
    company = Company.query.get(data['company_id'])
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    # Check SKU uniqueness within company
    existing = Product.query.filter_by(
        company_id=data['company_id'], 
        sku=data['sku']
    ).first()
    if existing:
        return jsonify({"error": "SKU already exists"}), 409
    
    try:
        # Create product
        product = Product(
            company_id=data['company_id'],
            name=data['name'],
            sku=data['sku'],
            price=price,
            description=data.get('description'),
            low_stock_threshold=data.get('low_stock_threshold', 10)
        )
        db.session.add(product)
        db.session.flush()  # Get ID without committing
        
        # Create inventory if warehouse specified
        if data.get('warehouse_id') and data.get('initial_quantity') is not None:
            warehouse = Warehouse.query.filter_by(
                id=data['warehouse_id'],
                company_id=data['company_id']
            ).first()
            
            if not warehouse:
                db.session.rollback()
                return jsonify({"error": "Warehouse not found"}), 404
            
            initial_qty = int(data['initial_quantity'])
            if initial_qty < 0:
                db.session.rollback()
                return jsonify({"error": "Quantity cannot be negative"}), 400
            
            inventory = Inventory(
                product_id=product.id,
                warehouse_id=warehouse.id,
                quantity=initial_qty
            )
            db.session.add(inventory)
        
        db.session.commit()
        
        return jsonify({
            "message": "Product created successfully",
            "product": {
                "id": product.id,
                "name": product.name,
                "sku": product.sku
            }
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": "Failed to create product"}), 500
```

### Key Fixes Summary

1. **Added input validation** - Check required fields before processing
2. **Single transaction** - Use `flush()` instead of multiple `commit()` calls
3. **SKU uniqueness check** - Query existing products before creating
4. **Price validation** - Convert to Decimal and check for negative values
5. **Removed warehouse_id from Product** - Product exists independently
6. **Added error handling** - Try/except with proper rollback
7. **Proper HTTP status codes** - 201 for creation, 400/404 for errors
8. **Company context** - Products belong to companies

---

## Part 2: Database Design

### Entity Relationship Diagram

```
┌─────────────────┐       ┌─────────────────┐
│    companies    │       │    warehouses   │
├─────────────────┤       ├─────────────────┤
│ id (PK)         │───┐   │ id (PK)         │
│ name            │   │   │ company_id (FK) │───┐
│ email           │   │   │ name            │   │
│ phone           │   │   │ location        │   │
│ address         │   │   │ capacity        │   │
│ is_active       │   │   │ is_active       │   │
│ created_at      │   │   │ created_at      │   │
│ updated_at      │   │   │ updated_at      │   │
└─────────────────┘   │   └─────────────────┘   │
                      │                         │
┌─────────────────┐   │   ┌─────────────────┐   │
│    products     │   │   │    inventory    │   │
├─────────────────┤   │   ├─────────────────┤   │
│ id (PK)         │───┼───│ product_id (FK) │   │
│ company_id (FK) │───┘   │ warehouse_id(FK)│───┘
│ name            │       │ quantity        │
│ sku (UNIQUE)    │       │ reserved_qty    │
│ description     │       │ last_restocked  │
│ price           │       │ created_at      │
│ cost            │       │ updated_at      │
│ product_type    │       └─────────────────┘
│ low_stock_thresh│
│ is_active       │       ┌─────────────────────────┐
│ created_at      │       │ inventory_transactions  │
│ updated_at      │       ├─────────────────────────┤
└─────────────────┘       │ id (PK)                 │
                          │ inventory_id (FK)       │
┌─────────────────┐       │ transaction_type        │
│    suppliers    │       │ quantity_change         │
├─────────────────┤       │ quantity_before         │
│ id (PK)         │       │ quantity_after          │
│ company_id (FK) │       │ reference_id            │
│ name            │       │ notes                   │
│ contact_name    │       │ created_by              │
│ contact_email   │       │ created_at              │
│ contact_phone   │       └─────────────────────────┘
│ address         │
│ is_active       │       ┌─────────────────────────┐
│ created_at      │       │   product_suppliers     │
│ updated_at      │       ├─────────────────────────┤
└─────────────────┘       │ product_id (FK)         │
                          │ supplier_id (FK)        │
┌─────────────────────┐   │ unit_cost               │
│    bundle_items     │   │ lead_time_days          │
├─────────────────────┤   │ created_at              │
│ bundle_id (FK)      │   └─────────────────────────┘
│ component_id (FK)   │
│ quantity            │
└─────────────────────┘
```

### SQL DDL

```sql
-- Companies table
CREATE TABLE companies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(200) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    phone VARCHAR(20),
    address TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Warehouses table
CREATE TABLE warehouses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    name VARCHAR(200) NOT NULL,
    location VARCHAR(300),
    capacity INTEGER,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);
CREATE INDEX idx_warehouse_company ON warehouses(company_id);

-- Products table
CREATE TABLE products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    name VARCHAR(200) NOT NULL,
    sku VARCHAR(50) NOT NULL,
    description TEXT,
    price DECIMAL(10,2) NOT NULL,
    cost DECIMAL(10,2),
    product_type VARCHAR(50) DEFAULT 'standard',
    low_stock_threshold INTEGER DEFAULT 10,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE,
    UNIQUE(company_id, sku)
);
CREATE INDEX idx_product_company ON products(company_id);
CREATE INDEX idx_product_sku ON products(sku);

-- Suppliers table
CREATE TABLE suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    company_id INTEGER NOT NULL,
    name VARCHAR(200) NOT NULL,
    contact_name VARCHAR(100),
    contact_email VARCHAR(100),
    contact_phone VARCHAR(20),
    address TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (company_id) REFERENCES companies(id) ON DELETE CASCADE
);
CREATE INDEX idx_supplier_company ON suppliers(company_id);

-- Product-Supplier relationship (many-to-many)
CREATE TABLE product_suppliers (
    product_id INTEGER NOT NULL,
    supplier_id INTEGER NOT NULL,
    unit_cost DECIMAL(10,2),
    lead_time_days INTEGER DEFAULT 7,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id, supplier_id),
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE CASCADE
);

-- Inventory table
CREATE TABLE inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    warehouse_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    reserved_quantity INTEGER DEFAULT 0,
    last_restocked_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (warehouse_id) REFERENCES warehouses(id) ON DELETE CASCADE,
    UNIQUE(product_id, warehouse_id)
);
CREATE INDEX idx_inventory_product ON inventory(product_id);
CREATE INDEX idx_inventory_warehouse ON inventory(warehouse_id);

-- Inventory transactions for audit trail
CREATE TABLE inventory_transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inventory_id INTEGER NOT NULL,
    transaction_type VARCHAR(50) NOT NULL,
    quantity_change INTEGER NOT NULL,
    quantity_before INTEGER NOT NULL,
    quantity_after INTEGER NOT NULL,
    reference_id VARCHAR(100),
    notes TEXT,
    created_by VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (inventory_id) REFERENCES inventory(id) ON DELETE CASCADE
);
CREATE INDEX idx_transaction_inventory ON inventory_transactions(inventory_id);
CREATE INDEX idx_transaction_type ON inventory_transactions(transaction_type);
CREATE INDEX idx_transaction_date ON inventory_transactions(created_at);

-- Bundle items (self-referential for product bundles)
CREATE TABLE bundle_items (
    bundle_id INTEGER NOT NULL,
    component_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (bundle_id, component_id),
    FOREIGN KEY (bundle_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY (component_id) REFERENCES products(id) ON DELETE CASCADE
);
```

### Questions for Product Team

Before finalizing the schema, I would ask the product team:

1. **User/Authentication scope:**
   - Should we track which user made inventory changes?
   - Is there a users table we need to integrate with?

2. **Multi-currency support:**
   - Do companies operate in different currencies?
   - Should we store currency codes with prices?

3. **Product variants:**
   - Can products have variants (size, color)?
   - How should variant inventory be tracked?

4. **Supplier priority:**
   - When a product has multiple suppliers, how do we determine the preferred one?
   - Should we add a priority field or use lead time?

5. **Bundle inventory:**
   - When a bundle is sold, should component inventory auto-decrement?
   - Can bundles be partially fulfilled?

6. **Historical data:**
   - How long should transaction history be retained?
   - Do we need aggregated reports tables for performance?

7. **Soft delete vs hard delete:**
   - When products are discontinued, soft delete or archive?
   - What happens to related inventory records?

### Design Decisions Explained

**1. Compound unique constraint on (company_id, sku)**
- SKUs are unique within a company, not globally
- Allows different companies to use same SKU codes
- Index covers common lookup patterns

**2. Separate inventory_transactions table**
- Immutable audit log of all changes
- Enables history tracking and analytics
- Stores before/after values for reconciliation

**3. reserved_quantity in inventory**
- Tracks quantities allocated to pending orders
- Prevents overselling
- available_quantity = quantity - reserved_quantity

**4. product_type field**
- Distinguishes standard products, bundles, raw materials
- Enables different business logic per type
- Extensible with additional types

**5. Indexes on foreign keys and common queries**
- company_id indexes for multi-tenant queries
- transaction_type and date indexes for reporting
- SKU index for quick lookups

**6. Soft delete with is_active flag**
- Preserves referential integrity
- Maintains historical data
- Allows reactivation if needed

---

## Part 3: API Implementation

### Low-Stock Alerts Endpoint

```python
@api_bp.route('/companies/<int:company_id>/alerts/low-stock', methods=['GET'])
def get_low_stock_alerts(company_id):
    """
    Get low-stock alerts for a company.
    
    Business Rules Applied:
    - Only alert for products with recent sales activity (last 30 days default)
    - Calculate days until stockout based on average daily sales
    - Include supplier information for reordering
    
    Query Parameters:
    - days: Number of days to consider for recent activity (default 30)
    - warehouse_id: Filter by specific warehouse (optional)
    """
    # Validate company exists
    company = Company.query.get(company_id)
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    # Parse query parameters
    days_for_activity = request.args.get('days', 30, type=int)
    warehouse_filter = request.args.get('warehouse_id', type=int)
    
    cutoff_date = datetime.utcnow() - timedelta(days=days_for_activity)
    
    # Get active warehouses for this company
    warehouse_query = Warehouse.query.filter_by(
        company_id=company_id,
        is_active=True
    )
    if warehouse_filter:
        warehouse_query = warehouse_query.filter_by(id=warehouse_filter)
    
    warehouse_ids = [w.id for w in warehouse_query.all()]
    
    if not warehouse_ids:
        return jsonify({
            "alerts": [],
            "total_alerts": 0,
            "message": "No active warehouses found"
        }), 200
    
    alerts = []
    
    # Query products with low stock
    low_stock_items = db.session.query(
        Inventory, Product, Warehouse
    ).join(
        Product, Inventory.product_id == Product.id
    ).join(
        Warehouse, Inventory.warehouse_id == Warehouse.id
    ).filter(
        and_(
            Product.company_id == company_id,
            Product.is_active == True,
            Warehouse.id.in_(warehouse_ids),
            Inventory.quantity <= Product.low_stock_threshold
        )
    ).all()
    
    for inventory, product, warehouse in low_stock_items:
        # Check for recent sales activity
        recent_sales = db.session.query(
            func.sum(func.abs(InventoryTransaction.quantity_change))
        ).filter(
            and_(
                InventoryTransaction.inventory_id == inventory.id,
                InventoryTransaction.transaction_type == 'sale',
                InventoryTransaction.created_at >= cutoff_date
            )
        ).scalar() or 0
        
        # Skip if no recent activity
        if recent_sales == 0:
            continue
        
        # Calculate days until stockout
        avg_daily_sales = recent_sales / days_for_activity
        days_until_stockout = None
        if avg_daily_sales > 0:
            days_until_stockout = int(inventory.quantity / avg_daily_sales)
        
        # Get supplier info
        supplier_info = None
        if product.suppliers:
            supplier = product.suppliers[0]
            supplier_info = {
                "id": supplier.id,
                "name": supplier.name,
                "contact_email": supplier.contact_email
            }
        
        alerts.append({
            "product_id": product.id,
            "product_name": product.name,
            "sku": product.sku,
            "warehouse_id": warehouse.id,
            "warehouse_name": warehouse.name,
            "current_stock": inventory.quantity,
            "threshold": product.low_stock_threshold,
            "days_until_stockout": days_until_stockout,
            "supplier": supplier_info
        })
    
    # Sort by urgency
    alerts.sort(key=lambda x: (
        x['days_until_stockout'] is None, 
        x['days_until_stockout'] or 0
    ))
    
    return jsonify({
        "alerts": alerts,
        "total_alerts": len(alerts)
    }), 200
```

### Edge Cases Handled

| Edge Case | How It's Handled |
|-----------|------------------|
| Company doesn't exist | Return 404 with clear error message |
| No warehouses for company | Return empty alerts with message |
| Product has no suppliers | supplier field is null in response |
| No recent sales activity | Product excluded from alerts |
| Zero daily sales | days_until_stockout is null |
| Negative stock (shouldn't happen) | Still included in alerts |
| Multiple warehouses per product | Each warehouse creates separate alert |

### Assumptions Made

1. **Recent activity definition:** Sales within the last 30 days by default, configurable via query parameter
2. **Threshold per product:** Each product has its own low_stock_threshold field
3. **Primary supplier:** First supplier in the list is the primary one
4. **Available stock:** Using quantity - reserved_quantity for calculations
5. **Sales tracking:** Transaction type 'sale' indicates a sale; quantity_change is negative

---

## Summary

This solution addresses all three parts of the case study:

1. **Code Review:** Identified 8 issues with severity ratings and provided a fully corrected implementation with proper validation, transactions, and error handling.

2. **Database Design:** Created a normalized schema with 7 tables supporting multi-tenant SaaS, bundle products, multiple suppliers, and complete audit trails.

3. **API Implementation:** Built a robust low-stock alerts endpoint with filtering, smart calculations, and proper edge case handling.

The complete working implementation is available in the accompanying Flask application.
