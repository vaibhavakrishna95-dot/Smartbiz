import os
import unittest
from app import app
from models import init_db
from seed_data import seed_database

class SmartBizSmokeTest(unittest.TestCase):
    def setUp(self):
        app.config['TESTING'] = True
        app.config['SECRET_KEY'] = 'test-secret'
        self.client = app.test_client()

    def test_routes_and_auth(self):
        # 1. Login page loads
        res = self.client.get('/login')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"SmartBiz", res.data)
        print("[PASS] /login page loaded successfully.")

        # 2. Authenticate as Admin
        res = self.client.post('/login', data={'username': 'admin', 'password': 'admin123'}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Executive Operations Dashboard", res.data)
        print("[PASS] Admin authentication successful, redirected to /dashboard.")

        # 3. Test Dashboard KPI & Content
        res = self.client.get('/dashboard')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"30-Day Revenue", res.data)
        print("[PASS] /dashboard rendered correctly.")

        # 4. Test Sales page
        res = self.client.get('/sales')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Recorded Sales Ledger", res.data)
        print("[PASS] /sales rendered correctly.")

        # 5. Test Inventory page
        res = self.client.get('/inventory')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Warehouse Stock Catalog", res.data)
        print("[PASS] /inventory rendered correctly.")

        # 6. Test Orders page
        res = self.client.get('/orders')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Orders List", res.data)
        print("[PASS] /orders rendered correctly.")

        # 7. Test Analytics & ML page
        res = self.client.get('/analytics')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Machine Learning Sales & Demand Forecasting", res.data)
        self.assertIn(b"Smart Replenishment Recommendations", res.data)
        print("[PASS] /analytics & ML engine rendered correctly.")

        # 8. Test Alerts Hub
        res = self.client.get('/alerts')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Operational Alert & Notification Center", res.data)
        print("[PASS] /alerts rendered correctly.")

        # 9. Test Employees page (Admin role)
        res = self.client.get('/employees')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Employee & Access Management", res.data)
        print("[PASS] /employees rendered correctly.")

        # 10. Test Reports page
        res = self.client.get('/reports')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Business Intelligence & Performance Reports", res.data)
        print("[PASS] /reports rendered correctly.")

        # 11. Test REST API endpoints
        res_trend = self.client.get('/api/sales-trend')
        self.assertEqual(res_trend.status_code, 200)
        self.assertIn('revenues', res_trend.get_json())
        print("[PASS] /api/sales-trend returned valid JSON.")

        res_cat = self.client.get('/api/category-distribution')
        self.assertEqual(res_cat.status_code, 200)
        self.assertIn('labels', res_cat.get_json())
        print("[PASS] /api/category-distribution returned valid JSON.")

        res_pred = self.client.get('/api/predict-demand/1?days=7')
        self.assertEqual(res_pred.status_code, 200)
        self.assertIn('total_predicted_demand', res_pred.get_json())
        print("[PASS] /api/predict-demand/1 returned ML forecast.")

        # 12. Test CSV export
        res_csv = self.client.get('/reports/export/sales')
        self.assertEqual(res_csv.status_code, 200)
        self.assertEqual(res_csv.content_type, 'text/csv; charset=utf-8')
        print("[PASS] /reports/export/sales CSV download verified.")

if __name__ == '__main__':
    unittest.main()
