"""pywebview JS API – bridge between the Vue frontend and Python backend.

Every public method on :class:`WebApi` is callable from JavaScript via
``window.pywebview.api.<method>(...)``.  Heavy operations run in background
threads and push progress / results back through ``evaluate_js``.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import subprocess
import threading
import traceback
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    import webview

from house_price_tool.workbook import base_output_stem, default_output_path, is_generated_output

def _settings_path() -> Path:
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / "HousePriceTool" / "settings.json"
        return Path.home() / "AppData" / "Roaming" / "HousePriceTool" / "settings.json"
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "HousePriceTool" / "settings.json"
    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "HousePriceTool" / "settings.json"
    return Path.home() / ".config" / "HousePriceTool" / "settings.json"


SETTINGS_PATH = _settings_path()

REPORT_SHEET_NAMES = {
    "所有总价区间",
    "总价面积分布",
    "详细价格表",
    "房价分布",
    "户型统计表",
    "核价异常",
}

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy-loaded heavy modules (pandas, openpyxl, etc.)
# ---------------------------------------------------------------------------

_HEAVY: dict[str, Any] | None = None
_HEAVY_LOCK = threading.Lock()


def _load_heavy() -> dict[str, Any]:
    global _HEAVY
    if _HEAVY is not None:
        return _HEAVY
    with _HEAVY_LOCK:
        if _HEAVY is None:
            import pandas as pd

            from house_price_tool.analyzer.report import analyze_sheet
            from house_price_tool.normalizers.registry import normalize_workbook
            from house_price_tool.workbook import remove_default_normalized_output

            _HEAVY = {
                "pd": pd,
                "analyze_sheet": analyze_sheet,
                "normalize_workbook": normalize_workbook,
                "remove_default_normalized_output": remove_default_normalized_output,
            }
    return _HEAVY


# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------


def _load_settings() -> dict[str, Any]:
    try:
        with SETTINGS_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_settings(settings: dict[str, Any]) -> None:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with SETTINGS_PATH.open("w", encoding="utf-8") as fh:
            json.dump(settings, fh, ensure_ascii=False, indent=2)
    except OSError as exc:
        logger.warning("设置保存失败: %s", exc)


def _open_path(path: Path) -> None:
    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(path)  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except OSError as exc:
        logger.warning("打开路径失败: %s", exc)


# ---------------------------------------------------------------------------
# Header detection (same logic as the tkinter GUI)
# ---------------------------------------------------------------------------


def _is_analyzable_header(values: tuple[object, ...]) -> bool:
    headers = {
        str(v).strip() for v in values if v is not None and str(v).strip()
    }
    required = {"室号", "总价"}
    unit_aliases = {"单元号", "门牌号", "门牌", "幢号/门牌号"}
    area_aliases = {"面积", "建筑面积", "预测面积"}
    return (
        required.issubset(headers)
        and bool(unit_aliases & headers)
        and bool(area_aliases & headers)
    )


# ---------------------------------------------------------------------------
# WebApi – exposed to JavaScript
# ---------------------------------------------------------------------------


class WebApi:
    """pywebview JS-API class.

    Every public method here becomes accessible in the browser via
    ``window.pywebview.api.<name>(...)``.
    """

    def __init__(self) -> None:
        self._window: "webview.Window | None" = None
        self._settings = _load_settings()
        self._normalized_output: Path | None = None
        self._last_output: Path | None = None
        self._converted_sheets: list[str] = []
        self._is_processing = False
        self._analyzable_cache: dict[str, list[str]] = {}

        # Restore last output if it still exists
        saved = self._settings.get("last_output", "")
        if saved:
            p = Path(saved).expanduser()
            if p.exists():
                self._last_output = p

    def set_window(self, window: "webview.Window") -> None:
        self._window = window

    # -- helpers ----------------------------------------------------------

    def _push(self, event_type: str, payload: dict) -> None:
        """Push an event to the Vue frontend."""
        if self._window is None:
            return
        data = json.dumps({"type": event_type, **payload}, ensure_ascii=False)
        js = (
            f"window.dispatchEvent(new CustomEvent('pywebview-event',"
            f"{{detail:{data}}}));"
        )
        try:
            self._window.evaluate_js(js)
        except Exception as exc:
            logger.debug("前端事件推送失败: %s", exc)

    def _push_log(self, msg: str) -> None:
        self._push("log", {"message": msg})

    def _format_error(self, exc: Exception) -> str:
        message = str(exc)
        if isinstance(exc, PermissionError) or "Operation not permitted" in message:
            return (
                "系统阻止了工具访问这个 Excel 文件。\n\n"
                "可以这样处理：\n"
                "1. 如果文件正被 WPS/Excel 打开，先关闭后再试。\n"
                "2. 把文件放到普通文件夹后重新选择。\n"
                "3. 检查系统隐私、安全软件或文件夹权限设置。"
            )
        return message

    def _short_reason(self, reason: str) -> str:
        if reason == "空工作表":
            return reason
        parts = [p.strip() for p in reason.split(";") if p.strip()]
        if not parts:
            return "未匹配到支持的表格结构"
        return "；".join(parts[:2]) + ("；..." if len(parts) > 2 else "")

    def _output_path(self, input_path: Path, suffix: str) -> Path:
        output_dir = str(self._settings.get("output_dir", "")).strip()
        if not output_dir:
            return default_output_path(input_path, suffix)
        target_dir = Path(output_dir).expanduser()
        target_dir.mkdir(parents=True, exist_ok=True)
        return target_dir / f"{base_output_stem(input_path)}_{suffix}{input_path.suffix}"

    def _public_summary(self, summary: dict) -> dict:
        keys = (
            "total_units",
            "buildings",
            "unit_types",
            "total_area",
            "min_price",
            "max_price",
            "price_range",
            "area_range",
        )
        return {key: summary.get(key) for key in keys if key in summary}

    def _to_number(self, value: object) -> float | None:
        if value is None:
            return None
        if isinstance(value, int | float):
            return float(value)
        text = str(value).strip().replace(",", "")
        for token in ("万元", "万", "元", "㎡", "m²"):
            text = text.replace(token, "")
        try:
            return float(text)
        except ValueError:
            return None

    # -- Settings ---------------------------------------------------------

    def get_settings(self) -> dict:
        return dict(self._settings)

    def save_settings(self, settings: dict) -> None:
        self._settings.update(settings)
        _save_settings(self._settings)

    # -- File dialog ------------------------------------------------------

    def browse_file(self) -> str | None:
        if self._window is None:
            return None
        import webview

        last_dir = self._settings.get("last_input_dir", str(Path.home()))
        result = self._window.create_file_dialog(
            webview.FileDialog.OPEN,
            directory=last_dir,
            allow_multiple=False,
            file_types=("Excel 文件 (*.xlsx;*.xls)",),
        )
        if result and len(result) > 0:
            path = result[0]
            self._settings["last_input_dir"] = str(Path(path).parent)
            _save_settings(self._settings)
            return path
        return None

    def browse_output_folder(self) -> str | None:
        if self._window is None:
            return None
        import webview

        last_dir = self._settings.get(
            "output_dir",
            self._settings.get("last_input_dir", str(Path.home())),
        )
        result = self._window.create_file_dialog(
            webview.FileDialog.FOLDER,
            directory=last_dir,
            allow_multiple=False,
        )
        if result and len(result) > 0:
            folder = result[0]
            self._settings["output_dir"] = folder
            _save_settings(self._settings)
            return folder
        return None

    # -- Open files / folders ---------------------------------------------

    def open_file(self, path: str) -> None:
        p = Path(path)
        if p.exists():
            _open_path(p)

    def open_folder(self, path: str) -> None:
        p = Path(path)
        target = p.parent if p.is_file() else p
        if target.exists():
            _open_path(target)

    def get_last_output(self) -> str | None:
        if self._last_output and self._last_output.exists():
            return str(self._last_output)
        return None

    def get_normalized_output(self) -> str | None:
        if self._normalized_output and self._normalized_output.exists():
            return str(self._normalized_output)
        return None

    # -- Normalize --------------------------------------------------------

    def normalize(self, file_path: str, all_sheets: bool, interval: int | None = None) -> None:
        """Start normalization in a background thread."""
        if self._is_processing:
            self._push("error", {"message": "当前任务还在处理中，请稍后再试。"})
            return
        input_path = Path(file_path)
        if is_generated_output(input_path):
            self._reuse_generated_workbook(input_path)
            return
        self._is_processing = True
        self._analyzable_cache.clear()
        self._settings["all_sheets"] = bool(all_sheets)
        if interval:
            self._settings["interval"] = str(interval)
        _save_settings(self._settings)
        t = threading.Thread(
            target=self._normalize_worker,
            args=(input_path, all_sheets),
            daemon=True,
        )
        t.start()

    def _reuse_generated_workbook(self, file_path: Path) -> None:
        if not file_path.exists():
            self._push("error", {"message": "这个整理结果文件不存在，请重新选择原始 Excel。"})
            return

        self._normalized_output = file_path
        self._last_output = file_path
        self._converted_sheets = []
        self._analyzable_cache.clear()
        sheets = self.get_analyzable_sheets()
        self._converted_sheets = list(sheets)

        if not sheets:
            self._push("error", {"message": "这是历史结果文件，但没有找到可分析的标准表。请改选原始 Excel。"})
            return

        self._settings["last_output"] = str(file_path)
        _save_settings(self._settings)
        self._push_log("已选择整理结果文件，直接进入补户型/分析步骤。")
        self._push(
            "normalized",
            {
                "path": str(file_path),
                "sheets": sheets,
                "converted": [],
                "skipped": [],
                "reused_existing": True,
                "message": f"已载入整理结果: {file_path}",
            },
        )

    def _normalize_worker(self, file_path: Path, all_sheets: bool) -> None:
        try:
            modules = _load_heavy()
            normalize_workbook = modules["normalize_workbook"]
            output_path = self._output_path(file_path, "整理后")
            self._push("progress", {"status": "正在识别并整理工作表..."})

            converted, skipped = normalize_workbook(
                input_path=file_path,
                output_path=output_path,
                all_sheets=all_sheets,
                default_house_type=None,
            )

            # Log results
            if converted:
                self._push_log("已整理:")
                for item in converted:
                    self._push_log(
                        f"  {item.source_sheet} -> {item.output_sheet}: "
                        f"{item.rows} 套 ({item.parser})"
                    )
            if skipped:
                self._push_log("已跳过:")
                for item in skipped:
                    self._push_log(
                        f"  {item.source_sheet}: {self._short_reason(item.reason)}"
                    )

            self._normalized_output = output_path
            self._last_output = output_path
            sheets = [item.output_sheet for item in converted]
            self._converted_sheets = sheets

            self._settings["last_output"] = str(output_path)
            _save_settings(self._settings)

            converted_data = [
                {
                    "source_sheet": c.source_sheet,
                    "output_sheet": c.output_sheet,
                    "parser": c.parser,
                    "rows": c.rows,
                }
                for c in converted
            ]
            skipped_data = [
                {
                    "source_sheet": s.source_sheet,
                    "reason": self._short_reason(s.reason),
                }
                for s in skipped
            ]

            msg = f"整理完成: {output_path}" if converted else "没有识别到可整理的工作表。"

            self._push("normalized", {
                "path": str(output_path),
                "sheets": sheets,
                "converted": converted_data,
                "skipped": skipped_data,
                "message": msg,
            })
        except Exception as exc:
            tb = traceback.format_exc()
            self._push_log(f"错误详情:\n{tb}")
            self._push("error", {"message": self._format_error(exc)})
        finally:
            self._is_processing = False

    # -- Analyze ----------------------------------------------------------

    def analyze(self, sheet_name: str, interval: int) -> None:
        """Start analysis in a background thread."""
        if self._is_processing:
            self._push("error", {"message": "当前任务还在处理中，请稍后再试。"})
            return
        if not self._normalized_output or not self._normalized_output.exists():
            self._push("error", {"message": "请先整理标准表。"})
            return
        self._is_processing = True
        self._settings["interval"] = str(interval)
        _save_settings(self._settings)
        t = threading.Thread(
            target=self._analyze_worker,
            args=(self._normalized_output, sheet_name, interval),
            daemon=True,
        )
        t.start()

    def _analyze_worker(
        self, path: Path, sheet_name: str, interval: int
    ) -> None:
        try:
            analyze_sheet = _load_heavy()["analyze_sheet"]
            self._push("progress", {"status": "正在生成分析工作表..."})
            summary = analyze_sheet(path, sheet_name, path, interval)
            self._last_output = path

            self._push_log(f"分析工作表: {sheet_name}")
            self._push_log(
                f"分析完成: {summary['total_units']} 套，"
                f"{summary['buildings']} 栋楼，"
                f"{summary['unit_types']} 种户型"
            )

            self._settings["last_output"] = str(path)
            _save_settings(self._settings)

            self._push("analyzed", {
                "message": f"分析完成: {path}",
                "summary": self._public_summary(summary),
                "output_path": str(path),
            })
        except Exception as exc:
            tb = traceback.format_exc()
            self._push_log(f"错误详情:\n{tb}")
            self._push("error", {"message": self._format_error(exc)})
        finally:
            self._is_processing = False

    # -- Preview / Quality ------------------------------------------------

    def get_preview(self, sheet_name: str, limit: int = 50) -> dict:
        if not self._normalized_output or not self._normalized_output.exists():
            return {"columns": [], "rows": []}
        try:
            from openpyxl import load_workbook

            wb = load_workbook(self._normalized_output, read_only=True, data_only=True)
            try:
                ws = wb[sheet_name]
                it = ws.iter_rows(values_only=True)
                header = next(it, None)
                if header is None:
                    return {"columns": [], "rows": []}
                columns = [
                    str(v) if v is not None else f"列{i+1}"
                    for i, v in enumerate(header)
                ]
                rows = []
                for _, row in zip(range(limit), it):
                    rows.append([self._fmt(v) for v in row])
                return {"columns": columns, "rows": rows}
            finally:
                wb.close()
        except Exception as exc:
            return {"columns": [], "rows": [], "error": str(exc)}

    def _fmt(self, v: object) -> str:
        if v is None:
            return ""
        if isinstance(v, float) and v == int(v):
            return str(int(v))
        return str(v)

    def get_quality(self, sheet_name: str) -> dict:
        if not self._normalized_output or not self._normalized_output.exists():
            return {"total": 0, "complete": 0, "missing": 0, "required": [], "advice": "先导入 Excel 并整理标准表。"}
        try:
            columns, rows = self._read_rows(self._normalized_output, sheet_name, 100000)
            col_index = {name: idx for idx, name in enumerate(columns)}
            total = len(rows)
            ht_idx = col_index.get("户型")
            missing_ht = 0
            complete_ht = 0
            required_names = ["幢号", "单元号", "室号", "面积", "总价"]
            req_indices = {n: col_index.get(n) for n in required_names}
            req_blanks: dict[str, int] = {n: 0 for n in required_names if req_indices[n] is not None}
            empty_vals = {"-", "—", "nan", "None", ""}

            for row in rows:
                if ht_idx is not None:
                    v = row[ht_idx] if ht_idx < len(row) else None
                    t = "" if v is None else str(v).strip()
                    if t and t not in empty_vals:
                        complete_ht += 1
                    else:
                        missing_ht += 1
                for name, idx in req_indices.items():
                    if idx is None:
                        continue
                    v = row[idx] if idx < len(row) else None
                    if v is None or str(v).strip() == "":
                        req_blanks[name] += 1

            if ht_idx is None:
                missing_ht = total

            issues = []
            for name in required_names:
                idx = req_indices[name]
                if idx is None:
                    issues.append(f"缺少列 {name}")
                elif req_blanks.get(name, 0):
                    issues.append(f"{name} 空 {req_blanks[name]} 条")

            advice = "户型完整，可以生成分析表。"
            if missing_ht:
                advice = "请打开 Excel 补齐户型，保存后点击刷新校验。"
            if issues:
                advice = "必要字段存在缺失，请先检查标准表。"

            return {
                "total": total,
                "complete": complete_ht,
                "missing": missing_ht,
                "required": issues[:3],
                "advice": advice,
            }
        except Exception as exc:
            return {
                "total": 0, "complete": 0, "missing": 0,
                "required": ["读取失败"],
                "advice": f"请确认 Excel 已保存并关闭占用：{exc}",
            }

    def get_sheet_summary(self, sheet_name: str) -> dict:
        if not self._normalized_output or not self._normalized_output.exists():
            return {}
        try:
            columns, rows = self._read_rows(self._normalized_output, sheet_name, 100000)
            col_index = {name: idx for idx, name in enumerate(columns)}
            total_units = len(rows)

            def col_values(name: str) -> list[object]:
                idx = col_index.get(name)
                if idx is None:
                    return []
                return [row[idx] for row in rows if idx < len(row)]

            areas = [
                value
                for value in (self._to_number(v) for v in col_values("面积"))
                if value is not None
            ]
            prices = [
                value
                for value in (self._to_number(v) for v in col_values("总价"))
                if value is not None
            ]
            buildings = {
                str(v).strip()
                for v in col_values("幢号")
                if v is not None and str(v).strip()
            }
            unit_types = {
                str(v).strip()
                for v in col_values("户型")
                if v is not None and str(v).strip() not in {"", "-", "—", "nan", "None"}
            }

            min_price = max_price = None
            if prices:
                # Standard tables store total price in yuan; older mock/demo files may use 万元.
                divisor = 10000 if max(prices) > 10000 else 1
                min_price = int(round(min(prices) / divisor))
                max_price = int(round(max(prices) / divisor))

            return {
                "total_units": total_units,
                "buildings": len(buildings),
                "unit_types": len(unit_types),
                "total_area": round(sum(areas), 2) if areas else 0,
                "min_price": min_price,
                "max_price": max_price,
                "price_range": (
                    f"{min_price}万 ~ {max_price}万"
                    if min_price is not None and max_price is not None
                    else ""
                ),
                "area_range": (
                    f"{round(min(areas), 1)}㎡ ~ {round(max(areas), 1)}㎡"
                    if areas else ""
                ),
            }
        except Exception:
            return {}

    def _read_rows(self, path: Path, sheet: str, limit: int):
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[sheet]
            it = ws.iter_rows(values_only=True)
            header = next(it, None)
            if header is None:
                return [], []
            cols = [str(v) if v is not None else f"列{i+1}" for i, v in enumerate(header)]
            data = [list(row) for _, row in zip(range(limit), it)]
            return cols, data
        finally:
            wb.close()

    # -- Analyzable sheets ------------------------------------------------

    def get_analyzable_sheets(self) -> list[str]:
        if not self._normalized_output or not self._normalized_output.exists():
            return []
        try:
            p = self._normalized_output
            cache_key = f"{p}:{p.stat().st_mtime_ns}"
            if cache_key in self._analyzable_cache:
                return list(self._analyzable_cache[cache_key])

            from openpyxl import load_workbook
            wb = load_workbook(p, read_only=True, data_only=True)
            try:
                sheets = []
                for name in wb.sheetnames:
                    if name in REPORT_SHEET_NAMES:
                        continue
                    first = next(
                        wb[name].iter_rows(min_row=1, max_row=1, values_only=True),
                        (),
                    )
                    if _is_analyzable_header(first):
                        sheets.append(name)

                # Preserve ordering: known converted sheets first
                known = [s for s in self._converted_sheets if s in sheets]
                rest = [s for s in sheets if s not in known]
                ordered = known + rest
                self._analyzable_cache[cache_key] = list(ordered)
                return ordered
            finally:
                wb.close()
        except Exception:
            return list(self._converted_sheets)

    # -- Default output path helper ---------------------------------------

    def get_output_hint(self, file_path: str) -> str:
        try:
            p = self._output_path(Path(file_path), "整理后")
            return str(p.parent)
        except Exception:
            return "outputs"

    # -- Preload ----------------------------------------------------------

    def preload(self) -> None:
        """Preload heavy modules in background."""
        threading.Thread(target=_load_heavy, daemon=True).start()
