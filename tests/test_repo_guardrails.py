# -*- coding: utf-8 -*-
"""全專案去識別化、機密零外洩、Skill 三家相容規格與官網守門測試。"""
import re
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


if __name__ == '__main__':
    unittest.main(verbosity=2)
