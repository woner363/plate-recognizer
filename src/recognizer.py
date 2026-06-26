"""车牌识别引擎。

按优先级尝试：
    1. hyperlpr3   - 专为中文车牌优化（推荐）
    2. easyocr     - 通用 OCR 回退方案
    3. MockEngine  - 无依赖时手动输入

通过统一的 RecognitionEngine 协议，业务层只依赖接口。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

from . import plate_validator

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Recognition:
    """单次识别结果 (不可变)。"""
    plate_no: str
    confidence: float


class RecognitionEngine(Protocol):
    name: str
    def recognize(self, image_path: str) -> Recognition | None: ...


class HyperLPR3Engine:
    name = "hyperlpr3"

    def __init__(self) -> None:
        import cv2  # noqa: F401  - 校验存在
        import hyperlpr3 as lpr3
        self._catcher = lpr3.LicensePlateCatcher()
        self._cv2 = __import__("cv2")

    def recognize(self, image_path: str) -> Recognition | None:
        image = self._cv2.imread(image_path)
        if image is None:
            log.warning("无法读取图像: %s", image_path)
            return None
        results = self._catcher(image)
        if not results:
            return None
        # results: [(plate_no, confidence, type, bbox)]
        best = max(results, key=lambda r: r[1])
        plate = plate_validator.normalize(best[0])
        return Recognition(plate_no=plate, confidence=float(best[1]))


class EasyOCREngine:
    name = "easyocr"

    def __init__(self) -> None:
        import easyocr
        # 中文+英文；首次运行会下载模型
        self._reader = easyocr.Reader(["ch_sim", "en"], gpu=False)

    def recognize(self, image_path: str) -> Recognition | None:
        results = self._reader.readtext(image_path)
        if not results:
            return None
        # 选最长、合法度最高的文本
        candidates = []
        for _, text, conf in results:
            normalized = plate_validator.normalize(text)
            score = float(conf) + (1.0 if plate_validator.is_valid(normalized) else 0.0)
            candidates.append((normalized, float(conf), score))
        if not candidates:
            return None
        candidates.sort(key=lambda c: c[2], reverse=True)
        plate, conf, _ = candidates[0]
        if not plate:
            return None
        return Recognition(plate_no=plate, confidence=conf)


class MockEngine:
    """无可用 OCR 库时的占位引擎；总是返回 None，让用户手动输入。"""
    name = "manual"

    def recognize(self, image_path: str) -> Recognition | None:
        log.info("MockEngine: 未安装 OCR 库，需手动输入车牌")
        return None


def load_engine() -> RecognitionEngine:
    """按优先级返回第一个可用引擎。"""
    try:
        engine = HyperLPR3Engine()
        log.info("使用 hyperlpr3 引擎")
        return engine
    except Exception as e:
        log.info("hyperlpr3 不可用: %s", e)
    try:
        engine = EasyOCREngine()
        log.info("使用 easyocr 引擎")
        return engine
    except Exception as e:
        log.info("easyocr 不可用: %s", e)
    log.warning("无可用 OCR 引擎，回退到手动输入模式")
    return MockEngine()
