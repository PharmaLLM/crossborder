import json
import time
from loguru import logger
from models.database import DatabaseManager


class SocialPublisher:

    def __init__(self):
        self._mgr = DatabaseManager()
        self._ensure_tables()

    def _get_conn(self):
        return self._mgr._get_conn()

    def _ensure_tables(self):
        conn = self._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS social_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                account_name TEXT NOT NULL,
                account_id TEXT,
                access_token TEXT,
                refresh_token TEXT,
                token_expires_at REAL DEFAULT 0,
                config TEXT DEFAULT '{}',
                enabled INTEGER DEFAULT 1,
                last_published_at REAL DEFAULT 0,
                created_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS published_content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_id INTEGER NOT NULL,
                content_type TEXT NOT NULL,
                title TEXT,
                body TEXT,
                media_urls TEXT DEFAULT '[]',
                hashtags TEXT DEFAULT '[]',
                platform_post_id TEXT,
                platform_url TEXT,
                status TEXT DEFAULT 'draft',
                scheduled_at REAL,
                published_at REAL,
                metrics TEXT DEFAULT '{}',
                created_at REAL NOT NULL
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_social_accounts_platform ON social_accounts(platform)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_social_accounts_enabled ON social_accounts(enabled)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_published_content_account ON published_content(account_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_published_content_status ON published_content(status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_published_content_scheduled ON published_content(scheduled_at)"
        )
        conn.commit()
        logger.info("SocialPublisher tables ensured")

    def add_account(self, platform: str, account_name: str, access_token: str = "", config: dict = None) -> int:
        conn = self._get_conn()
        now = time.time()
        config_json = json.dumps(config or {})
        cursor = conn.execute(
            "INSERT INTO social_accounts (platform, account_name, access_token, config, created_at) VALUES (?, ?, ?, ?, ?)",
            (platform, account_name, access_token, config_json, now),
        )
        conn.commit()
        logger.info(f"Added social account: {account_name} on {platform}")
        return cursor.lastrowid

    def remove_account(self, account_id: int):
        conn = self._get_conn()
        conn.execute(
            "UPDATE social_accounts SET enabled = 0 WHERE id = ?",
            (account_id,),
        )
        conn.commit()
        logger.info(f"Disabled social account: {account_id}")

    def list_accounts(self, platform: str = None) -> list[dict]:
        conn = self._get_conn()
        query = "SELECT * FROM social_accounts WHERE enabled = 1"
        params = []
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        query += " ORDER BY created_at DESC"
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for row in rows:
            row["config"] = json.loads(row.get("config", "{}"))
        return rows

    def create_post(
        self,
        account_id: int,
        content_type: str,
        title: str,
        body: str,
        media_urls: list = None,
        hashtags: list = None,
        scheduled_at: float = None,
    ) -> int:
        conn = self._get_conn()
        now = time.time()
        media_json = json.dumps(media_urls or [])
        hashtags_json = json.dumps(hashtags or [])
        status = "scheduled" if scheduled_at else "draft"
        cursor = conn.execute(
            "INSERT INTO published_content (account_id, content_type, title, body, media_urls, hashtags, status, scheduled_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (account_id, content_type, title, body, media_json, hashtags_json, status, scheduled_at, now),
        )
        conn.commit()
        logger.info(f"Created post for account {account_id}, status={status}")
        return cursor.lastrowid

    def update_post(self, post_id: int, **kwargs):
        conn = self._get_conn()
        if kwargs.get("status") not in (None, "draft"):
            raise ValueError("发布状态只能由发布回执更新")
        allowed = {"content_type", "title", "body", "media_urls", "hashtags", "scheduled_at", "status"}
        updates = {}
        for key, value in kwargs.items():
            if key not in allowed:
                continue
            if key in ("media_urls", "hashtags") and isinstance(value, list):
                value = json.dumps(value)
            updates[key] = value
        if not updates:
            return
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [post_id]
        conn.execute(
            f"UPDATE published_content SET {set_clause} WHERE id = ?",
            values,
        )
        conn.commit()
        logger.info(f"Updated post {post_id}")

    def delete_post(self, post_id: int):
        conn = self._get_conn()
        conn.execute(
            "DELETE FROM published_content WHERE id = ? AND status IN ('draft', 'scheduled')",
            (post_id,),
        )
        conn.commit()
        logger.info(f"Deleted post {post_id}")

    def publish_post(self, post_id: int) -> dict:
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM published_content WHERE id = ?",
            (post_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return {"success": False, "error": "Post not found"}
        post = dict(zip(columns, row))
        post["media_urls"] = json.loads(post.get("media_urls", "[]"))
        post["hashtags"] = json.loads(post.get("hashtags", "[]"))
        post["metrics"] = json.loads(post.get("metrics", "{}"))

        cursor = conn.execute(
            "SELECT * FROM social_accounts WHERE id = ? AND enabled = 1",
            (post["account_id"],),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return {"success": False, "error": "Account not found or disabled"}
        account = dict(zip(columns, row))
        account["config"] = json.loads(account.get("config", "{}"))

        conn.execute(
            "UPDATE published_content SET status = 'publishing' WHERE id = ?",
            (post_id,),
        )
        conn.commit()

        platform = account["platform"]
        publisher_map = {
            "tiktok": self._publish_to_tiktok,
            "instagram": self._publish_to_instagram,
            "facebook": self._publish_to_facebook,
            "twitter": self._publish_to_twitter,
            "youtube": self._publish_to_youtube,
            "pinterest": self._publish_to_pinterest,
        }
        publisher_fn = publisher_map.get(platform)
        if not publisher_fn:
            conn.execute(
                "UPDATE published_content SET status = 'failed' WHERE id = ?",
                (post_id,),
            )
            conn.commit()
            return {"success": False, "error": f"Unsupported platform: {platform}"}

        try:
            result = publisher_fn(account, post)
            now = time.time()
            conn.execute(
                "UPDATE published_content SET status = 'published', platform_post_id = ?, platform_url = ?, published_at = ? WHERE id = ?",
                (result.get("platform_post_id", ""), result.get("platform_url", ""), now, post_id),
            )
            conn.execute(
                "UPDATE social_accounts SET last_published_at = ? WHERE id = ?",
                (now, account["id"]),
            )
            conn.commit()
            logger.info(f"Published post {post_id} to {platform}")
            return {"success": True, "platform_post_id": result.get("platform_post_id"), "platform_url": result.get("platform_url")}
        except Exception as e:
            conn.execute(
                "UPDATE published_content SET status = 'failed' WHERE id = ?",
                (post_id,),
            )
            conn.commit()
            logger.error(f"Failed to publish post {post_id}: {e}")
            return {"success": False, "error": str(e)}

    def schedule_post(self, post_id: int, scheduled_at: float):
        conn = self._get_conn()
        conn.execute(
            "UPDATE published_content SET status = 'scheduled', scheduled_at = ? WHERE id = ?",
            (scheduled_at, post_id),
        )
        conn.commit()
        logger.info(f"Scheduled post {post_id} for {scheduled_at}")

    def process_scheduled_posts(self) -> list[dict]:
        conn = self._get_conn()
        now = time.time()
        cursor = conn.execute(
            "SELECT id FROM published_content WHERE status = 'scheduled' AND scheduled_at <= ?",
            (now,),
        )
        post_ids = [row[0] for row in cursor.fetchall()]
        results = []
        for post_id in post_ids:
            result = self.publish_post(post_id)
            result["post_id"] = post_id
            results.append(result)
        logger.info(f"Processed {len(post_ids)} scheduled posts")
        return results

    def _publish_to_tiktok(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def _publish_to_instagram(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def _publish_to_facebook(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def _publish_to_twitter(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def _publish_to_youtube(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def _publish_to_pinterest(self, account: dict, post: dict) -> dict:
        raise ValueError("该渠道尚未接通真实发布，请导出草稿并在平台人工发布")

    def fetch_metrics(self, post_id: int) -> dict:
        conn = self._get_conn()
        cursor = conn.execute(
            "SELECT * FROM published_content WHERE id = ?",
            (post_id,),
        )
        columns = [desc[0] for desc in cursor.description]
        row = cursor.fetchone()
        if not row:
            return {"error": "Post not found"}
        post = dict(zip(columns, row))
        if post["status"] != "published":
            return {"error": "Post not published yet"}

        return {"success": False, "status": "unavailable", "error": "互动数据接口尚未接入，暂无可核验数据"}

    def fetch_all_metrics(self, days: int = 7) -> dict:
        conn = self._get_conn()
        cutoff = time.time() - (days * 86400)
        cursor = conn.execute(
            "SELECT pc.*, sa.platform FROM published_content pc JOIN social_accounts sa ON pc.account_id = sa.id WHERE pc.status = 'published' AND COALESCE(pc.platform_post_id, '') NOT LIKE 'stub_%' AND pc.published_at >= ?",
            (cutoff,),
        )
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        by_platform = {}
        by_content_type = {}
        total_likes = 0
        total_comments = 0
        total_shares = 0
        total_views = 0

        for row in rows:
            metrics = json.loads(row.get("metrics", "{}"))
            platform = row["platform"]
            content_type = row["content_type"]
            likes = metrics.get("likes", 0)
            comments = metrics.get("comments", 0)
            shares = metrics.get("shares", 0)
            views = metrics.get("views", 0)

            total_likes += likes
            total_comments += comments
            total_shares += shares
            total_views += views

            if platform not in by_platform:
                by_platform[platform] = {"likes": 0, "comments": 0, "shares": 0, "views": 0, "posts": 0}
            by_platform[platform]["likes"] += likes
            by_platform[platform]["comments"] += comments
            by_platform[platform]["shares"] += shares
            by_platform[platform]["views"] += views
            by_platform[platform]["posts"] += 1

            if content_type not in by_content_type:
                by_content_type[content_type] = {"likes": 0, "comments": 0, "shares": 0, "views": 0, "posts": 0}
            by_content_type[content_type]["likes"] += likes
            by_content_type[content_type]["comments"] += comments
            by_content_type[content_type]["shares"] += shares
            by_content_type[content_type]["views"] += views
            by_content_type[content_type]["posts"] += 1

        return {
            "total": {"likes": total_likes, "comments": total_comments, "shares": total_shares, "views": total_views, "posts": len(rows)},
            "by_platform": by_platform,
            "by_content_type": by_content_type,
            "days": days,
        }

    def get_publishing_calendar(self, days: int = 30) -> list[dict]:
        conn = self._get_conn()
        cutoff = time.time() + (days * 86400)
        cursor = conn.execute(
            "SELECT pc.*, sa.platform, sa.account_name FROM published_content pc JOIN social_accounts sa ON pc.account_id = sa.id WHERE (pc.scheduled_at IS NULL OR pc.scheduled_at <= ?) ORDER BY COALESCE(pc.scheduled_at, pc.published_at) ASC",
            (cutoff,),
        )
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for row in rows:
            row["media_urls"] = json.loads(row.get("media_urls", "[]"))
            row["hashtags"] = json.loads(row.get("hashtags", "[]"))
            row["metrics"] = json.loads(row.get("metrics", "{}"))
            if str(row.get("platform_post_id") or "").startswith("stub_"):
                row.update(status="unverified", platform_url=None, metrics={})
        return rows

    def get_content_performance(self, account_id: int = None, days: int = 30) -> dict:
        conn = self._get_conn()
        cutoff = time.time() - (days * 86400)
        query = """
            SELECT pc.content_type, pc.hashtags, pc.metrics, sa.platform
            FROM published_content pc
            JOIN social_accounts sa ON pc.account_id = sa.id
            WHERE pc.status = 'published' AND COALESCE(pc.platform_post_id, '') NOT LIKE 'stub_%' AND pc.published_at >= ?
        """
        params = [cutoff]
        if account_id:
            query += " AND pc.account_id = ?"
            params.append(account_id)
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        content_type_stats = {}
        hashtag_stats = {}

        for row in rows:
            content_type = row["content_type"]
            metrics = json.loads(row.get("metrics", "{}"))
            hashtags = json.loads(row.get("hashtags", "[]"))
            likes = metrics.get("likes", 0)
            comments = metrics.get("comments", 0)
            shares = metrics.get("shares", 0)
            views = metrics.get("views", 0)
            engagement = likes + comments + shares

            if content_type not in content_type_stats:
                content_type_stats[content_type] = {"total_likes": 0, "total_comments": 0, "total_shares": 0, "total_views": 0, "total_engagement": 0, "posts": 0}
            content_type_stats[content_type]["total_likes"] += likes
            content_type_stats[content_type]["total_comments"] += comments
            content_type_stats[content_type]["total_shares"] += shares
            content_type_stats[content_type]["total_views"] += views
            content_type_stats[content_type]["total_engagement"] += engagement
            content_type_stats[content_type]["posts"] += 1

            for tag in hashtags:
                if tag not in hashtag_stats:
                    hashtag_stats[tag] = {"total_engagement": 0, "posts": 0}
                hashtag_stats[tag]["total_engagement"] += engagement
                hashtag_stats[tag]["posts"] += 1

        for ct, stats in content_type_stats.items():
            if stats["posts"] > 0:
                stats["avg_engagement"] = round(stats["total_engagement"] / stats["posts"], 2)
                stats["avg_views"] = round(stats["total_views"] / stats["posts"], 2)
            else:
                stats["avg_engagement"] = 0
                stats["avg_views"] = 0

        sorted_hashtags = sorted(hashtag_stats.items(), key=lambda x: x[1]["total_engagement"], reverse=True)[:20]
        top_hashtags = {tag: stats for tag, stats in sorted_hashtags}

        best_content_type = max(content_type_stats, key=lambda x: content_type_stats[x].get("avg_engagement", 0)) if content_type_stats else None

        return {
            "content_type_performance": content_type_stats,
            "top_hashtags": top_hashtags,
            "best_content_type": best_content_type,
            "total_posts": len(rows),
            "days": days,
        }


social_publisher = SocialPublisher()
