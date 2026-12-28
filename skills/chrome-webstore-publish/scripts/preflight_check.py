#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chrome 線上應用程式商店送審前自動體檢工具（跨平台純 Python 3.9+，零外部套件）。

用法範例：
  python preflight_check.py --ext-dir ./extension
  python preflight_check.py --ext-dir ./extension --listing ./docs/store/listing.md --baseline ./release/store-baseline.json
  python preflight_check.py --ext-dir ./extension --baseline ./release/store-baseline.json --init-baseline
  python preflight_check.py --ext-dir ./extension --json
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

PERMISSION_KEYS = (
    'permissions',
    'optional_permissions',
    'host_permissions',
    'optional_host_permissions',
)

SKIP_SCAN_DIRS = {'.git', 'node_modules', '__pycache__', 'vendor', 'dist', 'build'}
DEV_CLUTTER_DIRS = {'.git', 'node_modules', '__pycache__', '.vscode', '.idea'}
SENSITIVE_FILENAMES = {
    '.env',
    '.env.local',
    '.env.production',
    'credentials.json',
    'service-account.json',
    'publisher_id.txt',
}
DEV_CLUTTER_FILES = {'thumbs.db', '.ds_store', 'package-lock.json'}

CHROME_VERSION_RE = re.compile(r'^(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){0,3}$')
REMOTE_SCRIPT_RE = re.compile(r'<script\b[^>]*\bsrc\s*=\s*["\']https?://[^"\']+["\']', re.I)
EVAL_RE = re.compile(r'(?<!\w)(?:eval\s*\(|new\s+Function\s*\()')
DYNAMIC_INNERHTML_RE = re.compile(
    r'\.(?:innerHTML|outerHTML)\s*[+]?=\s*`[^`]*\$\{|\.insertAdjacentHTML\s*\([^)]*\$\{|\.(?:innerHTML|outerHTML)\s*[+]?=\s*[^"\'`\s;][^;\n]*',
)
GOOGLE_API_KEY_RE = re.compile(r'AIzaSy[0-9A-Za-z_-]{25,}')
PRIVATE_KEY_RE = re.compile(r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----')
URL_RE = re.compile(r'https?://[^\s)\]>]+')
SLASH_STUFFING_RE = re.compile(r'(?:[^\s、，,。；;：:/／]{1,8}[／/]){3,}[^\s、，,。；;：:/／]{1,8}')
COMMA_STUFFING_RE = re.compile(r'(?:[^\s、，,。；;：:/／]{1,8}、){4,}[^\s、，,。；;：:/／]{1,8}')


def host_of(pattern: str) -> str:
    m = re.match(r'^[a-z*]+://([^/]+)', pattern, re.I)
    return (m.group(1) if m else pattern).lower()


def extract_access(manifest: Dict[str, Any]) -> Dict[str, List[str]]:
    acc: Dict[str, List[str]] = {
        k: sorted(set(str(x) for x in manifest.get(k, []) if isinstance(x, str)))
        for k in PERMISSION_KEYS
    }
    hosts: Set[str] = set()
    for cs in manifest.get('content_scripts', []) or []:
        if isinstance(cs, dict):
            for pat in cs.get('matches', []) or []:
                if isinstance(pat, str):
                    hosts.add(host_of(pat))
    acc['content_script_hosts'] = sorted(hosts)
    return acc


def add_finding(
    findings: List[Dict[str, str]],
    level: str,
    code: str,
    message: str,
    file_path: str = '',
    hint: str = '',
) -> None:
    item: Dict[str, str] = {
        'level': level,
        'code': code,
        'message': message,
    }
    if file_path:
        item['file'] = file_path
    if hint:
        item['hint'] = hint
    findings.append(item)


def check_manifest(ext_dir: Path, findings: List[Dict[str, str]]) -> Optional[Dict[str, Any]]:
    m_path = ext_dir / 'manifest.json'
    if not m_path.exists():
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_MISSING',
            '外掛資料夾根目錄找不到 manifest.json',
            'manifest.json',
            '請確認 --ext-dir 指向包含 manifest.json 的資料夾',
        )
        return None

    try:
        manifest = json.loads(m_path.read_text(encoding='utf-8'))
    except Exception as exc:
        add_finding(findings, 'FAIL', 'MANIFEST_INVALID_JSON', f'manifest.json 解析失敗：{exc}', 'manifest.json')
        return None

    if manifest.get('manifest_version') != 3:
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_NOT_MV3',
            f'manifest_version 為 {manifest.get("manifest_version")}，Chrome 商店要求 Manifest V3',
            'manifest.json',
        )

    version = str(manifest.get('version', '')).strip()
    if not version or not CHROME_VERSION_RE.match(version):
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_BAD_VERSION',
            f'version 格式不符合 Chrome 規範：{version!r}',
            'manifest.json',
            '需為 1 至 4 組由點分隔的整數（每段 0～65535），例如 1.0.0',
        )

    name = str(manifest.get('name', '')).strip()
    if not name:
        add_finding(findings, 'FAIL', 'MANIFEST_MISSING_NAME', 'manifest.json 缺少 name 欄位', 'manifest.json')
    else:
        if len(name) > 75:
            add_finding(
                findings,
                'FAIL',
                'MANIFEST_NAME_TOO_LONG',
                f'name 長度 {len(name)} 字元，超過商店上限 75 字元',
                'manifest.json',
            )
        if re.search(r'[｜|]', name) or len(re.findall(r'[、／/]', name)) >= 2:
            add_finding(
                findings,
                'FAIL',
                'YELLOW_ARGON_NAME',
                f'name「{name}」含有分隔線或多重頓號／斜線功能堆疊，極易觸發 Yellow Argon 退件',
                'manifest.json',
                '請改為乾淨品牌名稱（必要時僅加一組括號說明用途或適用區域）',
            )

    short_name = str(manifest.get('short_name', '')).strip()
    if short_name and len(short_name) > 12:
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_SHORT_NAME_TOO_LONG',
            f'short_name 長度 {len(short_name)} 字元，建議不超過 12 字元',
            'manifest.json',
        )

    desc = str(manifest.get('description', '')).strip()
    if not desc:
        add_finding(findings, 'WARN', 'MANIFEST_MISSING_DESC', 'manifest.json 缺少 description 摘要', 'manifest.json')
    elif len(desc) > 132:
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_DESC_TOO_LONG',
            f'description 長度 {len(desc)} 字元，超過 Chrome 商店上限 132 字元',
            'manifest.json',
        )

    if manifest.get('update_url'):
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_UPDATE_URL',
            '商店版 manifest.json 不可包含 update_url 欄位',
            'manifest.json',
            '從 Chrome 商店安裝的擴充功能由商店自動管理更新，請移除 update_url',
        )

    if manifest.get('key'):
        add_finding(
            findings,
            'WARN',
            'MANIFEST_UNPACKED_KEY',
            'manifest.json 包含 key 欄位：商店上傳時不需自帶，且事後替未封裝版加 key 會造成重開 Chrome 後外掛消失',
            'manifest.json',
            '除非確認是新專案首次建立且已知其影響，建議移除 key 欄位',
        )

    icons = manifest.get('icons') or {}
    if '128' not in icons:
        add_finding(
            findings,
            'FAIL',
            'MANIFEST_MISSING_ICON128',
            'manifest.json 缺少 128×128 圖示（icons["128"]），Chrome 商店上架必備',
            'manifest.json',
        )

    # 檢查所有引用的檔案是否確實存在
    refs: List[Tuple[str, str]] = []
    if isinstance(icons, dict):
        for k, v in icons.items():
            if isinstance(v, str):
                refs.append((f'icons.{k}', v))

    action = manifest.get('action') or {}
    if isinstance(action, dict):
        if isinstance(action.get('default_popup'), str):
            refs.append(('action.default_popup', action['default_popup']))
        d_icon = action.get('default_icon')
        if isinstance(d_icon, str):
            refs.append(('action.default_icon', d_icon))
        elif isinstance(d_icon, dict):
            for k, v in d_icon.items():
                if isinstance(v, str):
                    refs.append((f'action.default_icon.{k}', v))

    bg = manifest.get('background') or {}
    if isinstance(bg, dict) and isinstance(bg.get('service_worker'), str):
        refs.append(('background.service_worker', bg['service_worker']))

    if isinstance(manifest.get('options_page'), str):
        refs.append(('options_page', manifest['options_page']))
    opt_ui = manifest.get('options_ui') or {}
    if isinstance(opt_ui, dict) and isinstance(opt_ui.get('page'), str):
        refs.append(('options_ui.page', opt_ui['page']))

    sp = manifest.get('side_panel') or {}
    if isinstance(sp, dict) and isinstance(sp.get('default_path'), str):
        refs.append(('side_panel.default_path', sp['default_path']))

    for idx, cs in enumerate(manifest.get('content_scripts', []) or []):
        if isinstance(cs, dict):
            for key in ('js', 'css'):
                for item in cs.get(key, []) or []:
                    if isinstance(item, str):
                        refs.append((f'content_scripts[{idx}].{key}', item))

    for field, rel in refs:
        target = ext_dir / rel
        if not target.exists():
            add_finding(
                findings,
                'FAIL',
                'MISSING_REFERENCED_FILE',
                f'manifest.json 的 {field} 引用了不存在的檔案：{rel}',
                'manifest.json',
            )

    return manifest


