import os
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["Rules"])

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
DOMAIN_RULES_DIR = CONFIG_DIR / "domain_rules"
PLATFORM_RULES_DIR = CONFIG_DIR / "platform_rules"


def _read_yaml(path: Path):
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {path.name}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid YAML: {exc}")


def _write_yaml(path: Path, data: dict):
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Request body must be a JSON object")
    try:
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=400, detail=f"YAML write error: {exc}")


@router.get("/api/rules/domain/{platform}")
async def get_domain_rules(platform: str):
    path = DOMAIN_RULES_DIR / f"{platform}.yaml"
    return _read_yaml(path)


@router.get("/api/rules/platform/{platform}")
async def get_platform_rules(platform: str):
    path = PLATFORM_RULES_DIR / f"{platform}.yaml"
    return _read_yaml(path)


@router.put("/api/rules/domain/{platform}")
async def update_domain_rules(platform: str, data: dict):
    path = DOMAIN_RULES_DIR / f"{platform}.yaml"
    _write_yaml(path, data)
    return {"status": "ok", "platform": platform}


@router.put("/api/rules/platform/{platform}")
async def update_platform_rules(platform: str, data: dict):
    path = PLATFORM_RULES_DIR / f"{platform}.yaml"
    _write_yaml(path, data)
    return {"status": "ok", "platform": platform}


@router.get("/api/rules/platforms")
async def list_platforms():
    platforms = set()
    for rules_dir in (DOMAIN_RULES_DIR, PLATFORM_RULES_DIR):
        if rules_dir.exists():
            for f in os.listdir(rules_dir):
                if f.endswith(".yaml") or f.endswith(".yml"):
                    platforms.add(os.path.splitext(f)[0])
    return {"platforms": sorted(platforms)}
