import os
import io
import csv
from datetime import datetime, timedelta
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for, 
    session, flash, jsonify, Response
)
from werkzeug.security import check_password_hash, generate_password_hash
from models import get_db_connection, init_db, log_activity, create_alert
from ml_engine import (
    predict_demand_for_product, 
    detect_anomalies, 
    get_intelligent_recommendations
)

app = Flask(__name__)
app.secret_key = "smartbiz-super-secret-operational-key-2026"

# ----------------- Decorators -----------------
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please sign in to access SmartBiz Operational Intelligence.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'Admin':
            flash("Access Restricted: Administrator privileges required.", "danger")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

@app.context_processor
def inject_global_data():
    """Injects business info, user info and unread alert counts into all templates."""
    unread_alerts = 0
    business_info = None
    if 'user_id' in session:
        conn = get_db_connection()
        unread_alerts = conn.execute(
            "SELECT COUNT(*) as cnt FROM alerts WHERE is_read = 0 AND resolved = 0"
        ).fetchone()['cnt']
        business_info = conn.execute(
            "SELECT * FROM businesses LIMIT 1"
        ).fetchone()
        conn.close()
    return {
        'unread_alerts_count': unread_alerts,
        'business': business_info,
        'now': datetime.now()
    }

# ----------------- Authentication Routes -----------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['user_id']
            session['username'] = user['username']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            session['department'] = user['department']

            log_activity(user['user_id'], "User Login", "Auth", f"Successful login from role: {user['role']}")
            flash(f"Welcome back, {user['full_name']}! Signed in as {user['role']}.", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid username or password credentials.", "danger")

    return render_template('login.html')

@app.route('/logout')
def logout():
    uid = session.get('user_id')
    if uid:
        log_activity(uid, "User Logout", "Auth", "User logged out.")
    session.clear()
    flash("You have been signed out successfully.", "info")
    return redirect(url_for('login'))

# ----------------- Dashboard Route -----------------
@app.route('/')
@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db_connection()

    # KPI 1: Total Revenue (All-time and Past 30 Days)
    rev_row = conn.execute("""
        SELECT 
            COALESCE(SUM(total_amount), 0) as total_rev,
            COALESCE(SUM(CASE WHEN date >= date('now', '-30 days') THEN total_amount ELSE 0 END), 0) as rev_30d,
            COALESCE(SUM(CASE WHEN date >= date('now', '-60 days') AND date < date('now', '-30 days') THEN total_amount ELSE 0 END), 0) as prev_30d
        FROM sales
    """).fetchone()
    
    total_revenue = rev_row['total_rev']
    revenue_30d = rev_row['rev_30d']
    prev_30d = rev_row['prev_30d']
    
    rev_growth = 0.0
    if prev_30d > 0:
        rev_growth = round(((revenue_30d - prev_30d) / prev_30d) * 100, 1)

    # KPI 2: Total Units Sold & Orders
    sales_count_row = conn.execute("""
        SELECT COUNT(*) as trans_count, COALESCE(SUM(quantity), 0) as total_units
        FROM sales
    """).fetchone()

    # KPI 3: Orders Breakdown
    orders_summary = conn.execute("""
        SELECT 
            COUNT(*) as total_orders,
            SUM(CASE WHEN status = 'Pending' THEN 1 ELSE 0 END) as pending_orders,
            SUM(CASE WHEN status = 'Processing' THEN 1 ELSE 0 END) as processing_orders,
            SUM(CASE WHEN status = 'Delivered' THEN 1 ELSE 0 END) as delivered_orders
        FROM orders
    """).fetchone()

    # KPI 4: Low Stock Alert Items Count
    low_stock_count = conn.execute("""
        SELECT COUNT(*) as cnt
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        WHERE i.quantity <= p.min_reorder_level
    """).fetchone()['cnt']

    # KPI 5: Active Inventory Value
    inventory_val_row = conn.execute("""
        SELECT COALESCE(SUM(i.quantity * p.cost_price), 0) as total_cost_val,
               COALESCE(SUM(i.quantity * p.selling_price), 0) as total_retail_val
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
    """).fetchone()

    # Recent Sales Transactions (Last 6)
    recent_sales = conn.execute("""
        SELECT s.sale_id, p.name as product_name, p.category, s.quantity, s.unit_price, 
               s.total_amount, s.date, s.payment_method, u.full_name as recorded_by
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        LEFT JOIN users u ON s.recorded_by_user_id = u.user_id
        ORDER BY s.date DESC, s.sale_id DESC
        LIMIT 6
    """).fetchall()

    # Top Critical Alerts (Unresolved, limit 4)
    active_alerts = conn.execute("""
        SELECT * FROM alerts
        WHERE resolved = 0
        ORDER BY timestamp DESC
        LIMIT 4
    """).fetchall()

    # Recent Orders
    recent_orders = conn.execute("""
        SELECT * FROM orders
        ORDER BY order_date DESC
        LIMIT 5
    """).fetchall()

    conn.close()

    kpi = {
        'total_revenue': total_revenue,
        'revenue_30d': revenue_30d,
        'rev_growth': rev_growth,
        'total_units_sold': sales_count_row['total_units'],
        'transactions_count': sales_count_row['trans_count'],
        'total_orders': orders_summary['total_orders'] or 0,
        'pending_orders': orders_summary['pending_orders'] or 0,
        'low_stock_count': low_stock_count,
        'inventory_cost_val': inventory_val_row['total_cost_val'],
        'inventory_retail_val': inventory_val_row['total_retail_val']
    }

    return render_template(
        'dashboard.html',
        kpi=kpi,
        recent_sales=recent_sales,
        active_alerts=active_alerts,
        recent_orders=recent_orders
    )

# ----------------- Sales Management -----------------
@app.route('/sales', methods=['GET', 'POST'])
@login_required
def sales():
    conn = get_db_connection()

    if request.method == 'POST':
        product_id = int(request.form.get('product_id'))
        quantity = int(request.form.get('quantity', 1))
        payment_method = request.form.get('payment_method', 'Credit Card')
        sale_date = request.form.get('sale_date') or datetime.now().strftime("%Y-%m-%d")

        # Get product price and check stock
        prod = conn.execute("""
            SELECT p.product_id, p.name, p.selling_price, p.min_reorder_level, 
                   COALESCE(i.quantity, 0) as current_stock
            FROM products p
            LEFT JOIN inventory i ON p.product_id = i.product_id
            WHERE p.product_id = ?
        """, (product_id,)).fetchone()

        if not prod:
            flash("Product not found.", "danger")
            conn.close()
            return redirect(url_for('sales'))

        current_stock = prod['current_stock']
        if quantity > current_stock:
            flash(f"Insufficient stock for '{prod['name']}'. Available: {current_stock}, Requested: {quantity}.", "danger")
            conn.close()
            return redirect(url_for('sales'))

        unit_price = prod['selling_price']
        total_amount = round(quantity * unit_price, 2)
        user_id = session.get('user_id')

        # Insert sale
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO sales (product_id, quantity, unit_price, total_amount, date, payment_method, recorded_by_user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (product_id, quantity, unit_price, total_amount, sale_date, payment_method, user_id))

        # Decrement inventory
        new_stock = current_stock - quantity
        cursor.execute("""
            UPDATE inventory 
            SET quantity = ?, last_updated = CURRENT_TIMESTAMP
            WHERE product_id = ?
        """, (new_stock, product_id))

        conn.commit()

        # Log Activity
        log_activity(user_id, "Record Sale", "Sales", f"Sold {quantity}x '{prod['name']}' (${total_amount:,.2f})")

        # Check for low-stock condition
        if new_stock <= prod['min_reorder_level']:
            create_alert(
                "LOW_STOCK",
                "critical" if new_stock <= (prod['min_reorder_level'] / 2) else "warning",
                f"Low Stock Alert: '{prod['name']}' decreased to {new_stock} units (Reorder threshold: {prod['min_reorder_level']})."
            )

        flash(f"Sale recorded successfully! {quantity}x '{prod['name']}' for ${total_amount:,.2f}.", "success")
        conn.close()
        return redirect(url_for('sales'))

    # GET: View all sales with filters
    category_filter = request.args.get('category', '')
    product_filter = request.args.get('product', '')
    date_filter = request.args.get('date_range', '')

    query = """
        SELECT s.sale_id, s.product_id, p.name as product_name, p.category, 
               s.quantity, s.unit_price, s.total_amount, s.date, 
               s.payment_method, u.full_name as recorded_by
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        LEFT JOIN users u ON s.recorded_by_user_id = u.user_id
        WHERE 1=1
    """
    params = []

    if category_filter:
        query += " AND p.category = ?"
        params.append(category_filter)
    if product_filter:
        query += " AND p.name LIKE ?"
        params.append(f"%{product_filter}%")
    if date_filter == '7d':
        query += " AND s.date >= date('now', '-7 days')"
    elif date_filter == '30d':
        query += " AND s.date >= date('now', '-30 days')"

    query += " ORDER BY s.date DESC, s.sale_id DESC LIMIT 150"

    sales_records = conn.execute(query, params).fetchall()

    # Product list for the 'Add Sale' modal dropdown
    products = conn.execute("""
        SELECT p.product_id, p.name, p.selling_price, p.category, COALESCE(i.quantity, 0) as stock_qty
        FROM products p
        LEFT JOIN inventory i ON p.product_id = i.product_id
        ORDER BY p.name ASC
    """).fetchall()

    categories = [r['category'] for r in conn.execute("SELECT DISTINCT category FROM products").fetchall()]

    conn.close()

    return render_template(
        'sales.html', 
        sales=sales_records, 
        products=products, 
        categories=categories,
        current_category=category_filter,
        current_date_filter=date_filter
    )

# ----------------- Inventory Management -----------------
@app.route('/inventory', methods=['GET', 'POST'])
@login_required
def inventory():
    conn = get_db_connection()

    if request.method == 'POST':
        action = request.form.get('action')
        user_id = session.get('user_id')

        if action == 'adjust_stock':
            product_id = int(request.form.get('product_id'))
            adjustment_type = request.form.get('type', 'add')  # add or set
            qty = int(request.form.get('quantity', 0))
            reason = request.form.get('reason', 'Restock / Delivery')

            curr = conn.execute("SELECT quantity FROM inventory WHERE product_id = ?", (product_id,)).fetchone()
            curr_qty = curr['quantity'] if curr else 0

            new_qty = (curr_qty + qty) if adjustment_type == 'add' else qty
            new_qty = max(0, new_qty)

            conn.execute("""
                UPDATE inventory 
                SET quantity = ?, last_updated = CURRENT_TIMESTAMP
                WHERE product_id = ?
            """, (new_qty, product_id))
            conn.commit()

            prod = conn.execute("SELECT name, min_reorder_level FROM products WHERE product_id = ?", (product_id,)).fetchone()
            log_activity(user_id, "Stock Adjustment", "Inventory", f"Updated '{prod['name']}' from {curr_qty} to {new_qty} units. Reason: {reason}")
            
            # If stock is now healthy, resolve any low stock alert
            if new_qty > prod['min_reorder_level']:
                conn.execute("""
                    UPDATE alerts SET resolved = 1 
                    WHERE alert_type = 'LOW_STOCK' AND message LIKE ?
                """, (f"%{prod['name']}%",))
                conn.commit()

            flash(f"Inventory updated for '{prod['name']}'. New stock: {new_qty} units.", "success")

        elif action == 'add_product':
            if session.get('role') != 'Admin':
                flash("Only Administrators can add new products.", "danger")
            else:
                name = request.form.get('name')
                sku = request.form.get('sku')
                category = request.form.get('category')
                cost_price = float(request.form.get('cost_price', 0))
                selling_price = float(request.form.get('selling_price', 0))
                min_reorder = int(request.form.get('min_reorder_level', 15))
                initial_stock = int(request.form.get('initial_stock', 0))
                supplier_id = int(request.form.get('supplier_id', 1))

                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO products (name, sku, category, cost_price, selling_price, min_reorder_level, supplier_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (name, sku, category, cost_price, selling_price, min_reorder, supplier_id))
                new_prod_id = cursor.lastrowid

                cursor.execute("""
                    INSERT INTO inventory (product_id, quantity, warehouse_location)
                    VALUES (?, ?, 'Warehouse A - General')
                """, (new_prod_id, initial_stock))
                conn.commit()

                log_activity(user_id, "Product Added", "Inventory", f"Added new product '{name}' (SKU: {sku}) with initial stock {initial_stock}.")
                flash(f"Product '{name}' added successfully to inventory!", "success")

        conn.close()
        return redirect(url_for('inventory'))

    # GET: List inventory
    items = conn.execute("""
        SELECT p.product_id, p.name, p.sku, p.category, p.cost_price, p.selling_price, 
               p.min_reorder_level, COALESCE(i.quantity, 0) as quantity, 
               i.warehouse_location, i.last_updated, s.supplier_name
        FROM products p
        LEFT JOIN inventory i ON p.product_id = i.product_id
        LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
        ORDER BY (COALESCE(i.quantity, 0) <= p.min_reorder_level) DESC, p.name ASC
    """).fetchall()

    suppliers = conn.execute("SELECT supplier_id, supplier_name FROM suppliers ORDER BY supplier_name ASC").fetchall()
    conn.close()

    return render_template('inventory.html', items=items, suppliers=suppliers)

# ----------------- Order Management -----------------
@app.route('/orders', methods=['GET', 'POST'])
@login_required
def orders():
    conn = get_db_connection()

    if request.method == 'POST':
        action = request.form.get('action')
        user_id = session.get('user_id')

        if action == 'update_status':
            order_id = int(request.form.get('order_id'))
            new_status = request.form.get('status')
            
            conn.execute("UPDATE orders SET status = ? WHERE order_id = ?", (new_status, order_id))
            conn.commit()
            
            log_activity(user_id, "Order Status Update", "Orders", f"Order #{order_id} updated to '{new_status}'")
            flash(f"Order #{order_id} status updated to {new_status}.", "success")

        elif action == 'create_order':
            cname = request.form.get('customer_name')
            cemail = request.form.get('customer_email')
            caddr = request.form.get('shipping_address')
            prod_id = int(request.form.get('product_id'))
            qty = int(request.form.get('quantity', 1))

            prod = conn.execute("SELECT selling_price, name FROM products WHERE product_id = ?", (prod_id,)).fetchone()
            total_amt = round(qty * prod['selling_price'], 2)

            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO orders (customer_name, customer_email, total_amount, status, shipping_address)
                VALUES (?, ?, ?, 'Pending', ?)
            """, (cname, cemail, total_amt, caddr))
            new_order_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO order_items (order_id, product_id, quantity, unit_price)
                VALUES (?, ?, ?, ?)
            """, (new_order_id, prod_id, qty, prod['selling_price']))
            conn.commit()

            log_activity(user_id, "Create Customer Order", "Orders", f"Created order #{new_order_id} for '{cname}' (${total_amt:,.2f})")
            flash(f"Customer Order #{new_order_id} created successfully!", "success")

        conn.close()
        return redirect(url_for('orders'))

    # GET orders
    status_filter = request.args.get('status', '')
    query = """
        SELECT o.order_id, o.customer_name, o.customer_email, o.total_amount, 
               o.status, o.order_date, o.shipping_address,
               COUNT(oi.item_id) as item_count
        FROM orders o
        LEFT JOIN order_items oi ON o.order_id = oi.order_id
        WHERE 1=1
    """
    params = []
    if status_filter:
        query += " AND o.status = ?"
        params.append(status_filter)

    query += " GROUP BY o.order_id ORDER BY o.order_date DESC"
    all_orders = conn.execute(query, params).fetchall()

    # Detailed items per order for the details view
    order_items_raw = conn.execute("""
        SELECT oi.order_id, oi.quantity, oi.unit_price, p.name as product_name
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
    """).fetchall()

    order_items_map = {}
    for item in order_items_raw:
        order_items_map.setdefault(item['order_id'], []).append(item)

    products = conn.execute("SELECT product_id, name, selling_price FROM products ORDER BY name ASC").fetchall()
    conn.close()

    return render_template(
        'orders.html', 
        orders=all_orders, 
        order_items_map=order_items_map,
        products=products,
        current_status=status_filter
    )

