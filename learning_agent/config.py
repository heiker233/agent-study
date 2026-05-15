import json
import os
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

from .context import DEFAULT_MODEL_CONTEXT_TOKENS


DEFAULT_MODEL_NAME = "gpt-5.4-mini"
DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_TEMPERATURE = 0.0
DEFAULT_CONFIG_DIR = Path("config")
AUTH_FILE_NAME = "auth.json"
CONFIG_FILE_NAME = "config.toml"


@dataclass(frozen=True)
class AppConfig:
    api_key: str
    base_url: str
    model_name: str
    model_context_tokens: int
    temperature: float
    timeout_seconds: int


def load_app_config(env=None, config_dir=DEFAULT_CONFIG_DIR):
    """集中读取运行配置，供 UI、CLI 和 agent 构建共用。"""
    env = env or os.environ
    file_auth = _load_auth_file(config_dir)
    file_config = _load_config_file(config_dir)
    model_config = file_config.get("model", {})
    return AppConfig(
        api_key=_read_text(
            file_auth.get("api_key"),
            env.get("OPENAI_API_KEY"),
            "",
        ),
        base_url=_read_text(
            model_config.get("base_url"),
            env.get("OPENAI_BASE_URL"),
            "",
        ),
        model_name=_read_text(
            model_config.get("name"),
            env.get("DEEPAGENTS_MODEL"),
            DEFAULT_MODEL_NAME,
        ),
        model_context_tokens=_read_positive_int(
            model_config.get("context_tokens", env.get("MODEL_CONTEXT_TOKENS")),
            DEFAULT_MODEL_CONTEXT_TOKENS,
        ),
        temperature=_read_float(
            model_config.get("temperature", env.get("OPENAI_TEMPERATURE")),
            DEFAULT_TEMPERATURE,
        ),
        timeout_seconds=_read_positive_int(
            model_config.get("timeout_seconds", env.get("OPENAI_TIMEOUT_SECONDS")),
            DEFAULT_TIMEOUT_SECONDS,
        ),
    )


def save_app_config(config, config_dir=DEFAULT_CONFIG_DIR):
    """把前端模型设置保存到本地配置文件，供下次启动复用。"""
    directory = Path(config_dir)
    directory.mkdir(exist_ok=True)
    auth_path = directory / AUTH_FILE_NAME
    config_path = directory / CONFIG_FILE_NAME

    auth_text = json.dumps({"api_key": config.api_key}, ensure_ascii=False, indent=2)
    auth_path.write_text(f"{auth_text}\n", encoding="utf-8")
    config_path.write_text(_render_config_toml(config), encoding="utf-8")


def update_app_config(config, api_key=None, base_url=None, model_name=None):
    """应用前端临时修改的模型连接配置。"""
    return replace(
        config,
        api_key=_clean_optional_text(api_key, config.api_key),
        base_url=_clean_optional_text(base_url, config.base_url),
        model_name=_clean_optional_text(model_name, config.model_name),
    )


def _clean_optional_text(value, fallback):
    if value is None:
        return fallback
    value = str(value).strip()
    return value if value else fallback


def _load_auth_file(config_dir):
    path = Path(config_dir) / AUTH_FILE_NAME
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_config_file(config_dir):
    path = Path(config_dir) / CONFIG_FILE_NAME
    if not path.exists():
        return {}
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(*values):
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _render_config_toml(config):
    return (
        "[model]\n"
        f'base_url = "{_escape_toml_string(config.base_url)}"\n'
        f'name = "{_escape_toml_string(config.model_name)}"\n'
        f"context_tokens = {int(config.model_context_tokens)}\n"
        f"temperature = {float(config.temperature)}\n"
        f"timeout_seconds = {int(config.timeout_seconds)}\n"
    )


def _escape_toml_string(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _read_positive_int(raw_value, default):
    try:
        value = int(raw_value)
        return value if value > 0 else default
    except (TypeError, ValueError):
        return default


def _read_float(raw_value, default):
    try:
        return float(raw_value)
    except (TypeError, ValueError):
        return default
