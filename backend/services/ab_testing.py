import json
import time
import math
import hashlib
from loguru import logger
from models.database import database


AB_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS ab_experiments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    test_type TEXT NOT NULL,
    status TEXT DEFAULT 'draft',
    traffic_split TEXT DEFAULT '{"control": 50, "treatment": 50}',
    start_at REAL,
    end_at REAL,
    winning_variant TEXT,
    confidence REAL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS ab_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    variant_name TEXT NOT NULL,
    variant_type TEXT DEFAULT 'control',
    content TEXT NOT NULL,
    metadata TEXT DEFAULT '{}',
    impressions INTEGER DEFAULT 0,
    clicks INTEGER DEFAULT 0,
    conversions INTEGER DEFAULT 0,
    revenue REAL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS ab_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id INTEGER NOT NULL,
    variant_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    event_data TEXT DEFAULT '{}',
    created_at REAL NOT NULL
);
"""

AB_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_ab_variants_experiment ON ab_variants(experiment_id);
CREATE INDEX IF NOT EXISTS idx_ab_events_experiment ON ab_events(experiment_id);
CREATE INDEX IF NOT EXISTS idx_ab_events_variant ON ab_events(variant_id);
CREATE INDEX IF NOT EXISTS idx_ab_experiments_status ON ab_experiments(status);
"""

VALID_TEST_TYPES = {'listing_title', 'ad_copy', 'hook', 'product_image', 'pricing'}
VALID_STATUSES = {'draft', 'running', 'paused', 'completed', 'stopped'}
VALID_VARIANT_TYPES = {'control', 'treatment'}
VALID_EVENT_TYPES = {'impression', 'click', 'conversion', 'revenue'}


