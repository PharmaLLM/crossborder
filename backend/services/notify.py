"""
Telegram Notification Service - 外部通知通道

- 紧急差评 → 即时推送
- 库存低于安全线 → 即时推送
- 日报摘要 → 每天定时发送
"""

import httpx
import json
import time
import smtplib
import hashlib
import urllib.request
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from loguru import logger
from pydantic import BaseModel
from models.database import database


class TelegramConfig(BaseModel):
    """Telegram Bot 配置"""
    enabled: bool = False
    bot_token: str = ""  # 从环境变量或配置文件读取
    chat_id: str = ""


class TelegramNotifier:
    """Telegram 通知服务"""

    def __init__(self, config: TelegramConfig | None = None):
        self.config = config or TelegramConfig()
        self._base_url = "https://api.telegram.org/bot"

    @property
    def is_enabled(self) -> bool:
        return self.config.enabled and bool(self.config.bot_token) and bool(self.config.chat_id)

    async def send_message(self, text: str, parse_mode: str = "HTML") -> bool:
        """发送 Telegram 消息"""
        if not self.is_enabled:
            logger.debug("[Telegram] Not enabled, skipping message")
            return False

        url = f"{self._base_url}{self.config.bot_token}/sendMessage"
        payload = {
            "chat_id": self.config.chat_id,
            "text": text,
            "parse_mode": parse_mode,
        }

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, json=payload)
                if response.status_code == 200:
                    logger.info(f"[Telegram] Message sent successfully")
                    return True
                else:
                    logger.error(f"[Telegram] Failed: {response.status_code} - {response.text}")
                    return False
        except Exception as e:
            logger.error(f"[Telegram] Send error: {e}")
            return False

    async def send_stock_alert(self, low_stock_count: int, items: list[dict]) -> bool:
        """发送库存预警通知"""
        text = (
            f"📦 <b>库存预警</b>\n\n"
            f"发现 <b>{low_stock_count}</b> 个商品库存低于安全线\n\n"
            f"⚠️ 需要关注的商品：\n"
        )
        for item in items[:5]:
            text += f"• {item.get('product_name', 'Unknown')} (库存: {item.get('quantity', 0)})\n"

        text += f"\n请及时补货避免影响销售！"
        return await self.send_message(text)

    async def send_comment_alert(self, negative_count: int, total_analyzed: int) -> bool:
        """发送评论预警通知"""
        text = (
            f"💬 <b>评论预警</b>\n\n"
            f"最新扫描发现 <b>{negative_count}</b> 条负面评论\n"
            f"（共分析 {total_analyzed} 条评论）\n\n"
            f"建议立即处理高严重度评论，避免影响转化率。"
        )
        return await self.send_message(text)

    async def send_ad_alert(self, high_acos_count: int, campaigns: list[dict]) -> bool:
        """发送广告预警通知"""
        text = (
            f"📊 <b>广告预警</b>\n\n"
            f"发现 <b>{high_acos_count}</b> 个广告 ACOS 超过 35%\n\n"
            f"⚠️ 需要优化的广告：\n"
        )
        for c in campaigns[:5]:
            text += f"• {c.get('name', 'Unknown')} (ACOS: {c.get('acos', 0)}%)\n"

        text += f"\n建议暂停低效广告或优化关键词。"
        return await self.send_message(text)

    async def send_daily_report(self, report_data: dict) -> bool:
        """发送日报摘要"""
        text = (
            f"📋 <b>CrossBorder 日报</b>\n\n"
            f"📊 今日数据摘要：\n"
            f"• 评论数: {report_data.get('comments', 0)}\n"
            f"• 广告花费: ${report_data.get('ad_spend', 0):.2f}\n"
            f"• 销售额: ${report_data.get('sales', 0):.2f}\n"
            f"• ACOS: {report_data.get('acos', 0):.1f}%\n"
            f"• ROAS: {report_data.get('roas', 0):.1f}\n\n"
            f"⚠️ 待处理事项：\n"
            f"• 待处理评论: {report_data.get('pending_comments', 0)}\n"
            f"• 库存预警: {report_data.get('stock_alerts', 0)}\n"
            f"• 广告异常: {report_data.get('ad_alerts', 0)}\n\n"
            f"查看详情: CrossBorder Dashboard"
        )
        return await self.send_message(text)


