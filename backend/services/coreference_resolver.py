import re

from loguru import logger
from langchain_core.messages import SystemMessage, HumanMessage

from utils.llm_client import get_llm_no_stream


class CoreferenceResolver:

    PRONOUNS = {"这", "那", "它", "他", "她", "这个", "那个", "这些", "那些", "他们", "她们"}

    SUBJECT_OMISSION_PATTERNS = [
        r"^(怎么样|如何|能不能|可以|帮我|看看|查查|分析|优化|检查|生成|创建|调整)",
        r"^(有没有|是不是|需要|要不要|能不能|可不可以|行不行)",
        r"^(再|继续|还有|另外|同时|并且)",
        r"^(对比|比较|区别|差异|优劣)",
        r"^(更新|修改|删除|取消|暂停|恢复)",
    ]

    _PRODUCT_PATTERN = re.compile(
        r"([\w\s]+?(?:耳机|充电器|手机壳|数据线|蓝牙|音箱|键盘|鼠标|平板|手表|灯|摄像头|路由器|硬盘|显示器|耳机|充电宝|保护套|支架|适配器))"
    )
    _CAMPAIGN_PATTERN = re.compile(r"(?:广告|活动|campaign|Campaign)[\s：:]*(\S+)")
    _PLATFORM_PATTERN = re.compile(r"(?:亚马逊|Amazon|Shopee|Lazada|TikTok|tiktok|速卖通|AliExpress|eBay|eBay|Temu|temu|沃尔玛|Walmart)")

    def __init__(self):
        self.llm = get_llm_no_stream()
        self._compiled_omission_patterns = [re.compile(p) for p in self.SUBJECT_OMISSION_PATTERNS]

    def _needs_resolution(self, user_input: str) -> bool:
        # 遍历代词集合而非字符，以支持多字代词（如"这个"、"那些"）
        for pronoun in self.PRONOUNS:
            if pronoun in user_input:
                return True
        for pattern in self._compiled_omission_patterns:
            if pattern.search(user_input):
                return True
        return False

    def resolve(self, user_input: str, context_messages: list[dict]) -> tuple[str, bool]:
        if not self._needs_resolution(user_input):
            return (user_input, False)

        entities = self._extract_entities_from_context(context_messages)

        if entities:
            resolved = self._rule_based_resolve(user_input, entities)
            if resolved != user_input:
                return (resolved, True)

        try:
            context_str = self._format_context(context_messages)
            prompt = (
                f"在以下对话上下文中，解析用户输入中的指代关系。上下文: {context_str}\n"
                f"用户输入: {user_input}\n"
                f"请返回完整的、消解指代后的用户输入。只返回消解后的文本，不要解释。"
            )
            messages = [
                SystemMessage(content="你是一个指代消解助手，根据对话上下文解析用户输入中的代词和省略主语。"),
                HumanMessage(content=prompt),
            ]
            from services.agent_runtime import agent_runtime
            response = agent_runtime.invoke_sync(self.llm, messages, "coreference_resolver")
            resolved = response.content.strip()
            if resolved and resolved != user_input:
                return (resolved, True)
        except Exception as e:
            logger.error(f"Coreference resolution failed: {e}")

        return (user_input, False)

    def _rule_based_resolve(self, user_input: str, entities: list[dict]) -> str:
        resolved = user_input
        for pronoun in sorted(self.PRONOUNS, key=len, reverse=True):
            if pronoun in resolved:
                replacement = self._find_best_replacement(pronoun, entities)
                if replacement:
                    resolved = resolved.replace(pronoun, replacement, 1)
                    break

        if resolved == user_input:
            for pattern in self._compiled_omission_patterns:
                if pattern.search(resolved):
                    subject_entity = self._find_subject_entity(entities)
                    if subject_entity:
                        resolved = subject_entity + resolved
                        break

        return resolved

    def _find_best_replacement(self, pronoun: str, entities: list[dict]) -> str | None:
        if not entities:
            return None

        if pronoun in {"这", "这个", "这些"}:
            for entity in entities:
                if entity["type"] in ("product", "campaign", "platform"):
                    return entity["entity"]
        elif pronoun in {"那", "那个", "那些"}:
            for entity in reversed(entities):
                if entity["type"] in ("product", "campaign", "platform"):
                    return entity["entity"]
        elif pronoun in {"它"}:
            for entity in entities:
                if entity["type"] == "product":
                    return entity["entity"]
        elif pronoun in {"他", "他们"}:
            for entity in entities:
                if entity["type"] == "person":
                    return entity["entity"]
        elif pronoun in {"她", "她们"}:
            for entity in entities:
                if entity["type"] == "person":
                    return entity["entity"]

        return entities[0]["entity"] if entities else None

    def _find_subject_entity(self, entities: list[dict]) -> str | None:
        for entity in entities:
            if entity["type"] in ("product", "campaign", "platform"):
                return entity["entity"]
        return None

    def _extract_entities_from_context(self, context_messages: list[dict]) -> list[dict]:
        entities = []
        recent_messages = context_messages[-3:] if len(context_messages) > 3 else context_messages

        for position, msg in enumerate(recent_messages):
            content = msg.get("content", "") or msg.get("summary", "") or ""

            for match in self._PRODUCT_PATTERN.finditer(content):
                entities.append({
                    "entity": match.group(1).strip(),
                    "type": "product",
                    "position": position,
                })

            for match in self._CAMPAIGN_PATTERN.finditer(content):
                entities.append({
                    "entity": match.group(1).strip(),
                    "type": "campaign",
                    "position": position,
                })

            for match in self._PLATFORM_PATTERN.finditer(content):
                entities.append({
                    "entity": match.group(0),
                    "type": "platform",
                    "position": position,
                })

        seen = set()
        unique_entities = []
        for entity in reversed(entities):
            key = (entity["entity"], entity["type"])
            if key not in seen:
                seen.add(key)
                unique_entities.append(entity)

        unique_entities.sort(key=lambda x: x["position"], reverse=True)
        return unique_entities

    def _format_context(self, context_messages: list[dict]) -> str:
        parts = []
        for msg in context_messages[-5:]:
            role = msg.get("role", "user")
            content = msg.get("content", "") or msg.get("summary", "") or ""
            if content:
                parts.append(f"{role}: {content[:200]}")
        return "\n".join(parts)
