 # SmartBiz – Operational Intelligence Management System

> **A web-based platform connecting business operations, monitoring performance telemetry, and providing AI-powered operational intelligence.**

---

## 🌟 Executive Overview & Concept

**SmartBiz** is an enterprise-grade Operational Intelligence and Business Management platform. It bridges day-to-day operations (sales, inventory, order processing, and staff activity) with intelligent machine learning diagnostics (demand forecasting, automated runout alerts, sales anomaly detection, and profit margin optimization).

---

## 🛠️ Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend UI** | HTML5, CSS3, Modern SaaS Design System | Clean, high-contrast Dribbble-inspired KPI cards and responsive interface |
| **Icons & Visuals**| Phosphor Icons & Chart.js 4.4 | Smooth data visualizations, live charts, and micro-interactions |
| **Backend Framework** | Python 3 + Flask | Scalable web application, routing, session security, REST APIs |
| **Database** | SQLite (Starter) / MySQL (Production) | Normalized relational storage with foreign keys and index optimization |
| **Machine Learning** | Scikit-Learn, Pandas, NumPy | Random Forest demand forecasting and Isolation Forest anomaly detection |

---

## 📊 Core Modules

1. **Executive Dashboard (`/dashboard`)**
   - Dribbble-style KPI Cards: 30-Day Revenue, Units Dispatched, Low-Stock Alerts, Active Orders.
   - Interactive Chart.js trend curves for 30-day sales velocity and revenue by product category.
   - Live Operational Alerts stream and recent transactions ledger.

2. **Sales Management (`/sales`)**
   - Point-of-Sale (POS) transaction recording.
   - Automated stock decrementing upon transaction posting.
   - Multi-parameter filtering by date range, product name, and category.
   - Instant CSV data export.

3. **Inventory & Stock Control (`/inventory`)**
   - Real-time stock status monitoring with threshold indicators.
   - Stock adjustment tools (restock shipments, physical recount overrides).
   - Low-stock visual flags (`Healthy`, `Low Stock`, `Critical Out of Stock`).
   - Admin SKU registration modal.

4. **Order Tracking & Fulfillment (`/orders`)**
   - Multi-stage lifecycle tracking: `Pending` &rarr; `Processing` &rarr; `Shipped` &rarr; `Delivered` / `Cancelled`.
   - Customer shipping destination and line-item breakdown.
   - Fast status update workflow.

5. **Analytics & Machine Learning Engine (`/analytics`)**
   - **Sales & Demand Prediction:** Uses trained regression models with temporal features (day of week, day of month, weekend status, rolling 7-day average, and trend index) to forecast daily and 7-day demand per product SKU with model confidence scoring.
   - **ML Anomaly Detection:** Applies scikit-learn's **Isolation Forest** on sales volume and revenue to detect abnormal demand spikes or unexpected volume swings.
   - **Smart Replenishment Intelligence:** Dynamically computes daily velocity and projects runout dates (`~X days to stockout`), outputting recommended purchase order quantities based on lead times.
   - **Business Decision Support:** Highlights fast-moving products vs slow-moving/dead stock with tied-up capital calculations and pricing margin optimization recommendations.

6. **Operational Alert Center (`/alerts`)**
   - Unified notification hub for critical low stock, anomaly detections, and system events.
   - Filter by severity (`Critical`, `Warning`, `Informational`).
   - One-click resolution and "Mark All as Read" workflow.

7. **Employee & Role-Based Access (`/employees`)**
   - Role-Based Access Control (**Admin** vs **Employee**).
   - Team member roster and assignment.
   - Audit trail activity logging tracking user actions across modules.

8. **Performance Reports (`/reports`)**
   - Monthly revenue and average order value aggregates.
   - Category gross margin breakdown.
   - Top 5 revenue-generating SKUs.
   - Print-friendly layout and CSV exports.

---

## 🚀 Quick Start Guide

### 1. Requirements & Dependencies
Ensure Python 3.10+ is installed:
```bash
pip install -r requirements.txt
```

### 2. Seed Database with Realistic Data
Populate 90 days of transactions, inventory, and users:
```bash
python seed_data.py
```

### 3. Run the SmartBiz Server
```bash
python app.py
```
Open your browser and navigate to:
**`http://127.0.0.1:5000`**

### 4. Demo Login Credentials
- **Administrator Role:**
  - Username: `admin`
  - Password: `admin123`
- **Employee / Staff Role:**
  - Username: `staff`
  - Password: `staff123`

*(Note: The login page also features 1-click demo buttons for rapid evaluation!)*

---

## 🗄️ Database Architecture

The system comes preconfigured with SQLite (`smartbiz.db`) and includes an enterprise-ready MySQL migration script: [`schema_mysql.sql`](schema_mysql.sql).

### Core Tables:
- `users`: Authentication, bcrypt hashed credentials, and role permissions.
- `businesses`: Organization metadata and operational settings.
- `suppliers`: Vendor profiles and fulfillment lead times.
- `products`: Catalog, SKUs, cost prices, retail prices, and reorder levels.
- `inventory`: Real-time stock counts and warehouse aisle locations.
- `sales`: Detailed transaction log with timestamps and handler IDs.
- `orders` & `order_items`: Customer orders and multi-item line records.
- `alerts`: System notifications and operational bottleneck warnings.
- `predictions`: Machine learning forecasted demand and confidence scores.
- `activity_logs`: System audit trail and event tracking.

---

## 📡 REST API Endpoints

- `GET /api/sales-trend` &rarr; 30-day historical revenue and volume time series.
- `GET /api/category-distribution` &rarr; Category breakdown for Chart.js.
- `GET /api/inventory-status` &rarr; Current stock vs reorder thresholds.
- `GET /api/predict-demand/<product_id>?days=7` &rarr; Live ML demand prediction payload.
- `GET /reports/export/sales` &rarr; Downloadable CSV sales ledger.
- `GET /reports/export/inventory` &rarr; Downloadable CSV inventory valuation report.
