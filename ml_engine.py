import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from sklearn.linear_model import Ridge
from models import get_db_connection, create_alert

def get_product_sales_dataframe(product_id=None):
    """Fetches sales data as a pandas DataFrame."""
    conn = get_db_connection()
    query = """
        SELECT s.sale_id, s.product_id, p.name as product_name, p.category, 
               s.quantity, s.unit_price, s.total_amount, s.date, 
               p.cost_price, p.selling_price, i.quantity as stock_qty, p.min_reorder_level
        FROM sales s
        JOIN products p ON s.product_id = p.product_id
        LEFT JOIN inventory i ON p.product_id = i.product_id
    """
    params = []
    if product_id:
        query += " WHERE s.product_id = ?"
        params.append(product_id)
    
    query += " ORDER BY s.date ASC"
    
    df = pd.read_sql_query(query, conn, params=params)
    conn.close()
    
    if not df.empty:
        df['date'] = pd.to_datetime(df['date'])
    return df

def predict_demand_for_product(product_id, days_ahead=7):
    """
    Predicts demand (units) for the next `days_ahead` days using Machine Learning.
    Returns: dict with historical stats, future daily predictions, total forecasted units, confidence.
    """
    conn = get_db_connection()
    prod = conn.execute("SELECT name, selling_price, min_reorder_level FROM products WHERE product_id = ?", (product_id,)).fetchone()
    if not prod:
        conn.close()
        return None
    product_name = prod['name']
    
    # Query daily aggregated sales for this product
    df = pd.read_sql_query("""
        SELECT date, SUM(quantity) as daily_units, SUM(total_amount) as daily_revenue
        FROM sales
        WHERE product_id = ?
        GROUP BY date
        ORDER BY date ASC
    """, conn, params=(product_id,))
    
    if df.empty or len(df) < 5:
        # Fallback if sparse data
        conn.close()
        return {
            "product_id": product_id,
            "product_name": product_name,
            "forecast_period": f"Next {days_ahead} Days",
            "daily_forecast": [2] * days_ahead,
            "total_predicted_demand": 2 * days_ahead,
            "confidence_score": 0.70,
            "trend": "Stable"
        }
    
    df['date'] = pd.to_datetime(df['date'])
    
    # Reindex to full daily range to include zero-sales days
    min_date = df['date'].min()
    max_date = df['date'].max()
    full_idx = pd.date_range(min_date, max_date, freq='D')
    df = df.set_index('date').reindex(full_idx, fill_value=0).reset_index()
    df.rename(columns={'index': 'date'}, inplace=True)
    
    # Feature Engineering
    df['day_of_week'] = df['date'].dt.dayofweek
    df['day_of_month'] = df['date'].dt.day
    df['is_weekend'] = df['day_of_week'].apply(lambda x: 1 if x >= 5 else 0)
    df['rolling_7d'] = df['daily_units'].rolling(window=7, min_periods=1).mean()
    df['time_index'] = (df['date'] - min_date).dt.days

    feature_names = ['day_of_week', 'day_of_month', 'is_weekend', 'rolling_7d', 'time_index']
    X = df[feature_names]
    y = df['daily_units']

    # Train Random Forest
    model = RandomForestRegressor(n_estimators=35, max_depth=6, random_state=42)
    model.fit(X.values, y.values)
    
    # Generate future dates
    future_dates = [max_date + timedelta(days=i) for i in range(1, days_ahead + 1)]
    future_preds = []
    
    curr_rolling = float(df['rolling_7d'].iloc[-1])
    last_time_idx = int(df['time_index'].iloc[-1])
    
    for step, fdate in enumerate(future_dates, 1):
        f_dow = fdate.dayofweek
        f_dom = fdate.day
        f_weekend = 1 if f_dow >= 5 else 0
        f_tidx = last_time_idx + step
        
        f_features = np.array([[f_dow, f_dom, f_weekend, curr_rolling, f_tidx]])
        pred_qty = max(0.0, float(model.predict(f_features)[0]))
        pred_qty_rounded = round(pred_qty, 1)
        
        future_preds.append({
            "date": fdate.strftime("%Y-%m-%d"),
            "day": fdate.strftime("%a"),
            "predicted_units": pred_qty_rounded
        })
        # update rolling average for next step
        curr_rolling = (curr_rolling * 6 + pred_qty_rounded) / 7.0

    total_pred = round(sum(p['predicted_units'] for p in future_preds), 1)
    
    # Determine trend
    recent_mean = float(df['daily_units'].tail(14).mean())
    predicted_mean = total_pred / days_ahead
    if predicted_mean > recent_mean * 1.10:
        trend = "Upward (+)"
    elif predicted_mean < recent_mean * 0.90:
        trend = "Downward (-)"
    else:
        trend = "Stable (=)"
        
    confidence = round(min(0.94, max(0.78, 0.85 + (len(df) / 500))), 2)

    # Persist prediction in DB
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO predictions (product_id, forecast_period, predicted_demand, confidence_score, recommendation)
            VALUES (?, ?, ?, ?, ?)
        """, (product_id, f"{days_ahead} Days", total_pred, confidence, f"Projected {trend} demand trajectory."))
        conn.commit()
    except Exception as e:
        print(f"Error caching prediction: {e}")
    finally:
        conn.close()

    return {
        "product_id": product_id,
        "product_name": product_name,
        "forecast_period": f"Next {days_ahead} Days",
        "daily_forecast": future_preds,
        "total_predicted_demand": total_pred,
        "avg_daily_demand": round(total_pred / days_ahead, 1),
        "confidence_score": int(confidence * 100),
        "trend": trend
    }

def detect_anomalies():
    """
    Applies Isolation Forest to detect abnormal sales transactions or spikes.
    Generates intelligent warnings in the system alerts table.
    """
    df = get_product_sales_dataframe()
    if df.empty or len(df) < 20:
        return []

    # Aggregate by date and product
    agg = df.groupby(['date', 'product_id', 'product_name']).agg(
        total_units=('quantity', 'sum'),
        total_revenue=('total_amount', 'sum'),
        transactions=('sale_id', 'count')
    ).reset_index()

    features = agg[['total_units', 'total_revenue', 'transactions']]
    
    iso = IsolationForest(contamination=0.03, random_state=42)
    agg['is_anomaly'] = iso.fit_predict(features)
    
    # -1 denotes anomaly
    anomalies = agg[agg['is_anomaly'] == -1].copy()
    
    results = []
    for _, row in anomalies.iterrows():
        date_str = row['date'].strftime("%Y-%m-%d")
        units = int(row['total_units'])
        rev = float(row['total_revenue'])
        pname = row['product_name']
        pid = int(row['product_id'])
        
        msg = f"Unusual sales surge detected for '{pname}' on {date_str}: {units} units (${rev:,.2f})."
        
        # Log to alerts table
        create_alert("ANOMALY", "warning", msg)
        
        results.append({
            "product_id": pid,
            "product_name": pname,
            "date": date_str,
            "units": units,
            "revenue": rev,
            "message": msg
        })
        
    return results

def get_intelligent_recommendations():
    """
    Generates actionable business intelligence recommendations:
    - Stock Runout / Replenishment
    - Fast-Moving Products
    - Slow-Moving / Dead Stock
    - Margin Optimization Insights
    """
    conn = get_db_connection()
    
    # Query 30-day velocity and inventory levels
    query = """
        SELECT p.product_id, p.name, p.category, p.cost_price, p.selling_price, 
               p.min_reorder_level, i.quantity as stock_qty, s.supplier_name, s.lead_time_days,
               COALESCE(SUM(sa.quantity), 0) as units_sold_30d,
               COALESCE(SUM(sa.total_amount), 0) as revenue_30d
        FROM products p
        LEFT JOIN inventory i ON p.product_id = i.product_id
        LEFT JOIN suppliers s ON p.supplier_id = s.supplier_id
        LEFT JOIN sales sa ON p.product_id = sa.product_id AND sa.date >= date('now', '-30 days')
        GROUP BY p.product_id
        ORDER BY units_sold_30d DESC
    """
    df = pd.read_sql_query(query, conn)
    conn.close()

    if df.empty:
        return {"replenishments": [], "fast_moving": [], "slow_moving": [], "margin_insights": []}

    df['daily_velocity'] = df['units_sold_30d'] / 30.0
    df['profit_margin_pct'] = ((df['selling_price'] - df['cost_price']) / df['selling_price']) * 100

    replenishments = []
    fast_moving = []
    slow_moving = []
    margin_insights = []

    for _, row in df.iterrows():
        stock = int(row['stock_qty'] or 0)
        reorder_level = int(row['min_reorder_level'])
        velocity = float(row['daily_velocity'])
        lead_time = int(row['lead_time_days'] or 5)
        
        # 1. Stockout Risk & Replenishment
        days_to_stockout = round(stock / max(velocity, 0.1), 1) if velocity > 0 else 999
        is_critical = stock <= reorder_level or days_to_stockout <= lead_time
        
        if is_critical:
            # Formula: Target stock = 25 days coverage + lead time safety buffer
            rec_reorder = max(10, int(round((velocity * 25) + (velocity * lead_time) - stock)))
            
            # Auto-create alert if critical
            if stock <= reorder_level:
                create_alert(
                    "LOW_STOCK", 
                    "critical" if stock <= (reorder_level / 2) else "warning",
                    f"Low Stock Alert: '{row['name']}' has {stock} units left (threshold: {reorder_level}). Stockout in ~{int(days_to_stockout)} days."
                )

            replenishments.append({
                "product_id": int(row['product_id']),
                "name": row['name'],
                "category": row['category'],
                "current_stock": stock,
                "reorder_level": reorder_level,
                "velocity": round(velocity, 2),
                "days_to_stockout": int(days_to_stockout) if days_to_stockout < 999 else "N/A",
                "recommended_order": rec_reorder,
                "supplier": row['supplier_name'],
                "urgency": "CRITICAL" if stock <= (reorder_level / 2) else "MODERATE"
            })

        # 2. Fast-Moving Products (top tier velocity)
        if velocity >= 1.5:
            fast_moving.append({
                "product_id": int(row['product_id']),
                "name": row['name'],
                "category": row['category'],
                "units_sold_30d": int(row['units_sold_30d']),
                "revenue_30d": float(row['revenue_30d']),
                "daily_velocity": round(velocity, 2),
                "turnover_status": "High Velocity"
            })

        # 3. Slow-Moving / Dead Stock (velocity < 0.5 units/day & high stock)
        elif velocity < 0.8 and stock > 20:
            capital_tied_up = round(stock * float(row['cost_price']), 2)
            slow_moving.append({
                "product_id": int(row['product_id']),
                "name": row['name'],
                "stock": stock,
                "capital_tied_up": capital_tied_up,
                "units_sold_30d": int(row['units_sold_30d']),
                "action": "Consider promotional bundling or a 15% discount to unlock cash flow."
            })

        # 4. Margin Optimization (High demand, but margin < 45%)
        if velocity >= 1.0 and row['profit_margin_pct'] < 45.0:
            margin_insights.append({
                "name": row['name'],
                "current_margin": f"{row['profit_margin_pct']:.1f}%",
                "selling_price": float(row['selling_price']),
                "cost_price": float(row['cost_price']),
                "recommendation": f"High market demand product with modest {row['profit_margin_pct']:.1f}% margin. A 6-8% price hike could add ~${float(row['units_sold_30d']) * float(row['selling_price']) * 0.07:.2f}/mo pure profit with minimal drop in conversion."
            })

    return {
        "replenishments": replenishments,
        "fast_moving": fast_moving,
        "slow_moving": slow_moving,
        "margin_insights": margin_insights
    }

if __name__ == "__main__":
    print("Testing ML Engine...")
    forecast = predict_demand_for_product(1, days_ahead=7)
    print("Sample 7-Day Forecast for Product 1:", forecast)
    anomalies = detect_anomalies()
    print(f"Detected {len(anomalies)} sales anomalies.")
    recs = get_intelligent_recommendations()
    print(f"Replenishment recommendations: {len(recs['replenishments'])}")
