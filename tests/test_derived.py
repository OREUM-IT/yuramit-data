# -*- coding: utf-8 -*-
"""커밋된 산출물(data/derived/)끼리 어긋나지 않는지 본다.

    python -m unittest tests.test_derived

산출물은 이미지에 구워져 그대로 배포된다(docs/deploy.md). 빈 popularity.json 이나
서로 다른 시점의 places.json·popularity.json 이 커밋되면 PR 에서 막는다.
places.json 은 v2(장소 정본 빌드 산출물)다 — 자세한 검사는 tests/test_places_*.py.
"""
import json
import os
import unittest

from pipeline.place_build import MIN_EXPECTED

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DERIVED = os.path.join(ROOT, "data", "derived")
# .github/workflows/cd.yml '산출물이 커밋돼 있는지 확인' 과 같은 목록
REQUIRED = ("places.json", "datalab.json", "staytime.json", "courses.json",
            "popularity.json", "place-aliases.json", "places.manifest.json")


def load(name):
    with open(os.path.join(DERIVED, name), encoding="utf-8") as f:
        return json.load(f)


class DerivedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = load("places.json")
        cls.pop = load("popularity.json")
        cls.ids = [p["id"] for p in cls.places["places"]]

    def test_required_files_exist(self):
        for name in REQUIRED:
            path = os.path.join(DERIVED, name)
            self.assertTrue(os.path.isfile(path) and os.path.getsize(path) > 0, name)

    def test_places_count_and_keys(self):
        # v2: count 는 active 수, places 는 원장 전 행(active·merged·removed)
        active = [p for p in self.places["places"] if p["status"] == "active"]
        self.assertEqual(self.places["schemaVersion"], 2)
        self.assertEqual(self.places["count"], len(active))
        self.assertGreaterEqual(len(active), MIN_EXPECTED)
        self.assertEqual(len(set(self.ids)), len(self.ids), "id 가 겹친다")
        orders = [p["order"] for p in self.places["places"]]
        self.assertEqual(len(set(orders)), len(orders), "order 가 겹친다")

    def test_popularity_not_empty(self):
        # 원본 없이 돌린 결과(빈 ranks)가 커밋되면 배지가 전부 사라진다
        ranks = self.pop["ranks"]
        self.assertGreater(len(ranks), 0)
        self.assertEqual(self.pop["count"], len(ranks))
        for pid, rank in ranks.items():
            self.assertIsInstance(rank, int, pid)
            self.assertGreaterEqual(rank, 1, pid)

    def test_pop_rank_matches_popularity(self):
        """active 는 별칭을 풀어 최솟값(합친 id 의 순위가 남긴 장소로), 나머지는 자기 순위."""
        ranks = self.pop["ranks"]
        self.assertEqual(sorted(set(ranks) - set(self.ids)), [],
                         "popularity.json 에만 있는 id")
        alias = {p["id"]: p["aliasOf"] for p in self.places["places"] if p["status"] == "merged"}
        best = {}
        for pid, rank in ranks.items():
            k = alias.get(pid, pid)
            best[k] = min(rank, best.get(k, rank))
        wrong = [p["id"] for p in self.places["places"]
                 if p.get("popRank") != (best.get(p["id"]) if p["status"] == "active"
                                         else ranks.get(p["id"]))]
        self.assertEqual(wrong, [], "places.json popRank 가 popularity.json 과 다르다")

    def test_course_places_are_in_master(self):
        """[교차 참조] 코스 placeId 는 원장 id 이고, 합친 id 면 별칭으로 active 에 닿는다.

        courses.json 은 코스 원천(places/courses.jsonl)으로 만드는 층이라 place-merge 뒤 `make courses` 로
        다시 잇기 전까지 합친 id 가 남을 수 있다. 뺀 장소(removed)나 원장 밖 id 는 안 된다.
        """
        by = {p["id"]: p for p in self.places["places"]}

        def reaches_active(pid):
            p = by.get(pid)
            if p and p["status"] == "merged":
                p = by.get(p["aliasOf"])
            return bool(p) and p["status"] == "active"
        missing = [(c["courseId"], p["placeId"]) for c in load("courses.json")["courses"]
                   for p in c["places"] if not reaches_active(p.get("placeId"))]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