class ABTestManager:

    def __init__(self):
        self._ensure_tables()

    def _ensure_tables(self):
        conn = database._get_conn()
        conn.executescript(AB_TABLES_SQL)
        conn.executescript(AB_INDEX_SQL)
        conn.commit()
        logger.info("AB testing tables ensured")

    def create_experiment(self, name: str, test_type: str, description: str = '',
                          traffic_split: dict = None) -> int:
        if test_type not in VALID_TEST_TYPES:
            raise ValueError(f"Invalid test_type: {test_type}. Must be one of {VALID_TEST_TYPES}")
        if traffic_split is None:
            traffic_split = {"control": 50, "treatment": 50}
        conn = database._get_conn()
        now = time.time()
        cursor = conn.execute(
            """INSERT INTO ab_experiments (name, description, test_type, status, traffic_split, created_at)
               VALUES (?, ?, ?, 'draft', ?, ?)""",
            (name, description, test_type, json.dumps(traffic_split), now)
        )
        conn.commit()
        experiment_id = cursor.lastrowid
        logger.info(f"Created AB experiment: {name} (id={experiment_id}, type={test_type})")
        return experiment_id

    def add_variant(self, experiment_id: int, variant_name: str, content: str,
                    variant_type: str = 'treatment', metadata: dict = None) -> int:
        if variant_type not in VALID_VARIANT_TYPES:
            raise ValueError(f"Invalid variant_type: {variant_type}. Must be one of {VALID_VARIANT_TYPES}")

        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT id, status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[1] not in ('draft', 'paused'):
            raise ValueError(f"Cannot add variant to experiment with status '{exp[1]}'")

        if variant_type == 'treatment':
            cursor = conn.execute(
                "SELECT id FROM ab_variants WHERE experiment_id = ? AND variant_type = 'control'",
                (experiment_id,)
            )
            if not cursor.fetchone():
                raise ValueError("Control variant must be added before treatment variants")

        cursor = conn.execute(
            "SELECT id FROM ab_variants WHERE experiment_id = ? AND variant_name = ?",
            (experiment_id, variant_name)
        )
        if cursor.fetchone():
            raise ValueError(f"Variant '{variant_name}' already exists in experiment {experiment_id}")

        now = time.time()
        meta_json = json.dumps(metadata) if metadata else '{}'
        cursor = conn.execute(
            """INSERT INTO ab_variants (experiment_id, variant_name, variant_type, content, metadata, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (experiment_id, variant_name, variant_type, content, meta_json, now)
        )
        conn.commit()
        variant_id = cursor.lastrowid
        logger.info(f"Added variant '{variant_name}' ({variant_type}) to experiment {experiment_id}")
        return variant_id

    def start_experiment(self, experiment_id: int) -> bool:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[0] not in ('draft', 'paused'):
            raise ValueError(f"Cannot start experiment with status '{exp[0]}'")

        cursor = conn.execute(
            "SELECT COUNT(*) FROM ab_variants WHERE experiment_id = ?",
            (experiment_id,)
        )
        variant_count = cursor.fetchone()[0]
        if variant_count < 2:
            raise ValueError(f"Experiment must have at least 2 variants, currently has {variant_count}")

        now = time.time()
        conn.execute(
            "UPDATE ab_experiments SET status = 'running', start_at = ? WHERE id = ?",
            (now, experiment_id)
        )
        conn.commit()
        logger.info(f"Started AB experiment {experiment_id}")
        return True

    def pause_experiment(self, experiment_id: int) -> bool:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[0] != 'running':
            raise ValueError(f"Cannot pause experiment with status '{exp[0]}'")

        conn.execute(
            "UPDATE ab_experiments SET status = 'paused' WHERE id = ?",
            (experiment_id,)
        )
        conn.commit()
        logger.info(f"Paused AB experiment {experiment_id}")
        return True

    def stop_experiment(self, experiment_id: int) -> bool:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[0] not in ('running', 'paused'):
            raise ValueError(f"Cannot stop experiment with status '{exp[0]}'")

        now = time.time()
        conn.execute(
            "UPDATE ab_experiments SET status = 'stopped', end_at = ? WHERE id = ?",
            (now, experiment_id)
        )
        conn.commit()
        logger.info(f"Stopped AB experiment {experiment_id}")
        return True

    def record_event(self, experiment_id: int, variant_name: str, event_type: str,
                     event_data: dict = None):
        if event_type not in VALID_EVENT_TYPES:
            raise ValueError(f"Invalid event_type: {event_type}. Must be one of {VALID_EVENT_TYPES}")

        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT id FROM ab_variants WHERE experiment_id = ? AND variant_name = ?",
            (experiment_id, variant_name)
        )
        variant = cursor.fetchone()
        if not variant:
            raise ValueError(f"Variant '{variant_name}' not found in experiment {experiment_id}")
        variant_id = variant[0]

        now = time.time()
        data_json = json.dumps(event_data) if event_data else '{}'
        conn.execute(
            """INSERT INTO ab_events (experiment_id, variant_id, event_type, event_data, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (experiment_id, variant_id, event_type, data_json, now)
        )

        if event_type == 'impression':
            conn.execute(
                "UPDATE ab_variants SET impressions = impressions + 1 WHERE id = ?",
                (variant_id,)
            )
        elif event_type == 'click':
            conn.execute(
                "UPDATE ab_variants SET clicks = clicks + 1 WHERE id = ?",
                (variant_id,)
            )
        elif event_type == 'conversion':
            conn.execute(
                "UPDATE ab_variants SET conversions = conversions + 1 WHERE id = ?",
                (variant_id,)
            )
        elif event_type == 'revenue':
            revenue_value = 0
            if event_data and 'value' in event_data:
                revenue_value = float(event_data['value'])
            conn.execute(
                "UPDATE ab_variants SET revenue = revenue + ? WHERE id = ?",
                (revenue_value, variant_id)
            )

        conn.commit()
        logger.debug(f"Recorded {event_type} event for variant '{variant_name}' in experiment {experiment_id}")

    def assign_variant(self, experiment_id: int, user_id: str) -> str:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT traffic_split, status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[1] != 'running':
            raise ValueError(f"Experiment {experiment_id} is not running")

        traffic_split = json.loads(exp[0])

        cursor = conn.execute(
            "SELECT variant_name FROM ab_variants WHERE experiment_id = ? ORDER BY id",
            (experiment_id,)
        )
        variants = [row[0] for row in cursor.fetchall()]
        if not variants:
            raise ValueError(f"No variants found for experiment {experiment_id}")

        hash_input = f"{experiment_id}:{user_id}"
        hash_value = int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
        bucket = hash_value % 100

        cumulative = 0
        for variant_name in variants:
            split_pct = traffic_split.get(variant_name, 0)
            cumulative += split_pct
            if bucket < cumulative:
                return variant_name

        return variants[0]

    def get_results(self, experiment_id: int) -> dict:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT * FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        exp_row = cursor.fetchone()
        if not exp_row:
            raise ValueError(f"Experiment {experiment_id} not found")
        experiment = dict(zip(columns, exp_row))

        cursor = conn.execute(
            "SELECT * FROM ab_variants WHERE experiment_id = ? ORDER BY id",
            (experiment_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        variants = [dict(zip(columns, row)) for row in cursor.fetchall()]

        variant_metrics = []
        for v in variants:
            impressions = v['impressions'] or 0
            clicks = v['clicks'] or 0
            conversions = v['conversions'] or 0
            revenue = v['revenue'] or 0

            ctr = clicks / impressions if impressions > 0 else 0
            conversion_rate = conversions / impressions if impressions > 0 else 0
            revenue_per_impression = revenue / impressions if impressions > 0 else 0
            revenue_per_conversion = revenue / conversions if conversions > 0 else 0

            variant_metrics.append({
                'id': v['id'],
                'variant_name': v['variant_name'],
                'variant_type': v['variant_type'],
                'content': v['content'],
                'metadata': json.loads(v['metadata']) if v['metadata'] else {},
                'impressions': impressions,
                'clicks': clicks,
                'conversions': conversions,
                'revenue': revenue,
                'ctr': round(ctr, 6),
                'conversion_rate': round(conversion_rate, 6),
                'revenue_per_impression': round(revenue_per_impression, 6),
                'revenue_per_conversion': round(revenue_per_conversion, 2),
            })

        control = None
        treatments = []
        for vm in variant_metrics:
            if vm['variant_type'] == 'control':
                control = vm
            else:
                treatments.append(vm)

        statistical_significance = {}
        if control and treatments:
            for treatment in treatments:
                chi2_result = self._chi_squared_test(
                    control['conversions'], control['impressions'],
                    treatment['conversions'], treatment['impressions']
                )
                z_result = self._z_test_rate(
                    control['ctr'], control['impressions'],
                    treatment['ctr'], treatment['impressions']
                )
                statistical_significance[treatment['variant_name']] = {
                    'chi_squared': chi2_result,
                    'z_test': z_result,
                }

        winning_variant = None
        confidence = 0
        if control and treatments:
            best_treatment = None
            best_rate = control['conversion_rate']
            for treatment in treatments:
                if treatment['conversion_rate'] > best_rate:
                    best_rate = treatment['conversion_rate']
                    best_treatment = treatment

            if best_treatment:
                sig = statistical_significance.get(best_treatment['variant_name'], {})
                chi2_sig = sig.get('chi_squared', {}).get('significant', False)
                z_sig = sig.get('z_test', {}).get('significant', False)

                if chi2_sig or z_sig:
                    winning_variant = best_treatment['variant_name']
                    p_values = []
                    if sig.get('chi_squared', {}).get('p_value') is not None:
                        p_values.append(sig['chi_squared']['p_value'])
                    if sig.get('z_test', {}).get('p_value') is not None:
                        p_values.append(sig['z_test']['p_value'])
                    min_p = min(p_values) if p_values else 1
                    confidence = 1 - min_p

        recommendation = "Insufficient data to determine a winner"
        if winning_variant and confidence > 0.95:
            recommendation = f"Variant '{winning_variant}' is the winner with {confidence:.1%} confidence. Recommend deploying this variant."
        elif winning_variant and confidence > 0.90:
            recommendation = f"Variant '{winning_variant}' shows promising results with {confidence:.1%} confidence. Continue testing for higher confidence."
        elif control and treatments:
            total_impressions = sum(v['impressions'] for v in variant_metrics)
            if total_impressions < 100:
                recommendation = "Not enough data. Continue running the experiment to collect more samples."
            else:
                recommendation = "No statistically significant winner found. Consider running the experiment longer or increasing traffic."

        return {
            'experiment': {
                'id': experiment['id'],
                'name': experiment['name'],
                'description': experiment['description'],
                'test_type': experiment['test_type'],
                'status': experiment['status'],
                'traffic_split': json.loads(experiment['traffic_split']),
                'start_at': experiment['start_at'],
                'end_at': experiment['end_at'],
                'created_at': experiment['created_at'],
            },
            'variants': variant_metrics,
            'metrics': {
                'total_impressions': sum(v['impressions'] for v in variant_metrics),
                'total_clicks': sum(v['clicks'] for v in variant_metrics),
                'total_conversions': sum(v['conversions'] for v in variant_metrics),
                'total_revenue': sum(v['revenue'] for v in variant_metrics),
            },
            'statistical_significance': statistical_significance,
            'winning_variant': winning_variant,
            'confidence': round(confidence, 6),
            'recommendation': recommendation,
        }

    def _chi_squared_test(self, control_conversions: int, control_total: int,
                          treatment_conversions: int, treatment_total: int) -> dict:
        a = control_conversions
        b = control_total - control_conversions
        c = treatment_conversions
        d = treatment_total - treatment_conversions

        if control_total == 0 or treatment_total == 0:
            return {'chi2_statistic': 0, 'p_value': 1.0, 'significant': False}

        n = a + b + c + d
        if n == 0:
            return {'chi2_statistic': 0, 'p_value': 1.0, 'significant': False}

        denominator = (a + b) * (c + d) * (a + c) * (b + d)
        if denominator == 0:
            return {'chi2_statistic': 0, 'p_value': 1.0, 'significant': False}

        chi2 = n * (a * d - b * c) ** 2 / denominator

        try:
            p_value = math.erfc(math.sqrt(chi2) / math.sqrt(2))
        except (OverflowError, ValueError):
            p_value = 0.0

        p_value = max(0.0, min(1.0, p_value))

        return {
            'chi2_statistic': round(chi2, 6),
            'p_value': round(p_value, 6),
            'significant': p_value < 0.05,
        }

    def _z_test_rate(self, p1: float, n1: int, p2: float, n2: int) -> dict:
        if n1 == 0 or n2 == 0:
            return {'z_score': 0, 'p_value': 1.0, 'significant': False}

        x1 = p1 * n1
        x2 = p2 * n2
        p_pooled = (x1 + x2) / (n1 + n2)

        if p_pooled == 0 or p_pooled == 1:
            return {'z_score': 0, 'p_value': 1.0, 'significant': False}

        se = math.sqrt(p_pooled * (1 - p_pooled) * (1 / n1 + 1 / n2))
        if se == 0:
            return {'z_score': 0, 'p_value': 1.0, 'significant': False}

        z = (p1 - p2) / se

        try:
            p_value = math.erfc(abs(z) / math.sqrt(2))
        except (OverflowError, ValueError):
            p_value = 0.0

        p_value = max(0.0, min(1.0, p_value))

        return {
            'z_score': round(z, 6),
            'p_value': round(p_value, 6),
            'significant': p_value < 0.05,
        }

    def auto_complete_experiment(self, experiment_id: int, min_samples: int = 100) -> bool:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT status FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        exp = cursor.fetchone()
        if not exp:
            raise ValueError(f"Experiment {experiment_id} not found")
        if exp[0] != 'running':
            return False

        cursor = conn.execute(
            "SELECT impressions FROM ab_variants WHERE experiment_id = ?",
            (experiment_id,)
        )
        variants_impressions = [row[0] for row in cursor.fetchall()]

        if not variants_impressions or min(variants_impressions) < min_samples:
            return False

        results = self.get_results(experiment_id)

        if results['winning_variant'] and results['confidence'] > 0.95:
            now = time.time()
            conn.execute(
                """UPDATE ab_experiments
                   SET status = 'completed', end_at = ?, winning_variant = ?, confidence = ?
                   WHERE id = ?""",
                (now, results['winning_variant'], results['confidence'], experiment_id)
            )
            conn.commit()
            logger.info(f"Auto-completed experiment {experiment_id}, winner: {results['winning_variant']}")
            return True

        return False

    def list_experiments(self, status: str = None, test_type: str = None) -> list[dict]:
        conn = database._get_conn()

        query = "SELECT * FROM ab_experiments WHERE 1=1"
        params = []

        if status:
            if status not in VALID_STATUSES:
                raise ValueError(f"Invalid status: {status}")
            query += " AND status = ?"
            params.append(status)

        if test_type:
            if test_type not in VALID_TEST_TYPES:
                raise ValueError(f"Invalid test_type: {test_type}")
            query += " AND test_type = ?"
            params.append(test_type)

        query += " ORDER BY created_at DESC"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        experiments = [dict(zip(columns, row)) for row in cursor.fetchall()]

        result = []
        for exp in experiments:
            cursor = conn.execute(
                "SELECT COUNT(*) as variant_count, SUM(impressions) as total_impressions, "
                "SUM(clicks) as total_clicks, SUM(conversions) as total_conversions, "
                "SUM(revenue) as total_revenue "
                "FROM ab_variants WHERE experiment_id = ?",
                (exp['id'],)
            )
            summary = cursor.fetchone()

            result.append({
                'id': exp['id'],
                'name': exp['name'],
                'description': exp['description'],
                'test_type': exp['test_type'],
                'status': exp['status'],
                'traffic_split': json.loads(exp['traffic_split']),
                'start_at': exp['start_at'],
                'end_at': exp['end_at'],
                'winning_variant': exp['winning_variant'],
                'confidence': exp['confidence'],
                'created_at': exp['created_at'],
                'variant_count': summary[0] or 0,
                'total_impressions': summary[1] or 0,
                'total_clicks': summary[2] or 0,
                'total_conversions': summary[3] or 0,
                'total_revenue': summary[4] or 0,
            })

        return result

    def get_experiment_detail(self, experiment_id: int) -> dict:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT * FROM ab_experiments WHERE id = ?",
            (experiment_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        exp_row = cursor.fetchone()
        if not exp_row:
            raise ValueError(f"Experiment {experiment_id} not found")
        experiment = dict(zip(columns, exp_row))

        cursor = conn.execute(
            "SELECT * FROM ab_variants WHERE experiment_id = ? ORDER BY id",
            (experiment_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        variants = [dict(zip(columns, row)) for row in cursor.fetchall()]

        cursor = conn.execute(
            "SELECT * FROM ab_events WHERE experiment_id = ? ORDER BY created_at DESC LIMIT 200",
            (experiment_id,)
        )
        columns = [desc[0] for desc in cursor.description]
        events = [dict(zip(columns, row)) for row in cursor.fetchall()]

        return {
            'experiment': {
                'id': experiment['id'],
                'name': experiment['name'],
                'description': experiment['description'],
                'test_type': experiment['test_type'],
                'status': experiment['status'],
                'traffic_split': json.loads(experiment['traffic_split']),
                'start_at': experiment['start_at'],
                'end_at': experiment['end_at'],
                'winning_variant': experiment['winning_variant'],
                'confidence': experiment['confidence'],
                'created_at': experiment['created_at'],
            },
            'variants': [
                {
                    **v,
                    'metadata': json.loads(v['metadata']) if v['metadata'] else {},
                }
                for v in variants
            ],
            'recent_events': [
                {
                    **e,
                    'event_data': json.loads(e['event_data']) if e['event_data'] else {},
                }
                for e in events
            ],
            'event_count': len(events),
        }

    def get_recommendations(self) -> list[dict]:
        conn = database._get_conn()

        cursor = conn.execute(
            "SELECT * FROM ab_experiments WHERE status = 'completed' AND winning_variant IS NOT NULL ORDER BY end_at DESC"
        )
        columns = [desc[0] for desc in cursor.description]
        experiments = [dict(zip(columns, row)) for row in cursor.fetchall()]

        recommendations = []
        for exp in experiments:
            cursor = conn.execute(
                "SELECT * FROM ab_variants WHERE experiment_id = ? AND variant_name = ?",
                (exp['id'], exp['winning_variant'])
            )
            v_columns = [desc[0] for desc in cursor.description]
            winner_row = cursor.fetchone()
            if not winner_row:
                continue
            winner = dict(zip(v_columns, winner_row))

            cursor = conn.execute(
                "SELECT * FROM ab_variants WHERE experiment_id = ? AND variant_type = 'control'",
                (exp['id'],)
            )
            control_row = cursor.fetchone()
            control = dict(zip(v_columns, control_row)) if control_row else None

            lift = 0
            if control and control['impressions'] > 0 and winner['impressions'] > 0:
                control_cr = control['conversions'] / control['impressions']
                winner_cr = winner['conversions'] / winner['impressions']
                if control_cr > 0:
                    lift = (winner_cr - control_cr) / control_cr * 100

            recommendations.append({
                'experiment_id': exp['id'],
                'experiment_name': exp['name'],
                'test_type': exp['test_type'],
                'winning_variant': exp['winning_variant'],
                'confidence': exp['confidence'],
                'winning_content': winner['content'],
                'lift_percentage': round(lift, 2),
                'winner_metrics': {
                    'impressions': winner['impressions'],
                    'clicks': winner['clicks'],
                    'conversions': winner['conversions'],
                    'revenue': winner['revenue'],
                },
                'completed_at': exp['end_at'],
            })

        return recommendations


ab_test_manager = ABTestManager()
