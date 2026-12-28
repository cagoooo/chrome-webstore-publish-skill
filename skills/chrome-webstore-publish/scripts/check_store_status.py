#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查詢 Chrome 線上應用程式商店公開頁面的已發布版本與更新日期（Python 3.9+ 零外部套件）。

為什麼需要這支小工具：
  Chrome 商店頁面在部分嵌入式或自動化瀏覽器常被阻擋，且審核通過通知信往往比實際上線慢。
  直接抓取公開商店頁 HTML 解析版本與更新日期，最快確認新版是否已正式上線。

用法範例：
  python check_store_status.py --item-id <32碼商店項目ID>
  python check_store_status.py --url "https://chromewebstore.google.com/detail/<項目ID>" --json
"""
import argparse
import html as html_lib
import json
import re
import sys
import urllib.error
import urllib.request
from typing import Dict

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

ITEM_ID_RE = re.compile(r'([a-p]{32})')
TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
VERSION_PATTERNS = [
    re.compile(r'版本\s*</[^>]+>\s*<[^>]+>([^<]+)<', re.I),
    re.compile(r'Version\s*</[^>]+>\s*<[^>]+>([^<]+)<', re.I),
]
UPDATED_PATTERNS = [
    re.compile(r'更新日期\s*</[^>]+>\s*<[^>]+>([^<]+)<', re.I),
    re.compile(r'Updated\s*</[^>]+>\s*<[^>]+>([^<]+)<', re.I),
    re.compile(r'(\d{4}年\d{1,2}月\d{1,2}日)'),
]


def extract_item_id(raw_id: str, raw_url: str) -> str:
    candidate = (raw_id or '').strip()
    if candidate:
        m = ITEM_ID_RE.search(candidate)
        if m:
            return m.group(1)
    if raw_url:
        m = ITEM_ID_RE.search(raw_url)
        if m:
            return m.group(1)
    raise SystemExit('錯誤：請提供合法的 32 碼 Chrome 商店項目 ID（--item-id 或 --url）')


def parse_store_html(page_html: str) -> Dict[str, str]:
    title_m = TITLE_RE.search(page_html)
    title = html_lib.unescape(title_m.group(1)).strip() if title_m else ''

    version = ''
    for pat in VERSION_PATTERNS:
        m = pat.search(page_html)
        if m:
            version = html_lib.unescape(m.group(1)).strip()
            break

    updated = ''
    for pat in UPDATED_PATTERNS:
        m = pat.search(page_html)
        if m:
            updated = html_lib.unescape(m.group(1)).strip()
            break

    return {
        'title': title,
        'version': version,
        'updated': updated,
    }


def fetch_store_page(item_id: str, lang: str = 'zh-TW') -> str:
    url = f'https://chromewebstore.google.com/detail/{item_id}?hl={lang}'
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36',
            'Accept-Language': f'{lang},zh;q=0.9,en;q=0.8',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as exc:
        raise SystemExit(f'查詢失敗：HTTP {exc.code}（若為 404，可能是項目尚未公開、ID 錯誤或為私人項目）')
    except Exception as exc:
        raise SystemExit(f'查詢失敗：無法連線至 Chrome 商店（{exc}）')


def main() -> int:
    ap = argparse.ArgumentParser(description='查詢 Chrome 商店公開頁版本與更新日期')
    ap.add_argument('--item-id', default='', help='32 碼 Chrome 商店項目 ID')
    ap.add_argument('--url', default='', help='Chrome 商店項目網址')
    ap.add_argument('--lang', default='zh-TW', help='頁面語系（預設 zh-TW）')
    ap.add_argument('--json', action='store_true', help='以 JSON 格式輸出')
    args = ap.parse_args()

    item_id = extract_item_id(args.item_id, args.url)
    page_html = fetch_store_page(item_id, args.lang)
    info = parse_store_html(page_html)
    info['item_id'] = item_id
    info['url'] = f'https://chromewebstore.google.com/detail/{item_id}'

    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f'商店項目：{info["title"] or item_id}')
        print(f'公開網址：{info["url"]}')
        print(f'目前版本：{info["version"] or "（未解析到，可能剛上線或版面變更）"}')
        print(f'更新日期：{info["updated"] or "（未解析到）"}')

    return 0 if info['version'] else 1


if __name__ == '__main__':
    sys.exit(main())
