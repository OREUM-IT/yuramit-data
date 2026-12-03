# -*- coding: utf-8 -*-
"""popularity.py 는 원본이 없으면 popularity.json 을 건드리지 않고 멈춰야 한다.

    python -m unittest tests.test_popularity

원본 CSV 는 커밋하지 않아서(CLAUDE.md 1번) 새로 클론한 곳에는 늘 없다. 예전에는
그 상태로 `make all` 을 돌리면 빈 순위가 popularity.json 을 덮어쓰고, 뒤이어
places 가 popRank 173곳을 지웠다. 여기서는 레포를 임시 폴더에 옮겨 진짜로 돌려
본다 — 이 레포의 data/ 는 건드리지 않는다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from pipeline import popularity

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SENTINEL = os.path.join(ROOT, "data", "derived", "popularity.json")


def _fresh_clone(tmp):
    """새로 클론한 것과 같은 모양: 코드·매핑·커밋된 산출물은 있고 원본 CSV 는 없다."""
    shutil.copytree(os.path.join(ROOT, "pipeline"), os.path.join(tmp, "pipeline"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "data", "mapping"),
                    os.path.join(tmp, "data", "mapping"))
    os.makedirs(os.path.join(tmp, "data", "derived"))
    shutil.copy(SENTINEL, os.path.join(tmp, "data", "derived", "popularity.json"))
    raw = os.path.join(tmp, "data", "datalab_raw")
    os.makedirs(raw)
    for name in (".gitignore", "README.md"):
        shutil.copy(os.path.join(ROOT, "data", "datalab_raw", name), raw)
    return raw


def _run(tmp):
    env = dict(os.environ)
    # 앱 레포가 없어도 원본 검사에서 먼저 멈춰야 한다. 일부러 없는 경로를 준다.
    env["APP_REPO"] = os.path.join(tmp, "no-app-repo")
    return subprocess.run([sys.executable, "-m", "pipeline.popularity"], cwd=tmp,
                          env=env, capture_output=True, text=True, timeout=120)


class FreshCloneTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.raw = _fresh_clone(self.tmp)
        self.dst = os.path.join(self.tmp, "data", "derived", "popularity.json")
        with open(self.dst, "rb") as f:
            self.before = f.read()

    def assertStoppedUntouched(self, proc):
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(popularity.SRC, proc.stderr)
        with open(self.dst, "rb") as f:
            self.assertEqual(f.read(), self.before, "popularity.json 이 바뀌었다")
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.dst))),
                         ["popularity.json"], "임시 파일이 남았다")

    def test_no_download_folder(self):
        self.assertStoppedUntouched(_run(self.tmp))

    def test_download_without_popular_spots_csv(self):
        # 다른 탭(관광소비)만 받아 둔 지역 폴더가 있어도 순위 원본은 없는 것이다
        d = os.path.join(self.raw, "20260924212535_경주시_2023-2025_데이터랩_다운로드")
        os.makedirs(d)
        with open(os.path.join(d, "20260924212535_관광소비_내국인.csv"), "w",
                  encoding="utf-8") as f:
            f.write("업종대분류,비율\n식음료,30\n")
        self.assertStoppedUntouched(_run(self.tmp))


class MainTest(unittest.TestCase):
    """원본이 있을 때의 갈래 — 하나도 안 맞으면 멈추고, 커밋본보다 줄어드는 지역이
    있으면 멈추고(--allow-shrink 면 쓴다), 줄지 않으면 같은 꼴로 쓴다."""

    PLACES = [{"id": "gj1", "nameKo": "불국사", "region": "경주"},
              {"id": "gj2", "nameKo": "석굴암", "region": "경주"},
              {"id": "bs1", "nameKo": "해운대", "region": "부산"}]
    GYEONGJU = [{"관광지명": "경주석굴암", "분류": "역사유적지", "순위": "2"},
                {"관광지명": "경주불국사경내", "분류": "역사유적지", "순위": "5"},
                {"관광지명": "불국사", "분류": "역사유적지", "순위": "9"},
                {"관광지명": "경주호텔", "분류": "호텔", "순위": "1"}]

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dst = os.path.join(self.tmp, "popularity.json")

    def _committed(self, text):
        with open(self.dst, "w", encoding="utf-8") as f:
            f.write(text)
        self.before = text

    def _committed_ranks(self, ranks):
        self._committed(json.dumps({"source": "x", "count": len(ranks), "ranks": ranks},
                                   ensure_ascii=False, indent=1))

    def _patch(self, rows):
        """경주 원본만 받아 둔 상태. 부산 원본은 없다."""
        by = {}
        for p in self.PLACES:
            by.setdefault(p["region"], []).append(p)
        for target, value in (("DERIVED", self.tmp),
                              ("datalab_regions", lambda: [("경주", "경주시")]),
                              ("datalab_rows", lambda region_raw, suffix: rows),
                              ("load_places", lambda: self.PLACES),
                              ("app_places_by_region", lambda: by)):
            p = mock.patch.object(popularity, target, value)
            p.start()
            self.addCleanup(p.stop)

    def _main_stops(self, argv=()):
        with mock.patch("sys.stdout"), self.assertRaises(SystemExit) as cm:
            popularity.main(list(argv))
        self.assertNotIn(cm.exception.code, (0, None))
        with open(self.dst, encoding="utf-8") as f:
            self.assertEqual(f.read(), self.before, "popularity.json 이 바뀌었다")
        self.assertEqual(os.listdir(self.tmp), ["popularity.json"], "임시 파일이 남았다")
        return str(cm.exception.code)

    def _main_writes(self, argv=()):
        with mock.patch("sys.stdout"):
            popularity.main(list(argv))
        with open(self.dst, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(os.listdir(self.tmp), ["popularity.json"])
        return text

    def test_stops_when_nothing_matches(self):
        self._committed_ranks({})
        self._patch([{"관광지명": "없는곳", "분류": "역사유적지", "순위": "1"}])
        self._main_stops()

    def test_writes_ranks_in_committed_format(self):
        self._committed_ranks({"gj2": 3})   # 경주 1곳 → 2곳. 줄지 않는다
        self._patch(self.GYEONGJU)
        text = self._main_writes()
        want = {"source": f"한국관광 데이터랩 {popularity.SRC}", "count": 2,
                "ranks": {"gj2": 2, "gj1": 5}}
        # 커밋된 파일과 같은 꼴(indent=1, 한글 그대로, 끝 개행 없음)이어야 diff 가 안 생긴다
        self.assertEqual(text, json.dumps(want, ensure_ascii=False, indent=1))

    def test_writes_when_no_committed_file(self):
        # 처음 만드는 경우. 비교할 것이 없으니 쓴다
        self._patch(self.GYEONGJU)
        self.assertEqual(json.loads(self._main_writes())["count"], 2)

    def test_stops_when_some_regions_have_no_source(self):
        # 부산 순위가 있는데 경주 원본만 받아 두고 돌린 경우. 예전에는 부산 배지가
        # 조용히 사라졌다(실제로는 173곳 → 경주 28곳)
        self._committed_ranks({"gj2": 2, "gj1": 5, "bs1": 1})
        self._patch(self.GYEONGJU)
        msg = self._main_stops()
        self.assertIn("부산", msg)
        self.assertIn("원본 없음", msg)
        self.assertIn("--allow-shrink", msg)

    def test_allow_shrink_writes_anyway(self):
        self._committed_ranks({"gj2": 2, "gj1": 5, "bs1": 1})
        self._patch(self.GYEONGJU)
        ranks = json.loads(self._main_writes(["--allow-shrink"]))["ranks"]
        self.assertEqual(ranks, {"gj2": 2, "gj1": 5})

    def test_stops_when_committed_file_is_unreadable(self):
        self._committed("기존 파일")
        self._patch(self.GYEONGJU)
        self.assertIn("--allow-shrink", self._main_stops())


class ShrunkRegionsTest(unittest.TestCase):
    BY = {"경주": [{"id": "gj1"}, {"id": "gj2"}], "부산": [{"id": "bs1"}]}

    def test_same_count_with_different_places_is_not_shrink(self):
        # 새로 받은 순위에서 장소가 바뀌기만 한 것은 막지 않는다
        self.assertEqual(popularity.shrunk_regions({"gj1": 1}, {"gj2": 1}, self.BY), [])

    def test_counts_each_region(self):
        before = {"gj1": 1, "gj2": 2, "bs1": 1}
        self.assertEqual(popularity.shrunk_regions(before, {"gj1": 1, "bs1": 3}, self.BY),
                         [("경주", 2, 1)])

    def test_id_missing_from_app_counts_as_shrink(self):
        self.assertEqual(popularity.shrunk_regions({"gone": 1}, {"gj1": 1}, self.BY),
                         [("?", 1, 0)])


if __name__ == "__main__":
    unittest.main()