def check_baseline(
    manifest: Dict[str, Any],
    baseline_path: Path,
    init_baseline: bool,
    findings: List[Dict[str, str]],
) -> None:
    acc = extract_access(manifest)
    if init_baseline:
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        with open(baseline_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(acc, ensure_ascii=False, indent=2) + '\n')
        add_finding(
            findings,
            'INFO',
            'BASELINE_WRITTEN',
            f'已將目前權限與網域寫入權限基線：{baseline_path}',
        )
        return

    if not baseline_path.exists():
        add_finding(
            findings,
            'WARN',
            'BASELINE_NOT_FOUND',
            f'找不到權限基線檔：{baseline_path}（首次上架後建議執行 --init-baseline 鎖定權限）',
        )
        return

    base = json.loads(baseline_path.read_text(encoding='utf-8'))
    added: List[str] = []
    for key, vals in acc.items():
        base_set = set(base.get(key, []))
        for val in vals:
            if val not in base_set:
                added.append(f'{key}: {val}')
    if added:
        add_finding(
            findings,
            'FAIL',
            'PERMISSION_BASELINE_EXPANDED',
            '偵測到比已上架基線多出的權限或網域，升級時 Chrome 會自動停用老師的外掛並要求重新同意：'
            + '；'.join(added),
            str(baseline_path),
            '若屬必要新增，請先同步更新隱私權說明與權限理由，再執行 --init-baseline 更新基線',
        )


