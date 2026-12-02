# -*- coding: utf-8 -*-
"""[내부 리더] data 안의 리더(staytime·region_prefixes·courses·verify·API)는 active 만 읽는다.

    python -m unittest tests.test_places_readers

places.json v2 는 합치거나 뺀 장소 행도 담는다. 리더가 그 행까지 읽으면 staytime 합계가
active 수보다 커지고, 지역 접두사·코스 연결에 없는 장소가 끼어든다.
"""
import json
import os
import tempfile
import unittest

from pipeline import common, courses, staytime, verify

DOC = {"schemaVersion": 2, "count": 2, "places": [
    {"id": "ro1", "status": "active", "region": "경주", "stayMin": 60, "nameKo": "불국사",
     "catApp": "herit", "catFinal": "herit", "catFinalKo": "문화유산·전통체험", "lat": 35.79, "lng": 129.33},
    {"id": "ro2", "status": "active", "region": "영월", "stayMin": 30, "nameKo": "청령포",
     "catApp": "herit", "catFinal": "herit", "catFinalKo": "문화유산·전통체험", "lat": 37.17, "lng": 128.44},
    {"id": "ro3", "status": "merged", "aliasOf": "ro1", "region": "가상도시", "stayMin": 40,
     "nameKo": "불국사(옛)", "catApp": "heal", "lat": 35.79, "lng": 129.33},
    {"id": "ro4", "status": "removed", "region": "없는도시", "stayMin": 50, "nameKo": "폐장",
     "catApp": "heal", "lat": 36.0, "lng": 128.0},
]}


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "places.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(DOC, f, ensure_ascii=False)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_places_active_only_by_default(self):
        self.assertEqual([p["id"] for p in common.load_places(path=self.path)], ["ro1", "ro2"])
        self.assertEqual(len(common.load_places(active_only=False, path=self.path)), 4)
        self.assertEqual([p["id"] for p in common.load_places(
            statuses=("active", "merged"), path=self.path)], ["ro1", "ro2", "ro3"])

    def test_v1_file_counts_as_active(self):
        v1 = {"count": 1, "places": [{"id": "ro1", "region": "경주"}]}
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(v1, f)
        self.assertEqual(len(common.load_places(path=self.path)), 1)

    def test_staytime_sum_equals_active(self):
        by = staytime.app_places_by_region(common.load_places(path=self.path))
        self.assertEqual(sum(len(v) for v in by.values()), 2)
        self.assertNotIn("가상도시", by)

    def test_region_prefixes_skip_inactive_rows(self):
        old_derived, old_cache = common.DERIVED, common._REGION_PREFIX
        try:
            common.DERIVED, common._REGION_PREFIX = self.tmp.name, None
            names = common.region_prefixes()
        finally:
            common.DERIVED, common._REGION_PREFIX = old_derived, old_cache
        self.assertIn("영월", names)
        self.assertNotIn("가상도시", names)
        self.assertNotIn("없는도시", names)

    def test_courses_link_by_id_and_alias(self):
        master = common.load_places(path=self.path)
        cps = [{"coursePlaceId": "ro1", "catApp": "heal"}, {"coursePlaceId": "ro3", "catApp": "heal"},
               {"coursePlaceId": "ro4", "catApp": "heal"}]
        linked = courses.link_to_master(cps, master, {"ro3": "ro1"})
        self.assertEqual(linked, 2)
        self.assertEqual([c["placeId"] for c in cps], ["ro1", "ro1", None])
        self.assertEqual(cps[0]["catFinal"], "herit")

    def test_committed_readers_use_active_rows(self):
        """커밋된 places.json 으로: staytime 합계 == active(체류시간 있는 곳), verify 는 removed 를 안 본다."""
        all_rows = common.load_places(active_only=False)
        active = common.load_places()
        self.assertEqual(len(active), sum(1 for p in all_rows if p["status"] == "active"))
        by = staytime.app_places_by_region(active)
        self.assertEqual(sum(len(v) for v in by.values()),
                         sum(1 for p in active if p["region"] and p["stayMin"]))
        names = verify.app_places_by_region()
        seen = {p["id"] for v in names.values() for p in v}
        removed = {p["id"] for p in all_rows if p["status"] == "removed"}
        merged = {p["id"] for p in all_rows if p["status"] == "merged"}
        self.assertFalse(seen & removed)
        self.assertTrue(merged <= seen)


if __name__ == "__main__":
    unittest.main()
