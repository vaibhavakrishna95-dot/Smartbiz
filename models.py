import sqlite3
import os
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "smartbiz.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Businesses table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS businesses (
        business_id INTEGER PRIMARY KEY AUTOINCREMENT,
        business_name TEXT NOT NULL,
        domain TEXT,
        currency TEXT DEFAULT 'USD',
        contact_email TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # Users table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'Employee', -- 'Admin' or 'Employee'
        department TEXT DEFAULT 'Operations',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # Suppliers table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS suppliers (
        supplier_id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_name TEXT NOT NULL,
        contact_person TEXT,
        email TEXT,
        phone TEXT,
        lead_time_days INTEGER DEFAULT 5
    )
    ''')

    # Products table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        sku TEXT UNIQUE NOT NULL,
        category TEXT NOT NULL,
        cost_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        min_reorder_level INTEGER DEFAULT 15,
        supplier_id INTEGER,
        FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id)
    )
    ''')

    # Inventory table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS inventory (
        inventory_id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER UNIQUE NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0,
        warehouse_location TEXT DEFAULT 'Warehouse A',
        last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    )
    ''')

    # Sales table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sales (
        sale_id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        total_amount REAL NOT NULL,
        date DATE NOT NULL,
        payment_method TEXT DEFAULT 'Credit Card',
        recorded_by_user_id INTEGER,
        FOREIGN KEY (product_id) REFERENCES products(product_id),
        FOREIGN KEY (recorded_by_user_id) REFERENCES users(user_id)
    )
    ''')

    # Orders table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_name TEXT NOT NULL,
        customer_email TEXT,
        total_amount REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pending', -- Pending, Processing, Shipped, Delivered, Cancelled
        order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        shipping_address TEXT
    )
    ''')

    # Order items table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS order_items (
        item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders(order_id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    )
    ''')

    # Purchase Orders table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS purchase_orders (
        po_id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        status TEXT DEFAULT 'Pending', -- Draft, Ordered, Received
        order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (supplier_id) REFERENCES suppliers(supplier_id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    )
    ''')

    # Alerts table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS alerts (
        alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
        alert_type TEXT NOT NULL, -- LOW_STOCK, ANOMALY, ORDER_SPIKE, SYSTEM
        severity TEXT DEFAULT 'warning', -- info, warning, critical
        message TEXT NOT NULL,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        is_read INTEGER DEFAULT 0,
        resolved INTEGER DEFAULT 0
    )
    ''')

    # Predictions table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS predictions (
        prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        forecast_period TEXT NOT NULL,
        predicted_demand REAL NOT NULL,
        confidence_score REAL DEFAULT 0.85,
        recommendation TEXT,
        generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    )
    ''')

    # Activity Logs table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS activity_logs (
        log_id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        module TEXT NOT NULL,
        details TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(user_id)
    )
    ''')

    conn.commit()
    conn.close()

def log_activity(user_id, action, module, details=""):
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO activity_logs (user_id, action, module, details) VALUES (?, ?, ?, ?)",
        (user_id, action, module, details)
    )
    conn.commit()
    conn.close()

def create_alert(alert_type, severity, message):
    conn = get_db_connection()
    # Check if identical unresolved alert already exists in last 24h to avoid spam
    existing = conn.execute(
        "SELECT alert_id FROM alerts WHERE alert_type = ? AND message = ? AND resolved = 0",
        (alert_type, message)
    ).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO alerts (alert_type, severity, message, is_read, resolved) VALUES (?, ?, ?, 0, 0)",
            (alert_type, severity, message)
        )
        conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("SmartBiz SQLite Database schema initialized successfully.")
