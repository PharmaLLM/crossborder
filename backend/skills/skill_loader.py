"""
渐进式 Skill 加载引擎

三层加载机制:
  L1: YAML frontmatter (name + description) - 启动时加载
  L2: SKILL.md body - 按需加载
  L3: references/ 目录文件 - 按需加载

Skill 退回纯能力层，不再参与路由。
路由职责交给 Agent，Skill 只被 Agent 内部调用。

Skill 执行时自动匹配平台上下文，注入领域规则。
"""
import json
import re
import yaml
from pathlib import Path
from typing import Optional
from loguru import logger
from pydantic import BaseModel, Field
from utils.llm_client import get_llm_no_stream
from langchain_core.messages import SystemMessage, HumanMessage


class SkillMetadata(BaseModel):
    """Skill L1 层：YAML frontmatter 元数据

    v2.1.0 扩展:新增 7 个 Skill Market 字段(全部可选,向后兼容)。
    既有 15 个 builtin Skill 无需修改 frontmatter,缺失字段自动用默认值。
    """
    name: str
    description: str = Field(..., max_length=1024)
    license: Optional[str] = None
    compatibility: Optional[str | dict] = None
    metadata: Optional[dict] = None
    allowed_tools: Optional[list[str]] = None
    phase: Optional[int] = None
    intent: Optional[str] = None
    # ↓ v2.1.0 Skill Market 扩展字段(全部可选,向后兼容)
    creator: Optional[str] = None                # 创建者(user_id 或 'system')
    version: str = "1.0"                         # 语义化版本
    category: Optional[str] = None               # 分类(content/ads/supply_chain/analytics/...)
    tags: list[str] = Field(default_factory=list)  # 标签(便于搜索)
    source: str = "builtin"                      # builtin / market / cloned
    usage_count: int = 0                         # 调用次数(运行时更新)
    success_rate: float = 1.0                    # 成功率(0.0-1.0,基于反馈)


