#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一鍵執行全套單元測試與去識別化／安全守門檢查。"""
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))


def main() -> int:
    suite = unittest.defaultTestLoader.discover(str(TESTS_DIR), pattern='test_*.py')
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
