import json
import time
import re
import csv
import io
from datetime import datetime
from loguru import logger
from models.database import database
from services.platform.registry import platform_registry

CURRENCY_RATES = {
    'USD': 1.0,
    'SGD': 0.74,
    'THB': 0.028,
    'MYR': 0.22,
    'PHP': 0.018,
    'VND': 0.000039,
    'IDR': 0.000063,
    'CNY': 0.14,
    'JPY': 0.0067,
    'KRW': 0.00074,
    'TWD': 0.032,
    'BRL': 0.20,
    'MXN': 0.059,
    'EUR': 1.08,
    'GBP': 1.27,
}

JOB_TYPE_RULE_PREFIX = {
    'sync_orders': 'orders',
    'sync_products': 'products',
    'sync_inventory': 'inventory',
    'sync_reviews': 'reviews',
    'sync_ads': 'ads',
    'custom': 'custom',
}

JOB_TYPE_TABLE_MAP = {
    'sync_orders': 'orders',
    'sync_products': 'products',
    'sync_inventory': 'inventory',
    'sync_reviews': 'reviews',
    'sync_ads': 'ad_campaigns',
    'custom': 'custom',
}

PIPELINE_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS pipeline_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_name TEXT NOT NULL,
    job_type TEXT NOT NULL,
    source TEXT NOT NULL,
    config TEXT DEFAULT '{}',
    schedule TEXT DEFAULT '',
    status TEXT DEFAULT 'idle',
    last_run_at REAL DEFAULT 0,
    last_run_status TEXT DEFAULT '',
    last_run_items INTEGER DEFAULT 0,
    run_count INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    step TEXT NOT NULL,
    status TEXT NOT NULL,
    items_processed INTEGER DEFAULT 0,
    items_failed INTEGER DEFAULT 0,
    error_message TEXT,
    duration_ms INTEGER DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS data_quality_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name TEXT NOT NULL,
    rule_type TEXT NOT NULL,
    field_path TEXT NOT NULL,
    condition TEXT DEFAULT '',
    severity TEXT DEFAULT 'warning',
    enabled INTEGER DEFAULT 1,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS data_lineage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name TEXT NOT NULL,
    record_id TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_id TEXT,
    transform_applied TEXT DEFAULT '',
    created_at REAL NOT NULL
);
"""

PIPELINE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_status ON pipeline_jobs(status);
CREATE INDEX IF NOT EXISTS idx_pipeline_jobs_source ON pipeline_jobs(source);
CREATE INDEX IF NOT EXISTS idx_pipeline_logs_job ON pipeline_logs(job_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_logs_step ON pipeline_logs(step);
CREATE INDEX IF NOT EXISTS idx_pipeline_logs_created ON pipeline_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_data_quality_rules_type ON data_quality_rules(rule_type);
CREATE INDEX IF NOT EXISTS idx_data_lineage_table ON data_lineage(table_name);
CREATE INDEX IF NOT EXISTS idx_data_lineage_record ON data_lineage(record_id);
"""


