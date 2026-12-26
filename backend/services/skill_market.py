"""v2.1.0 Skill Market 服务:动态沉淀、版本管理、搜索、克隆、使用统计。

设计原则:
- 不修改文件系统内置 Skill(builtin),只通过 DB 管理 market/cloned Skill
- SkillLoader 启动时从 DB 加载 market/cloned Skill 合并到内存(通过 sync_to_loader)
- 自动抽离:Agent 任务成功且收到 thumbs_up 时,触发 LLM 抽离工作流为 Skill

数据流:
  专家工作流(thumbs_up) → auto_extract_from_session → LLM 抽离 → skill_market 表
  → sync_to_loader → SkillLoader.register_dynamic → 内存可执行 Skill
  → 其他用户搜索/克隆 → record_usage → 更新 success_rate/usage_count

v2.1.0 补充:
- list_skills() 合并 builtin(backend/skills/)+ market + cloned 三类 Skill
- builtin Skill 只读(不可评分),但可被克隆(fork → market 表)
"""
import asyncio
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Optional
from loguru import logger
from langchain_core.messages import SystemMessage, HumanMessage

from services.memory_base import BaseMemoryStore
from utils.llm_client import get_llm_no_stream


class SkillMarketService(BaseMemoryStore):
    """Skill Market 持久化与检索服务。

    表结构已在 models/database.py 的 SCHEMA_SQL 中定义:
      - skill_market(主表)
      - skill_market_versions(版本历史)
      - skill_usage_log(使用日志)
    """

    _table_name = "skill_market"
    # 表已由 database.py 创建,这里留空,ensure_table() 为 no-op
    TABLE_SQL = ""

    # ============================================================
    # 发布与版本
    # ============================================================
    @classmethod
    def publish_skill(cls, name: str, description: str, skill_yaml: str,
                      skill_body: str, creator: str, category: str = "",
                      tags: Optional[list[str]] = None, references: Optional[dict] = None,
                      source: str = "market", tenant_id: str = "default",
                      status: str = "published") -> dict:
        """发布新 Skill 或更新已有 Skill(版本+1)。

        若 skill_id 已存在则更新,version 自增;否则新增。
        """
        skill_id = f"sm_{uuid.uuid4().hex[:8]}"
        now = time.time()
        tags_json = json.dumps(tags or [], ensure_ascii=False)
        refs_json = json.dumps(references or {}, ensure_ascii=False)
        version = "1.0"

        try:
            with cls.db_conn() as conn:
                # 检查同名 Skill(同 tenant 内)
                cursor = conn.execute(
                    "SELECT skill_id, version FROM skill_market WHERE tenant_id = ? AND name = ? ORDER BY updated_at DESC LIMIT 1",
                    (tenant_id, name),
                )
                existing = cursor.fetchone()
                if existing:
                    skill_id = existing[0]
                    # 版本号自增(简化:整数 +1)
                    try:
                        major = int(existing[1].split(".")[0])
                        version = f"{major + 1}.0"
                    except (ValueError, IndexError):
                        version = "1.1"

                # UPSERT 主表
                conn.execute(
                    """INSERT OR REPLACE INTO skill_market
                       (skill_id, tenant_id, name, description, category, tags, creator, version,
                        source, skill_yaml, skill_body, references_json, status,
                        usage_count, success_count, failure_count, success_rate,
                        avg_rating, rating_count, cloned_from, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 
                               COALESCE((SELECT usage_count FROM skill_market WHERE skill_id = ?), 0),
                               COALESCE((SELECT success_count FROM skill_market WHERE skill_id = ?), 0),
                               COALESCE((SELECT failure_count FROM skill_market WHERE skill_id = ?), 0),
                               COALESCE((SELECT success_rate FROM skill_market WHERE skill_id = ?), 1.0),
                               COALESCE((SELECT avg_rating FROM skill_market WHERE skill_id = ?), 0),
                               COALESCE((SELECT rating_count FROM skill_market WHERE skill_id = ?), 0),
                               NULL, ?, ?)""",
                    (skill_id, tenant_id, name, description, category, tags_json, creator, version,
                     source, skill_yaml, skill_body, refs_json, status,
                     skill_id, skill_id, skill_id, skill_id, skill_id, skill_id,
                     now, now),
                )
                # 版本历史
                conn.execute(
                    """INSERT OR REPLACE INTO skill_market_versions
                       (tenant_id, skill_id, version, skill_yaml, skill_body, changelog, created_by, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (tenant_id, skill_id, version, skill_yaml, skill_body, "", creator, now),
                )
                conn.commit()
            logger.info(f"[SkillMarket] Published: {name} v{version} (skill_id={skill_id})")
            return {"skill_id": skill_id, "name": name, "version": version, "status": status}
        except sqlite3.Error as e:
            logger.error(f"[SkillMarket] publish_skill failed: {e}")
            return {"skill_id": None, "error": str(e)}
        except Exception as e:
            logger.error(f"[SkillMarket] publish_skill unexpected: {e}")
            return {"skill_id": None, "error": str(e)}

    @classmethod
    def get_skill(cls, skill_id: str) -> Optional[dict]:
        """获取单个 Skill 详情"""
        row = cls._query_one(
            "SELECT * FROM skill_market WHERE skill_id = ?",
            (skill_id,),
        )
        if row:
            row["tags"] = json.loads(row.get("tags") or "[]")
            row["references_json"] = json.loads(row.get("references_json") or "{}")
        return row

    @classmethod
    def list_skills(cls, category: str = "", tag: str = "", creator: str = "",
                    source: str = "", limit: int = 50, offset: int = 0,
                    tenant_id: str = "default") -> list[dict]:
        """列表查询(支持过滤) — 合并 builtin + market + cloned 三类。

        Args:
            source: 'builtin' / 'market' / 'cloned' / '' (空 = 全部)
        """
        results: list[dict] = []

        # 1. builtin Skills(从 backend/skills/ 目录扫描)
        if not source or source == "builtin":
            for skill in cls.list_builtin_skills():
                if category and skill.get("category") != category:
                    continue
                if creator and skill.get("creator") != creator:
                    continue
                if tag:
                    tags_list = json.loads(skill.get("tags") or "[]")
                    if tag not in tags_list:
                        continue
                results.append(skill)

        # 2. DB 中的 market / cloned Skills
        if not source or source in ("market", "cloned"):
            query = "SELECT * FROM skill_market WHERE tenant_id = ?"
            params: list = [tenant_id]
            if category:
                query += " AND category = ?"
                params.append(category)
            if tag:
                query += " AND tags LIKE ?"
                params.append(f'%"{tag}"%')
            if creator:
                query += " AND creator = ?"
                params.append(creator)
            if source:
                query += " AND source = ?"
                params.append(source)
            query += " ORDER BY updated_at DESC LIMIT ? OFFSET ?"
            params.extend([limit + offset, 0])  # 取多些,合并后截断
            rows = cls._query(query, tuple(params))
            for r in rows:
                r["tags"] = json.loads(r.get("tags") or "[]")
                results.append(r)

        # 3. 按 updated_at DESC 排序(builtin updated_at=0 排在最前)
        results.sort(key=lambda x: x.get("updated_at") or 0, reverse=True)

        # 4. 分页
        return results[offset:offset + limit]

    @classmethod
    def list_builtin_skills(cls) -> list[dict]:
        """扫描 backend/skills/ 目录,返回所有 builtin Skill(skill_market 格式)。

        builtin Skill 特性:
        - skill_id = 'builtin-{name}'(虚拟 ID,不写入 DB)
        - source = 'builtin'
        - creator = SKILL.md metadata.author(默认 'system')
        - usage_count = 0(不在此聚合)
        - 只读:不允许评分(record_usage 会跳过 builtin-* ID)
        """
        import yaml as _yaml
        skills_dir = Path(__file__).parent.parent / "skills"
        if not skills_dir.exists():
            return []

        results: list[dict] = []
        for skill_dir in sorted(skills_dir.iterdir()):
            if not skill_dir.is_dir() or skill_dir.name.startswith("_"):
                continue
            record = cls._scan_builtin_skill(skill_dir, _yaml)
            if record:
                results.append(record)
        return results

    @classmethod
    def _scan_builtin_skill(cls, skill_dir: Path, _yaml) -> Optional[dict]:
        """扫描单个 builtin Skill 目录,返回 skill_market 格式的记录。

        tags 字段统一返回 list[str](与 DB 行经过 json.loads 后的格式一致),
        避免前端在 builtin 上调用 .slice/.map 失败。
        """
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            return None
        try:
            text = skill_md.read_text(encoding="utf-8")
        except OSError as e:
            logger.warning(f"[SkillMarket] read {skill_md} failed: {e}")
            return None
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.DOTALL)
        if not match:
            return None
        frontmatter_yaml = match.group(1)
        body = match.group(2).strip()
        try:
            meta = _yaml.safe_load(frontmatter_yaml) or {}
        except _yaml.YAMLError as e:
            logger.warning(f"[SkillMarket] parse frontmatter failed for {skill_dir}: {e}")
            return None
        if not isinstance(meta, dict):
            return None

        name = meta.get("name") or skill_dir.name
        nested_meta = meta.get("metadata") or {}
        if not isinstance(nested_meta, dict):
            nested_meta = {}
        description = (meta.get("description") or "").strip()
        # tags 统一为 list[str],与 DB 行保持一致
        raw_tags = meta.get("tags", [])
        if isinstance(raw_tags, list):
            tags_list = [str(t) for t in raw_tags if t]
        elif isinstance(raw_tags, str) and raw_tags:
            tags_list = [raw_tags]
        else:
            tags_list = []
        return {
            "skill_id": f"builtin-{name}",
            "tenant_id": "default",
            "name": name,
            "description": description[:1024] if description else "",
            "category": meta.get("category", ""),
            "tags": tags_list,  # list[str],非 JSON 字符串
            "creator": nested_meta.get("author", "system"),
            "version": str(nested_meta.get("version", "1.0")),
            "source": "builtin",
            "skill_yaml": frontmatter_yaml,
            "skill_body": body,
            "references_json": "{}",
            "status": "published",
            "usage_count": 0,
            "success_count": 0,
            "failure_count": 0,
            "success_rate": 1.0,
            "avg_rating": 0.0,
            "rating_count": 0,
            "cloned_from": None,
            "created_at": 0,
            "updated_at": 0,
        }

    @classmethod
    def get_skill(cls, skill_id: str) -> Optional[dict]:
        """获取单个 Skill 详情(支持 builtin-xxx 虚拟 ID)"""
        if skill_id.startswith("builtin-"):
            name = skill_id[len("builtin-"):]
            for s in cls.list_builtin_skills():
                if s["name"] == name:
                    return s
            return None
        row = cls._query_one(
            "SELECT * FROM skill_market WHERE skill_id = ?",
            (skill_id,),
        )
        if row:
            row["tags"] = json.loads(row.get("tags") or "[]")
            row["references_json"] = json.loads(row.get("references_json") or "{}")
        return row

    @classmethod
    def search_skills(cls, query: str, limit: int = 20, tenant_id: str = "default") -> list[dict]:
        """全文搜索(name + description + tags) — 合并 builtin + DB 动态 Skill。"""
        like = f"%{query}%"
        results: list[dict] = []

        def _ensure_tags_list(skill: dict) -> list[str]:
            """统一把 skill['tags'] 转为 list[str](兼容 DB JSON 字符串和 builtin 已是 list)。"""
            raw = skill.get("tags")
            if isinstance(raw, list):
                return [str(t) for t in raw if t]
            if isinstance(raw, str) and raw:
                try:
                    parsed = json.loads(raw)
                    if isinstance(parsed, list):
                        return [str(t) for t in parsed if t]
                except (json.JSONDecodeError, TypeError):
                    return []
            return []

        # 1. builtin Skills 文本匹配
        for skill in cls.list_builtin_skills():
            tags_list = _ensure_tags_list(skill)
            name_match = query.lower() in (skill.get("name") or "").lower()
            desc_match = query.lower() in (skill.get("description") or "").lower()
            tag_match = any(query.lower() in t.lower() for t in tags_list)
            if name_match or desc_match or tag_match:
                results.append(skill)

        # 2. DB Skills 文本匹配
        rows = cls._query(
            """SELECT * FROM skill_market
               WHERE tenant_id = ?
                 AND (name LIKE ? OR description LIKE ? OR tags LIKE ?)
               ORDER BY usage_count DESC, avg_rating DESC LIMIT ?""",
            (tenant_id, like, like, like, limit),
        )
        for r in rows:
            r["tags"] = json.loads(r.get("tags") or "[]")
            results.append(r)

        # 3. 合并后按 usage_count DESC 排序
        results.sort(key=lambda x: x.get("usage_count") or 0, reverse=True)
        return results[:limit]

    @classmethod
    def clone_skill(cls, skill_id: str, new_name: str, creator: str,
                    tenant_id: str = "default") -> dict:
        """克隆 Skill(类似 fork)"""
        source = cls.get_skill(skill_id)
        if not source:
            return {"skill_id": None, "error": "source skill not found"}
        return cls.publish_skill(
            name=new_name,
            description=source["description"],
            skill_yaml=source["skill_yaml"],
            skill_body=source["skill_body"],
            creator=creator,
            category=source.get("category") or "",
            tags=json.loads(source.get("tags") or "[]"),
            references=json.loads(source.get("references_json") or "{}"),
            source="cloned",
            tenant_id=tenant_id,
        )

    # ============================================================
    # 使用统计
    # ============================================================
    @classmethod
    def record_usage(cls, skill_id: str, session_id: str, user_id: str,
                     success: bool, feedback_type: str = "",
                     duration_ms: int = 0, error_msg: str = "",
                     tenant_id: str = "default") -> bool:
        """记录使用 → 更新 skill_market.usage_count/success_rate。

        builtin Skill 不参与 usage 统计(只读,系统自带)。
        """
        if skill_id.startswith("builtin-"):
            return True
        now = time.time()
        try:
            with cls.db_conn() as conn:
                # 1. 写日志
                conn.execute(
                    """INSERT INTO skill_usage_log
                       (tenant_id, skill_id, session_id, user_id, success,
                        feedback_type, duration_ms, error_msg, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (tenant_id, skill_id, session_id, user_id,
                     1 if success else 0, feedback_type, duration_ms, error_msg, now),
                )
                # 2. 更新主表统计
                conn.execute(
                    """UPDATE skill_market SET
                         usage_count = usage_count + 1,
                         success_count = success_count + ?,
                         failure_count = failure_count + ?,
                         success_rate = CAST(success_count + ? AS REAL) / (usage_count + 1),
                         updated_at = ?
                       WHERE skill_id = ?""",
                    (1 if success else 0, 0 if success else 1,
                     1 if success else 0, now, skill_id),
                )
                conn.commit()
            return True
        except sqlite3.Error as e:
            logger.warning(f"[SkillMarket] record_usage failed: {e}")
            return False
        except Exception as e:
            logger.warning(f"[SkillMarket] record_usage unexpected: {e}")
            return False

    @classmethod
    def rate_skill(cls, skill_id: str, rating: float, user_id: str,
                   tenant_id: str = "default") -> bool:
        """评分(1-5 星)→ 更新 avg_rating。

        builtin Skill 不允许评分(只读,系统自带)。
        """
        if skill_id.startswith("builtin-"):
            return False
        if not (1.0 <= rating <= 5.0):
            return False
        try:
            with cls.db_conn() as conn:
                # 增量平均:(old_avg * old_count + new_rating) / (old_count + 1)
                conn.execute(
                    """UPDATE skill_market SET
                         avg_rating = (avg_rating * rating_count + ?) / (rating_count + 1),
                         rating_count = rating_count + 1,
                         updated_at = ?
                       WHERE skill_id = ?""",
                    (rating, time.time(), skill_id),
                )
                conn.commit()
            return True
        except sqlite3.Error as e:
            logger.warning(f"[SkillMarket] rate_skill failed: {e}")
            return False
        except Exception as e:
            logger.warning(f"[SkillMarket] rate_skill unexpected: {e}")
            return False

    # ============================================================
    # 自动抽离(从成功工作流生成 Skill)
    # ============================================================
    @classmethod
    async def auto_extract_from_session(cls, session_id: str, user_id: str,
                                         task_summary: str, workflow_trace: list[dict],
                                         tenant_id: str = "default") -> Optional[dict]:
        """从成功的工作流抽离 Skill(LLM 生成 SKILL.md),返回新 skill_id。

        触发条件(由 orchestrator 判断):
          - task_summary 长度 > 100
          - workflow_trace 步骤 ≥ 3
          - 用户反馈为 thumbs_up

        Args:
            workflow_trace: Agent 调用序列,[{"agent": "...", "action": "...", "result": "..."}]
        """
        # 前置检查
        if len(task_summary) < 100 or len(workflow_trace) < 3:
            return None

        # 调 LLM 生成 SKILL.md
        system_prompt = """你是跨境电商 Skill 设计师。请把以下专家工作流抽离为可复用的 Skill。

输出严格遵循以下格式(YAML frontmatter + Markdown body):

---
name: <skill-name-kebab-case>
description: <一句话描述,≤ 200 字符,说明何时使用>
license: MIT
compatibility: crossborder-api >= 2.1.0
phase: 2
intent: <intent_label>
allowed_tools: []
category: <content/ads/supply_chain/analytics/customer/other>
tags: [<tag1>, <tag2>]
---

# <Skill Name>

<2-3 段说明:适用场景、推荐工作流、关键注意事项>

## 工作流程

### Step 1: ...
### Step 2: ...
"""
        workflow_text = "\n".join(
            f"- Agent: {step.get('agent', '?')} | Action: {step.get('action', '?')} | Result: {step.get('result', '?')[:200]}"
            for step in workflow_trace[:10]
        )
        human_prompt = f"""任务摘要:
{task_summary[:1000]}

工作流轨迹:
{workflow_text}

请抽离为标准 Skill。
"""
        try:
            llm = get_llm_no_stream()
            response = await llm.ainvoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=human_prompt),
            ])
            content = response.content if hasattr(response, "content") else str(response)

            # 拆分 YAML frontmatter 和 body
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    skill_yaml = parts[1].strip()
                    skill_body = parts[2].strip()
                else:
                    skill_yaml = ""
                    skill_body = content
            else:
                skill_yaml = ""
                skill_body = content

            # 解析 name 和 description
            import yaml
            try:
                meta = yaml.safe_load(skill_yaml) or {}
            except yaml.YAMLError:
                meta = {}
            name = meta.get("name") or f"extracted-{session_id[:8]}"
            description = meta.get("description") or task_summary[:200]
            category = meta.get("category") or "other"
            tags = meta.get("tags") or []

            # 发布(status=draft,需手动 publish)
            result = cls.publish_skill(
                name=name,
                description=description,
                skill_yaml=skill_yaml,
                skill_body=skill_body,
                creator=user_id or "auto-extract",
                category=category,
                tags=tags,
                source="market",
                tenant_id=tenant_id,
                status="draft",
            )
            logger.info(f"[SkillMarket] Auto-extracted: {name} → {result.get('skill_id')}")
            return result
        except asyncio.TimeoutError:
            logger.warning(f"[SkillMarket] auto_extract timeout for session {session_id}")
            return None
        except (json.JSONDecodeError, yaml.YAMLError) as e:
            logger.warning(f"[SkillMarket] auto_extract parse failed: {e}")
            return None
        except Exception as e:
            logger.warning(f"[SkillMarket] auto_extract failed: {e}")
            return None

    # ============================================================
    # 同步到 SkillLoader
    # ============================================================
    @classmethod
    def sync_to_loader(cls, loader, tenant_id: str = "default") -> int:
        """启动时调用:把 DB 中的 market/cloned Skill 同步到 SkillLoader 内存。

        Args:
            loader: SkillLoader 实例
            tenant_id: 租户 ID

        Returns:
            成功注册的 Skill 数量
        """
        rows = cls._query(
            "SELECT * FROM skill_market WHERE tenant_id = ? AND source IN ('market', 'cloned') AND status = 'published'",
            (tenant_id,),
        )
        count = 0
        for row in rows:
            if loader.register_dynamic(row):
                count += 1
        if count > 0:
            logger.info(f"[SkillMarket] Synced {count} market skills to loader")
        return count

    # ============================================================
    # 统计
    # ============================================================
    @classmethod
    def get_stats(cls, tenant_id: str = "default") -> dict:
        """统计:总数、按 category 分布、按 source 分布、Top 10 高使用 Skill。

        builtin Skills 也计入总数和 source 分布(category 取 SKILL.md 的 category 字段)。
        """
        builtin_skills = cls.list_builtin_skills()
        builtin_total = len(builtin_skills)

        db_total_row = cls._query_one(
            "SELECT COUNT(*) AS cnt FROM skill_market WHERE tenant_id = ?",
            (tenant_id,),
        )
        db_total = db_total_row.get("cnt", 0) if db_total_row else 0
        total = builtin_total + db_total

        # by_category:builtin + DB 合并
        cat_counter: dict[str, int] = {}
        for s in builtin_skills:
            cat = s.get("category") or "other"
            cat_counter[cat] = cat_counter.get(cat, 0) + 1
        for r in cls._query(
            "SELECT category, COUNT(*) AS cnt FROM skill_market WHERE tenant_id = ? GROUP BY category",
            (tenant_id,),
        ):
            cat = r.get("category") or "other"
            cat_counter[cat] = cat_counter.get(cat, 0) + r.get("cnt", 0)
        by_category = [{"category": c, "cnt": n} for c, n in sorted(cat_counter.items(), key=lambda x: -x[1])]

        # by_source:builtin + market + cloned
        source_counter: dict[str, int] = {"builtin": builtin_total}
        for r in cls._query(
            "SELECT source, COUNT(*) AS cnt FROM skill_market WHERE tenant_id = ? GROUP BY source",
            (tenant_id,),
        ):
            src = r.get("source", "market")
            source_counter[src] = source_counter.get(src, 0) + r.get("cnt", 0)
        by_source = [{"source": s, "cnt": n} for s, n in source_counter.items()]

        # top_used:DB 的高使用 Skill(builtin usage_count=0 不参与)
        top_used = cls._query(
            """SELECT name, usage_count, success_rate, avg_rating
               FROM skill_market WHERE tenant_id = ?
               ORDER BY usage_count DESC LIMIT 10""",
            (tenant_id,),
        )

        return {
            "total": total,
            "by_category": by_category,
            "by_source": by_source,
            "top_used": top_used,
            "builtin_count": builtin_total,
            "market_count": db_total,
        }


# 全局单例
skill_market_service = SkillMarketService()