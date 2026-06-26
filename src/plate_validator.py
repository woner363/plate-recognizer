"""中国车牌号格式校验与规范化。

支持：
  - 蓝牌 / 黄牌 (7位): 京A12345
  - 新能源 (8位): 京AD12345 / 京AF12345
"""
from __future__ import annotations

import re

# 省份简称
PROVINCES = "京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼"

# 普通车牌 7位
RE_NORMAL = re.compile(rf"^[{PROVINCES}][A-Z][A-Z0-9]{{5}}$")
# 新能源车牌 8位
RE_NEW_ENERGY = re.compile(rf"^[{PROVINCES}][A-Z][A-Z0-9]{{6}}$")


def normalize(plate: str) -> str:
    """去除空格、点号、连字符，转大写。"""
    if plate is None:
        return ""
    return re.sub(r"[\s\.\-·]+", "", plate).upper()


def is_valid(plate: str) -> bool:
    """是否符合中国车牌格式。"""
    p = normalize(plate)
    if not p:
        return False
    return bool(RE_NORMAL.match(p) or RE_NEW_ENERGY.match(p))


def describe_error(plate: str) -> str | None:
    """返回错误描述；合法时返回 None。"""
    p = normalize(plate)
    if not p:
        return "车牌号不能为空"
    if len(p) not in (7, 8):
        return f"车牌位数应为 7 或 8，当前 {len(p)} 位"
    if p[0] not in PROVINCES:
        return f"首字必须是中国省份简称之一（如 京/沪/粤）"
    if not is_valid(p):
        return "格式不符合中国车牌规则"
    return None