class DataPipeline:
    def __init__(self):
        self._init_tables()
        self._init_default_rules()

    def _init_tables(self):
        conn = database._get_conn()
        conn.executescript(PIPELINE_TABLES_SQL)
        conn.executescript(PIPELINE_INDEX_SQL)
        conn.commit()
        logger.info("DataPipeline tables initialized")

    def _init_default_rules(self):
        conn = database._get_conn()
        cursor = conn.execute("SELECT COUNT(*) FROM data_quality_rules")
        if cursor.fetchone()[0] > 0:
            return
        now = time.time()
        default_rules = [
            ('orders.order_id not null', 'not_null', 'orders.order_id', '', 'error'),
            ('orders.total_amount > 0', 'range', 'orders.total_amount', '0,', 'error'),
            ('orders.status valid', 'regex', 'orders.status', r'^(pending|shipped|delivered|cancelled|returned|unshipped|partially_shipped|SHIPPED|CANCELLED|COMPLETED|READY_TO_SHIP|TO_CONFIRM_RECEIVE|IN_CANCEL|active|inactive)$', 'warning'),
            ('products.name not null', 'not_null', 'products.name', '', 'error'),
            ('products.price >= 0', 'range', 'products.price', '0,', 'error'),
            ('reviews.rating 1-5', 'range', 'reviews.rating', '1,5', 'error'),
            ('reviews.content not empty', 'not_null', 'reviews.content', '', 'warning'),
            ('inventory.quantity >= 0', 'range', 'inventory.quantity', '0,', 'error'),
            ('inventory.sku not null', 'not_null', 'inventory.sku', '', 'error'),
        ]
        for rule_name, rule_type, field_path, condition, severity in default_rules:
            conn.execute(
                "INSERT INTO data_quality_rules (rule_name, rule_type, field_path, condition, severity, enabled, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                (rule_name, rule_type, field_path, condition, severity, now)
            )
        conn.commit()
        logger.info(f"Initialized {len(default_rules)} default quality rules")

    def create_job(self, job_name, job_type, source, config=None, schedule=''):
        conn = database._get_conn()
        now = time.time()
        config_json = json.dumps(config or {})
        cursor = conn.execute(
            "INSERT INTO pipeline_jobs (job_name, job_type, source, config, schedule, status, created_at) VALUES (?, ?, ?, ?, ?, 'idle', ?)",
            (job_name, job_type, source, config_json, schedule, now)
        )
        conn.commit()
        job_id = cursor.lastrowid
        logger.info(f"Created pipeline job: {job_name} (id={job_id}, type={job_type}, source={source})")
        return job_id

    def list_jobs(self):
        conn = database._get_conn()
        cursor = conn.execute("SELECT * FROM pipeline_jobs ORDER BY id DESC")
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for row in rows:
            try:
                row['config'] = json.loads(row.get('config', '{}'))
            except (json.JSONDecodeError, TypeError):
                row['config'] = {}
        return rows

    def _get_job(self, job_id):
        conn = database._get_conn()
        cursor = conn.execute("SELECT * FROM pipeline_jobs WHERE id = ?", (job_id,))
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return None
        job = dict(zip(columns, row))
        try:
            job['config'] = json.loads(job.get('config', '{}'))
        except (json.JSONDecodeError, TypeError):
            job['config'] = {}
        return job

    def _update_job_status(self, job_id, status):
        conn = database._get_conn()
        conn.execute(
            "UPDATE pipeline_jobs SET status = ? WHERE id = ?",
            (status, job_id)
        )
        conn.commit()

    def _update_job_completion(self, job_id, status, items_processed, items_failed):
        conn = database._get_conn()
        now = time.time()
        if status == 'error':
            run_status = 'error'
        elif items_failed == 0 and items_processed > 0:
            run_status = 'success'
        elif items_processed > 0 and items_failed > 0:
            run_status = 'partial'
        else:
            run_status = 'failed'
        conn.execute(
            "UPDATE pipeline_jobs SET status = ?, last_run_at = ?, last_run_status = ?, last_run_items = ?, run_count = run_count + 1 WHERE id = ?",
            (status, now, run_status, items_processed, job_id)
        )
        conn.commit()

    def _log_step(self, job_id, step, status, items_processed=0, items_failed=0, error_message='', duration_ms=0):
        conn = database._get_conn()
        now = time.time()
        conn.execute(
            "INSERT INTO pipeline_logs (job_id, step, status, items_processed, items_failed, error_message, duration_ms, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, step, status, items_processed, items_failed, error_message or None, duration_ms, now)
        )
        conn.commit()

    async def run_job(self, job_id):
        job = self._get_job(job_id)
        if not job:
            return {'job_id': job_id, 'status': 'error', 'items_processed': 0, 'items_failed': 0, 'duration_ms': 0, 'error': 'Job not found'}
        if job['status'] == 'running':
            return {'job_id': job_id, 'status': 'skipped', 'items_processed': 0, 'items_failed': 0, 'duration_ms': 0, 'error': 'Job already running'}
        self._update_job_status(job_id, 'running')
        total_start = time.time()
        total_processed = 0
        total_failed = 0
        try:
            step_start = time.time()
            raw_data = await self._extract(job)
            duration_ms = int((time.time() - step_start) * 1000)
            self._log_step(job_id, 'extract', 'completed', len(raw_data), 0, '', duration_ms)

            step_start = time.time()
            valid_data, invalid_data = self._validate(raw_data, job['job_type'])
            duration_ms = int((time.time() - step_start) * 1000)
            self._log_step(job_id, 'validate', 'completed', len(valid_data), len(invalid_data), '', duration_ms)

            step_start = time.time()
            transformed_data = self._transform(valid_data, job['job_type'])
            duration_ms = int((time.time() - step_start) * 1000)
            self._log_step(job_id, 'transform', 'completed', len(transformed_data), 0, '', duration_ms)

            step_start = time.time()
            loaded_count = self._load(transformed_data, job['job_type'], job.get('source', ''), job.get('config', {}))
            duration_ms = int((time.time() - step_start) * 1000)
            self._log_step(job_id, 'load', 'completed', loaded_count, 0, '', duration_ms)

            total_duration = int((time.time() - total_start) * 1000)
            total_processed = loaded_count
            total_failed = len(invalid_data)
            self._update_job_completion(job_id, 'idle', total_processed, total_failed)
            logger.info(f"Pipeline job {job_id} completed: {total_processed} processed, {total_failed} failed, {total_duration}ms")
            return {
                'job_id': job_id,
                'status': 'completed',
                'items_processed': total_processed,
                'items_failed': total_failed,
                'duration_ms': total_duration,
            }
        except Exception as e:
            total_duration = int((time.time() - total_start) * 1000)
            self._log_step(job_id, 'pipeline', 'failed', 0, 0, str(e), total_duration)
            self._update_job_completion(job_id, 'error', 0, 0)
            logger.error(f"Pipeline job {job_id} failed: {e}")
            return {
                'job_id': job_id,
                'status': 'error',
                'items_processed': 0,
                'items_failed': 0,
                'duration_ms': total_duration,
                'error': str(e),
            }

    async def run_all_pending(self):
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, schedule, last_run_at FROM pipeline_jobs WHERE enabled = 1 AND status = 'idle'"
        )
        now = time.time()
        job_ids = []
        for row in cursor.fetchall():
            job_id, schedule, last_run_at = row
            if schedule:
                try:
                    interval = int(schedule)
                    if interval > 0 and (now - (last_run_at or 0)) < interval:
                        continue
                except ValueError:
                    pass
            job_ids.append(job_id)
        results = []
        for job_id in job_ids:
            result = await self.run_job(job_id)
            results.append(result)
        logger.info(f"Run all pending: {len(results)} jobs executed")
        return results

    async def _extract(self, job):
        source = job.get('source', '')
        config = job.get('config', {})
        job_type = job.get('job_type', '')

        if source == 'platform_api':
            platform_name = config.get('platform', '')
            if not platform_name:
                raise ValueError("请选择同步平台")
            adapter = platform_registry.get(platform_name)
            if not adapter:
                raise ValueError(f"未找到平台连接: {platform_name}")
            limit = config.get('limit', 50)
            if job_type == 'sync_orders':
                return await adapter.get_orders(limit=limit)
            elif job_type == 'sync_products':
                return await adapter.get_products(limit=limit)
            elif job_type == 'sync_inventory':
                skus = config.get('skus')
                return await adapter.get_inventory(skus=skus)
            elif job_type == 'sync_reviews':
                product_id = config.get('product_id')
                return await adapter.get_reviews(product_id=product_id, limit=limit)
            elif job_type == 'sync_ads':
                return await adapter.get_ad_campaigns()
            else:
                logger.warning(f"Unknown job type for platform_api extract: {job_type}")
                return []

        elif source == 'file':
            file_path = config.get('file_path', '')
            if not file_path:
                logger.warning("No file_path specified in config for file source")
                return []
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                if file_path.endswith('.json'):
                    data = json.loads(content)
                    return data if isinstance(data, list) else [data]
                elif file_path.endswith('.csv'):
                    reader = csv.DictReader(io.StringIO(content))
                    return list(reader)
                else:
                    logger.warning(f"Unsupported file format: {file_path}")
                    return []
            except Exception as e:
                raise ValueError(f"导入文件读取失败: {e}") from e

        elif source == 'manual':
            return []

        else:
            logger.warning(f"Unknown source type: {source}")
            return []

    def _validate(self, data, job_type):
        if not data:
            return [], []
        conn = database._get_conn()
        cursor = conn.execute("SELECT * FROM data_quality_rules WHERE enabled = 1")
        columns = [desc[0] for desc in cursor.description]
        rules = [dict(zip(columns, row)) for row in cursor.fetchall()]
        rule_prefix = JOB_TYPE_RULE_PREFIX.get(job_type, '')
        applicable_rules = [r for r in rules if r['field_path'].startswith(f"{rule_prefix}.")]
        if not applicable_rules:
            return data, []
        unique_rules = [r for r in applicable_rules if r['rule_type'] == 'unique']
        unique_checks = {}
        for rule in unique_rules:
            _, field_name = rule['field_path'].split('.', 1)
            values = [str(rec.get(field_name, '')) for rec in data if rec.get(field_name) is not None]
            seen = {}
            for v in values:
                seen[v] = seen.get(v, 0) + 1
            unique_checks[rule['field_path']] = seen
        valid_records = []
        invalid_records = []
        for record in data:
            is_valid = True
            reasons = []
            for rule in applicable_rules:
                if rule['rule_type'] == 'unique':
                    _, field_name = rule['field_path'].split('.', 1)
                    value = str(record.get(field_name, ''))
                    if unique_checks.get(rule['field_path'], {}).get(value, 0) > 1:
                        is_valid = False
                        reasons.append(f"{rule['field_path']} not unique: {value}")
                    continue
                passed = self._check_rule(record, rule)
                if not passed:
                    is_valid = False
                    reasons.append(f"{rule['field_path']} failed {rule['rule_type']}: {rule.get('condition', '')}")
            if is_valid:
                valid_records.append(record)
            else:
                invalid_records.append({**record, '_validation_errors': reasons})
        return valid_records, invalid_records

    def _check_rule(self, record, rule):
        field_path = rule['field_path']
        if '.' in field_path:
            _, field_name = field_path.split('.', 1)
        else:
            field_name = field_path
        value = record.get(field_name)
        rule_type = rule['rule_type']
        condition = rule.get('condition', '')

        if rule_type == 'not_null':
            if value is None:
                return False
            if isinstance(value, str) and value.strip() == '':
                return False
            return True

        elif rule_type == 'range':
            if value is None:
                return False
            try:
                num_value = float(value)
            except (ValueError, TypeError):
                return False
            if not condition:
                return True
            parts = condition.split(',')
            if parts[0].strip():
                min_val = float(parts[0].strip())
                if num_value < min_val:
                    return False
            if len(parts) > 1 and parts[1].strip():
                max_val = float(parts[1].strip())
                if num_value > max_val:
                    return False
            return True

        elif rule_type == 'regex':
            if value is None:
                return False
            try:
                return bool(re.match(condition, str(value)))
            except re.error:
                return False

        elif rule_type == 'unique':
            return True

        elif rule_type == 'custom':
            return True

        return True

    def _transform(self, data, job_type):
        if not data:
            return []
        transforms_applied = []
        transformed = []
        seen_keys = set()

        for record in data:
            rec = dict(record)

            # Keep source currency; hard-coded exchange rates must not change business amounts.
            if rec.get('currency'):
                rec['currency'] = str(rec['currency']).upper()
            if job_type == 'sync_orders':
                rec.setdefault('total_amount', rec.get('total'))
                rec.setdefault('customer_id', rec.get('customer', ''))
                rec.setdefault('order_date', rec.get('created_at'))

            for field in ['created_at', 'updated_at', 'timestamp', 'start_date', 'end_date', 'recorded_at']:
                if field in rec and rec[field] is not None:
                    val = rec[field]
                    if isinstance(val, str):
                        try:
                            dt = datetime.fromisoformat(val.replace('Z', '+00:00'))
                            rec[field] = dt.isoformat()
                            if 'date_iso' not in transforms_applied:
                                transforms_applied.append('date_iso')
                        except (ValueError, AttributeError):
                            pass

            if job_type == 'sync_products':
                if 'product_name' in rec and 'name' not in rec:
                    rec['name'] = rec['product_name']
                elif 'name' in rec and 'product_name' not in rec:
                    rec['product_name'] = rec['name']

            elif job_type == 'sync_inventory':
                if 'product_id' not in rec and 'sku' in rec:
                    rec['product_id'] = rec['sku']

            dedup_key = None
            platform = rec.get('platform', '')
            for id_field in ['order_id', 'product_id', 'review_id', 'campaign_id', 'sku']:
                if id_field in rec and rec[id_field]:
                    dedup_key = f"{platform}:{rec[id_field]}:{rec.get('warehouse', '') if job_type == 'sync_inventory' else ''}"
                    break
            if dedup_key:
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

            defaults = {
                'platform': '',
                'status': 'active',
                'currency': 'USD',
            }
            for key, default_val in defaults.items():
                if key not in rec or rec[key] is None:
                    rec[key] = default_val

            rec['_transforms'] = ','.join(transforms_applied) if transforms_applied else ''
            transformed.append(rec)

        return transformed

    def _load(self, data, job_type, source='', config=None):
        if not data:
            return 0
        conn = database._get_conn()
        loaded = 0
        now = time.time()
        source_type = source
        source_id = ''
        if config:
            source_id = config.get('platform', config.get('file_path', ''))

        if job_type == 'sync_products':
            for rec in data:
                product_id = rec.get('product_id', '')
                if not product_id:
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO products (product_id, name, platform, price, cost, category, rating, reviews_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                    (
                        product_id,
                        rec.get('name', rec.get('product_name', '')),
                        rec.get('platform', ''),
                        rec.get('price'),
                        rec.get('cost'),
                        rec.get('category'),
                        rec.get('rating'),
                        rec.get('reviews_count'),
                    )
                )
                conn.execute(
                    "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ('products', product_id, source_type, source_id, rec.get('_transforms', ''), now)
                )
                loaded += 1
            conn.commit()

        elif job_type == 'sync_inventory':
            for rec in data:
                product_id = rec.get('product_id', rec.get('sku', ''))
                if not product_id:
                    continue
                cursor = conn.execute(
                    "SELECT id FROM inventory WHERE product_id = ? AND COALESCE(warehouse, '') = ?",
                    (product_id, rec.get('warehouse') or ''),
                )
                existing = cursor.fetchone()
                if existing:
                    conn.execute(
                        "UPDATE inventory SET product_name = ?, quantity = ?, reorder_point = ?, warehouse = ?, status = ?, updated_at = datetime('now') WHERE id = ?",
                        (
                            rec.get('product_name', ''),
                            rec.get('quantity', 0),
                            rec.get('reorder_point', 10),
                            rec.get('warehouse'),
                            rec.get('status', 'ok'),
                            existing[0],
                        )
                    )
                else:
                    conn.execute(
                        "INSERT INTO inventory (product_id, product_name, quantity, reorder_point, warehouse, status, updated_at) VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
                        (
                            product_id,
                            rec.get('product_name', ''),
                            rec.get('quantity', 0),
                            rec.get('reorder_point', 10),
                            rec.get('warehouse'),
                            rec.get('status', 'ok'),
                        )
                    )
                conn.execute(
                    "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ('inventory', product_id, source_type, source_id, rec.get('_transforms', ''), now)
                )
                loaded += 1
            conn.commit()

        elif job_type == 'sync_ads':
            for rec in data:
                campaign_id = rec.get('campaign_id', '')
                if not campaign_id:
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO ad_campaigns (campaign_id, name, platform, budget, status, start_date, end_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                    (
                        campaign_id,
                        rec.get('name', ''),
                        rec.get('platform', ''),
                        rec.get('budget'),
                        rec.get('status', 'active'),
                        rec.get('start_date'),
                        rec.get('end_date'),
                    )
                )
                conn.execute(
                    "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ('ad_campaigns', campaign_id, source_type, source_id, rec.get('_transforms', ''), now)
                )
                loaded += 1
                if all(k in rec for k in ['impressions', 'clicks', 'spend']):
                    date_str = rec.get('date', time.strftime('%Y-%m-%d'))
                    conn.execute(
                        "INSERT INTO ad_metrics (campaign_id, date, impressions, clicks, spend, conversions, revenue, acos, roas, ctr, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                        (
                            campaign_id,
                            date_str,
                            rec.get('impressions', 0),
                            rec.get('clicks', 0),
                            rec.get('spend', 0),
                            rec.get('conversions', 0),
                            rec.get('revenue', 0),
                            rec.get('acos'),
                            rec.get('roas'),
                            rec.get('ctr'),
                        )
                    )
            conn.commit()

        elif job_type == 'sync_orders':
            for rec in data:
                order_id = rec.get('order_id', '')
                if not order_id:
                    continue
                conn.execute(
                    "INSERT OR REPLACE INTO orders (order_id, customer_id, product_id, product_name, platform, quantity, total_amount, currency, status, shipping_address, tracking_number, order_date, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
                    (
                        order_id,
                        rec.get('customer_id', ''),
                        rec.get('product_id'),
                        rec.get('product_name'),
                        rec.get('platform', ''),
                        rec.get('quantity', 1),
                        rec.get('total_amount'),
                        rec.get('currency', 'USD'),
                        rec.get('status', 'pending'),
                        rec.get('shipping_address'),
                        rec.get('tracking_number'),
                        rec.get('order_date'),
                    )
                )
                conn.execute(
                    "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    ('orders', order_id, source_type, source_id, rec.get('_transforms', ''), now)
                )
                loaded += 1
            conn.commit()

        elif job_type == 'sync_reviews':
            # 同时写入 VectorStore 的 comments 表和 data_lineage 表
            from models.database import vector_store
            vec_conn = vector_store._get_conn()
            try:
                for rec in data:
                    review_id = rec.get('review_id', '')
                    if not review_id:
                        continue
                    content = rec.get('content', '')
                    if not content:
                        continue
                    # 写入 comments 表
                    vec_conn.execute(
                        """INSERT OR REPLACE INTO comments
                           (id, platform, author, content, language, sentiment, timestamp)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (
                            review_id,
                            rec.get('platform', 'unknown'),
                            rec.get('author', rec.get('user_name', 'anonymous')),
                            content,
                            rec.get('language', 'en'),
                            rec.get('sentiment', 'neutral'),
                            rec.get('created_at', now),
                        ),
                    )
                    # 写入血缘记录
                    conn.execute(
                        "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                        ('reviews', review_id, source_type, source_id, rec.get('_transforms', ''), now)
                    )
                    loaded += 1
                vec_conn.commit()
                conn.commit()
            finally:
                vec_conn.close()

        else:
            for rec in data:
                record_id = rec.get('id', rec.get('product_id', rec.get('order_id', rec.get('review_id', rec.get('campaign_id', str(id(rec)))))))
                conn.execute(
                    "INSERT INTO data_lineage (table_name, record_id, source_type, source_id, transform_applied, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (JOB_TYPE_TABLE_MAP.get(job_type, 'custom'), str(record_id), source_type, source_id, rec.get('_transforms', ''), now)
                )
                loaded += 1
            conn.commit()

        logger.info(f"Loaded {loaded} records for job_type={job_type}")
        return loaded

    def add_quality_rule(self, rule_name, rule_type, field_path, condition='', severity='warning'):
        conn = database._get_conn()
        now = time.time()
        cursor = conn.execute(
            "INSERT INTO data_quality_rules (rule_name, rule_type, field_path, condition, severity, enabled, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
            (rule_name, rule_type, field_path, condition, severity, now)
        )
        conn.commit()
        rule_id = cursor.lastrowid
        logger.info(f"Added quality rule: {rule_name} (id={rule_id})")
        return rule_id

    def list_quality_rules(self):
        conn = database._get_conn()
        cursor = conn.execute("SELECT * FROM data_quality_rules ORDER BY id DESC")
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def remove_quality_rule(self, rule_id):
        conn = database._get_conn()
        conn.execute("DELETE FROM data_quality_rules WHERE id = ?", (rule_id,))
        conn.commit()
        logger.info(f"Removed quality rule id={rule_id}")

    def get_job_history(self, job_id=None, limit=20):
        conn = database._get_conn()
        if job_id:
            cursor = conn.execute(
                "SELECT * FROM pipeline_logs WHERE job_id = ? ORDER BY created_at DESC LIMIT ?",
                (job_id, limit)
            )
        else:
            cursor = conn.execute(
                "SELECT * FROM pipeline_logs ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_data_lineage(self, table_name=None, record_id=None):
        conn = database._get_conn()
        query = "SELECT * FROM data_lineage WHERE 1=1"
        params = []
        if table_name:
            query += " AND table_name = ?"
            params.append(table_name)
        if record_id:
            query += " AND record_id = ?"
            params.append(record_id)
        query += " ORDER BY created_at DESC LIMIT 100"
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_quality_report(self):
        conn = database._get_conn()
        cursor = conn.execute("SELECT COUNT(*) FROM data_quality_rules")
        total_rules = cursor.fetchone()[0]
        cursor = conn.execute("SELECT COUNT(*) FROM data_quality_rules WHERE enabled = 1")
        enabled_rules = cursor.fetchone()[0]
        cursor = conn.execute("SELECT COUNT(*) FROM pipeline_logs WHERE created_at > ?", (time.time() - 86400,))
        recent_runs = cursor.fetchone()[0]
        cursor = conn.execute("SELECT COUNT(*) FROM pipeline_logs WHERE status = 'failed' AND created_at > ?", (time.time() - 86400,))
        recent_failures = cursor.fetchone()[0]
        tables_info = {}
        for table_name in ['products', 'inventory', 'ad_campaigns', 'ad_metrics']:
            try:
                cursor = conn.execute(f"SELECT COUNT(*) FROM {table_name}")
                count = cursor.fetchone()[0]
                cursor = conn.execute(
                    "SELECT MAX(created_at) FROM data_lineage WHERE table_name = ?",
                    (table_name,)
                )
                last_sync_row = cursor.fetchone()
                last_sync = last_sync_row[0] if last_sync_row and last_sync_row[0] else None
                tables_info[table_name] = {
                    'total_records': count,
                    'last_sync': last_sync,
                }
            except Exception:
                tables_info[table_name] = {'total_records': 0, 'last_sync': None}
        return {
            'total_rules': total_rules,
            'enabled_rules': enabled_rules,
            'recent_runs_24h': recent_runs,
            'recent_failures_24h': recent_failures,
            'tables': tables_info,
        }


data_pipeline = DataPipeline()