def check_files_and_code(ext_dir: Path, strict: bool, findings: List[Dict[str, str]]) -> None:
    for p in sorted(ext_dir.rglob('*')):
        rel = p.relative_to(ext_dir).as_posix()
        parts = rel.split('/')
        lower_parts = [x.lower() for x in parts]

        if p.is_dir():
            if p.name.lower() in DEV_CLUTTER_DIRS:
                add_finding(
                    findings,
                    'WARN',
                    'DEV_CLUTTER_DIR',
                    f'外掛目錄內含開發資料夾：{rel}（打包時必須排除）',
                    rel,
                )
            continue

        name_lower = p.name.lower()
        if name_lower in SENSITIVE_FILENAMES or name_lower.endswith('.pem') or name_lower.endswith('.key'):
            add_finding(
                findings,
                'FAIL',
                'SENSITIVE_FILE_IN_EXT',
                f'外掛目錄內發現敏感憑證或環境檔：{rel}',
                rel,
                '請立刻移出外掛資料夾並加入 .gitignore，避免打包上傳或公開外洩',
            )
            continue

        if name_lower in DEV_CLUTTER_FILES:
            add_finding(
                findings,
                'WARN',
                'DEV_CLUTTER_FILE',
                f'外掛目錄內含系統雜物或開發檔：{rel}（打包時會自動排除）',
                rel,
            )

        if any(d in SKIP_SCAN_DIRS for d in lower_parts[:-1]):
            continue

        ext = p.suffix.lower()
        if ext not in {'.js', '.mjs', '.cjs', '.html', '.htm', '.json', '.css'}:
            continue

        try:
            text = p.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue

        # 1. 機密與私鑰掃描
        if GOOGLE_API_KEY_RE.search(text):
            add_finding(
                findings,
                'FAIL',
                'SECRET_DETECTED',
                f'偵測到疑似硬編碼 Google API Key（AIzaSy...）：{rel}',
                rel,
                'API Key 不可寫死在擴充功能套件裡，應改由使用者在設定頁自填或由後端安全代理',
            )
        if PRIVATE_KEY_RE.search(text):
            add_finding(
                findings,
                'FAIL',
                'SECRET_DETECTED',
                f'偵測到私鑰內容（PRIVATE KEY）：{rel}',
                rel,
            )

        # 2. Blue Argon（遠端代管程式碼風險）
        if ext in {'.html', '.htm'}:
            for idx, line in enumerate(text.splitlines(), 1):
                if REMOTE_SCRIPT_RE.search(line):
                    add_finding(
                        findings,
                        'FAIL',
                        'BLUE_ARGON_REMOTE_SCRIPT',
                        f'{rel}:{idx} 載入遠端外部 <script src="http...">，MV3 必退 Blue Argon',
                        f'{rel}:{idx}',
                        '請將需要的第三方函式庫下載至擴充功能內（例如 vendor/）離線載入',
                    )

        if ext in {'.js', '.mjs', '.cjs'}:
            for idx, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith('//') or stripped.startswith('*'):
                    continue
                if EVAL_RE.search(line):
                    add_finding(
                        findings,
                        'FAIL',
                        'BLUE_ARGON_EVAL',
                        f'{rel}:{idx} 使用 eval() 或 new Function()，違反 MV3 遠端／動態程式碼規範',
                        f'{rel}:{idx}',
                        '請改寫為靜態函式與明確資料解析',
                    )
                elif DYNAMIC_INNERHTML_RE.search(line):
                    level = 'FAIL' if strict else 'WARN'
                    add_finding(
                        findings,
                        level,
                        'BLUE_ARGON_INNERHTML',
                        f'{rel}:{idx} 使用動態 innerHTML / insertAdjacentHTML，若帶入外部網路資料極易被退 Blue Argon',
                        f'{rel}:{idx}',
                        '請確認不是外部網路字串；安全寫法為 document.createElement + textContent + replaceChildren',
                    )


