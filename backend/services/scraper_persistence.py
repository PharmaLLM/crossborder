import hashlib
import uuid
from datetime import datetime
from loguru import logger

from models.database import DatabaseManager, VectorStore, database
from utils.embedding import get_embeddings_batch, get_embedding_dim


_scraper_db = database
_vector_store = VectorStore()


def save_scraped_products(platform: str, products: list[dict]) -> int:
    conn = _scraper_db._get_conn()
    count = 0
    for p in products:
        product_id = p.get("product_id") or p.get("url") or f"prod_{uuid.uuid4().hex[:12]}"
        name = p.get("title") or p.get("name") or ""
        price = p.get("price") or 0.0
        cost = p.get("cost") or 0.0
        category = p.get("category") or ""
        rating = p.get("rating")
        reviews_count = p.get("reviews_count")
        sales_trend = p.get("sales_trend") or ""
        profit_margin = p.get("profit_margin")

        conn.execute(
            """INSERT OR REPLACE INTO products
               (product_id, name, platform, price, cost, category, rating, reviews_count, sales_trend, profit_margin)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (product_id, name, platform, price, cost, category, rating, reviews_count, sales_trend, profit_margin),
        )

        competitor_name = p.get("competitor_name") or name
        competitor_price = p.get("competitor_price") or price
        competitor_rating = rating
        competitor_reviews = reviews_count
        market_position = p.get("market_position") or ""
        updated_at = datetime.utcnow().isoformat()

        existing = conn.execute(
            "SELECT id FROM competitor_analysis WHERE product_id = ? AND competitor_name = ?",
            (product_id, competitor_name),
        ).fetchone()

        if existing:
            conn.execute(
                """UPDATE competitor_analysis SET competitor_price=?, competitor_rating=?,
                   competitor_reviews=?, analysis_date=?
                   WHERE product_id=? AND competitor_name=?""",
                (competitor_price, competitor_rating, competitor_reviews, updated_at, product_id, competitor_name),
            )
        else:
            conn.execute(
                """INSERT INTO competitor_analysis
                   (product_id, competitor_name, competitor_price, competitor_rating, competitor_reviews, analysis_date)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (product_id, competitor_name, competitor_price, competitor_rating, competitor_reviews, updated_at),
            )
        count += 1

    conn.commit()
    logger.info(f"Saved {count} products from {platform}")
    return count


def save_scraped_reviews(platform: str, reviews: list[dict]) -> int:
    count = 0
    texts = []
    comment_ids = []

    for r in reviews:
        content = (r.get("content") or "").strip()
        if not content or len(content) < 3:
            continue

        # 基于内容哈希生成确定性 comment_id，确保去重生效
        content_hash = hashlib.md5(f"{platform}:{content}".encode()).hexdigest()[:12]
        comment_id = f"scr_{content_hash}"
        author = r.get("author") or r.get("user") or "anonymous"
        rating = r.get("rating") or 0
        sentiment = r.get("sentiment") or "neutral"
        language = r.get("language") or "en"

        # comments 表位于 VectorStore 数据库中，列名为 id/author 而非 comment_id/product_id
        conn = _vector_store._get_conn()
        existing = conn.execute(
            "SELECT id FROM comments WHERE id = ?", (comment_id,)
        ).fetchone()

        if existing:
            continue

        conn.execute(
            """INSERT OR REPLACE INTO comments
               (id, platform, author, content, language, sentiment, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (comment_id, platform, author, content, language, sentiment, datetime.utcnow().isoformat()),
        )
        conn.commit()

        texts.append(content)
        comment_ids.append(comment_id)
        count += 1

    if texts:
        try:
            embeddings = get_embeddings_batch(texts)
            for cid, emb in zip(comment_ids, embeddings):
                _vector_store.store_embedding(cid, emb)
        except Exception as e:
            logger.warning(f"Failed to generate embeddings for scraped reviews: {e}")

    logger.info(f"Saved {count} reviews from {platform}")
    return count


def save_scraped_prices(platform: str, prices: list[dict]) -> list[dict]:
    conn = _scraper_db._get_conn()
    changes = []

    for p in prices:
        product_id = p.get("product_id") or p.get("url") or f"price_{uuid.uuid4().hex[:8]}"
        competitor_price = p.get("current_price") or p.get("competitor_price") or 0.0
        competitor_name = p.get("competitor_name") or p.get("title") or ""

        cursor = conn.execute(
            "SELECT competitor_price FROM competitor_analysis WHERE product_id = ?",
            (product_id,),
        )
        row = cursor.fetchone()

        if row and row[0] is not None:
            old_price = row[0]
            if abs(old_price - competitor_price) > 0.01:
                changes.append({
                    "product_id": product_id,
                    "old_price": old_price,
                    "new_price": competitor_price,
                    "change_percent": round((competitor_price - old_price) / old_price * 100, 2) if old_price else 0,
                    "direction": "up" if competitor_price > old_price else "down",
                })

        existing = conn.execute(
            "SELECT id FROM competitor_analysis WHERE product_id = ? AND competitor_name = ?",
            (product_id, competitor_name),
        ).fetchone()

        if existing:
            conn.execute(
                """UPDATE competitor_analysis SET competitor_price=?, analysis_date=?
                   WHERE product_id=? AND competitor_name=?""",
                (competitor_price, datetime.utcnow().isoformat(), product_id, competitor_name),
            )
        else:
            conn.execute(
                """INSERT INTO competitor_analysis
                   (product_id, competitor_name, competitor_price, competitor_rating, competitor_reviews, analysis_date)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (product_id, competitor_name, competitor_price, None, None, datetime.utcnow().isoformat()),
            )

    conn.commit()
    logger.info(f"Saved {len(prices)} prices from {platform}, detected {len(changes)} changes")
    return changes


def detect_price_changes(platform: str, current_prices: list[dict]) -> list[dict]:
    conn = _scraper_db._get_conn()
    changes = []

    for p in current_prices:
        product_id = p.get("product_id") or p.get("url") or ""
        new_price = p.get("current_price") or p.get("competitor_price") or 0.0

        if not product_id:
            continue

        cursor = conn.execute(
            "SELECT competitor_price FROM competitor_analysis WHERE product_id = ?",
            (product_id,),
        )
        row = cursor.fetchone()

        if row and row[0] is not None:
            old_price = row[0]
            if abs(old_price - new_price) > 0.01:
                changes.append({
                    "product_id": product_id,
                    "old_price": old_price,
                    "new_price": new_price,
                    "change_percent": round((new_price - old_price) / old_price * 100, 2) if old_price else 0,
                    "direction": "up" if new_price > old_price else "down",
                })

    return changes


def get_scrape_history(limit: int = 50) -> list[dict]:
    conn = _scraper_db._get_conn()
    cursor = conn.execute(
        "SELECT * FROM scrape_history ORDER BY created_at DESC LIMIT ?",
        (limit,),
    )
    columns = [desc[0] for desc in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def record_scrape_run(source: str, data_type: str, record_count: int, status: str, details: str = ""):
    conn = _scraper_db._get_conn()
    conn.execute(
        "INSERT INTO scrape_history (source, data_type, record_count, status, details) VALUES (?, ?, ?, ?, ?)",
        (source, data_type, record_count, status, details),
    )
    conn.commit()
