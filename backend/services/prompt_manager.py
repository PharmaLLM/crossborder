import json
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from loguru import logger

PROMPTS_DIR = Path(__file__).parent.parent / "config" / "prompts"


@dataclass
class PromptTemplate:
    name: str
    version: str = "1.0"
    template: str = ""
    variables: list[str] = field(default_factory=list)
    model_hint: str = ""


class PromptManager:
    def __init__(self):
        self._prompts: dict[str, dict[str, PromptTemplate]] = {}
        self._load_prompts()

    def _load_prompts(self):
        if not PROMPTS_DIR.exists():
            logger.info(f"Prompts directory not found: {PROMPTS_DIR}, using empty prompts")
            return

        for yaml_file in PROMPTS_DIR.glob("*.yaml"):
            try:
                with open(yaml_file, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if not data or "name" not in data:
                    logger.warning(f"Skipping invalid prompt file: {yaml_file}")
                    continue
                name = data["name"]
                version = str(data.get("version", "1.0"))
                template = PromptTemplate(
                    name=name,
                    version=version,
                    template=data.get("template", ""),
                    variables=data.get("variables", []),
                    model_hint=data.get("model_hint", ""),
                )
                if name not in self._prompts:
                    self._prompts[name] = {}
                self._prompts[name][version] = template
                logger.debug(f"Loaded prompt: {name} v{version}")
            except Exception as e:
                logger.error(f"Failed to load prompt file {yaml_file}: {e}")

    def get(self, name: str, version: str = None) -> PromptTemplate | None:
        versions = self._prompts.get(name)
        if not versions:
            return None
        if version:
            return versions.get(version)
        # 按语义版本号比较（1.10.0 > 1.9.0），而非字符串比较
        latest = max(versions.keys(), key=lambda v: tuple(int(x) for x in v.split('.')))
        return versions[latest]

    def render(self, name: str, variables: dict = None, version: str = None) -> str:
        template = self.get(name, version=version)
        if not template:
            logger.warning(f"Prompt not found: {name}")
            return ""

        class DefaultDict(dict):
            def __missing__(self, key):
                return "{" + key + "}"

        if variables:
            try:
                return template.template.format_map(DefaultDict(variables))
            except (ValueError, KeyError) as e:
                logger.warning(f"Prompt template formatting failed for {name}: {e}, returning raw template")
                return template.template
        return template.template

    def list_prompts(self) -> list[str]:
        return list(self._prompts.keys())

    def add_prompt(self, name: str, template: str, variables: list[str] = None, version: str = "1.0", model_hint: str = ""):
        # 校验 name 仅含字母数字、下划线、连字符，防止路径遍历
        if not re.match(r'^[\w-]+$', name):
            logger.warning(f"Invalid prompt name (path traversal risk): {name}")
            return
        prompt = PromptTemplate(
            name=name,
            version=version,
            template=template,
            variables=variables or [],
            model_hint=model_hint,
        )
        if name not in self._prompts:
            self._prompts[name] = {}
        self._prompts[name][version] = prompt
        self._save_prompt_yaml(name, prompt)

    def _save_prompt_yaml(self, name: str, prompt: PromptTemplate):
        if not PROMPTS_DIR.exists():
            return
        try:
            data = {
                "name": prompt.name,
                "version": prompt.version,
                "template": prompt.template,
                "variables": prompt.variables,
                "model_hint": prompt.model_hint,
            }
            file_path = PROMPTS_DIR / f"{name}.yaml"
            with open(file_path, "w", encoding="utf-8") as f:
                yaml.dump(data, f, allow_unicode=True, default_flow_style=False)
            logger.debug(f"Saved prompt: {name} to {file_path}")
        except Exception as e:
            logger.error(f"Failed to save prompt {name}: {e}")


prompt_manager = PromptManager()
