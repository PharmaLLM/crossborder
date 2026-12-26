import json
import re
from pydantic import BaseModel
from loguru import logger


class IntentResult(BaseModel):
    intent: str
    confidence: float = 0.5
    entities: dict = {}


class MultiIntentResult(BaseModel):
    intents: list[IntentResult]


class DecompositionTask(BaseModel):
    id: str = ""
    description: str
    agent: str = "general"
    depends_on: list[str] = []


class DecompositionResult(BaseModel):
    tasks: list[DecompositionTask]


class QualityScore(BaseModel):
    completeness: int = 50
    consistency: int = 50
    actionability: int = 50
    overall: int = 50
    issues: list[str] = []


class ConflictCheckResult(BaseModel):
    has_conflict: bool = False
    description: str = ""


def _extract_json_block(content: str) -> str | None:
    start = content.find('{')
    end = content.rfind('}')
    if start != -1 and end > start:
        return content[start:end + 1]
    return None


def _normalize_quotes(s: str) -> str:
    s = s.replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u2018', '"').replace('\u2019', '"')
    s = s.replace('\u300a', '"').replace('\u300b', '"')
    return s


def _escape_unescaped_inner_quotes(s: str) -> str:
    result = []
    in_string = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == '\\' and i + 1 < len(s):
            result.append(ch)
            result.append(s[i + 1])
            i += 2
            continue
        if ch == '"':
            if not in_string:
                in_string = True
                result.append(ch)
            else:
                if i + 1 < len(s) and s[i + 1] not in (',', '}', ']', ':', ' ', '\n', '\r', '\t'):
                    result.append('\\"')
                else:
                    in_string = False
                    result.append(ch)
            i += 1
            continue
        if in_string and ch in ('\n', '\r'):
            result.append('\\n' if ch == '\n' else '\\r')
            i += 1
            continue
        if in_string and ch == '\t':
            result.append('\\t')
            i += 1
            continue
        result.append(ch)
        i += 1
    return ''.join(result)


def _balance_brackets(s: str) -> str:
    open_curly = s.count('{') - s.count('}')
    open_square = s.count('[') - s.count(']')
    if open_curly > 0:
        s += '}' * open_curly
    if open_square > 0:
        s += ']' * open_square
    return s


def _fix_unquoted_keys(s: str) -> str:
    s = re.sub(r'(?<=[{,])\s*(\w+)\s*:', r' "\1":', s)
    s = re.sub(r':\s*(\w+)(\s*[,}\]])', r': "\1"\2', s)
    return s


def _remove_trailing_commas(s: str) -> str:
    s = re.sub(r',\s*([}\]])', r'\1', s)
    return s


def _force_single_quotes_to_double(s: str) -> str:
    result = []
    in_double = False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == '\\' and i + 1 < len(s):
            result.append(ch)
            result.append(s[i + 1])
            i += 2
            continue
        if ch == '"':
            in_double = not in_double
            result.append(ch)
            i += 1
            continue
        if ch == "'" and not in_double:
            result.append('"')
            i += 1
            continue
        result.append(ch)
        i += 1
    return ''.join(result)


def parse_json_response(content: str, model_class: type[BaseModel]) -> BaseModel | None:
    json_str = _extract_json_block(content)
    if json_str is None:
        return _repair_and_parse(content, model_class)

    try:
        data = json.loads(json_str)
        return model_class.model_validate(data)
    except (json.JSONDecodeError, Exception):
        pass

    return _repair_and_parse(content, model_class)


def _repair_and_parse(content: str, model_class: type[BaseModel]) -> BaseModel | None:
    json_str = _extract_json_block(content)
    if json_str is None:
        return None

    pipeline = [
        _normalize_quotes,
        _force_single_quotes_to_double,
        lambda s: _escape_unescaped_inner_quotes(s),
        _remove_trailing_commas,
        _fix_unquoted_keys,
        _balance_brackets,
    ]

    repaired = json_str
    for step in pipeline:
        try:
            repaired = step(repaired)
        except Exception:
            continue

    try:
        data = json.loads(repaired)
        return model_class.model_validate(data)
    except (json.JSONDecodeError, Exception):
        pass

    for step in pipeline:
        try:
            candidate = step(json_str)
            for step2 in pipeline:
                if step2 is step:
                    continue
                try:
                    candidate = step2(candidate)
                except Exception:
                    continue
            data = json.loads(candidate)
            return model_class.model_validate(data)
        except (json.JSONDecodeError, Exception):
            continue

    try:
        # 修复 Python 风格的布尔值 True/False → JSON 的 true/false
        bool_str = re.sub(r'"has_conflict"\s*:\s*True\b', '"has_conflict": true', json_str, flags=re.IGNORECASE)
        bool_str = re.sub(r'"has_conflict"\s*:\s*False\b', '"has_conflict": false', bool_str, flags=re.IGNORECASE)
        data = json.loads(bool_str)
        return model_class.model_validate(data)
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"All JSON repair attempts failed for {model_class.__name__}: {e}")
        return None


def safe_parse_intent(content: str) -> dict:
    result = parse_json_response(content, IntentResult)
    if result:
        return result.model_dump()
    return {"intent": "general", "confidence": 0.5, "entities": {}}


def safe_parse_decomposition(content: str) -> dict:
    result = parse_json_response(content, DecompositionResult)
    if result:
        return result.model_dump()
    return {"tasks": []}


def safe_parse_conflict_check(content: str) -> dict:
    result = parse_json_response(content, ConflictCheckResult)
    if result:
        return result.model_dump()
    return {"has_conflict": False, "description": ""}