def extract_listing_body(raw: str) -> str:
    # 若為 Markdown 草稿並包含 ```text 區塊，優先檢查該區塊；否則檢查全文
    blocks = re.findall(r'```text\r?\n([\s\S]*?)\r?\n```', raw)
    if blocks:
        return '\n\n'.join(blocks)
    return raw


def check_listing(listing_path: Path, findings: List[Dict[str, str]]) -> None:
    if not listing_path.exists():
        add_finding(findings, 'FAIL', 'LISTING_NOT_FOUND', f'找不到商店說明檔：{listing_path}', str(listing_path))
        return
    raw = listing_path.read_text(encoding='utf-8')
    body = extract_listing_body(raw).strip()

    m_slash = SLASH_STUFFING_RE.search(body)
    if m_slash:
        add_finding(
            findings,
            'FAIL',
            'YELLOW_ARGON_LISTING_SLASH',
            f'商店說明含 4 項以上連續斜線列舉（「{m_slash.group(0)}」），易觸發 Yellow Argon 關鍵字堆疊退件',
            str(listing_path),
            '請改為自然統稱句子（例如「各級學校教師與行政人員」），避免用斜線串接多個職稱或功能詞',
        )

    m_comma = COMMA_STUFFING_RE.search(body)
    if m_comma:
        add_finding(
            findings,
            'FAIL',
            'YELLOW_ARGON_LISTING_COMMA',
            f'商店說明含 5 項以上連續頓號列舉（「{m_comma.group(0)}」），易觸發 Yellow Argon 關鍵字堆疊退件',
            str(listing_path),
            '請改為分點白話短句描述實際用途，不要連續列舉大量關鍵字',
        )

    urls = URL_RE.findall(body)
    if len(urls) >= 4:
        add_finding(
            findings,
            'WARN',
            'YELLOW_ARGON_TOO_MANY_URLS',
            f'商店說明正文出現 {len(urls)} 條網址，容易被判定為垃圾內容',
            str(listing_path),
            '建議把官網、支援頁、隱私權政策填進後台專屬欄位，正文僅保留 0～1 條連結或引導查看上方連結',
        )

    if len(body) > 2000:
        add_finding(
            findings,
            'WARN',
            'LISTING_TOO_LONG',
            f'商店說明字數偏長（{len(body)} 字元），建議精簡為 600～1000 字自然段落，詳細教學交給獨立官網承載',
            str(listing_path),
        )


