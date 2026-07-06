"""Atomic file writing utilities to prevent file corruption during power failures."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
import joblib
import pandas as pd


def atomic_write_text(path: Path | str, content: str, encoding: str = "utf-8") -> None:
    """Write text content to a file atomically by writing to a temp file and replacing."""
    target_path = Path(path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    
    # We use a unique temporary filename in the same directory
    temp_path = target_path.with_name(f"{target_path.name}.tmp")
    try:
        temp_path.write_text(content, encoding=encoding)
        # atomic replace
        temp_path.replace(target_path)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def atomic_write_csv(df: pd.DataFrame, path: Path | str, **kwargs: Any) -> None:
    """Write a pandas DataFrame to CSV atomically by writing to a temp file and replacing."""
    target_path = Path(path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    
    temp_path = target_path.with_name(f"{target_path.name}.tmp")
    try:
        df.to_csv(temp_path, **kwargs)
        temp_path.replace(target_path)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def atomic_dump_joblib(obj: Any, path: Path | str) -> None:
    """Dump a Python object using joblib atomically by writing to a temp file and replacing."""
    target_path = Path(path)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    
    temp_path = target_path.with_name(f"{target_path.name}.tmp")
    try:
        joblib.dump(obj, temp_path)
        temp_path.replace(target_path)
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
