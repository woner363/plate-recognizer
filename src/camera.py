"""摄像头抓拍封装 (OpenCV)。

提供：
    Camera.open()         打开默认摄像头
    Camera.read_frame()   读取最新一帧 (BGR ndarray)
    Camera.capture_to(path)  抓拍保存为 JPG
    Camera.close()        释放资源
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


class CameraError(RuntimeError):
    """摄像头相关错误。"""


class Camera:
    def __init__(self, device_index: int = 0) -> None:
        self._device_index = device_index
        self._cap = None  # type: ignore[assignment]

    def open(self) -> None:
        import cv2
        cap = cv2.VideoCapture(self._device_index)
        if not cap.isOpened():
            raise CameraError(f"无法打开摄像头 (index={self._device_index})")
        self._cap = cap
        log.info("摄像头已打开: index=%s", self._device_index)

    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()

    def read_frame(self):
        if not self.is_open():
            raise CameraError("摄像头未打开")
        ok, frame = self._cap.read()
        if not ok or frame is None:
            raise CameraError("读取摄像头帧失败")
        return frame

    def capture_to(self, save_dir: str | Path) -> str:
        """抓拍当前帧，保存为带时间戳的 JPG，返回绝对路径。"""
        import cv2
        frame = self.read_frame()
        save_dir = Path(save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        filename = datetime.now().strftime("plate_%Y%m%d_%H%M%S_%f") + ".jpg"
        out_path = save_dir / filename
        if not cv2.imwrite(str(out_path), frame):
            raise CameraError(f"保存图像失败: {out_path}")
        log.info("抓拍已保存: %s", out_path)
        return str(out_path)

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            log.info("摄像头已关闭")

    def __enter__(self) -> "Camera":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
