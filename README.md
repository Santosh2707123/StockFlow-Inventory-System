# StockFlow - Inventory Management System

A B2B SaaS inventory management platform designed for small businesses to track products across multiple warehouses and manage supplier relationships.

## Project Overview

StockFlow helps businesses:
- Track inventory across multiple warehouses
- Manage supplier relationships
- Get low-stock alerts with smart reorder suggestions
- Maintain complete audit trails of inventory changes

## Tech Stack

- **Backend:** Python 3.9+, Flask 2.3
- **Database:** SQLAlchemy ORM with SQLite (dev) / PostgreSQL (production)
- **API:** RESTful JSON API

## Quick Start

### Prerequisites
- Python 3.9 or higher
- pip (Python package manager)

### Installation

1. Clone the repository:
```bash
git clone https://github.com/Santosh2707123/StockFlow-Inventory-System.git
cd StockFlow-Inventory-System
```

2. Create and activate a virtual environment:
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux/Mac
source venv/bin/activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run the application:
```bash
python run.py
```

The server will start at `http://localhost:5000`

## API Endpoints

### Health Check
```
GET /api/health
```

### Companies
```
GET  /api/companies          - List all companies
POST /api/companies          - Create a new company
```

### Warehouses
```
POST /api/companies/{id}/warehouses - Create a warehouse
```

### Products
```
POST /api/products - Create a new product with optional initial inventory
```

**Request Body:**
```json
{
    "company_id": 1,
    "name": "Widget Pro",
    "sku": "WGT-001",
    "price": 29.99,
    "warehouse_id": 1,
    "initial_quantity": 100 
}
```

### Low Stock Alerts
```
GET /api/companies/{id}/alerts/low-stock
```

**Query Parameters:**
- `days` - Days to consider for recent activity (default: 30)
- `warehouse_id` - Filter by specific warehouse (optional)

**Response:**
```json
{
    "alerts": [
        {
            "product_id": 1,
            "product_name": "Widget Pro",
            "sku": "WGT-001",
            "warehouse_id": 1,
            "warehouse_name": "Main Warehouse",
            "current_stock": 5,
            "threshold": 20,
            "days_until_stockout": 12,
            "supplier": {
                "id": 1,
                "name": "Supplier Corp",
                "contact_email": "orders@supplier.com"
            }
        }
    ],
    "total_alerts": 1
}
```

## Project Structure

```
StockFlow-Inventory-System/
├── app/
│   ├── __init__.py      # Flask app factory
│   ├── models.py        # Database models
│   └── routes.py        # API endpoints
├── docs/
│   └── CASE_STUDY_SOLUTION.md  # Detailed solution writeup
├── config.py            # Configuration settings
├── requirements.txt     # Python dependencies
├── run.py              # Application entry point
└── README.md
```

## Database Schema

The system uses the following main tables:

- **companies** - Business accounts using the platform
- **warehouses** - Physical storage locations per company
- **products** - Items tracked in inventory
- **suppliers** - Vendors who supply products
- **inventory** - Stock levels per product per warehouse
- **inventory_transactions** - Audit log of all stock changes
- **product_suppliers** - Many-to-many product-supplier relationships
- **bundle_items** - Products that contain other products

## Features

### Implemented
- Multi-tenant architecture (company-based isolation)
- Multi-warehouse support per company
- Product management with SKU uniqueness per company
- Inventory tracking with reserved quantities
- Low-stock alerts with stockout predictions
- Complete transaction audit trail
- Bundle product support
- Multiple suppliers per product

### Design Considerations
- Proper input validation on all endpoints
- Transaction-safe database operations
- Indexed queries for performance
- Soft delete support via is_active flags

## Testing

You can test the API using curl:

```bash
# Health check
curl http://localhost:5000/api/health

# Create a company
curl -X POST http://localhost:5000/api/companies \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Corp", "email": "test@example.com"}'

# Create a warehouse
curl -X POST http://localhost:5000/api/companies/1/warehouses \
  -H "Content-Type: application/json" \
  -d '{"name": "Main Warehouse", "location": "New York"}'

# Create a product
curl -X POST http://localhost:5000/api/products \
  -H "Content-Type: application/json" \
  -d '{"company_id": 1, "name": "Widget", "sku": "WGT-001", "price": 19.99, "warehouse_id": 1, "initial_quantity": 50}'

# Get low stock alerts
curl http://localhost:5000/api/companies/1/alerts/low-stock
```

## Configuration

Environment variables:
- `SECRET_KEY` - Flask secret key (defaults to dev key)
- `DATABASE_URL` - Database connection string (defaults to SQLite)

## Author

Santosh Satput

## License

This project is created as part of an internship assessment.
