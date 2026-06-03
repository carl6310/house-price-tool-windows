from __future__ import annotations

import os
import sys
from pathlib import Path

import webview

from house_price_tool.web_api import WebApi


def _set_macos_app_name() -> None:
    try:
        from Foundation import NSProcessInfo

        NSProcessInfo.processInfo().setProcessName_("房价整理工作台")
    except Exception:
        pass


def _frontend_target() -> dict[str, str]:
    override = os.environ.get("HOUSE_PRICE_TOOL_FRONTEND_URL")
    if override:
        return {"url": override}

    dist_override = os.environ.get("HOUSE_PRICE_TOOL_FRONTEND_DIST")
    candidates: list[Path] = []
    if dist_override:
        candidates.append(Path(dist_override).expanduser() / "index.html")

    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        candidates.append(Path(frozen_root) / "frontend" / "dist" / "index.html")

    root = Path(__file__).resolve().parents[2]
    candidates.extend(
        [
            root / "frontend" / "dist" / "index.html",
            root.parent / "frontend" / "dist" / "index.html",
        ]
    )

    for candidate in candidates:
        if candidate.exists():
            return {"url": candidate.resolve().as_uri()}

    return {"html": (
        "<!doctype html><meta charset='utf-8'>"
        "<title>房价整理工作台</title>"
        "<body style=\"font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;"
        "padding:32px;background:#f5f7fa;color:#111827\">"
        "<h1>前端资源未构建</h1>"
        "<p>请先在项目根目录运行 <code>cd frontend && npm run build</code>，"
        "或重新执行 <code>python3 scripts/build_mac_app.py</code>。</p>"
        "</body>"
    )}


def _icon_path() -> str | None:
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        for candidate in (
            Path(frozen_root) / "assets" / "app_icon.png",
            Path(frozen_root) / "AppIcon.icns",
        ):
            if candidate.exists():
                return str(candidate)

    root = Path(__file__).resolve().parents[2]
    candidates = [
        root / "AppIcon.icns",
        root / "assets" / "app_icon.png",
        root / "房价整理工作台.app" / "Contents" / "Resources" / "AppIcon.icns",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def main() -> None:
    _set_macos_app_name()
    api = WebApi()
    target = _frontend_target()
    window = webview.create_window(
        "房价整理工作台",
        js_api=api,
        width=1360,
        height=900,
        min_size=(1120, 740),
        background_color="#F5F7FA",
        text_select=True,
        **target,
    )
    api.set_window(window)
    webview.start(icon=_icon_path())


if __name__ == "__main__":
    main()
