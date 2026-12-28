#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Chrome 線上應用程式商店跨平台升版、安全打包與 API v2 自動送審工具（Python 3.9+ 零外部套件）。

核心特色：
  1. 升版保留原始換行（避免 Windows 改壞 LF），並以 \\g<1> 正則避免群組號接數字報錯
  2. 純 Python 寫入全 POSIX 正斜線 ZIP（避開 Windows Compress-Archive 反斜線陷阱）
  3. 支援 Chrome Web Store API v2：上傳草稿、狀態輪詢（IN_PROGRESS/SUCCEEDED）、撤回待審（--cancel-pending）、送審與延後發布（--defer）
  4. 支援 OAuth credentials.json 與服務帳戶 service-account.json（呼叫本機 node 內建 crypto 簽署 RS256），絕不印出憑證內容
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

CHROME_VERSION_RE = re.compile(r'^(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){0,3}$')
EXCLUDE_DIRS = {'.git', 'node_modules', 'test', 'tests', 'release', '__pycache__', '.vscode', '.idea'}
EXCLUDE_FILES = {
    'thumbs.db',
    '.ds_store',
    '.gitignore',
    '.env',
    '.env.local',
    'package.json',
    'package-lock.json',
    'credentials.json',
    'service-account.json',
    'publisher_id.txt',
}
EXCLUDE_SUFFIXES = {'.md', '.pem', '.key'}

NODE_JWT_SIGN_JS = r'''
const fs = require("fs");
const crypto = require("crypto");
const https = require("https");
const sa = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const b64url = (x) => (Buffer.isBuffer(x) ? x : Buffer.from(x))
  .toString("base64").replace(/=+$/g, "").replace(/\+/g, "-").replace(/\//g, "_");
const now = Math.floor(Date.now() / 1000);
const head = b64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
const claim = b64url(JSON.stringify({
  iss: sa.client_email,
  scope: "https://www.googleapis.com/auth/chromewebstore",
  aud: "https://oauth2.googleapis.com/token",
  iat: now,
  exp: now + 3600
}));
const signer = crypto.createSign("RSA-SHA256");
signer.update(head + "." + claim);
const assertion = head + "." + claim + "." + b64url(signer.sign(sa.private_key));
const body = "grant_type=" + encodeURIComponent("urn:ietf:params:oauth:grant-type:jwt-bearer")
  + "&assertion=" + encodeURIComponent(assertion);
const req = https.request({
  hostname: "oauth2.googleapis.com",
  path: "/token",
  method: "POST",
  headers: {
    "Content-Type": "application/x-www-form-urlencoded",
    "Content-Length": Buffer.byteLength(body)
  }
}, (res) => {
  let d = "";
  res.on("data", (c) => d += c);
  res.on("end", () => {
    if (res.statusCode !== 200) {
      console.error("token_http_" + res.statusCode);
      process.exit(1);
    }
    const j = JSON.parse(d);
    if (!j.access_token) process.exit(1);
    process.stdout.write(j.access_token);
  });
});
req.on("error", () => process.exit(1));
req.write(body);
req.end();
'''


def say(msg: str) -> None:
    print(msg, flush=True)


def is_valid_chrome_version(ver: str) -> bool:
    return bool(CHROME_VERSION_RE.match(ver))


def version_tuple(ver: str) -> Tuple[int, ...]:
    return tuple(int(x) for x in ver.split('.'))


def compare_versions(a: str, b: str) -> int:
    va = list(version_tuple(a))
    vb = list(version_tuple(b))
    max_len = max(len(va), len(vb))
    va.extend([0] * (max_len - len(va)))
    vb.extend([0] * (max_len - len(vb)))
    if va > vb:
        return 1
    if va < vb:
        return -1
    return 0


def bump_version(current: str, kind: str) -> str:
    parts = [int(x) for x in current.split('.')]
    while len(parts) < 3:
        parts.append(0)
    if kind == 'minor':
        parts[1] += 1
        for i in range(2, len(parts)):
            parts[i] = 0
    else:
        parts[-1] += 1
    return '.'.join(str(x) for x in parts)


