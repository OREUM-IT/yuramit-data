# -*- coding: utf-8 -*-
"""문서에 적힌 기준값이 코드와 같은지 본다.

    python -m unittest tests.test_docs

docs/pipeline.md 가 MIN_EXPECTED 를 1,000 으로 적어 둔 채 코드는 3000 이었던 일이
있었다. 코드값을 바꾸면 문서도 같이 고치게 여기서 막는다. 장소 정본 빌드의 기준은
place_build.MIN_EXPECTED(4,800)다.
"""
import os
import unittest

from pipeline.place_build import MIN_EXPECTED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class DocsTest(unittest.TestCase):
    def test_pipeline_doc_states_code_min_expected(self):
        with open(os.path.join(ROOT, "docs", "pipeline.md"), encoding="utf-8") as f:
            doc = f.read()
        self.assertIn(f"`MIN_EXPECTED`({MIN_EXPECTED:,})", doc)


if __name__ == "__main__":
    unittest.main()
