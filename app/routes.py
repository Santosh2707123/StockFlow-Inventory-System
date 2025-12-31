from datetime import datetime, timedelta
from decimal import Decimal
from flask import Blueprint, request, jsonify
from sqlalchemy import func, and_
from app import db
from app.models import (
    Company, Warehouse, Product, Supplier, 
    Inventory, InventoryTransaction, product_suppliers
)

api_bp = Blueprint('api', __name__)


# ============================================================================
# PART 1: CORRECTED CREATE PRODUCT ENDPOINT
# ============================================================================

@api_bp.route('/products', methods=['POST'])
def create_product():
    """
    Create a new product with initial inventory.
    
    This is the corrected version of the original buggy endpoint.
    See docs/CASE_STUDY_SOLUTION.md for detailed explanation of fixes.
    """
    data = request.json
    
    # Validate required fields exist
    required_fields = ['name', 'sku', 'price', 'company_id']
    missing_fields = [f for f in required_fields if f not in data or data[f] is None]
    if missing_fields:
        return jsonify({
            "error": "Missing required fields",
            "missing": missing_fields
        }), 400
    
    # Validate price is a valid decimal and positive
    try:
        price = Decimal(str(data['price']))
        if price < 0:
            return jsonify({"error": "Price cannot be negative"}), 400
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid price format"}), 400
    
    # Check if company exists
    company = Company.query.get(data['company_id'])
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    # Check for duplicate SKU within the company
    existing_product = Product.query.filter_by(
        company_id=data['company_id'],
        sku=data['sku']
    ).first()
    if existing_product:
        return jsonify({"error": "SKU already exists for this company"}), 409
    
    # Use transaction to ensure atomicity
    try:
        # Create new product
        product = Product(
            company_id=data['company_id'],
            name=data['name'],
            sku=data['sku'],
            price=price,
            description=data.get('description'),
            cost=Decimal(str(data['cost'])) if data.get('cost') else None,
            product_type=data.get('product_type', 'standard'),
            low_stock_threshold=data.get('low_stock_threshold', 10)
        )
        db.session.add(product)
        db.session.flush()  # Get product.id without committing
        
        # Create inventory records if warehouse_id and initial_quantity provided
        inventory_records = []
        if data.get('warehouse_id') and data.get('initial_quantity') is not None:
            # Validate warehouse exists and belongs to the company
            warehouse = Warehouse.query.filter_by(
                id=data['warehouse_id'],
                company_id=data['company_id']
            ).first()
            
            if not warehouse:
                db.session.rollback()
                return jsonify({
                    "error": "Warehouse not found or doesn't belong to company"
                }), 404
            
            initial_qty = int(data['initial_quantity'])
            if initial_qty < 0:
                db.session.rollback()
                return jsonify({"error": "Initial quantity cannot be negative"}), 400
            
            inventory = Inventory(
                product_id=product.id,
                warehouse_id=warehouse.id,
                quantity=initial_qty,
                last_restocked_at=datetime.utcnow() if initial_qty > 0 else None
            )
            db.session.add(inventory)
            db.session.flush()
            
            # Record the transaction for audit trail
            if initial_qty > 0:
                transaction = InventoryTransaction(
                    inventory_id=inventory.id,
                    transaction_type='initial_stock',
                    quantity_change=initial_qty,
                    quantity_before=0,
                    quantity_after=initial_qty,
                    notes='Initial stock on product creation'
                )
                db.session.add(transaction)
            
            inventory_records.append({
                "warehouse_id": warehouse.id,
                "quantity": initial_qty
            })
        
        db.session.commit()
        
        return jsonify({
            "message": "Product created successfully",
            "product": {
                "id": product.id,
                "name": product.name,
                "sku": product.sku,
                "price": str(product.price)
            },
            "inventory": inventory_records
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": "Failed to create product", "details": str(e)}), 500


# ============================================================================
# PART 3: LOW-STOCK ALERTS ENDPOINT
# ============================================================================

@api_bp.route('/companies/<int:company_id>/alerts/low-stock', methods=['GET'])
def get_low_stock_alerts(company_id):
    """
    Get low-stock alerts for a company.
    
    Returns products where current stock is below the threshold,
    filtered to only include products with recent sales activity.
    
    Query Parameters:
        - days: Number of days to consider for recent activity (default: 30)
        - warehouse_id: Filter by specific warehouse (optional)
    """
    # Validate company exists
    company = Company.query.get(company_id)
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    # Get query parameters
    days_for_activity = request.args.get('days', 30, type=int)
    warehouse_filter = request.args.get('warehouse_id', type=int)
    
    cutoff_date = datetime.utcnow() - timedelta(days=days_for_activity)
    
    # Get all warehouses for this company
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
    
    # Find products with low stock that have recent activity
    alerts = []
    
    # Get inventory records where quantity is below threshold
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
        
        # Skip products without recent activity
        if recent_sales == 0:
            continue
        
        # Calculate days until stockout based on average daily sales
        avg_daily_sales = recent_sales / days_for_activity if days_for_activity > 0 else 0
        days_until_stockout = None
        if avg_daily_sales > 0:
            days_until_stockout = int(inventory.quantity / avg_daily_sales)
        
        # Get primary supplier for this product
        supplier_info = None
        if product.suppliers:
            primary_supplier = product.suppliers[0]
            supplier_info = {
                "id": primary_supplier.id,
                "name": primary_supplier.name,
                "contact_email": primary_supplier.contact_email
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
            "avg_daily_sales": round(avg_daily_sales, 2),
            "supplier": supplier_info
        })
    
    # Sort by urgency (days until stockout, null values last)
    alerts.sort(key=lambda x: (x['days_until_stockout'] is None, x['days_until_stockout'] or 0))
    
    return jsonify({
        "alerts": alerts,
        "total_alerts": len(alerts),
        "filters": {
            "company_id": company_id,
            "days_for_activity": days_for_activity,
            "warehouse_id": warehouse_filter
        }
    }), 200


# ============================================================================
# ADDITIONAL HELPER ENDPOINTS
# ============================================================================

@api_bp.route('/companies', methods=['GET'])
def get_companies():
    """Get all companies."""
    companies = Company.query.filter_by(is_active=True).all()
    return jsonify({
        "companies": [{
            "id": c.id,
            "name": c.name,
            "email": c.email
        } for c in companies]
    }), 200


@api_bp.route('/companies', methods=['POST'])
def create_company():
    """Create a new company."""
    data = request.json
    
    if not data.get('name') or not data.get('email'):
        return jsonify({"error": "Name and email are required"}), 400
    
    company = Company(
        name=data['name'],
        email=data['email'],
        phone=data.get('phone'),
        address=data.get('address')
    )
    
    try:
        db.session.add(company)
        db.session.commit()
        return jsonify({
            "message": "Company created",
            "company_id": company.id
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@api_bp.route('/companies/<int:company_id>/warehouses', methods=['POST'])
def create_warehouse(company_id):
    """Create a new warehouse for a company."""
    company = Company.query.get(company_id)
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    data = request.json
    if not data.get('name'):
        return jsonify({"error": "Warehouse name is required"}), 400
    
    warehouse = Warehouse(
        company_id=company_id,
        name=data['name'],
        location=data.get('location'),
        capacity=data.get('capacity')
    )
    
    try:
        db.session.add(warehouse)
        db.session.commit()
        return jsonify({
            "message": "Warehouse created",
            "warehouse_id": warehouse.id
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@api_bp.route('/companies/<int:company_id>/suppliers', methods=['POST'])
def create_supplier(company_id):
    """Create a new supplier for a company."""
    company = Company.query.get(company_id)
    if not company:
        return jsonify({"error": "Company not found"}), 404
    
    data = request.json
    if not data.get('name'):
        return jsonify({"error": "Supplier name is required"}), 400
    
    supplier = Supplier(
        company_id=company_id,
        name=data['name'],
        contact_name=data.get('contact_name'),
        contact_email=data.get('contact_email'),
        contact_phone=data.get('contact_phone'),
        address=data.get('address')
    )
    
    try:
        db.session.add(supplier)
        db.session.commit()
        return jsonify({
            "message": "Supplier created",
            "supplier_id": supplier.id
        }), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@api_bp.route('/inventory/<int:inventory_id>/transactions', methods=['POST'])
def record_transaction(inventory_id):
    """Record an inventory transaction (sale, purchase, adjustment)."""
    inventory = Inventory.query.get(inventory_id)
    if not inventory:
        return jsonify({"error": "Inventory record not found"}), 404
    
    data = request.json
    valid_types = ['sale', 'purchase', 'adjustment', 'transfer']
    
    if data.get('transaction_type') not in valid_types:
        return jsonify({"error": f"Transaction type must be one of: {valid_types}"}), 400
    
    if 'quantity_change' not in data:
        return jsonify({"error": "quantity_change is required"}), 400
    
    try:
        qty_change = int(data['quantity_change'])
        new_quantity = inventory.quantity + qty_change
        
        if new_quantity < 0:
            return jsonify({"error": "Insufficient inventory"}), 400
        
        transaction = InventoryTransaction(
            inventory_id=inventory_id,
            transaction_type=data['transaction_type'],
            quantity_change=qty_change,
            quantity_before=inventory.quantity,
            quantity_after=new_quantity,
            reference_id=data.get('reference_id'),
            notes=data.get('notes'),
            created_by=data.get('created_by')
        )
        
        inventory.quantity = new_quantity
        if qty_change > 0:
            inventory.last_restocked_at = datetime.utcnow()
        
        db.session.add(transaction)
        db.session.commit()
        
        return jsonify({
            "message": "Transaction recorded",
            "transaction_id": transaction.id,
            "new_quantity": new_quantity
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@api_bp.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint."""
    return jsonify({"status": "healthy", "timestamp": datetime.utcnow().isoformat()}), 200
