#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 部署前將 docs/ 複製到輸出目錄並統一蓋章 __BUILD_VERSION__。

設計原則：
  - 版本號由「git 提交時間（台北時區）＋短雜湊」組成（由呼叫端傳入），同一次提交重跑 CI 版本不變，避免假更新循環。
  - 只替換精確佔位符 __BUILD_VERSION__，寫回時保留原始換行與 UTF-8 編碼。
  - 蓋章完成立即檢核關鍵檔案不得殘留 __BUILD_VERSION__。

用法：
  python scripts/stamp_version.py docs _site 2026.12.28-1100-abc1234
"""
import shutil
import sys
from pathlib import Path

STAMP_EXTS = {'.html', '.js', '.json', '.webmanifest', '.txt'}
REQUIRED_STAMP_FILES = ('index.html', 'sw.js', 'version.json')
PLACEHOLDER = '__BUILD_VERSION__'


def stamp_site(src_dir: Path, out_dir: Path, build_version: str) -> int:
    if not build_version or PLACEHOLDER in build_version:
        raise SystemExit(f'錯誤：版本號不合法：{build_version!r}')
    if not src_dir.is_dir():
        raise SystemExit(f'錯誤：找不到來源目錄：{src_dir}')

    if out_dir.exists():
        shutil.rmtree(out_dir)
    shutil.copytree(src_dir, out_dir)

    replaced_files = 0
    for p in sorted(out_dir.rglob('*')):
        if not p.is_file() or p.suffix.lower() not in STAMP_EXTS:
            continue
        with open(p, 'r', encoding='utf-8', newline='') as f:
            raw = f.read()
        if PLACEHOLDER not in raw:
            continue
        updated = raw.replace(PLACEHOLDER, build_version)
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(updated)
        replaced_files += 1

    # 嚴格檢查關鍵檔案不得殘留佔位符
    for rel in REQUIRED_STAMP_FILES:
        target = out_dir / rel
        if not target.exists():
            raise SystemExit(f'錯誤：輸出目錄缺少必要檔案：{rel}')
        text = target.read_text(encoding='utf-8')
        if PLACEHOLDER in text:
            raise SystemExit(f'錯誤：{rel} 仍殘留未替換的 {PLACEHOLDER}')
        if build_version not in text:
            raise SystemExit(f'錯誤：{rel} 未寫入版本號 {build_version}')

    print(f'✓ 已完成站台蓋章：{build_version}（共替換 {replaced_files} 個檔案，關鍵檔零殘留）')
    return 0


def main() -> int:
    if len(sys.argv) != 4:
        raise SystemExit('用法：python scripts/stamp_version.py <src_dir> <out_dir> <build_version>')
    return stamp_site(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3].strip())


if __name__ == '__main__':
    sys.exit(main())
