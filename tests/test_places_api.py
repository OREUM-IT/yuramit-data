# -*- coding: utf-8 -*-
"""[묘비·호환] data 직통 API 는 원장에 있는 id 에 404 를 주지 않는다(active·merged 200, removed 410).

    python -m unittest tests.test_places_api

fastapi 가 없으면 건너뛴다(파이프라인 테스트는 표준 라이브러리만 쓴다. CI 는 설치 뒤
tests/smoke_api.py 로 같은 것을 한 번 더 본다).
"""
import os
import re
import unittest

try:
    from fastapi.testclient import TestClient

    from api import main as api
except ImportError:          # fastapi·httpx2 가 없는 환경
    api = None

from pipeline import common

CTM_ID = "ctm01279793"      # 사비나미술관, 추가 장소. 체류시간이 있어 일정에 들어간다
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipIf(api is None, "fastapi 가 없다(pip install -r requirements-api.txt httpx2)")
class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_places_lists_active_only(self):
        body = self.client.get("/v1/places").json()
        self.assertEqual(body["count"], len(common.load_places()))
        self.assertTrue(all(p["status"] == "active" for p in body["places"]))

    def test_every_ledger_id_resolves_or_is_gone(self):
        rows = common.load_places(active_only=False)
        for p in rows:
            try:
                row, keep = api.resolve_place(p["id"])
            except api.PlaceGone:
                self.assertEqual(p["status"], "removed", p["id"])
                continue
            self.assertIsNotNone(row, p["id"])
            self.assertEqual(row["status"], "active", p["id"])
            self.assertEqual(keep, p.get("aliasOf"), p["id"])

    def test_itinerary_http(self):
        old = self.client.post("/v1/itinerary", json={"placeIds": ["nax701"]})
        self.assertEqual(old.status_code, 200)
        self.assertEqual(old.json()["resolvedIds"], {"nax701": "kdx26"})
        gone = self.client.post("/v1/itinerary", json={"placeIds": ["kdx26", "nax40"]})
        self.assertEqual(gone.status_code, 410)
        self.assertEqual(gone.json()["detail"]["removed"][0]["id"], "nax40")
        self.assertEqual(self.client.post("/v1/itinerary",
                                          json={"placeIds": ["nope1"]}).status_code, 404)

    def test_itinerary_dedupes_after_resolving(self):
        """옛 id 와 남긴 id 를 함께 주면 같은 장소를 한 번만 넣는다(웹 course-store 와 같은 규칙)."""
        r = self.client.post("/v1/itinerary", json={"placeIds": ["nax701", "kdx26", CTM_ID]})
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual(body["resolvedIds"], {"nax701": "kdx26"})
        self.assertEqual(body["duplicateIds"], ["kdx26"])
        ids = [row.get("placeId") or row.get("id") for row in body["schedule"]]
        self.assertEqual(len(ids), len(set(ids)), ids)

    def test_broken_aliases_fail_at_startup(self):
        """별칭이 원장 밖 keep·active 가 아닌 keep·merged 가 아닌 drop 을 가리키면 기동에서 죽는다."""
        doc = {"schemaVersion": 2, "count": 2, "places": [
            {"id": "ro1", "status": "active"}, {"id": "ro2", "status": "merged", "aliasOf": "ro9"},
            {"id": "ro3", "status": "removed"}]}
        saved = dict(api._store)
        try:
            for aliases in ({"ro2": "ro9"}, {"ro2": "ro3"}, {"ro2": "ro1", "ro3": "ro1"}, {}):
                with self.assertRaises(RuntimeError, msg=aliases):
                    api._index_places(doc, aliases)
            api._index_places(doc, {"ro2": "ro1"})          # 맞는 별칭은 통과한다
        finally:
            api._store.clear()
            api._store.update(saved)

    def test_health_reports_aliases(self):
        self.assertTrue(self.client.get("/health").json()["loaded"]["aliases"])

    def test_documented_full_size(self):
        """api/main.py 와 docs/contract.md 에 적은 /v1/places 전체 응답 크기(바이트, 압축 없이)와 장소 수가
        지금 응답과 같다. 장소 산출물이 바뀌어 크기가 달라지면 두 곳의 숫자를 함께 고친다."""
        r = self.client.get("/v1/places")
        self.assertIsNone(r.headers.get("content-encoding"))
        got = (f"{len(r.content):,}바이트", f"active {r.json()['count']:,}곳")
        with open(os.path.join(ROOT, "docs", "contract.md"), encoding="utf-8") as fh:
            contract = fh.read()
        for name, text in (("api/main.py", api.places.__doc__), ("docs/contract.md", contract)):
            m = re.search(r"([\d,]+바이트), 압축 없이, (active [\d,]+곳)", text)
            self.assertIsNotNone(m, name)
            self.assertEqual(m.groups(), got, name)


if __name__ == "__main__":
    unittest.main()
