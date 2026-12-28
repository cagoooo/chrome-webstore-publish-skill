# -*- coding: utf-8 -*-
"""全專案去識別化、機密零外洩、Skill 三家相容規格與官網守門測試。"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / 'skills' / 'chrome-webstore-publish'
SKILL_MD = SKILL_DIR / 'SKILL.md'
PREFLIGHT = SKILL_DIR / 'scripts' / 'preflight_check.py'

TEXT_EXTENSIONS = {
    '.md', '.txt', '.py', '.js', '.mjs', '.cjs', '.json',
    '.html', '.htm', '.css', '.yml', '.yaml', '.bat',
}
SKIP_DIRS = {'.git', 'dist', 'node_modules', '__pycache__'}

# 動態組合高敏感檢核字串，避免測試檔自身觸發靜態字面掃描
FORBIDDEN_LITERALS = [
    ('個人 Gmail', 'cagooo' + '@' + 'gmail.com'),
    ('學校信箱', 'ipad' + '@' + 'mail2.smes.tyc.edu.tw'),
    ('本機使用者路徑', 'Users\\' + 'smes'),
    ('本機專案路徑 GemPIRLS', 'H:\\' + 'GemPIRLS'),
    ('本機專案路徑 Akailao', 'H:\\' + 'Akailao'),
    ('本機專案路徑 Cowork', 'E:\\' + 'Cowork'),
    ('特定縣市公文主機 odis', 'odis.tycg' + '.gov.tw'),
    ('特定縣市公文主機 edms', 'edms.tycg' + '.gov.tw'),
    ('誤植校名', '\u65b0\u660e'),
    ('舊版廢止教師頁', 'tadnews/page.php?ncsn=11'),
    ('舊版教師頁錨點', 'content_id=11&type=news'),
]

UUID_RE = re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', re.I)
GOOGLE_API_KEY_RE = re.compile(r'AIzaSy[0-9A-Za-z_-]{20,}')
PRIVATE_KEY_RE = re.compile(r'-----BEGIN (?:RSA |EC )?PRIVATE KEY-----')


def iter_repo_text_files():
    for p in sorted(ROOT.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT).as_posix()
        parts = rel.split('/')
        if any(part in SKIP_DIRS for part in parts[:-1]):
            continue
        if p.suffix.lower() not in TEXT_EXTENSIONS:
            continue
        yield p, rel


class TestSkillCompliance(unittest.TestCase):
    def test_frontmatter_two_fields_only_and_valid(self):
        text = SKILL_MD.read_text(encoding='utf-8')
        m = re.match(r'^---\r?\n([\s\S]*?)\r?\n---', text)
        self.assertIsNotNone(m, 'SKILL.md 缺少 YAML Frontmatter')
        fm = {}
        for line in m.group(1).splitlines():
            km = re.match(r'^(\S+):\s*(.*)$', line)
            if km:
                fm[km.group(1)] = km.group(2).strip()
        self.assertEqual(set(fm.keys()), {'name', 'description'}, 'Frontmatter 僅能包含 name 與 description 兩個欄位')
        self.assertEqual(fm['name'], 'chrome-webstore-publish')
        self.assertLessEqual(len(fm['name']), 64)
        self.assertTrue(re.match(r'^[a-z0-9-]+$', fm['name']))
        self.assertGreater(len(fm['description']), 20)
        self.assertLessEqual(len(fm['description']), 1024)
        self.assertNotIn('<', fm['description'])
        self.assertNotIn('>', fm['description'])

    def test_skill_dir_has_no_extraneous_docs(self):
        forbidden = {'README.md', 'CHANGELOG.md', 'INSTALLATION_GUIDE.md', 'QUICK_REFERENCE.md'}
        present = {p.name for p in SKILL_DIR.iterdir() if p.is_file()}
        self.assertEqual(present & forbidden, set(), f'Skill 資料夾不應含多餘文件：{present & forbidden}')

    def test_skill_referenced_files_exist(self):
        text = SKILL_MD.read_text(encoding='utf-8')
        links = re.findall(r'\((references/[^)]+|scripts/[^)]+|assets/[^)]+)\)', text)
        self.assertGreaterEqual(len(links), 6)
        for rel in links:
            self.assertTrue((SKILL_DIR / rel).exists(), f'SKILL.md 參照檔案不存在：{rel}')

    def test_template_store_listing_passes_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            # 用空目錄檢查只會失敗 manifest，故從 test_scripts 建一份乾淨最小外掛一起跑
            from test_scripts import create_minimal_extension
            ext = create_minimal_extension(Path(td))
            listing = SKILL_DIR / 'assets' / 'templates' / 'store-listing.md'
            r = subprocess.run(
                [sys.executable, str(PREFLIGHT), '--ext-dir', str(ext), '--listing', str(listing)],
                capture_output=True,
                text=True,
                encoding='utf-8',
            )
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)


class TestDeidentificationAndSecurity(unittest.TestCase):
    def test_zero_secrets_pii_uuids_or_local_paths(self):
        violations = []
        for path, rel in iter_repo_text_files():
            if rel in {'tests/test_repo_guardrails.py', 'tests/test_scripts.py'}:
                continue
            text = path.read_text(encoding='utf-8')
            for label, needle in FORBIDDEN_LITERALS:
                if needle.lower() in text.lower():
                    violations.append(f'{rel}: 含禁止字串（{label}）')
            if UUID_RE.search(text):
                violations.append(f'{rel}: 含真實 UUID（可能為發布者編號）')
            if GOOGLE_API_KEY_RE.search(text):
                violations.append(f'{rel}: 含 Google API Key 模式')
            if PRIVATE_KEY_RE.search(text):
                violations.append(f'{rel}: 含私鑰標頭')
        self.assertEqual(violations, [], '去識別化／安全掃描發現違規：\n  ' + '\n  '.join(violations))

    def test_bat_launcher_is_strictly_ascii(self):
        bat = ROOT / 'launchers' / 'run-preflight.bat'
        self.assertTrue(bat.exists())
        raw = bat.read_text(encoding='utf-8')
        non_ascii = [(i + 1, ch) for i, ch in enumerate(raw) if ord(ch) >= 128]
        self.assertEqual(non_ascii, [], f'Windows .bat 必須為純 ASCII，發現非 ASCII 字元：{non_ascii[:5]}')

    def test_footer_and_readme_author_link(self):
        index_html = (ROOT / 'docs' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('Made with', index_html)
        self.assertIn('❤️', index_html)
        self.assertIn('https://cagoooo.github.io/Akai/', index_html)
        self.assertIn('桃園市龍潭區石門國民小學', index_html)
        self.assertIn('阿凱老師', index_html)

        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertIn('https://cagoooo.github.io/Akai/', readme)
        self.assertIn('桃園市龍潭區石門國民小學', readme)


class TestWebAssetsAndPwaUpdate(unittest.TestCase):
    def test_favicon_manifest_and_og_meta_match_real_hash(self):
        docs = ROOT / 'docs'
        required_files = [
            'favicon.ico',
            'favicon.svg',
            'favicon-16.png',
            'favicon-32.png',
            'apple-touch-icon.png',
            'og-preview.png',
            'manifest.webmanifest',
            'sw.js',
            'sw-register.js',
            'version.json',
            'assets/icon-192.png',
            'assets/icon-512.png',
            'assets/icon-192-maskable.png',
            'assets/icon-512-maskable.png',
        ]
        for rel in required_files:
            p = docs / rel
            self.assertTrue(p.exists() and p.stat().st_size > 0, f'缺少或為空的網頁資產：docs/{rel}')

        og_hash = hashlib.sha256((docs / 'og-preview.png').read_bytes()).hexdigest()[:12]
        expected_og_url = f'https://cagoooo.github.io/chrome-webstore-publish-skill/og-preview.png?v={og_hash}'
        html = (docs / 'index.html').read_text(encoding='utf-8')
        self.assertIn(f'property="og:image" content="{expected_og_url}"', html)
        self.assertIn(f'property="og:image:secure_url" content="{expected_og_url}"', html)
        self.assertIn(f'name="twitter:image" content="{expected_og_url}"', html)
        self.assertIn('property="og:image:width" content="1200"', html)
        self.assertIn('property="og:image:height" content="630"', html)
        self.assertIn('property="og:locale" content="zh_TW"', html)
        self.assertIn('name="twitter:card" content="summary_large_image"', html)
        self.assertIn('rel="manifest" href="manifest.webmanifest"', html)
        self.assertIn('--maxw: min(1720px, 95vw)', html)

        manifest = json.loads((docs / 'manifest.webmanifest').read_text(encoding='utf-8'))
        self.assertEqual(manifest.get('start_url'), './')
        self.assertEqual(manifest.get('scope'), './')
        for icon in manifest.get('icons', []):
            self.assertTrue((docs / icon['src']).exists(), f'manifest 圖示不存在：{icon["src"]}')

    def test_stamp_version_and_sw_isolation_and_version_gate(self):
        stamp_script = ROOT / 'scripts' / 'stamp_version.py'
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / '_site'
            ver = '2026.12.28-1115-abcdef1'
            r = subprocess.run(
                [sys.executable, str(stamp_script), str(ROOT / 'docs'), str(out_dir), ver],
                capture_output=True,
                text=True,
                encoding='utf-8',
            )
            self.assertEqual(r.returncode, 0, msg=r.stdout + r.stderr)
            for rel in ('index.html', 'sw.js', 'version.json'):
                txt = (out_dir / rel).read_text(encoding='utf-8')
                self.assertNotIn('__BUILD_VERSION__', txt)
                self.assertIn(ver, txt)

            node_bin = shutil.which('node')
            if node_bin:
                # 用 Node vm 驗證 sw.js 只清除自己前綴快取且導覽採 no-cache + manual，以及版本閘門邏輯
                js_test = r'''
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const swCode = fs.readFileSync(process.argv[1], 'utf8');
const regCode = fs.readFileSync(process.argv[2], 'utf8');

// 1. 驗證 sw.js 共用網域快取隔離與導覽 no-cache
const listeners = {};
const deleted = [];
const allKeys = [
  'cws-publish-skill-2026.12.27-0900-old1111',
  'cws-publish-skill-2026.12.28-1115-abcdef1',
  'akai-v3.6.351-57b9b30',
  'workbox-precache-v2-https://cagoooo.github.io/other/'
];
let fetchedReq = null;
const swCtx = {
  URL,
  Request: class MockReq {
    constructor(u, opts) { this.url = u; Object.assign(this, opts || {}); }
  },
  caches: {
    keys: async () => allKeys,
    delete: async (k) => { deleted.push(k); return true; },
    open: async () => ({ put: async () => {}, add: async () => {} }),
    match: async () => null,
  },
  fetch: async (req) => { fetchedReq = req; return { status: 200, type: 'basic', clone: () => ({}) }; },
  self: {
    location: { origin: 'https://cagoooo.github.io' },
    addEventListener: (ev, fn) => { listeners[ev] = fn; },
    skipWaiting: async () => {},
    clients: { claim: async () => {}, matchAll: async () => [] },
  },
};
vm.runInNewContext(swCode, swCtx);

(async () => {
  let actPromise;
  listeners.activate({ waitUntil: (p) => { actPromise = p; } });
  await actPromise;
  assert.deepEqual(deleted, ['cws-publish-skill-2026.12.27-0900-old1111'], '只應刪除自己前綴的舊快取');

  let respPromise;
  listeners.fetch({
    request: { method: 'GET', mode: 'navigate', url: 'https://cagoooo.github.io/chrome-webstore-publish-skill/', headers: { get: () => 'text/html' } },
    respondWith: (p) => { respPromise = p; },
  });
  await respPromise;
  assert.equal(fetchedReq.cache, 'no-cache');
  assert.equal(fetchedReq.redirect, 'manual');

  // 2. 驗證 sw-register.js 版本閘門
  const win = {};
  const regCtx = {
    window: win,
    location: { hostname: 'localhost', search: '', href: 'http://localhost/' },
    URLSearchParams,
    document: { querySelector: () => ({ getAttribute: () => '2026.12.28-1115-abcdef1' }) },
    navigator: {},
    Date,
  };
  vm.runInNewContext(regCode, regCtx);
  const { isNewerVersion } = win.__cwsSwVersionGate;
  assert.equal(isNewerVersion('2026.12.28-1115-abcdef1', '2026.12.28-1115-abcdef1'), false, '相同版本不提示');
  assert.equal(isNewerVersion('2026.12.28-1000-older99', '2026.12.28-1115-abcdef1'), false, 'CDN 舊版不提示');
  assert.equal(isNewerVersion('2026.12.28-1120-newer99', '2026.12.28-1115-abcdef1'), true, '較新提交時間應提示');
  assert.equal(isNewerVersion('2026.12.28-1115-9999999', '2026.12.28-1115-abcdef1'), true, '同分鐘不同雜湊應提示');
  assert.equal(isNewerVersion('__BUILD_VERSION__', '2026.12.28-1115-abcdef1'), false, '未蓋章佔位符不提示');
  console.log('SW_VM_TESTS_OK');
})();
'''
                nr = subprocess.run(
                    [node_bin, '-e', js_test, str(out_dir / 'sw.js'), str(out_dir / 'sw-register.js')],
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                )
                self.assertEqual(nr.returncode, 0, msg=nr.stdout + nr.stderr)
                self.assertIn('SW_VM_TESTS_OK', nr.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
