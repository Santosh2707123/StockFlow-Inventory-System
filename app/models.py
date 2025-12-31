from datetime import datetime
from app import db

# Association table for product-supplier many-to-many relationship
product_suppliers = db.Table('product_suppliers',
    db.Column('product_id', db.Integer, db.ForeignKey('products.id'), primary_key=True),
    db.Column('supplier_id', db.Integer, db.ForeignKey('suppliers.id'), primary_key=True),
    db.Column('unit_cost', db.Numeric(10, 2)),
    db.Column('lead_time_days', db.Integer, default=7),
    db.Column('created_at', db.DateTime, default=datetime.utcnow)
)

# Bundle items association table
bundle_items = db.Table('bundle_items',
    db.Column('bundle_id', db.Integer, db.ForeignKey('products.id'), primary_key=True),
    db.Column('component_id', db.Integer, db.ForeignKey('products.id'), primary_key=True),
    db.Column('quantity', db.Integer, nullable=False, default=1)
)


class Company(db.Model):
    __tablename__ = 'companies'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    # Relationships
    warehouses = db.relationship('Warehouse', backref='company', lazy='dynamic')
    products = db.relationship('Product', backref='company', lazy='dynamic')
    suppliers = db.relationship('Supplier', backref='company', lazy='dynamic')
    
    def __repr__(self):
        return f'<Company {self.name}>'


class Warehouse(db.Model):
    __tablename__ = 'warehouses'
    
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(300))
    capacity = db.Column(db.Integer)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    inventory = db.relationship('Inventory', backref='warehouse', lazy='dynamic')
    
    # Index for faster company lookups
    __table_args__ = (
        db.Index('idx_warehouse_company', 'company_id'),
    )
    
    def __repr__(self):
        return f'<Warehouse {self.name}>'


class Product(db.Model):
    __tablename__ = 'products'
    
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    sku = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    cost = db.Column(db.Numeric(10, 2))
    product_type = db.Column(db.String(50), default='standard')  # standard, bundle, raw_material
    low_stock_threshold = db.Column(db.Integer, default=10)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Bundle relationship - a product can contain other products
    bundle_components = db.relationship(
        'Product',
        secondary=bundle_items,
        primaryjoin=(id == bundle_items.c.bundle_id),
        secondaryjoin=(id == bundle_items.c.component_id),
        backref='part_of_bundles'
    )
    
    # Supplier relationship
    suppliers = db.relationship('Supplier', secondary=product_suppliers, backref='products')
    
    # Inventory relationship
    inventory = db.relationship('Inventory', backref='product', lazy='dynamic')
    
    # Unique SKU per company
    __table_args__ = (
        db.UniqueConstraint('company_id', 'sku', name='unique_sku_per_company'),
        db.Index('idx_product_company', 'company_id'),
        db.Index('idx_product_sku', 'sku'),
    )
    
    def __repr__(self):
        return f'<Product {self.name} ({self.sku})>'


class Supplier(db.Model):
    __tablename__ = 'suppliers'
    
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('companies.id'), nullable=False)
    name = db.Column(db.String(200), nullable=False)
    contact_name = db.Column(db.String(100))
    contact_email = db.Column(db.String(100))
    contact_phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    __table_args__ = (
        db.Index('idx_supplier_company', 'company_id'),
    )
    
    def __repr__(self):
        return f'<Supplier {self.name}>'


class Inventory(db.Model):
    __tablename__ = 'inventory'
    
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    warehouse_id = db.Column(db.Integer, db.ForeignKey('warehouses.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=0)
    reserved_quantity = db.Column(db.Integer, default=0)  # For pending orders
    last_restocked_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Unique product per warehouse
    __table_args__ = (
        db.UniqueConstraint('product_id', 'warehouse_id', name='unique_product_warehouse'),
        db.Index('idx_inventory_product', 'product_id'),
        db.Index('idx_inventory_warehouse', 'warehouse_id'),
    )
    
    @property
    def available_quantity(self):
        return self.quantity - self.reserved_quantity
    
    def __repr__(self):
        return f'<Inventory Product:{self.product_id} Warehouse:{self.warehouse_id} Qty:{self.quantity}>'


class InventoryTransaction(db.Model):
    __tablename__ = 'inventory_transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    inventory_id = db.Column(db.Integer, db.ForeignKey('inventory.id'), nullable=False)
    transaction_type = db.Column(db.String(50), nullable=False)  # sale, purchase, adjustment, transfer
    quantity_change = db.Column(db.Integer, nullable=False)  # Positive for additions, negative for reductions
    quantity_before = db.Column(db.Integer, nullable=False)
    quantity_after = db.Column(db.Integer, nullable=False)
    reference_id = db.Column(db.String(100))  # Order ID, transfer ID, etc.
    notes = db.Column(db.Text)
    created_by = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    inventory = db.relationship('Inventory', backref='transactions')
    
    __table_args__ = (
        db.Index('idx_transaction_inventory', 'inventory_id'),
        db.Index('idx_transaction_type', 'transaction_type'),
        db.Index('idx_transaction_date', 'created_at'),
    )
    
    def __repr__(self):
        return f'<Transaction {self.transaction_type} {self.quantity_change}>'
