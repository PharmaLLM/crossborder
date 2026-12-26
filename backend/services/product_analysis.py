"""Product records and honest aggregates; market evidence is maintained separately."""
import uuid
from models.database import DatabaseManager
from services.customer_service import rows


class ProductAnalysisDB:
    def __init__(self, manager=None):
        self._mgr = manager or DatabaseManager()

    def _get_conn(self):
        return self._mgr._get_conn()

    def add_product(self, name, platform='', price=0, cost=0, category='', currency=None, market='', source=''):
        pid = f'PRD-{uuid.uuid4().hex[:12].upper()}'
        margin = (price-cost)/price*100 if price > 0 else None
        with self._mgr.get_connection() as c:
            c.execute('''INSERT INTO products(product_id,name,platform,price,cost,category,profit_margin,currency,market,source)
                VALUES (?,?,?,?,?,?,?,?,?,?)''', (pid, name, platform, price, cost, category, round(margin, 2) if margin is not None else None, currency, market, source))
            c.commit()
        return pid

    def get_products(self, limit=50, offset=0, category='all', sort_by='created_at'):
        columns = {'created_at', 'profit_margin', 'price', 'cost', 'name'}
        if sort_by not in columns:
            raise ValueError('不支持的商品排序字段')
        query = 'SELECT * FROM products'
        args = []
        if category != 'all':
            query += ' WHERE category=?'
            args.append(category)
        query += f' ORDER BY {sort_by} DESC,id DESC LIMIT ? OFFSET ?'
        items = rows(self._get_conn().execute(query, (*args, limit, offset)))
        return [{**p, 'id': p['product_id'], 'status': 'monitoring',
                 'gross_margin': round((p['price']-p['cost'])/p['price']*100, 2)
                    if p['price'] and p['price'] > 0 and p['cost'] is not None else None} for p in items]

    def get_all_products(self, limit=500):
        return self.get_products(limit)

    def add_trend(self, keyword, platform='', search_volume=0, trend_direction=''):
        with self._mgr.get_connection() as c:
            c.execute('INSERT INTO trend_data(keyword,platform,search_volume,trend_direction) VALUES (?,?,?,?)',
                      (keyword, platform, search_volume, trend_direction))
            c.commit()

    def get_trends(self, platform='', limit=50):
        query = 'SELECT * FROM trend_data'
        params = []
        if platform:
            query += ' WHERE platform=?'
            params.append(platform)
        query += ' ORDER BY recorded_at DESC,id DESC LIMIT ?'
        return rows(self._get_conn().execute(query, (*params, limit)))

    def calculate_profit(self, product_id, revenue, cost, platform_fee=0, shipping_cost=0):
        with self._mgr.get_connection() as c:
            if not c.execute('SELECT 1 FROM products WHERE product_id=?', (product_id,)).fetchone():
                raise LookupError('商品不存在，请使用单位贡献利润测算进行临时计算')
            net = revenue-cost-platform_fee-shipping_cost
            margin = net/revenue*100 if revenue > 0 else None
            c.execute('''INSERT INTO profit_calculations
                (product_id,revenue,cost,platform_fee,shipping_cost,net_profit,profit_margin) VALUES (?,?,?,?,?,?,?)''',
                (product_id, revenue, cost, platform_fee, shipping_cost, round(net, 2), round(margin, 2) if margin is not None else None))
            c.commit()
        return {'revenue': revenue, 'cost': cost, 'platform_fee': platform_fee, 'shipping_cost': shipping_cost,
                'net_profit': round(net, 2), 'profit_margin': round(margin, 2) if margin is not None else None,
                'basis': '旧版简化测算，未包含广告、仓储、售后及支付费用，非完整净利润'}

    def get_stats(self):
        c = self._get_conn()
        total, avg = c.execute('''SELECT COUNT(*),AVG(CASE WHEN price>0 AND cost IS NOT NULL
            THEN (price-cost)/price*100 END) FROM products''').fetchone()
        trending = c.execute("SELECT COUNT(*) FROM trend_data WHERE trend_direction='up'").fetchone()[0]
        avg = round(avg, 1) if avg is not None else None
        return {'total_products': total, 'monitoring_count': total, 'avg_profit_margin': avg,
                'avg_gross_margin': avg, 'trending_count': trending, 'competition_count': None,
                'totalProducts': total, 'avgProfitMargin': avg, 'trendingKeywords': trending,
                'profit_basis': '仅扣采购成本的毛利率，包含亏损商品', 'source': 'local_products/trend_data'}


product_analysis_db = ProductAnalysisDB()