class SkillInstance:
    """单个 Skill 实例，支持 L1/L2/L3 渐进式加载"""

    def __init__(self, skill_dir: Path):
        self.skill_dir = skill_dir
        self.metadata = self._load_metadata()
        self._body: Optional[str] = None
        self._body_loaded = False
        self._references: dict[str, str] = {}
        logger.info(f"[Skill] Loaded L1 metadata: {self.metadata.name} - {self.metadata.description[:80]}...")

    @classmethod
    def from_market_record(cls, record: dict) -> "SkillInstance":
        """v2.1.0: 从 SkillMarket DB 记录构造 SkillInstance(不依赖文件系统)。

        Args:
            record: skill_market 表的完整行(含 skill_yaml, skill_body, references_json 等)

        Returns:
            SkillInstance(已加载 L1+L2+L3 内存数据)
        """
        import yaml as _yaml
        # 解析 YAML frontmatter
        frontmatter = _yaml.safe_load(record.get("skill_yaml") or "name: unknown\n")
        if not isinstance(frontmatter, dict):
            frontmatter = {"name": record.get("name", "unknown")}
        # 注入 Skill Market 元数据
        frontmatter.setdefault("name", record.get("name"))
        frontmatter.setdefault("description", record.get("description"))
        frontmatter.setdefault("creator", record.get("creator"))
        frontmatter.setdefault("version", record.get("version", "1.0"))
        frontmatter.setdefault("category", record.get("category"))
        frontmatter.setdefault("tags", json.loads(record.get("tags") or "[]"))
        frontmatter.setdefault("source", record.get("source", "market"))
        frontmatter.setdefault("usage_count", record.get("usage_count", 0))
        frontmatter.setdefault("success_rate", record.get("success_rate", 1.0))

        instance = cls.__new__(cls)
        instance.skill_dir = None  # 标记非文件系统来源
        instance.metadata = SkillMetadata(**frontmatter)
        instance._body = record.get("skill_body") or ""
        instance._body_loaded = True
        # references_json: {ref_path: content}
        try:
            instance._references = json.loads(record.get("references_json") or "{}")
        except (json.JSONDecodeError, TypeError):
            instance._references = {}
        logger.info(f"[Skill] Loaded from Market: {instance.metadata.name} (v{instance.metadata.version})")
        return instance

    def _parse_frontmatter(self, text: str) -> tuple[str, str]:
        """解析 YAML frontmatter，返回 (metadata_yaml, body)"""
        pattern = r"^---\s*\n(.*?)\n---\s*\n(.*)$"
        match = re.match(pattern, text, re.DOTALL)
        if not match:
            logger.warning(f"[Skill] No frontmatter found in {self.skill_dir / 'SKILL.md'}")
            return "", text
        return match.group(1), match.group(2).strip()

    def _load_metadata(self) -> SkillMetadata:
        """启动时加载 L1 层 metadata"""
        skill_md = self.skill_dir / "SKILL.md"
        if not skill_md.exists():
            raise FileNotFoundError(f"SKILL.md not found in {self.skill_dir}")

        text = skill_md.read_text(encoding="utf-8")
        frontmatter_yaml, _ = self._parse_frontmatter(text)

        if not frontmatter_yaml:
            raise ValueError(f"No YAML frontmatter found in {skill_md}")

        data = yaml.safe_load(frontmatter_yaml)
        if not isinstance(data, dict):
            raise ValueError(f"Invalid frontmatter format in {skill_md}")

        # 兼容旧格式：frontmatter 中 'tools' 字段映射到 'allowed_tools'
        if "tools" in data and "allowed_tools" not in data:
            data["allowed_tools"] = data.pop("tools")

        return SkillMetadata(**data)

    async def load_body(self) -> str:
        """L2 层：按需加载完整 SKILL.md body（含 frontmatter）"""
        if self._body is None:
            # v2.1.0: 非文件系统来源(market/cloned)已在 from_market_record 中预填 _body
            if self.skill_dir is None:
                self._body_loaded = True
                return ""
            skill_md = self.skill_dir / "SKILL.md"
            self._body = skill_md.read_text(encoding="utf-8")
            self._body_loaded = True
            logger.debug(f"[Skill] L2 body loaded for {self.metadata.name}")
        return self._body

    async def load_reference(self, ref_path: str) -> str:
        """L3 层：按需加载 reference 文件"""
        path = Path(ref_path)
        if path.is_absolute() or not path.parts or path.parts[0] != "references" or ".." in path.parts:
            raise ValueError("参考资料路径必须位于当前 Skill 的 references/ 目录")
        if ref_path not in self._references:
            # v2.1.0: 非文件系统来源无 reference 文件可加载
            if self.skill_dir is None:
                logger.debug(f"[Skill] No reference for market skill {self.metadata.name}: {ref_path}")
                return ""
            full_path = (self.skill_dir / ref_path).resolve()
            if not full_path.is_relative_to((self.skill_dir / "references").resolve()):
                raise ValueError("参考资料路径不能越过当前 Skill 的 references/ 目录")
            if not full_path.exists():
                logger.warning(f"[Skill] Reference not found: {full_path}")
                return ""
            self._references[ref_path] = full_path.read_text(encoding="utf-8")
            logger.debug(f"[Skill] L3 reference loaded: {ref_path}")
        return self._references[ref_path]

    async def get_all_loaded_references(self) -> dict[str, str]:
        """获取所有已加载的 references"""
        return dict(self._references)

    async def execute(self, user_input: str, system_prompt_override: Optional[str] = None, platform: str = "") -> dict:
        """执行 Skill：加载 body → 注入平台规则 → 调用 LLM → 返回结果"""
        if system_prompt_override:
            system_prompt = system_prompt_override
        else:
            system_prompt = await self.load_body()

        # 注入平台领域规则（技能包内置平台知识）
        if platform:
            platform_rules = self._load_platform_rules(platform)
            if platform_rules:
                system_prompt += f"\n\n---\n## 当前平台: {platform}\n{platform_rules}"

        llm = get_llm_no_stream()
        messages = [SystemMessage(content=system_prompt), HumanMessage(content=user_input)]

        from services.agent_runtime import agent_runtime
        response = await agent_runtime.invoke(llm, messages, f"skill:{self.metadata.name}")
        return {
            "content": response.content,
            "skill_name": self.metadata.name,
            "platform": platform,
        }

    async def execute_with_tools(self, user_input: str, tools: list, platform: str = "") -> dict:
        """Compatibility entry point, using the same authorized tool loop."""
        from services.agent_runtime import execute_skill
        from services.tools import TOOL_FUNCTIONS
        result = await execute_skill(self, user_input, tools, TOOL_FUNCTIONS, platform=platform)
        return {"content": result.content, "tool_calls": [], "actions": result.actions,
                "tools": result.tools, "skill_name": self.metadata.name, "platform": platform}

    def _load_platform_rules(self, platform: str) -> str:
        """加载平台领域规则，将 YAML 规则转为 LLM 可理解的文本"""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", platform):
            return ""
        rules_dir = Path(__file__).parent.parent / "config" / "domain_rules"
        rules_file = rules_dir / f"{platform}.yaml"
        if not rules_file.exists():
            logger.debug(f"[Skill] No domain rules found for platform: {platform}")
            return ""

        try:
            with open(rules_file, "r", encoding="utf-8") as f:
                rules = yaml.safe_load(f)
            if not rules:
                return ""

            # 将 YAML 规则转为简洁的文本摘要供 LLM 参考
            sections = []
            if "search_algorithm" in rules:
                algo = rules["search_algorithm"]
                factors = algo.get("key_factors", [])
                factor_text = ", ".join(f"{f['factor']}({f['weight']})" for f in factors)
                sections.append(f"搜索算法: {algo.get('name', '')}，关键因子: {factor_text}")

            if "listing_rules" in rules:
                lr = rules["listing_rules"]
                if "title" in lr:
                    t = lr["title"]
                    sections.append(f"标题规则: 最长{t.get('max_length', '')}字符，结构: {t.get('structure', '')}")
                if "images" in lr:
                    img = lr["images"]
                    if "main_image" in img:
                        mi = img["main_image"]
                        sections.append(f"主图: {mi.get('requirement', '')}，推荐{mi.get('recommended', '')}")

            if "pricing_benchmarks" in rules:
                pb = rules["pricing_benchmarks"]
                sections.append(f"转化率基准: {pb.get('average_conversion_rate', '')}")

            if "advertising_rules" in rules:
                ar = rules["advertising_rules"]
                if "sponsored_products" in ar:
                    sp = ar["sponsored_products"]
                    sections.append(f"广告: 建议出价{sp.get('default_bid', '')}，目标ACOS {sp.get('acos_target', '')}")

            if "review_rules" in rules:
                rr = rules["review_rules"]
                sections.append(f"评论: {rr.get('response_time', '')}内回复差评，差评阈值{rr.get('negative_review_threshold', '')}星")

            if "inventory_rules" in rules:
                ir = rules["inventory_rules"]
                sections.append(f"库存: 安全库存{ir.get('safety_stock_days', '')}天，补货周期{ir.get('restock_lead_time_days', '')}天")

            return "\n".join(sections)
        except Exception as e:
            logger.warning(f"[Skill] Failed to load domain rules for {platform}: {e}")
            return ""