# ----------------- Employee Management -----------------
@app.route('/employees', methods=['GET', 'POST'])
@login_required
@admin_required
def employees():
    conn = get_db_connection()

    if request.method == 'POST':
        action = request.form.get('action')
        user_id = session.get('user_id')

        if action == 'add_employee':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '').strip()
            full_name = request.form.get('full_name', '').strip()
            role = request.form.get('role', 'Employee')
            department = request.form.get('department', 'Operations')

            existing = conn.execute("SELECT user_id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                flash(f"Username '{username}' already exists. Choose another.", "danger")
            else:
                p_hash = generate_password_hash(password)
                conn.execute("""
                    INSERT INTO users (username, password_hash, full_name, role, department)
                    VALUES (?, ?, ?, ?, ?)
                """, (username, p_hash, full_name, role, department))
                conn.commit()
                log_activity(user_id, "Add Employee", "Staff", f"Created employee profile for {full_name} ({role})")
                flash(f"Employee {full_name} ({role}) registered successfully!", "success")

        conn.close()
        return redirect(url_for('employees'))

    staff_list = conn.execute("""
        SELECT user_id, username, full_name, role, department, created_at
        FROM users
        ORDER BY role ASC, full_name ASC
    """).fetchall()

    logs = conn.execute("""
        SELECT l.log_id, l.action, l.module, l.details, l.timestamp, u.full_name, u.role
        FROM activity_logs l
        LEFT JOIN users u ON l.user_id = u.user_id
        ORDER BY l.timestamp DESC
        LIMIT 50
    """).fetchall()

    conn.close()
    return render_template('employees.html', staff=staff_list, logs=logs)

# ----------------- Analytics & AI Intelligence -----------------
@app.route('/analytics')
@login_required
def analytics():
    conn = get_db_connection()
    products = conn.execute("SELECT product_id, name, category FROM products ORDER BY name ASC").fetchall()
    
    selected_prod_id = request.args.get('product_id', type=int)
    if not selected_prod_id and products:
        selected_prod_id = products[0]['product_id']

    # Generate ML Demand Forecast for selected product
    forecast_data = predict_demand_for_product(selected_prod_id, days_ahead=7) if selected_prod_id else None

    # Detect anomalies via Isolation Forest
    anomalies = detect_anomalies()

    # Intelligent Recommendations
    recommendations = get_intelligent_recommendations()

    conn.close()

    return render_template(
        'analytics.html',
        products=products,
        selected_product_id=selected_prod_id,
        forecast=forecast_data,
        anomalies=anomalies[:8],
        recommendations=recommendations
    )

# ----------------- Alerts Center -----------------
@app.route('/alerts', methods=['GET', 'POST'])
@login_required
def alerts():
    conn = get_db_connection()

    if request.method == 'POST':
        action = request.form.get('action')
        alert_id = request.form.get('alert_id')
        user_id = session.get('user_id')

        if action == 'resolve':
            conn.execute("UPDATE alerts SET resolved = 1, is_read = 1 WHERE alert_id = ?", (alert_id,))
            conn.commit()
            log_activity(user_id, "Resolve Alert", "Alerts", f"Marked Alert #{alert_id} as resolved.")
            flash(f"Alert #{alert_id} resolved.", "success")
        elif action == 'mark_all_read':
            conn.execute("UPDATE alerts SET is_read = 1")
            conn.commit()
            flash("All alerts marked as read.", "info")

        conn.close()
        return redirect(url_for('alerts'))

    severity_filter = request.args.get('severity', '')
    query = "SELECT * FROM alerts WHERE 1=1"
    params = []
    if severity_filter:
        query += " AND severity = ?"
        params.append(severity_filter)

    query += " ORDER BY resolved ASC, timestamp DESC"
    all_alerts = conn.execute(query, params).fetchall()
    conn.close()

    return render_template('alerts.html', alerts=all_alerts, current_severity=severity_filter)

# ----------------- Business Performance Reports -----------------
@app.route('/reports')
@login_required
def reports():
    conn = get_db_connection()

    # Monthly performance aggregates
    monthly_sales = conn.execute("""
        SELECT strftime('%Y-%m', date) as month,
               COUNT(sale_id) as total_transactions,
               SUM(quantity) as total_units,
               SUM(total_amount) as total_revenue
        FROM sales
        GROUP BY month
        ORDER BY month DESC
        LIMIT 12
    """).fetchall()

    # Category performance
    category_perf = conn.execute("""
        SELECT p.category, 
               COUNT(s.sale_id) as sales_count,
               SUM(s.quantity) as units_sold,
               SUM(s.total_amount) as revenue,
               SUM(s.quantity * (p.selling_price - p.cost_price)) as gross_profit
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        GROUP BY p.category
        ORDER BY revenue DESC
    """).fetchall()

    # Top 5 products by revenue
    top_products = conn.execute("""
        SELECT p.name, p.category, SUM(s.quantity) as units, SUM(s.total_amount) as revenue
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        GROUP BY p.product_id
        ORDER BY revenue DESC
        LIMIT 5
    """).fetchall()

    conn.close()

    return render_template(
        'reports.html', 
        monthly_sales=monthly_sales, 
        category_perf=category_perf, 
        top_products=top_products
    )

@app.route('/reports/export/<export_type>')
@login_required
def export_csv(export_type):
    conn = get_db_connection()
    output = io.StringIO()
    writer = csv.writer(output)

    if export_type == 'sales':
        writer.writerow(['Sale ID', 'Product SKU', 'Product Name', 'Category', 'Quantity', 'Unit Price', 'Total Amount', 'Date', 'Payment Method'])
        rows = conn.execute("""
            SELECT s.sale_id, p.sku, p.name, p.category, s.quantity, s.unit_price, s.total_amount, s.date, s.payment_method
            FROM sales s
            JOIN products p ON s.product_id = p.product_id
            ORDER BY s.date DESC
        """).fetchall()
        for r in rows:
            writer.writerow([r['sale_id'], r['sku'], r['name'], r['category'], r['quantity'], r['unit_price'], r['total_amount'], r['date'], r['payment_method']])
        filename = f"smartbiz_sales_export_{datetime.now().strftime('%Y%m%d')}.csv"

    elif export_type == 'inventory':
        writer.writerow(['Product ID', 'SKU', 'Name', 'Category', 'Current Stock', 'Min Reorder Level', 'Cost Price', 'Selling Price', 'Inventory Valuation'])
        rows = conn.execute("""
            SELECT p.product_id, p.sku, p.name, p.category, COALESCE(i.quantity, 0) as stock, 
                   p.min_reorder_level, p.cost_price, p.selling_price,
                   (COALESCE(i.quantity, 0) * p.cost_price) as valuation
            FROM products p
            LEFT JOIN inventory i ON p.product_id = i.product_id
            ORDER BY p.category, p.name
        """).fetchall()
        for r in rows:
            writer.writerow([r['product_id'], r['sku'], r['name'], r['category'], r['stock'], r['min_reorder_level'], r['cost_price'], r['selling_price'], round(r['valuation'], 2)])
        filename = f"smartbiz_inventory_export_{datetime.now().strftime('%Y%m%d')}.csv"
    else:
        conn.close()
        return "Invalid export type", 400

    conn.close()
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename={filename}"}
    )