# ─── 全局实例 ─────────────────────────────────────────

def get_telegram_notifier() -> TelegramNotifier:
    """获取 Telegram 通知器实例"""
    import os
    config = TelegramConfig(
        enabled=os.getenv("TELEGRAM_ENABLED", "false").lower() == "true",
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
    )
    return TelegramNotifier(config)


telegram_notifier = get_telegram_notifier()


NOTIFICATION_TEMPLATES = {
    "price_alert": "价格变动告警",
    "stock_alert": "库存预警",
    "competitor_alert": "竞品动态",
    "order_exception": "订单异常",
    "compliance_alert": "合规风险",
    "quality_alert": "质量告警",
    "daily_report": "日报摘要",
}


def _init_notify_tables():
    conn = database._get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notify_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_type TEXT NOT NULL,
            name TEXT NOT NULL,
            config TEXT DEFAULT '{}',
            enabled INTEGER DEFAULT 1,
            priority INTEGER DEFAULT 1,
            created_at REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notify_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_type TEXT NOT NULL,
            title TEXT,
            message TEXT,
            priority TEXT DEFAULT 'normal',
            status TEXT DEFAULT 'sent',
            error TEXT,
            created_at REAL NOT NULL
        )
    """)
    conn.commit()


_init_notify_tables()


class NotifyChannel:
    def __init__(self, channel_type: str, name: str, config: dict):
        self.channel_type = channel_type
        self.name = name
        self.config = config

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        raise NotImplementedError

    def test_connection(self) -> bool:
        raise NotImplementedError


class EmailChannel(NotifyChannel):
    def __init__(self, name: str, config: dict):
        super().__init__("email", name, config)

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        smtp_host = self.config.get("smtp_host", "")
        smtp_port = self.config.get("smtp_port", 465)
        sender = self.config.get("sender", "")
        password = self.config.get("password", "")
        recipients = self.config.get("recipients", [])
        if not all([smtp_host, sender, password, recipients]):
            logger.error("[Email] Missing required config")
            return False
        try:
            msg = MIMEMultipart()
            msg["From"] = sender
            msg["To"] = ", ".join(recipients)
            msg["Subject"] = title
            msg.attach(MIMEText(message, "html"))
            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                server.login(sender, password)
                server.sendmail(sender, recipients, msg.as_string())
            logger.info(f"[Email] Sent to {recipients}")
            return True
        except Exception as e:
            logger.error(f"[Email] Send error: {e}")
            return False

    def test_connection(self) -> bool:
        smtp_host = self.config.get("smtp_host", "")
        smtp_port = self.config.get("smtp_port", 465)
        sender = self.config.get("sender", "")
        password = self.config.get("password", "")
        if not all([smtp_host, sender, password]):
            return False
        try:
            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                server.login(sender, password)
            return True
        except Exception:
            return False


class WeChatWorkChannel(NotifyChannel):
    def __init__(self, name: str, config: dict):
        super().__init__("wechat_work", name, config)

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            logger.error("[WeChatWork] Missing webhook_url")
            return False
        try:
            payload = json.dumps({
                "msgtype": "markdown",
                "markdown": {
                    "content": f"**{title}**\n\n{message}"
                }
            }).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("errcode", 0) == 0:
                    logger.info("[WeChatWork] Message sent successfully")
                    return True
                else:
                    logger.error(f"[WeChatWork] Failed: {result}")
                    return False
        except Exception as e:
            logger.error(f"[WeChatWork] Send error: {e}")
            return False

    def test_connection(self) -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            return False
        try:
            payload = json.dumps({
                "msgtype": "text",
                "text": {"content": "Connection test"}
            }).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result.get("errcode", 0) == 0
        except Exception:
            return False


class DingTalkChannel(NotifyChannel):
    def __init__(self, name: str, config: dict):
        super().__init__("dingtalk", name, config)

    def _sign(self):
        import hmac
        import base64
        secret = self.config.get("secret", "")
        webhook_url = self.config.get("webhook_url", "")
        if not secret:
            return webhook_url
        timestamp = str(round(time.time() * 1000))
        string_to_sign = f"{timestamp}\n{secret}"
        hmac_code = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        return f"{webhook_url}&timestamp={timestamp}&sign={sign}"

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            logger.error("[DingTalk] Missing webhook_url")
            return False
        try:
            url = self._sign()
            payload = json.dumps({
                "msgtype": "markdown",
                "markdown": {
                    "title": title,
                    "text": f"### {title}\n\n{message}"
                }
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("errcode", 0) == 0:
                    logger.info("[DingTalk] Message sent successfully")
                    return True
                else:
                    logger.error(f"[DingTalk] Failed: {result}")
                    return False
        except Exception as e:
            logger.error(f"[DingTalk] Send error: {e}")
            return False

    def test_connection(self) -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            return False
        try:
            url = self._sign()
            payload = json.dumps({
                "msgtype": "text",
                "text": {"content": "Connection test"}
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result.get("errcode", 0) == 0
        except Exception:
            return False


class SlackChannel(NotifyChannel):
    def __init__(self, name: str, config: dict):
        super().__init__("slack", name, config)

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            logger.error("[Slack] Missing webhook_url")
            return False
        try:
            payload = json.dumps({
                "blocks": [
                    {"type": "header", "text": {"type": "plain_text", "text": title}},
                    {"type": "section", "text": {"type": "mrkdwn", "text": message}}
                ]
            }).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    logger.info("[Slack] Message sent successfully")
                    return True
                else:
                    logger.error(f"[Slack] Failed: {resp.status}")
                    return False
        except Exception as e:
            logger.error(f"[Slack] Send error: {e}")
            return False

    def test_connection(self) -> bool:
        webhook_url = self.config.get("webhook_url", "")
        if not webhook_url:
            return False
        try:
            payload = json.dumps({"text": "Connection test"}).encode("utf-8")
            req = urllib.request.Request(
                webhook_url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception:
            return False


class TelegramChannel(NotifyChannel):
    def __init__(self, name: str, config: dict):
        super().__init__("telegram", name, config)

    def send(self, title: str, message: str, priority: str = 'normal') -> bool:
        bot_token = self.config.get("bot_token", "")
        chat_id = self.config.get("chat_id", "")
        if not all([bot_token, chat_id]):
            logger.error("[TelegramChannel] Missing bot_token or chat_id")
            return False
        try:
            text = f"<b>{title}</b>\n\n{message}"
            url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
            payload = json.dumps({
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML"
            }).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if result.get("ok", False):
                    logger.info("[TelegramChannel] Message sent successfully")
                    return True
                else:
                    logger.error(f"[TelegramChannel] Failed: {result}")
                    return False
        except Exception as e:
            logger.error(f"[TelegramChannel] Send error: {e}")
            return False

    def test_connection(self) -> bool:
        bot_token = self.config.get("bot_token", "")
        if not bot_token:
            return False
        try:
            url = f"https://api.telegram.org/bot{bot_token}/getMe"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=10) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                return result.get("ok", False)
        except Exception:
            return False


CHANNEL_CLASS_MAP = {
    "email": EmailChannel,
    "wechat_work": WeChatWorkChannel,
    "dingtalk": DingTalkChannel,
    "slack": SlackChannel,
    "telegram": TelegramChannel,
}

INSTANT_CHANNELS = {"telegram", "wechat_work", "dingtalk", "slack"}
DIGEST_CHANNELS = {"email"}


class NotificationManager:
    def __init__(self):
        self._channels: dict[int, NotifyChannel] = {}
        self._load_channels()

    def _load_channels(self):
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, channel_type, name, config, enabled FROM notify_channels WHERE enabled = 1"
        )
        for row in cursor.fetchall():
            channel_id, channel_type, name, config_json, enabled = row
            cls = CHANNEL_CLASS_MAP.get(channel_type)
            if cls:
                config = json.loads(config_json)
                self._channels[channel_id] = cls(name=name, config=config)
        logger.info(f"NotificationManager loaded {len(self._channels)} channels")

    def add_channel(self, channel_type: str, name: str, config: dict):
        conn = database._get_conn()
        now = time.time()
        conn.execute(
            "INSERT INTO notify_channels (channel_type, name, config, enabled, priority, created_at) VALUES (?, ?, ?, 1, 1, ?)",
            (channel_type, name, json.dumps(config), now)
        )
        conn.commit()
        cursor = conn.execute("SELECT last_insert_rowid()")
        channel_id = cursor.fetchone()[0]
        cls = CHANNEL_CLASS_MAP.get(channel_type)
        if cls:
            self._channels[channel_id] = cls(name=name, config=config)
        logger.info(f"Added channel: {name} ({channel_type})")
        return channel_id

    def remove_channel(self, channel_id: int):
        conn = database._get_conn()
        conn.execute("UPDATE notify_channels SET enabled = 0 WHERE id = ?", (channel_id,))
        conn.commit()
        self._channels.pop(channel_id, None)
        logger.info(f"Removed channel: {channel_id}")

    def list_channels(self) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute("SELECT id, channel_type, name, config, enabled, priority, created_at FROM notify_channels")
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def send_notification(self, title: str, message: str, priority: str = 'normal') -> dict:
        if self.aggregate_notifications(title, message):
            logger.info(f"Notification aggregated (duplicate): {title}")
            return {"status": "aggregated", "title": title}

        target_types = set()
        if priority in ('critical', 'p0'):
            target_types = INSTANT_CHANNELS | DIGEST_CHANNELS
        elif priority in ('high', 'p1'):
            target_types = INSTANT_CHANNELS
        elif priority in ('normal', 'p2'):
            target_types = DIGEST_CHANNELS
        elif priority in ('low', 'p3'):
            target_types = DIGEST_CHANNELS
        else:
            target_types = INSTANT_CHANNELS | DIGEST_CHANNELS

        results = {}
        for channel_id, channel in self._channels.items():
            if channel.channel_type in target_types:
                try:
                    success = channel.send(title, message, priority)
                    results[channel.name] = success
                    self._log_notification(channel.channel_type, title, message, priority, 'sent' if success else 'failed')
                except Exception as e:
                    results[channel.name] = False
                    self._log_notification(channel.channel_type, title, message, priority, 'failed', str(e))
        return results

    def send_to_channel(self, channel_type: str, title: str, message: str) -> bool:
        for channel_id, channel in self._channels.items():
            if channel.channel_type == channel_type:
                try:
                    success = channel.send(title, message)
                    self._log_notification(channel.channel_type, title, message, 'normal', 'sent' if success else 'failed')
                    return success
                except Exception as e:
                    self._log_notification(channel.channel_type, title, message, 'normal', 'failed', str(e))
                    return False
        logger.warning(f"No enabled channel found for type: {channel_type}")
        return False

    def test_channel(self, channel_id: int) -> bool:
        channel = self._channels.get(channel_id)
        if not channel:
            conn = database._get_conn()
            cursor = conn.execute(
                "SELECT channel_type, name, config FROM notify_channels WHERE id = ?", (channel_id,)
            )
            row = cursor.fetchone()
            if row:
                cls = CHANNEL_CLASS_MAP.get(row[0])
                if cls:
                    channel = cls(name=row[1], config=json.loads(row[2]))
        if channel:
            return channel.test_connection()
        return False

    def get_notification_log(self, limit: int = 50) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, channel_type, title, message, priority, status, error, created_at FROM notify_log ORDER BY created_at DESC LIMIT ?",
            (limit,)
        )
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def aggregate_notifications(self, title: str, message: str, window_seconds: int = 300) -> bool:
        content_hash = hashlib.md5(f"{title}:{message}".encode("utf-8")).hexdigest()
        conn = database._get_conn()
        cutoff = time.time() - window_seconds
        cursor = conn.execute(
            "SELECT id FROM notify_log WHERE title = ? AND message = ? AND created_at > ? LIMIT 1",
            (title, message, cutoff)
        )
        return cursor.fetchone() is not None

    def _log_notification(self, channel_type: str, title: str, message: str, priority: str, status: str, error: str = None):
        conn = database._get_conn()
        conn.execute(
            "INSERT INTO notify_log (channel_type, title, message, priority, status, error, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (channel_type, title, message, priority, status, error, time.time())
        )
        conn.commit()


notification_manager = NotificationManager()