def main() -> int:
    ap = argparse.ArgumentParser(description='Chrome 線上應用程式商店送審前自動體檢工具')
    ap.add_argument('--ext-dir', required=True, help='擴充功能原始碼資料夾（內含 manifest.json）')
    ap.add_argument('--listing', default='', help='商店長說明草稿檔（.txt 或 .md，選填）')
    ap.add_argument('--baseline', default='', help='權限基線鎖定檔路徑（store-baseline.json，選填）')
    ap.add_argument('--init-baseline', action='store_true', help='依目前 manifest 產生或更新權限基線檔')
    ap.add_argument('--strict', action='store_true', help='嚴格模式：將動態 innerHTML 警示也視為 FAIL')
    ap.add_argument('--json', action='store_true', help='以 JSON 格式輸出體檢報告')
    args = ap.parse_args()

    ext_dir = Path(args.ext_dir).resolve()
    findings: List[Dict[str, str]] = []

    if not ext_dir.is_dir():
        add_finding(findings, 'FAIL', 'EXT_DIR_NOT_FOUND', f'找不到擴充功能資料夾：{ext_dir}')
    else:
        manifest = check_manifest(ext_dir, findings)
        check_files_and_code(ext_dir, args.strict, findings)
        if manifest is not None and args.baseline:
            check_baseline(manifest, Path(args.baseline).resolve(), args.init_baseline, findings)

    if args.listing:
        check_listing(Path(args.listing).resolve(), findings)

    fail_count = sum(1 for x in findings if x['level'] == 'FAIL')
    warn_count = sum(1 for x in findings if x['level'] == 'WARN')
    info_count = sum(1 for x in findings if x['level'] == 'INFO')

    report = {
        'ext_dir': str(ext_dir),
        'passed': fail_count == 0,
        'summary': {'fail': fail_count, 'warn': warn_count, 'info': info_count},
        'findings': findings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print('=== Chrome 線上應用程式商店送審前體檢報告 ===')
        print(f'檢查目標：{ext_dir}')
        for item in findings:
            tag = {'FAIL': '❌ FAIL', 'WARN': '⚠️ WARN', 'INFO': 'ℹ️ INFO'}.get(item['level'], item['level'])
            print(f'[{tag}] ({item["code"]}) {item["message"]}')
            if item.get('hint'):
                print(f'         建議：{item["hint"]}')
        if fail_count == 0 and warn_count == 0:
            print('✅ 全部檢查通過！沒有發現阻擋性問題或風險項目')
        elif fail_count == 0:
            print(f'✅ 沒有阻擋性錯誤（另有 {warn_count} 項提醒，建議送審前確認）')
        else:
            print(f'🚫 共發現 {fail_count} 項阻擋性問題、{warn_count} 項提醒，請先修正再打包送審')

    return 0 if fail_count == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
