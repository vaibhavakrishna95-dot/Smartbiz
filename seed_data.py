import random
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from models import get_db_connection, init_db

def seed_database():
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()

    # Clear existing data
    tables = ['activity_logs', 'predictions', 'alerts', 'order_items', 'orders', 
              'purchase_orders', 'sales', 'inventory', 'products', 'suppliers', 'users', 'businesses']
    for table in tables:
        cursor.execute(f"DELETE FROM {table}")
        cursor.execute(f"DELETE FROM sqlite_sequence WHERE name='{table}'")

    print("Seeding Business...")
    cursor.execute('''
        INSERT INTO businesses (business_name, domain, currency, contact_email)
        VALUES (?, ?, ?, ?)
    ''', ('SmartBiz Global Corp', 'smartbiz.io', 'USD', 'ops@smartbiz.io'))

    print("Seeding Users...")
    users = [
        ('admin', generate_password_hash('admin123'), 'Alexander Wright', 'Admin', 'Executive Operations'),
        ('staff', generate_password_hash('staff123'), 'Elena Rostova', 'Employee', 'Inventory & Sales'),
        ('marcus', generate_password_hash('marcus123'), 'Marcus Chen', 'Employee', 'Order Fulfillment'),
        ('sarah', generate_password_hash('sarah123'), 'Sarah Jenkins', 'Admin', 'Analytics & Finance')
    ]
    cursor.executemany('''
        INSERT INTO users (username, password_hash, full_name, role, department)
        VALUES (?, ?, ?, ?, ?)
    ''', users)

    print("Seeding Suppliers...")
    suppliers = [
        ('Apex Silicon Technologies', 'Michael Vance', 'contact@apexsilicon.com', '+1-555-0192', 4),
        ('Omni Logistics & Hardware', 'David K.', 'orders@omnihw.com', '+1-555-0145', 7),
        ('Vanguard Displays & Peripherals', 'Sora Tanaka', 'sales@vanguardtech.jp', '+81-3-555-0199', 10),
        ('Nova Ergonomics Supply', 'Claire Martin', 'info@novaergo.co.uk', '+44-20-7946-0123', 5),
        ('Quantum Power Solutions', 'Rajiv Patel', 'support@quantumpower.in', '+91-22-2555-0188', 3)
    ]
    cursor.executemany('''
        INSERT INTO suppliers (supplier_name, contact_person, email, phone, lead_time_days)
        VALUES (?, ?, ?, ?, ?)
    ''', suppliers)

    print("Seeding Products...")
    products = [
        ('UltraGlide Ergonomic Wireless Mouse', 'PROD-MOU-01', 'Computer Accessories', 22.00, 49.99, 20, 1),
        ('Apex 27-inch 4K HDR Monitor', 'PROD-MON-02', 'Electronics', 185.00, 349.99, 12, 3),
        ('ProMatrix Mechanical Keyboard RGB', 'PROD-KEY-03', 'Computer Accessories', 45.00, 99.50, 18, 1),
        ('OmniHub 12-in-1 Thunderbolt 4 Dock', 'PROD-DOC-04', 'Electronics', 70.00, 159.00, 15, 2),
        ('ErgoStand Dual Pneumatic Monitor Arm', 'PROD-ARM-05', 'Office Equipment', 38.00, 89.99, 10, 4),
        ('QuantumVolt 100W GaN Fast Charger', 'PROD-CHG-06', 'Electronics', 19.50, 44.95, 25, 5),
        ('Lumina Desk Aura Smart LED Lamp', 'PROD-LMP-07', 'Smart Gadgets', 28.00, 69.00, 14, 4),
        ('AeroFlow Noise-Cancelling Headset', 'PROD-AUD-08', 'Electronics', 62.00, 139.99, 15, 2),
        ('HydroPure Smart Temperature Bottle', 'PROD-BOT-09', 'Smart Gadgets', 14.00, 34.99, 20, 4),
        ('Zenith Anti-Fatigue Desk Standing Mat', 'PROD-MAT-10', 'Office Equipment', 25.00, 59.95, 12, 4)
    ]
    cursor.executemany('''
        INSERT INTO products (name, sku, category, cost_price, selling_price, min_reorder_level, supplier_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', products)

    print("Seeding Inventory...")
    # Quantities deliberately varied: PROD-MON-02 (qty: 6, min: 12 - CRITICAL), PROD-LMP-07 (qty: 8, min: 14 - LOW)
    inventory_items = [
        (1, 65, 'Aisle 3 - Bay B'),
        (2, 6, 'Aisle 1 - High Bay D'),  # LOW STOCK / CRITICAL
        (3, 42, 'Aisle 2 - Bay A'),
        (4, 38, 'Aisle 4 - Bay C'),
        (5, 28, 'Aisle 5 - Bay E'),
        (6, 85, 'Aisle 3 - Bay C'),
        (7, 8, 'Aisle 2 - Bay F'),   # LOW STOCK
        (8, 31, 'Aisle 4 - Bay A'),
        (9, 74, 'Aisle 6 - Bay B'),
        (10, 22, 'Aisle 5 - Bay A')
    ]
    cursor.executemany('''
        INSERT INTO inventory (product_id, quantity, warehouse_location)
        VALUES (?, ?, ?)
    ''', inventory_items)

    print("Seeding Sales Data (past 90 days)...")
    sales = []
    base_date = datetime.now() - timedelta(days=90)
    
    # Generate realistic historical daily sales
    for day in range(91):
        current_date = (base_date + timedelta(days=day)).date()
        is_weekend = current_date.weekday() >= 5
        
        # Determine number of sales transactions for this day
        num_sales_today = random.randint(3, 7) if not is_weekend else random.randint(6, 12)
        
        # Inject deliberate anomaly on day 84 (approx 6 days ago)
        anomaly_day = (day == 84)

        for _ in range(num_sales_today):
            prod_id = random.randint(1, 10)
            unit_price = products[prod_id - 1][4]
            
            if anomaly_day and prod_id == 4:
                # Anomaly bulk purchase: 35 units in a single order!
                qty = 35
            else:
                qty = random.choices([1, 2, 3, 4, 5], weights=[50, 30, 12, 5, 3])[0]

            total_amount = round(qty * unit_price, 2)
            payment = random.choice(['Credit Card', 'Bank Transfer', 'Corporate Account', 'PayPal'])
            user_id = random.choice([1, 2, 3])
            
            sales.append((prod_id, qty, unit_price, total_amount, current_date.isoformat(), payment, user_id))

    cursor.executemany('''
        INSERT INTO sales (product_id, quantity, unit_price, total_amount, date, payment_method, recorded_by_user_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', sales)

    print("Seeding Orders...")
    customers = [
        ('TechCorp Solutions', 'procure@techcorp.com', '100 Silicon Way, San Jose, CA'),
        ('Global Logistics Ltd', 'purchasing@globallog.com', '45 Freight Blvd, Dallas, TX'),
        ('Acme Digital Studio', 'hello@acmestudio.design', '88 Broadway, New York, NY'),
        ('Summit Financial Group', 'admin@summitfin.org', '200 LaSalle St, Chicago, IL'),
        ('Horizon Creative Agency', 'ops@horizoncreative.io', '310 Sunset Blvd, Los Angeles, CA'),
        ('Apex Healthcare Systems', 'devices@apexhealth.org', '500 Medical Center Dr, Boston, MA'),
        ('NextGen Coworking', 'facilities@nextgenco.com', '12 Innovation Way, Austin, TX'),
        ('Vanguard Capital', 'finance@vanguardcap.com', '75 Wall St, New York, NY'),
        ('Quantum Dynamics', 'hardware@quantumdyn.com', '99 Research Pkwy, Seattle, WA'),
        ('BluePeak Technologies', 'orders@bluepeak.net', '404 Tech Drive, Atlanta, GA')
    ]

    order_statuses = ['Pending', 'Processing', 'Shipped', 'Delivered', 'Delivered', 'Delivered']
    
    for i, (cname, cemail, caddr) in enumerate(customers, 1):
        status = random.choice(order_statuses)
        order_date = datetime.now() - timedelta(days=random.randint(0, 15), hours=random.randint(1, 23))
        
        # Create order
        cursor.execute('''
            INSERT INTO orders (customer_name, customer_email, total_amount, status, order_date, shipping_address)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (cname, cemail, 0, status, order_date.strftime("%Y-%m-%d %H:%M:%S"), caddr))
        order_id = cursor.lastrowid
        
        # Add 1-3 items
        total_order_amt = 0
        num_items = random.randint(1, 3)
        chosen_prods = random.sample(range(1, 11), num_items)
        for pid in chosen_prods:
            qty = random.randint(1, 4)
            uprice = products[pid - 1][4]
            total_order_amt += qty * uprice
            cursor.execute('''
                INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                VALUES (?, ?, ?, ?)
            ''', (order_id, pid, qty, uprice))

        # Update order total
        cursor.execute('UPDATE orders SET total_amount = ? WHERE order_id = ?', (round(total_order_amt, 2), order_id))

    print("Seeding Purchase Orders...")
    pos = [
        (3, 2, 25, 'Ordered', (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")),
        (4, 7, 30, 'Draft', (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")),
        (1, 1, 50, 'Received', (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")),
        (2, 4, 20, 'Received', (datetime.now() - timedelta(days=20)).strftime("%Y-%m-%d"))
    ]
    cursor.executemany('''
        INSERT INTO purchase_orders (supplier_id, product_id, quantity, status, order_date)
        VALUES (?, ?, ?, ?, ?)
    ''', pos)

    print("Seeding Alerts...")
    initial_alerts = [
        ('LOW_STOCK', 'critical', 'Critical low stock: "Apex 27-inch 4K HDR Monitor" has only 6 units remaining (Threshold: 12).', 0, 0),
        ('LOW_STOCK', 'warning', 'Low stock alert: "Lumina Desk Aura Smart LED Lamp" has 8 units remaining (Threshold: 14).', 0, 0),
        ('ANOMALY', 'warning', 'Sales anomaly detected: Sudden volume surge on "OmniHub 12-in-1 Thunderbolt 4 Dock" (+340% vs 30-day baseline).', 0, 0),
        ('SYSTEM', 'info', 'System maintenance completed. AI Forecasting Model refreshed with latest 90-day transactions.', 1, 1)
    ]
    cursor.executemany('''
        INSERT INTO alerts (alert_type, severity, message, is_read, resolved)
        VALUES (?, ?, ?, ?, ?)
    ''', initial_alerts)

    print("Seeding Activity Logs...")
    logs = [
        (1, 'System Initialization', 'System', 'SmartBiz Operational Intelligence System booted up.'),
        (1, 'Product Catalog Updated', 'Inventory', 'Added 10 new product SKUs across 4 operational categories.'),
        (2, 'Stock Count Verified', 'Inventory', 'Physical count reconciled for Warehouse Aisle 1 & 2.'),
        (3, 'Order Dispatched', 'Orders', 'Order #1004 marked as Shipped via FedEx Priority.'),
        (1, 'AI Diagnostics Run', 'Analytics', 'Automated demand forecast and anomaly detection executed.')
    ]
    cursor.executemany('''
        INSERT INTO activity_logs (user_id, action, module, details)
        VALUES (?, ?, ?, ?)
    ''', logs)

    conn.commit()
    conn.close()
    print("Database seeding completed successfully!")

if __name__ == "__main__":
    seed_database()
