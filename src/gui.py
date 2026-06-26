"""车牌识别系统 - 主 GUI (Tkinter)。

布局：
  ┌─────────────────────────────┬─────────────────────────────────┐
  │ 摄像头预览                  │ 记录表格 (Treeview)             │
  │ [抓拍并识别]                │ [修正] [删除] [导出CSV] [打开图像]│
  │ [从文件识别…]               │                                 │
  └─────────────────────────────┴─────────────────────────────────┘
"""
from __future__ import annotations

import logging
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Optional

from .camera import Camera, CameraError
from .db import PlateRecord, PlateRepository
from .plate_validator import describe_error, normalize
from .recognizer import RecognitionEngine, load_engine

log = logging.getLogger(__name__)

PREVIEW_WIDTH = 480
PREVIEW_HEIGHT = 360
PREVIEW_INTERVAL_MS = 33  # ~30 fps


class PlateRecognizerApp:
    def __init__(
        self,
        root: tk.Tk,
        repo: PlateRepository,
        engine: RecognitionEngine,
        image_dir: Path,
    ) -> None:
        self._root = root
        self._repo = repo
        self._engine = engine
        self._image_dir = image_dir
        self._camera: Optional[Camera] = None
        self._preview_img = None  # 保留引用防止 GC
        self._preview_running = False

        self._build_ui()
        self._refresh_table()
        self._try_start_camera()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self._root.title("车牌识别系统")
        self._root.geometry("1100x620")

        main = ttk.Frame(self._root, padding=8)
        main.pack(fill=tk.BOTH, expand=True)

        # 左侧：摄像头
        left = ttk.LabelFrame(main, text="摄像头预览", padding=8)
        left.pack(side=tk.LEFT, fill=tk.Y)

        self._preview_label = ttk.Label(
            left, width=PREVIEW_WIDTH, anchor="center",
            text="(摄像头未启动)", background="#222", foreground="white",
        )
        self._preview_label.configure(width=int(PREVIEW_WIDTH / 8))
        self._preview_label.pack()
        # 使用固定大小占位
        self._preview_label.config(width=int(PREVIEW_WIDTH / 7))

        btns = ttk.Frame(left)
        btns.pack(pady=8, fill=tk.X)
        ttk.Button(btns, text="📷 抓拍并识别", command=self._on_capture).pack(fill=tk.X, pady=2)
        ttk.Button(btns, text="📁 从文件识别…", command=self._on_pick_file).pack(fill=tk.X, pady=2)
        ttk.Button(btns, text="🔁 重启摄像头", command=self._try_start_camera).pack(fill=tk.X, pady=2)

        engine_label = ttk.Label(left, text=f"识别引擎: {self._engine.name}", foreground="#555")
        engine_label.pack(pady=(8, 0))

        # 右侧：记录表格
        right = ttk.LabelFrame(main, text="识别记录", padding=8)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0))

        columns = ("id", "plate_no", "confidence", "captured_at", "corrected", "note")
        self._tree = ttk.Treeview(right, columns=columns, show="headings", height=20)
        headings = {
            "id": ("ID", 50),
            "plate_no": ("车牌号", 110),
            "confidence": ("置信度", 70),
            "captured_at": ("拍摄时间", 150),
            "corrected": ("已修正", 60),
            "note": ("备注", 180),
        }
        for col, (title, width) in headings.items():
            self._tree.heading(col, text=title)
            self._tree.column(col, width=width, anchor="center")
        self._tree.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        sb = ttk.Scrollbar(right, orient="vertical", command=self._tree.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self._tree.configure(yscrollcommand=sb.set)
        self._tree.bind("<Double-1>", lambda e: self._on_correct())

        tbtns = ttk.Frame(main)
        tbtns.pack(side=tk.BOTTOM, fill=tk.X, pady=(8, 0))
        ttk.Button(tbtns, text="✏️ 修正选中", command=self._on_correct).pack(side=tk.LEFT, padx=2)
        ttk.Button(tbtns, text="🗑 删除选中", command=self._on_delete).pack(side=tk.LEFT, padx=2)
        ttk.Button(tbtns, text="🖼 查看图像", command=self._on_view_image).pack(side=tk.LEFT, padx=2)
        ttk.Button(tbtns, text="💾 导出 CSV", command=self._on_export_csv).pack(side=tk.RIGHT, padx=2)
        ttk.Button(tbtns, text="🔄 刷新", command=self._refresh_table).pack(side=tk.RIGHT, padx=2)

        self._status = tk.StringVar(value="就绪")
        ttk.Label(self._root, textvariable=self._status, anchor="w",
                  relief=tk.SUNKEN, padding=4).pack(fill=tk.X, side=tk.BOTTOM)

        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

    # -------------------------------------------------------------- camera
    def _try_start_camera(self) -> None:
        if self._camera is not None:
            self._camera.close()
            self._camera = None
        try:
            cam = Camera(device_index=0)
            cam.open()
            self._camera = cam
            self._preview_running = True
            self._set_status("摄像头已启动")
            self._update_preview()
        except CameraError as e:
            self._preview_label.configure(image="", text=f"(摄像头不可用)\n{e}")
            self._set_status(f"摄像头不可用: {e}")

    def _update_preview(self) -> None:
        if not self._preview_running or self._camera is None:
            return
        try:
            frame = self._camera.read_frame()
            import cv2
            from PIL import Image, ImageTk
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame).resize((PREVIEW_WIDTH, PREVIEW_HEIGHT))
            self._preview_img = ImageTk.PhotoImage(img)
            self._preview_label.configure(image=self._preview_img, text="")
        except Exception as e:
            log.warning("预览失败: %s", e)
        self._root.after(PREVIEW_INTERVAL_MS, self._update_preview)

    # -------------------------------------------------------------- actions
    def _on_capture(self) -> None:
        if self._camera is None:
            messagebox.showwarning("提示", "摄像头未启动，请使用「从文件识别」或点击「重启摄像头」。")
            return
        try:
            image_path = self._camera.capture_to(self._image_dir)
        except CameraError as e:
            messagebox.showerror("抓拍失败", str(e))
            return
        self._recognize_async(image_path)

    def _on_pick_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择车牌图像",
            filetypes=[("图像文件", "*.jpg *.jpeg *.png *.bmp"), ("所有文件", "*.*")],
        )
        if path:
            self._recognize_async(path)

    def _recognize_async(self, image_path: str) -> None:
        """在后台线程做识别，避免阻塞 UI。"""
        self._set_status(f"正在识别: {Path(image_path).name} ...")

        def worker() -> None:
            try:
                result = self._engine.recognize(image_path)
            except Exception as e:
                log.exception("识别异常")
                self._root.after(0, lambda: messagebox.showerror("识别失败", str(e)))
                self._root.after(0, lambda: self._set_status("识别失败"))
                return
            self._root.after(0, lambda: self._handle_recognition(image_path, result))

        threading.Thread(target=worker, daemon=True).start()

    def _handle_recognition(self, image_path: str, result) -> None:
        if result is None or not result.plate_no:
            # 自动识别失败 → 让用户手动输入
            self._set_status("未识别到车牌，请手动输入")
            plate = self._ask_plate(prompt="未自动识别到车牌，请手动输入车牌号：", initial="")
            if plate is None:
                return
            self._repo.add(plate, confidence=0.0, image_path=image_path)
            self._set_status(f"已手动添加: {plate}")
        else:
            plate = normalize(result.plate_no)
            err = describe_error(plate)
            if err:
                # 自动识别但格式不合法
                self._set_status(f"识别结果疑似有误: {plate}")
                corrected = self._ask_plate(
                    prompt=f"识别结果「{plate}」格式异常：{err}\n请确认或修正：",
                    initial=plate,
                )
                if corrected is None:
                    return
                plate = corrected
            self._repo.add(plate, confidence=result.confidence, image_path=image_path)
            self._set_status(f"识别完成: {plate} (置信度 {result.confidence:.2f})")
        self._refresh_table()

    def _ask_plate(self, prompt: str, initial: str) -> Optional[str]:
        """带格式校验的车牌输入对话框。"""
        while True:
            value = simpledialog.askstring("车牌输入", prompt, initialvalue=initial, parent=self._root)
            if value is None:
                return None  # 用户取消
            value = normalize(value)
            err = describe_error(value)
            if err:
                if not messagebox.askretrycancel("格式错误", f"{err}\n是否重新输入？"):
                    # 用户坚持使用 → 允许，但标记备注
                    return value
                initial = value
                continue
            return value

    def _on_correct(self) -> None:
        record = self._selected_record()
        if record is None:
            return
        new_plate = self._ask_plate(
            prompt=f"修正车牌（当前: {record.plate_no}）：",
            initial=record.plate_no,
        )
        if new_plate is None or new_plate == record.plate_no:
            return
        note = simpledialog.askstring(
            "备注", "可选：填写修正原因 / 备注", parent=self._root,
        ) or record.note
        try:
            self._repo.update_plate(record.id, new_plate, note)
        except ValueError as e:
            messagebox.showerror("修正失败", str(e))
            return
        self._set_status(f"已修正: {record.plate_no} → {new_plate}")
        self._refresh_table()

    def _on_delete(self) -> None:
        record = self._selected_record()
        if record is None:
            return
        if not messagebox.askyesno("确认删除", f"删除记录 ID={record.id} ({record.plate_no})?"):
            return
        self._repo.delete(record.id)
        self._set_status(f"已删除 ID={record.id}")
        self._refresh_table()

    def _on_view_image(self) -> None:
        record = self._selected_record()
        if record is None:
            return
        if not record.image_path or not Path(record.image_path).exists():
            messagebox.showinfo("提示", "该记录没有关联图像或图像已被删除。")
            return
        import subprocess, sys
        if sys.platform == "darwin":
            subprocess.run(["open", record.image_path], check=False)
        elif sys.platform.startswith("win"):
            import os
            os.startfile(record.image_path)  # type: ignore[attr-defined]
        else:
            subprocess.run(["xdg-open", record.image_path], check=False)

    def _on_export_csv(self) -> None:
        path = filedialog.asksaveasfilename(
            title="导出 CSV", defaultextension=".csv",
            initialfile="plates.csv",
            filetypes=[("CSV", "*.csv")],
        )
        if not path:
            return
        try:
            n = self._repo.export_csv(path)
        except Exception as e:
            messagebox.showerror("导出失败", str(e))
            return
        messagebox.showinfo("导出成功", f"已导出 {n} 条记录到\n{path}")
        self._set_status(f"已导出 {n} 条记录")

    # ---------------------------------------------------------- helpers
    def _selected_record(self) -> Optional[PlateRecord]:
        sel = self._tree.selection()
        if not sel:
            messagebox.showinfo("提示", "请先在表格中选择一行")
            return None
        record_id = int(self._tree.item(sel[0], "values")[0])
        for r in self._repo.list_all():
            if r.id == record_id:
                return r
        return None

    def _refresh_table(self) -> None:
        for row in self._tree.get_children():
            self._tree.delete(row)
        for r in self._repo.list_all():
            self._tree.insert("", tk.END, values=(
                r.id,
                r.plate_no,
                f"{r.confidence:.2f}",
                r.captured_at,
                "✓" if r.corrected else "",
                r.note or "",
            ))

    def _set_status(self, text: str) -> None:
        self._status.set(text)
        log.info(text)

    def _on_close(self) -> None:
        self._preview_running = False
        if self._camera is not None:
            self._camera.close()
        self._root.destroy()