# ----------------- REST APIs for Real-time Chart.js & Dashboard -----------------
@app.route('/api/sales-trend')
@login_required
def api_sales_trend():
    """Returns daily revenue for the past 30 days for Chart.js line graph."""
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT date, SUM(total_amount) as daily_revenue, SUM(quantity) as daily_units
        FROM sales
        WHERE date >= date('now', '-30 days')
        GROUP BY date
        ORDER BY date ASC
    """).fetchall()
    conn.close()

    labels = [r['date'] for r in rows]
    revenues = [round(r['daily_revenue'], 2) for r in rows]
    units = [r['daily_units'] for r in rows]

    return jsonify({
        "labels": labels,
        "revenues": revenues,
        "units": units
    })

@app.route('/api/category-distribution')
@login_required
def api_category_distribution():
    """Returns sales distribution by category for Chart.js Doughnut chart."""
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT p.category, SUM(s.total_amount) as total_rev
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        GROUP BY p.category
        ORDER BY total_rev DESC
    """).fetchall()
    conn.close()

    return jsonify({
        "labels": [r['category'] for r in rows],
        "values": [round(r['total_rev'], 2) for r in rows]
    })

@app.route('/api/inventory-status')
@login_required
def api_inventory_status():
    """Returns stock levels vs min reorder levels for top products."""
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT p.name, COALESCE(i.quantity, 0) as stock, p.min_reorder_level
        FROM products p
        LEFT JOIN inventory i ON p.product_id = i.product_id
        ORDER BY p.product_id ASC
        LIMIT 10
    """).fetchall()
    conn.close()

    return jsonify({
        "labels": [r['name'][:18] + '...' if len(r['name']) > 18 else r['name'] for r in rows],
        "stock": [r['stock'] for r in rows],
        "reorder": [r['min_reorder_level'] for r in rows]
    })

@app.route('/api/predict-demand/<int:product_id>')
@login_required
def api_predict_demand(product_id):
    """Dynamic ML endpoint for product demand forecasting."""
    days = request.args.get('days', default=7, type=int)
    result = predict_demand_for_product(product_id, days_ahead=days)
    if not result:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(result)

# ----------------- Application Entry -----------------
if __name__ == '__main__':
    init_db()
    print("="*60)
    print("SmartBiz – Operational Intelligence Management System")
    print("Server starting on http://127.0.0.1:5000")
    print("Default Admin Credentials: username='admin', password='admin123'")
    print("Default Staff Credentials: username='staff', password='staff123'")
    print("="*60)
    app.run(host='0.0.0.0', port=5000, debug=True)
