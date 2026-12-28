# -*- coding: utf-8 -*-
"""三支跨平台 Chrome Web Store 自動化腳本的單元與整合測試（Python 3.9+ 標準函式庫）。"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / 'skills' / 'chrome-webstore-publish' / 'scripts'
PREFLIGHT = SCRIPTS_DIR / 'preflight_check.py'
RELEASE = SCRIPTS_DIR / 'cws_release.py'
STATUS = SCRIPTS_DIR / 'check_store_status.py'


def run_py(script: Path, *args: str):
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding='utf-8',
    )


def create_minimal_extension(base: Path, manifest_override=None, extra_files=None):
    ext = base / 'extension'
    (ext / 'icons').mkdir(parents=True, exist_ok=True)
    # 最小合法 1x1 PNG 頭（給圖示存在檢查）
    png_bytes = (
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
        b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00'
        b'\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82'
    )
    for size in (16, 48, 128):
        (ext / 'icons' / f'icon-{size}.png').write_bytes(png_bytes)
    (ext / 'background.js').write_text("console.log('ready');\n", encoding='utf-8')
    (ext / 'popup.html').write_text(
        '<!doctype html><html><body><div id="app"></div><script src="popup.js"></script></body></html>\n',
        encoding='utf-8',
    )
    (ext / 'popup.js').write_text(
        "const el = document.getElementById('app');\nif (el) el.textContent = 'Hello';\n",
        encoding='utf-8',
    )
    manifest = {
        'manifest_version': 3,
        'name': '範例閱讀整理小幫手',
        'short_name': '閱讀小幫手',
        'version': '0.9.9',
        'description': '協助老師將公開教學文章整理成結構化閱讀重點，所有偏好皆保存在本機瀏覽器。',
        'icons': {
            '16': 'icons/icon-16.png',
            '48': 'icons/icon-48.png',
            '128': 'icons/icon-128.png',
        },
        'action': {
            'default_title': '開啟閱讀小幫手',
            'default_popup': 'popup.html',
        },
        'background': {'service_worker': 'background.js'},
        'permissions': ['activeTab', 'storage'],
        'content_security_policy': {
            'extension_pages': "script-src 'self'; object-src 'self'"
        },
    }
    if manifest_override:
        manifest.update(manifest_override)
    with open(ext / 'manifest.json', 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    if extra_files:
        for rel, content in extra_files.items():
            p = ext / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                p.write_bytes(content)
            else:
                with open(p, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(content)
    return ext


class TestPreflightCheck(unittest.TestCase):
    def test_clean_extension_passes(self):
        with tempfile.TemporaryDirectory() as td:
            ext = create_minimal_extension(Path(td))
            r = run_py(PREFLIGHT, '--ext-dir', str(ext), '--json')
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)
            report = json.loads(r.stdout)
            self.assertEqual(report['summary']['fail'], 0)

    def test_yellow_argon_name_and_listing_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ext = create_minimal_extension(
                base,
                manifest_override={'name': '超強工具｜簽辦、歸檔、公告／轉寄全能助手'},
            )
            listing = base / 'listing.md'
            listing.write_text(
                '專為資訊／教學／生教／事務／輔導組長打造的國語、數學、自然、社會、英文、綜合工具。\n',
                encoding='utf-8',
            )
            r = run_py(PREFLIGHT, '--ext-dir', str(ext), '--listing', str(listing), '--json')
            self.assertEqual(r.returncode, 1)
            report = json.loads(r.stdout)
            codes = {item['code'] for item in report['findings'] if item['level'] == 'FAIL'}
            self.assertIn('YELLOW_ARGON_NAME', codes)
            self.assertIn('YELLOW_ARGON_LISTING_SLASH', codes)
            self.assertIn('YELLOW_ARGON_LISTING_COMMA', codes)

    def test_blue_argon_remote_script_and_eval_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            ext = create_minimal_extension(
                Path(td),
                extra_files={
                    'popup.html': '<!doctype html><html><body><script src="https://cdn.example.com/app.js"></script></body></html>\n',
                    'popup.js': 'const fn = eval("1+1");\ndocument.body.innerHTML = `<div>${userData}</div>`;\n',
                },
            )
            r = run_py(PREFLIGHT, '--ext-dir', str(ext), '--json')
            self.assertEqual(r.returncode, 1)
            report = json.loads(r.stdout)
            fail_codes = {item['code'] for item in report['findings'] if item['level'] == 'FAIL'}
            warn_codes = {item['code'] for item in report['findings'] if item['level'] == 'WARN'}
            self.assertIn('BLUE_ARGON_REMOTE_SCRIPT', fail_codes)
            self.assertIn('BLUE_ARGON_EVAL', fail_codes)
            self.assertIn('BLUE_ARGON_INNERHTML', warn_codes)

    def test_permission_baseline_blocks_unexpected_addition(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ext = create_minimal_extension(base)
            baseline = base / 'store-baseline.json'
            r1 = run_py(PREFLIGHT, '--ext-dir', str(ext), '--baseline', str(baseline), '--init-baseline')
            self.assertEqual(r1.returncode, 0, msg=r1.stdout + r1.stderr)
            self.assertTrue(baseline.exists())

            # 模擬改版多加一個權限
            m_path = ext / 'manifest.json'
            m = json.loads(m_path.read_text(encoding='utf-8'))
            m['permissions'].append('tabs')
            m_path.write_text(json.dumps(m, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

            r2 = run_py(PREFLIGHT, '--ext-dir', str(ext), '--baseline', str(baseline), '--json')
            self.assertEqual(r2.returncode, 1)
            report = json.loads(r2.stdout)
            fail_codes = {item['code'] for item in report['findings'] if item['level'] == 'FAIL'}
            self.assertIn('PERMISSION_BASELINE_EXPANDED', fail_codes)

    def test_secret_and_unpacked_key_detection(self):
        with tempfile.TemporaryDirectory() as td:
            fake_key = 'AIzaSy' + ('A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q')
            ext = create_minimal_extension(
                Path(td),
                manifest_override={'key': 'MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8A', 'update_url': 'https://example.com/u.xml'},
                extra_files={'config.js': f'const KEY = "{fake_key}";\n', '.env': 'SECRET=1\n'},
            )
            r = run_py(PREFLIGHT, '--ext-dir', str(ext), '--json')
            self.assertEqual(r.returncode, 1)
            report = json.loads(r.stdout)
            fail_codes = {item['code'] for item in report['findings'] if item['level'] == 'FAIL'}
            warn_codes = {item['code'] for item in report['findings'] if item['level'] == 'WARN'}
            self.assertIn('MANIFEST_UPDATE_URL', fail_codes)
            self.assertIn('SECRET_DETECTED', fail_codes)
            self.assertIn('SENSITIVE_FILE_IN_EXT', fail_codes)
            self.assertIn('MANIFEST_UNPACKED_KEY', warn_codes)


class TestCwsRelease(unittest.TestCase):
    def test_dry_run_builds_posix_zip_and_excludes_dev_files(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ext = create_minimal_extension(
                base,
                extra_files={
                    'README.md': '# dev doc\n',
                    'sub/helper.js': 'export const ok = true;\n',
                    '.env': 'TOKEN=abc\n',
                },
            )
            out_dir = base / 'dist'
            r = run_py(
                RELEASE,
                '--ext-dir', str(ext),
                '--out-dir', str(out_dir),
                '--name', 'sample-ext',
                '--dry-run',
            )
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)
            zips = list(out_dir.glob('*.zip'))
            self.assertEqual(len(zips), 1)
            with zipfile.ZipFile(zips[0], 'r') as zf:
                names = zf.namelist()
                self.assertIn('manifest.json', names)
                self.assertIn('sub/helper.js', names)
                self.assertNotIn('README.md', names)
                self.assertNotIn('.env', names)
                self.assertFalse(any('\\' in n for n in names))

    def test_bump_preserves_lf_and_handles_digit_boundary(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            ext = create_minimal_extension(base, manifest_override={'version': '0.9.9'})
            changelog = ext / 'CHANGELOG.json'
            with open(changelog, 'w', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps([{'version': '0.9.9', 'date': '2026-12-01', 'notes': ['初版']}], ensure_ascii=False, indent=2) + '\n')
            out_dir = base / 'dist'
            r = run_py(
                RELEASE,
                '--ext-dir', str(ext),
                '--out-dir', str(out_dir),
                '--bump', 'minor',
                '--changelog', str(changelog),
                '--notes', '新增安全體檢', '優化打包流程',
                '--no-upload',
            )
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)
            raw_bytes = (ext / 'manifest.json').read_bytes()
            self.assertNotIn(b'\r\n', raw_bytes, '升版不應破壞原本的 LF 換行')
            m = json.loads(raw_bytes.decode('utf-8'))
            self.assertEqual(m['version'], '0.10.0')
            cl = json.loads(changelog.read_text(encoding='utf-8'))
            self.assertEqual(cl[0]['version'], '0.10.0')
            self.assertEqual(cl[0]['notes'], ['新增安全體檢', '優化打包流程'])

    def test_api_v2_upload_state_classifier(self):
        spec = importlib.util.spec_from_file_location('cws_release', RELEASE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertTrue(mod.is_upload_in_progress('IN_PROGRESS'))
        self.assertTrue(mod.is_upload_in_progress('UPLOAD_IN_PROGRESS'))
        self.assertTrue(mod.is_upload_succeeded('SUCCEEDED'))
        self.assertTrue(mod.is_upload_succeeded('SUCCESS'))
        self.assertTrue(mod.is_upload_succeeded('UPLOAD_SUCCESS'))
        self.assertFalse(mod.is_upload_succeeded('FAILURE'))


class TestCheckStoreStatus(unittest.TestCase):
    def test_parse_zh_and_en_store_html(self):
        spec = importlib.util.spec_from_file_location('check_store_status', STATUS)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        zh_html = (
            '<html><head><title>範例閱讀小幫手 - Chrome 線上應用程式商店</title></head>'
            '<body><div>版本</div><div class="nBZElf">1.2.3</div>'
            '<div>更新日期</div><div>2026年12月27日</div></body></html>'
        )
        parsed_zh = mod.parse_store_html(zh_html)
        self.assertEqual(parsed_zh['version'], '1.2.3')
        self.assertEqual(parsed_zh['updated'], '2026年12月27日')
        self.assertIn('範例閱讀小幫手', parsed_zh['title'])

        en_html = (
            '<html><head><title>Sample Helper - Chrome Web Store</title></head>'
            '<body><div>Version</div><div class="x">2.4.0</div>'
            '<div>Updated</div><div>December 27, 2026</div></body></html>'
        )
        parsed_en = mod.parse_store_html(en_html)
        self.assertEqual(parsed_en['version'], '2.4.0')
        self.assertEqual(parsed_en['updated'], 'December 27, 2026')


if __name__ == '__main__':
    unittest.main(verbosity=2)
