"""单向同步 Web 静态资源：根目录 ``web/`` 为唯一前端源码，``mediaforge/web/`` 为生成镜像。

背景：服务端（``mediaforge.__main__``）与 wheel 打包读取的是包内 ``mediaforge/web/``，
而根目录 ``web/`` 是开发期编辑的源码。历史上两份被分别人工修改，导致镜像漂移、CI 失败。
本脚本确立单向流水线：**只允许修改 ``web/``，再由本脚本把字节逐份复制到 ``mediaforge/web/``**，
不允许在镜像目录里手工改文件。

用法：
    python scripts/sync_web_assets.py            # 把 web/ 复制到 mediaforge/web/，打印校验和
    python scripts/sync_web_assets.py --check  # 只校验两份逐字节一致，不一致时退出码 1（CI 用）

退出码：0 成功 / 一致；1 不一致或源文件缺失。
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "web"
TARGET_DIR = REPO_ROOT / "mediaforge" / "web"

WEB_ASSETS = ("index.html", "app.js", "style.css")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_pair(name: str) -> tuple[bytes, bytes]:
    source = SOURCE_DIR / name
    target = TARGET_DIR / name
    if not source.is_file():
        raise SystemExit(f"[sync-web-assets] 源文件缺失：{source}")
    return source.read_bytes(), target.read_bytes() if target.is_file() else b""


def check() -> int:
    """返回 0 表示两份逐字节一致，1 表示漂移。"""
    mismatches: list[str] = []
    for name in WEB_ASSETS:
        try:
            source_bytes, target_bytes = _read_pair(name)
        except SystemExit as exc:
            print(exc, file=sys.stderr)
            return 1
        if source_bytes != target_bytes:
            mismatches.append(name)
            print(
                f"[sync-web-assets] 不一致：{name} 源 sha256={_sha256(source_bytes)} "
                f"镜像 sha256={_sha256(target_bytes)}",
                file=sys.stderr,
            )
        else:
            print(f"[sync-web-assets] 一致：{name} sha256={_sha256(source_bytes)}")
    if mismatches:
        print(
            "[sync-web-assets] 镜像漂移：请只修改 web/，然后运行 "
            "`python scripts/sync_web_assets.py` 重新生成 mediaforge/web/。",
            file=sys.stderr,
        )
        return 1
    return 0


def sync() -> int:
    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    for name in WEB_ASSETS:
        source = SOURCE_DIR / name
        if not source.is_file():
            print(f"[sync-web-assets] 源文件缺失：{source}", file=sys.stderr)
            return 1
        target = TARGET_DIR / name
        shutil.copyfile(source, target)
        print(f"[sync-web-assets] 已同步：{name} sha256={_sha256(source.read_bytes())}")
    return 0


def main(argv: list[str]) -> int:
    if "--check" in argv:
        return check()
    return sync()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