class SkillLoader:
    """
    渐进式 Skill 加载引擎

    启动时扫描目录加载 L1 metadata，运行时按需加载 L2/L3。
    Skill 只被 Agent 内部调用，不参与路由。
    """

    def __init__(self, skills_dir: Path):
        self.skills_dir = skills_dir
        self.skills: dict[str, SkillInstance] = {}
        self._name_map: dict[str, str] = {}
        self._scan()

    def _scan(self):
        """启动时 L1 层：扫描 skills 目录，加载所有 Skill 的 metadata"""
        if not self.skills_dir.exists():
            logger.warning(f"[SkillLoader] Skills directory not found: {self.skills_dir}")
            return

        skill_dirs = sorted([
            d for d in self.skills_dir.iterdir()
            if d.is_dir() and (d / "SKILL.md").exists()
        ])

        for skill_dir in skill_dirs:
            try:
                skill = SkillInstance(skill_dir)
                name = skill.metadata.name
                self.skills[name] = skill

                self._name_map[name] = name
                self._name_map[name.replace("-", "_")] = name
                self._name_map[name.replace("-", " ").lower()] = name

                logger.info(f"[SkillLoader] Registered skill: {name}")
            except Exception as e:
                logger.error(f"[SkillLoader] Failed to load skill from {skill_dir}: {e}")

        logger.info(f"[SkillLoader] Total skills loaded: {len(self.skills)}")

    def register_dynamic(self, record: dict) -> bool:
        """v2.1.0: 注册一条来自 Skill Market DB 的 Skill(market/cloned)。

        Args:
            record: skill_market 表的完整行

        Returns:
            True 表示注册成功,False 表示跳过(如与 builtin 重名)
        """
        try:
            name = record.get("name")
            if not name:
                return False
            # 不覆盖 builtin Skill(避免市场 Skill 劫持核心能力)
            if name in self.skills and self.skills[name].metadata.source == "builtin":
                logger.warning(f"[SkillLoader] Skip market skill '{name}' (conflicts with builtin)")
                return False
            instance = SkillInstance.from_market_record(record)
            self.skills[name] = instance
            self._name_map[name] = name
            self._name_map[name.replace("-", "_")] = name
            self._name_map[name.replace("-", " ").lower()] = name
            logger.info(f"[SkillLoader] Registered market skill: {name} (v{instance.metadata.version})")
            return True
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            logger.error(f"[SkillLoader] Failed to register dynamic skill: {e}")
            return False
        except Exception as e:
            logger.error(f"[SkillLoader] Unexpected error registering dynamic skill: {e}")
            return False

    def list_skills(self) -> list[dict]:
        """列出所有已加载的 Skill（L1 层信息,含 v2.1.0 Skill Market 字段）"""
        return [
            {
                "name": s.metadata.name,
                "description": s.metadata.description,
                "phase": s.metadata.phase,
                "intent": s.metadata.intent,
                "allowed_tools": s.metadata.allowed_tools,
                # v2.1.0 Skill Market 字段
                "creator": s.metadata.creator,
                "version": s.metadata.version,
                "category": s.metadata.category,
                "tags": s.metadata.tags,
                "source": s.metadata.source,
                "usage_count": s.metadata.usage_count,
                "success_rate": s.metadata.success_rate,
            }
            for s in self.skills.values()
        ]

    def find_by_name(self, name: str) -> Optional[SkillInstance]:
        """按名称查找 Skill"""
        name_lower = name.lower().strip()
        # 先精确匹配
        if name_lower in self.skills:
            return self.skills[name_lower]
        # 再通过 name_map 查找
        mapped = self._name_map.get(name_lower)
        if mapped:
            return self.skills.get(mapped)
        return None

    def find_by_intent(self, intent: str) -> Optional[SkillInstance]:
        """按意图查找 Skill，返回第一个匹配的 Skill"""
        intent_lower = intent.lower().strip()
        for skill in self.skills.values():
            if skill.metadata.intent and skill.metadata.intent.lower() == intent_lower:
                return skill
        return None

    async def execute(self, skill_name: str, user_input: str, platform: str = "") -> dict:
        """执行指定 Skill"""
        skill = self.skills.get(skill_name)
        if not skill:
            raise ValueError(f"Skill not found: {skill_name}")
        return await skill.execute(user_input, platform=platform)

    async def execute_with_tools(self, skill_name: str, user_input: str, tools: list, platform: str = "") -> dict:
        """执行指定 Skill + Tool Calling"""
        skill = self.skills.get(skill_name)
        if not skill:
            raise ValueError(f"Skill not found: {skill_name}")
        return await skill.execute_with_tools(user_input, tools, platform=platform)
