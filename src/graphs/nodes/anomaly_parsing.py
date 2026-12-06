"""异常分析结果的纯逻辑工具。

本模块**不依赖** LangGraph / LangChain / LLM SDK，只做字符串与数据结构的处理，
因此可以被单元测试直接导入（见 tests/test_anomaly_parsing.py），也可以被其他
工作流复用。

职责边界：
- 从模型输出中"抠"出 JSON（模型偶尔会带解释文字或 ```json 代码块）；
- 把不稳定的模型输出归一化成稳定的结构（字段齐全、类型统一、顺序稳定）。
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

# 业务阈值：费用率环比波动幅度（绝对值）超过该值才算异常。
# 提示词里也会强调 20%，这里用代码再兜一层，避免模型输出不符合阈值的数据。
ANOMALY_THRESHOLD_PCT = float(os.getenv("ANOMALY_THRESHOLD_PCT", "20"))

# 模型输出中可能出现的 JSON 代码块
_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)
# 带百分号的数值（优先匹配，避免把 "20%" 解析成 20 之外的噪声）
_PERCENT_RE = re.compile(r"[-+]?\d+(?:\.\d+)?\s*%")
# 普通数值
_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")

CHANNEL_FIELDS = (
    "channel_name",
    "anomaly_type",
    "fluctuation",
    "attribution_hypothesis",
)


def extract_json_object(text: str) -> str:
    """从模型输出中提取最外层 JSON 对象文本；找不到时返回空字符串。

    兼容三种常见形态：纯 JSON、```json 代码块、JSON 前后夹带解释性文字。
    """
    if not text:
        return ""
    fenced = _FENCE_RE.search(text)
    candidate = fenced.group(1) if fenced else text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end <= start:
        return ""
    return candidate[start : end + 1]


def parse_analysis_json(text: str) -> Dict[str, Any]:
    """把模型输出解析成 dict；无法解析时返回 ``{"channels": []}``。

    调用方若需要区分"解析失败"与"确实没有异常"，应先用
    :func:`extract_json_object` 判断是否存在 JSON，再调用本函数。
    """
    raw = extract_json_object(text)
    if not raw:
        return {"channels": []}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {"channels": []}
    return parsed if isinstance(parsed, dict) else {"channels": []}


def fluctuation_value(value: Any) -> Optional[float]:
    """把波动幅度解析为**带方向**的百分数数值；无法解析时返回 None。

    支持：``"+25%"``、``"-30%"``、``"25"``、``25``、``0.25``（小数按比例换算）。
    统一口径为百分数，例如 ``0.25`` -> ``25.0``、``"-12.5%"`` -> ``-12.5``。
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        # |x| <= 1 视为比例（0.25 表示 25%）
        return round(number * 100, 4) if abs(number) <= 1 else round(number, 4)
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    match = _PERCENT_RE.search(text)
    has_percent = match is not None
    if match is None:
        match = _NUMBER_RE.search(text)
    if match is None:
        return None

    token = match.group(0).replace("%", "").strip()
    try:
        number = float(token)
    except ValueError:
        return None

    if not has_percent and abs(number) <= 1:
        number *= 100
    return round(number, 4)


def format_fluctuation(value: Any) -> str:
    """把波动幅度统一格式化为 ``+25%`` / ``-30%`` / ``0%`` 形式。

    解析失败时保留模型原始文本（清洗掉竖线与换行），避免丢信息。
    """
    number = fluctuation_value(value)
    if number is None:
        return _as_text(value)
    if number > 0:
        return f"+{abs(number):g}%"
    if number < 0:
        return f"-{abs(number):g}%"
    return "0%"


def _as_text(value: Any) -> str:
    """任意值 -> 单行字符串（用于表格单元格与字段归一化）。"""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).replace("\r", " ").replace("\n", " ").strip()


def normalize_channels(
    payload: Any,
    limit: int = 200,
    min_abs_fluctuation: float = ANOMALY_THRESHOLD_PCT,
) -> List[Dict[str, str]]:
    """校验并归一化 ``channels`` 列表。

    - 丢弃非 dict 项、缺少渠道名的项（这类数据无法生成有意义的行）；
    - 统一四个字段的字符串类型，波动幅度统一为 ``+25%`` 口径；
    - ``anomaly_type`` 缺失时用波动方向补全（费用率上升 / 费用率下降）；
    - 波动幅度可解析且绝对值未超过 ``min_abs_fluctuation`` 的项会被剔除，
      保证"异常"由代码兜底而不是只依赖模型遵守提示词；解析失败的项保留，
      以免把真实异常误删；
    - 最多保留 ``limit`` 条，防止模型异常输出撑爆表格。
    """
    if not isinstance(payload, dict):
        return []
    raw = payload.get("channels")
    if not isinstance(raw, list):
        return []

    channels: List[Dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue

        name = _as_text(item.get("channel_name") or item.get("channel"))
        if not name:
            continue

        number = fluctuation_value(item.get("fluctuation"))
        if number is not None and min_abs_fluctuation > 0 and abs(number) <= min_abs_fluctuation:
            continue
        anomaly_type = _as_text(item.get("anomaly_type"))
        if not anomaly_type and number is not None:
            anomaly_type = "费用率上升" if number > 0 else "费用率下降"

        channels.append(
            {
                "channel_name": name,
                "anomaly_type": anomaly_type,
                "fluctuation": format_fluctuation(item.get("fluctuation")),
                "attribution_hypothesis": _as_text(item.get("attribution_hypothesis")),
            }
        )
        if len(channels) >= limit:
            break
    return channels


def sort_channels(channels: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """按波动幅度绝对值从大到小排序，解析失败的项排在最后（保持原相对顺序）。

    业务上先看偏离最狠的渠道，比按模型输出顺序更有用。
    """
    if not channels:
        return []
    return sorted(
        channels,
        key=lambda ch: (
            fluctuation_value(ch.get("fluctuation")) is None,
            -abs(fluctuation_value(ch.get("fluctuation")) or 0.0),
        ),
    )
