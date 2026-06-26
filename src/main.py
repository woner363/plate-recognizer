"""程序入口：python -m src.main  或  python src/main.py"""
from __future__ import annotations

import logging
import sys
import tkinter as tk
from pathlib import Path

# 允许 `python src/main.py` 直接运行
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.db import PlateRepository
    from src.gui import PlateRecognizerApp
    from src.recognizer import load_engine
else:
    from .db import PlateRepository
    from .gui import PlateRecognizerApp
    from .recognizer import load_engine


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"
    image_dir = data_dir / "images"
    db_path = data_dir / "plates.db"
    data_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    repo = PlateRepository(db_path)
    engine = load_engine()

    root = tk.Tk()
    PlateRecognizerApp(root=root, repo=repo, engine=engine, image_dir=image_dir)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