def update_manifest_version(manifest_path: Path, new_ver: str) -> None:
    # 使用 newline="" 讀取並以 newline="" 寫回，完整保留原本的 LF 或 CRLF 換行
    with open(manifest_path, 'r', encoding='utf-8', newline='') as f:
        text = f.read()
    # 必須使用 \g<1> 避免新版本號開頭數字與 \1 黏在一起變成第 10 組
    new_text, count = re.subn(
        r'("version"\s*:\s*")([^"]+)(")',
        r'\g<1>' + new_ver + r'\g<3>',
        text,
        count=1,
    )
    if count != 1:
        raise SystemExit('錯誤：manifest.json 找不到唯一的 version 欄位，未修改檔案')
    with open(manifest_path, 'w', encoding='utf-8', newline='') as f:
        f.write(new_text)


def update_changelog(changelog_path: Path, new_ver: str, notes: List[str]) -> None:
    clean_notes = [str(n).strip() for n in notes if str(n).strip()]
    if not clean_notes:
        raise SystemExit('錯誤：使用 --changelog 升版時，請以 --notes 提供至少一則更新說明')
    if changelog_path.exists():
        data = json.loads(changelog_path.read_text(encoding='utf-8'))
        if not isinstance(data, list):
            raise SystemExit('錯誤：CHANGELOG.json 必須為 JSON 陣列')
    else:
        data = []
    entry = {
        'version': new_ver,
        'date': datetime.date.today().isoformat(),
        'notes': clean_notes,
    }
    if data and isinstance(data[0], dict) and data[0].get('version') == new_ver:
        data[0] = entry
    else:
        data.insert(0, entry)
    with open(changelog_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def verify_changelog_matches(changelog_path: Path, expected_ver: str) -> None:
    data = json.loads(changelog_path.read_text(encoding='utf-8'))
    latest = data[0].get('version', '') if isinstance(data, list) and data else ''
    if latest != expected_ver:
        raise SystemExit(
            f'錯誤：CHANGELOG.json 最新一筆為 {latest}，與 manifest 版本 {expected_ver} 不一致'
        )


def collect_pack_files(ext_dir: Path) -> List[Tuple[Path, str]]:
    files: List[Tuple[Path, str]] = []
    for p in sorted(ext_dir.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(ext_dir).as_posix()
        parts = rel.split('/')
        if any(part.lower() in EXCLUDE_DIRS or part.startswith('.') for part in parts[:-1]):
            continue
        name_lower = p.name.lower()
        if p.name.startswith('.') or name_lower in EXCLUDE_FILES or p.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        files.append((p, rel))
    if not any(rel == 'manifest.json' for _, rel in files):
        raise SystemExit('錯誤：打包清單根目錄缺少 manifest.json')
    return files


def build_and_verify_zip(ext_dir: Path, zip_path: Path, expected_ver: str) -> List[str]:
    files = collect_pack_files(ext_dir)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for src, arcname in files:
            arc = arcname.replace('\\', '/')
            if arc.startswith('/') or '..' in arc.split('/'):
                raise SystemExit(f'錯誤：不安全的壓縮路徑：{arc}')
            info = zipfile.ZipInfo(arc)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, src.read_bytes())

    # 立即回讀驗證 ZIP 結構與版號
    with zipfile.ZipFile(zip_path, 'r') as zf:
        names = zf.namelist()
        if any('\\' in n for n in names):
            raise SystemExit('驗證失敗：壓縮檔含有反斜線路徑')
        if 'manifest.json' not in names:
            raise SystemExit('驗證失敗：壓縮檔根目錄缺少 manifest.json')
        m = json.loads(zf.read('manifest.json').decode('utf-8'))
        if m.get('version') != expected_ver:
            raise SystemExit(f'驗證失敗：壓縮檔版本為 {m.get("version")}，預期 {expected_ver}')
        if m.get('update_url'):
            raise SystemExit('驗證失敗：商店版套件不應包含 update_url')
    return [rel for _, rel in files]


def is_upload_in_progress(state: str) -> bool:
    return 'IN_PROGRESS' in (state or '').upper()


def is_upload_succeeded(state: str) -> bool:
    if not state:
        return True
    return bool(re.match(r'^(UPLOAD_)?(SUCCESS|SUCCEEDED)$', state.upper()))


def load_auth(config_dir: Path, publisher_override: str) -> Optional[Tuple[str, str]]:
    creds_path = config_dir / 'credentials.json'
    sa_path = config_dir / 'service-account.json'
    pub_file = config_dir / 'publisher_id.txt'

    creds: Dict[str, Any] = json.loads(creds_path.read_text(encoding='utf-8')) if creds_path.exists() else {}
    sa: Dict[str, Any] = json.loads(sa_path.read_text(encoding='utf-8')) if sa_path.exists() else {}

    publisher_id = (
        publisher_override
        or os.environ.get('CWS_PUBLISHER_ID', '').strip()
        or str(creds.get('publisher_id', '')).strip()
        or str(sa.get('publisher_id', '')).strip()
        or (pub_file.read_text(encoding='utf-8').strip() if pub_file.exists() else '')
    )

    # 1) OAuth Refresh Token 優先
    if creds.get('client_id') and creds.get('client_secret') and creds.get('refresh_token'):
        form = urllib.parse.urlencode({
            'client_id': str(creds['client_id']),
            'client_secret': str(creds['client_secret']),
            'refresh_token': str(creds['refresh_token']),
            'grant_type': 'refresh_token',
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://oauth2.googleapis.com/token',
            data=form,
            method='POST',
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                token = json.loads(resp.read().decode('utf-8')).get('access_token', '')
        except Exception:
            raise SystemExit('錯誤：用 OAuth 更新權杖換取存取權杖失敗（請檢查專案外憑證檔，勿貼到聊天）')
        if not token:
            raise SystemExit('錯誤：未取得存取權杖')
        return token, publisher_id

    # 2) Service Account（透過本機 node 內建 crypto 簽署 RS256）
    if sa.get('client_email') and sa.get('private_key'):
        node_bin = shutil.which('node')
        if not node_bin:
            raise SystemExit('錯誤：偵測到服務帳戶金鑰，但找不到 node 可執行檔；請安裝 Node.js 或改用 OAuth credentials.json')
        with tempfile.TemporaryDirectory() as td:
            js_path = Path(td) / 'sign.js'
            js_path.write_text(NODE_JWT_SIGN_JS, encoding='utf-8')
            r = subprocess.run([node_bin, str(js_path), str(sa_path)], capture_output=True, text=True)
        if r.returncode != 0 or not r.stdout.strip():
            raise SystemExit('錯誤：用服務帳戶換取權杖失敗（請確認已在開發人員資訊主頁綁定該服務帳戶）')
        return r.stdout.strip(), publisher_id

    return None


def call_cws_api(
    method: str,
    url: str,
    token: str,
    data: Optional[bytes] = None,
    content_type: Optional[str] = None,
) -> Dict[str, Any]:
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Authorization', 'Bearer ' + token)
    if content_type:
        req.add_header('Content-Type', content_type)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode('utf-8') or '{}'
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        hint = ''
        if exc.code == 400:
            hint = '（HTTP 400 常見原因：上一版仍在「待審查」中，可先加 --cancel-pending 撤審，或到後台狀態頁確認是否已送審）'
        raise SystemExit(f'錯誤：Chrome 商店 API 回傳狀態碼 {exc.code}{hint}')


def main() -> int:
    ap = argparse.ArgumentParser(description='Chrome 線上應用程式商店跨平台打包與 API v2 發布腳本')
    ap.add_argument('--ext-dir', default='./extension', help='擴充功能資料夾（預設 ./extension）')
    ap.add_argument('--out-dir', default='./release/dist', help='ZIP 輸出資料夾（預設 ./release/dist）')
    ap.add_argument('--name', default='', help='ZIP 檔名前綴（預設取資料夾名稱）')
    ap.add_argument('--bump', choices=['patch', 'minor'], default='', help='自動遞增版本號')
    ap.add_argument('--set-version', default='', help='手動指定新版本號（須高於目前版本）')
    ap.add_argument('--keep-version', action='store_true', help='不升版，直接打包上傳目前版本')
    ap.add_argument('--changelog', default='', help='選填：同步更新 CHANGELOG.json 的路徑')
    ap.add_argument('--notes', nargs='*', default=[], help='搭配 --changelog 的更新項目文字')
    ap.add_argument('--dry-run', action='store_true', help='試跑：不改版本號、不上傳，只打包驗證 ZIP')
    ap.add_argument('--no-upload', action='store_true', help='升版打包後不上傳，改為手動上傳')
    ap.add_argument('--publish', action='store_true', help='上傳成功後立即送審')
    ap.add_argument('--defer', action='store_true', help='搭配 --publish / --publish-only 使用：審過後暫緩發布（STAGED_PUBLISH）')
    ap.add_argument('--publish-only', action='store_true', help='不打包不上傳，只把商店目前草稿送審')
    ap.add_argument('--cancel-pending', action='store_true', help='上傳前先撤回前一次待審查版本（:cancelSubmission）')
    ap.add_argument('--item-id', default='', help='Chrome 商店 32 碼項目 ID（或設環境變數 CWS_ITEM_ID）')
    ap.add_argument('--publisher-id', default='', help='發布者 UUID（建議改放環境變數 CWS_PUBLISHER_ID 或專案外設定檔）')
    ap.add_argument('--config-dir', default='', help='憑證目錄（預設 ~/.config/chrome-webstore）')
    args = ap.parse_args()

    if args.publish and args.dry_run:
        raise SystemExit('錯誤：--dry-run 試跑模式不可與 --publish 並用')
    if args.defer and not (args.publish or args.publish_only):
        raise SystemExit('錯誤：--defer 僅在加上 --publish 或 --publish-only 時有效')

    config_dir = Path(
        args.config_dir or os.environ.get('CWS_CONFIG_DIR', '') or (Path.home() / '.config' / 'chrome-webstore')
    ).expanduser()
    item_id = (args.item_id or os.environ.get('CWS_ITEM_ID', '')).strip()

    if args.publish_only:
        if not item_id:
            raise SystemExit('錯誤：請以 --item-id 或環境變數 CWS_ITEM_ID 提供商店項目 ID')
        auth = load_auth(config_dir, args.publisher_id)
        if not auth or not auth[1]:
            raise SystemExit(f'錯誤：找不到有效憑證或發布者編號（請檢查 {config_dir}）')
        token, pub_id = auth
        pub_type = 'STAGED_PUBLISH' if args.defer else 'DEFAULT_PUBLISH'
        say(f'正在將商店草稿送審（publishType={pub_type}）…')
        res = call_cws_api(
            'POST',
            f'https://chromewebstore.googleapis.com/v2/publishers/{pub_id}/items/{item_id}:publish',
            token,
            data=json.dumps({'publishType': pub_type}).encode('utf-8'),
            content_type='application/json; charset=utf-8',
        )
        say(f'送審狀態：{res.get("state", "已送出審核")}')
        return 0

    ext_dir = Path(args.ext_dir).resolve()
    manifest_path = ext_dir / 'manifest.json'
    if not manifest_path.exists():
        raise SystemExit(f'錯誤：找不到 {manifest_path}')

    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    current_ver = str(manifest.get('version', '')).strip()
    if not is_valid_chrome_version(current_ver):
        raise SystemExit(f'錯誤：manifest.json 的版本格式無效：{current_ver}')
    say(f'目前 manifest 版本：{current_ver}')

    target_ver = current_ver
    changelog_path = Path(args.changelog).resolve() if args.changelog else None

    if args.dry_run:
        if changelog_path and changelog_path.exists():
            verify_changelog_matches(changelog_path, current_ver)
    elif args.keep_version:
        if args.bump or args.set_version:
            raise SystemExit('錯誤：--keep-version 不可與 --bump 或 --set-version 並用')
        if changelog_path and changelog_path.exists():
            verify_changelog_matches(changelog_path, current_ver)
        say(f'不改版本號，直接打包目前版本：{current_ver}')
    else:
        if args.bump and args.set_version:
            raise SystemExit('錯誤：請擇一使用 --bump 或 --set-version')
        if not args.bump and not args.set_version:
            raise SystemExit('錯誤：請指定 --bump patch|minor、--set-version X.Y.Z、--keep-version 或 --dry-run')
        target_ver = args.set_version.strip() if args.set_version else bump_version(current_ver, args.bump)
        if not is_valid_chrome_version(target_ver):
            raise SystemExit(f'錯誤：目標版本格式無效：{target_ver}')
        if compare_versions(target_ver, current_ver) <= 0:
            raise SystemExit(f'錯誤：新版本 {target_ver} 必須高於目前版本 {current_ver}')
        if changelog_path:
            update_changelog(changelog_path, target_ver, args.notes)
        update_manifest_version(manifest_path, target_ver)
        say(f'已將版本更新為：{target_ver}')

    pkg_name = (args.name or ext_dir.parent.name or 'chrome-extension').strip()
    suffix = '-dryrun' if args.dry_run else ''
    zip_path = Path(args.out_dir).resolve() / f'{pkg_name}-v{target_ver}{suffix}.zip'
    packed = build_and_verify_zip(ext_dir, zip_path, target_ver)
    say(f'已產出並驗證安全正斜線 ZIP（共 {len(packed)} 個檔案）：{zip_path}')

    if args.dry_run:
        say('試跑完成：未修改任何原始檔案，也未上傳至商店')
        return 0
    if args.no_upload:
        say('已依 --no-upload 略過上傳，可至 Chrome 開發人員資訊主頁手動上傳該 ZIP')
        return 0

    auth = load_auth(config_dir, args.publisher_id)
    if not auth or not auth[1] or not item_id:
        say('尚未備妥商店 API 憑證、發布者編號或項目 ID，已完成本機打包，請改到開發人員資訊主頁手動上傳')
        say(f'提示：憑證檔應放於專案外的 {config_dir}')
        return 0

    token, pub_id = auth
    base = 'https://chromewebstore.googleapis.com'

    if args.cancel_pending:
        say('正在撤回商店先前的待審查提交（:cancelSubmission）…')
        try:
            call_cws_api(
                'POST',
                f'{base}/v2/publishers/{pub_id}/items/{item_id}:cancelSubmission',
                token,
                data=b'{}',
                content_type='application/json; charset=utf-8',
            )
            say('已撤回前一次送審，稍待 2 秒後上傳新版…')
            time.sleep(2)
        except SystemExit:
            say('（目前沒有待撤回的送審或已結束，繼續上傳新版）')

    say('正在上傳壓縮檔至 Chrome 商店草稿…')
    res = call_cws_api(
        'POST',
        f'{base}/upload/v2/publishers/{pub_id}/items/{item_id}:upload',
        token,
        data=zip_path.read_bytes(),
        content_type='application/zip',
    )
    state = str(res.get('uploadState', ''))
    for _ in range(20):
        if not is_upload_in_progress(state):
            break
        time.sleep(3)
        res = call_cws_api('GET', f'{base}/v2/publishers/{pub_id}/items/{item_id}:fetchStatus', token)
        state = str(res.get('uploadState', ''))

    if is_upload_in_progress(state):
        raise SystemExit('上傳仍在處理中，請稍後至開發人員資訊主頁確認')
    if not is_upload_succeeded(state):
        raise SystemExit(f'上傳狀態異常：{state}')
    say(f'上傳完成（狀態：{state or "OK"}），商店讀到的版本：{res.get("crxVersion", "未回報")}')

    if not args.publish:
        say('已進入商店草稿（未送審）；若也要修改商店說明文字，請先至後台存稿再一次按提交審查')
        return 0

    pub_type = 'STAGED_PUBLISH' if args.defer else 'DEFAULT_PUBLISH'
    say(f'正在送審（publishType={pub_type}）…')
    pub_res = call_cws_api(
        'POST',
        f'{base}/v2/publishers/{pub_id}/items/{item_id}:publish',
        token,
        data=json.dumps({'publishType': pub_type}).encode('utf-8'),
        content_type='application/json; charset=utf-8',
    )
    say(f'送審狀態：{pub_res.get("state", "已送出審核")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
