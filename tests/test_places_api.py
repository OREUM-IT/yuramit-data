# -*- coding: utf-8 -*-
"""[묘비·호환] data 직통 API 는 원장에 있는 id 에 404 를 주지 않는다(active·merged 200, removed 410).
[출처 표기] /v1/attribution 은 NOTICE 와 같은 Overture 표기·라이선스·적용 범위를 주고, 이미지가 NOTICE·LICENSES/ 를 싣는다.

    python -m unittest tests.test_places_api

fastapi 가 없으면 건너뛴다(파이프라인 테스트는 표준 라이브러리만 쓴다. CI 는 설치 뒤
tests/smoke_api.py 로 같은 것을 한 번 더 본다).
"""
import fnmatch
import json
import os
import re
import unittest

try:
    from fastapi.testclient import TestClient

    from api import main as api
except ImportError:          # fastapi·httpx2 가 없는 환경
    api = None

from pipeline import common
from pipeline import place_model as pm

CTM_ID = "ctm01279793"      # 사비나미술관, 추가 장소. 체류시간이 있어 일정에 들어간다
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LICENSE_URLS = {"CDLA-Permissive-2.0": "https://cdla.dev/permissive-2-0/",
                "Apache-2.0": "https://www.apache.org/licenses/LICENSE-2.0"}


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def overture_coords_now():
    """fixes.csv 로 센 수: Overture 를 근거로 쓴 좌표 고침이 지금 좌표(coordSource)인 active 장소.
    (장소 수, 그중 고친 좌표가 Overture 장소 점 좌표 그대로인 수)"""
    fixes = {f["fixId"]: f for f in pm.read_fixes()}
    places = points = 0
    for p in common.load_places():
        f = fixes.get(p.get("coordSource"))
        words = [part.split() for part in f["source"].split(" · ")] if f else []
        over = [w for w in words if len(w) >= 2 and w[0] == "overture"]
        if over:
            places += 1
            points += over[0][2:] == ["point"]
    return places, points


class ImageCarriesNoticeTest(unittest.TestCase):
    """Dockerfile 이 NOTICE 와 LICENSES/ 를 이미지에 싣고 .dockerignore 가 빼지 않는다(fastapi 없이 돈다).
    실제 이미지에 들었는지는 cd.yml '이미지 기동 검증' 이 /v1/attribution 으로 본다."""

    def test_dockerfile_copies_notice_and_licenses(self):
        copies = [l.split()[1:] for l in read("Dockerfile").splitlines() if l.startswith("COPY ")]
        self.assertIn(["NOTICE", "./NOTICE"], copies)
        self.assertIn(["LICENSES/", "./LICENSES/"], copies)

    def test_dockerignore_keeps_them(self):
        pats = [l.strip().rstrip("/") for l in read(".dockerignore").splitlines()
                if l.strip() and not l.startswith("#")]
        for name in ["NOTICE", "LICENSES"] + [f"LICENSES/{spdx}.txt" for spdx in LICENSE_URLS]:
            self.assertTrue(os.path.exists(os.path.join(ROOT, name)), name)
            hit = [p for p in pats if fnmatch.fnmatch(name, p) or name.startswith(p + "/")]
            self.assertEqual(hit, [], name)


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

    def test_health_reports_notice(self):
        loaded = self.client.get("/health").json()["loaded"]
        self.assertTrue(loaded["notice"])
        self.assertTrue(loaded["licenses"])

    def test_attribution(self):
        """[출처 표기] 표기 한 줄·라이선스 두 개(SPDX·URL)·NOTICE 전문을 준다. NOTICE 가 적은 것과 같다."""
        r = self.client.get("/v1/attribution")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        notice = read("NOTICE")
        self.assertEqual(body["notice"], notice)
        (src,) = body["sources"]
        self.assertEqual(src["id"], "overture")
        self.assertEqual(src["attribution"], "© Overture Maps Foundation")
        self.assertIn(f"{src['attribution']}, {src['url']}", notice)
        self.assertEqual(src["theme"], "places")
        for release in src["releases"]:
            self.assertIn(f"{src['theme']} theme, release {release}", notice)
        self.assertEqual({l["spdx"]: l["url"] for l in src["licenses"]}, LICENSE_URLS)
        flat = " ".join(notice.split())
        for l in src["licenses"]:
            self.assertIn(f"({l['spdx']}), {l['url']}", flat)
            self.assertIn(f"LICENSES/{l['spdx']}.txt", notice)
            self.assertEqual(l["text"], f"/v1/attribution/licenses/{l['spdx']}")
        self.assertEqual(src["covers"]["data"], "/v1/places")
        self.assertEqual(src["covers"]["fields"], ["lat", "lng"])
        # [D7] 옮긴 것은 좌표 값뿐이다(NOTICE 'What was taken' 과 같다)
        self.assertIn("Only coordinate values were taken: no Overture names, addresses, categories or other "
                      "attributes.", src["covers"]["description"])
        self.assertIn("Coordinate values (latitude and longitude) only. No Overture names, addresses, "
                      "categories or other attributes were copied.", flat)

    def test_attribution_counts_follow_fixes(self):
        """적용 범위의 수는 fixes.csv 로 센 수와 같다: Overture 를 근거로 쓴 좌표 고침이 지금 좌표인 active
        장소 1,192곳 = 점 좌표 그대로 693 + 대조만 한 499. 응답은 manifest externalSources.overture 를 읽는다."""
        covers = self.client.get("/v1/attribution").json()["sources"][0]["covers"]
        places, points = overture_coords_now()
        self.assertEqual((covers["fixes"], covers["pointCoords"], covers["checkedOnly"]),
                         (places, points, places - points))
        self.assertEqual((places, points), (1192, 693))
        manifest = json.loads(read("data", "derived", "places.manifest.json"))
        over = manifest["externalSources"]["overture"]
        self.assertEqual((sum(over["releases"].values()), sum(over["pointCoords"].values())),
                         (places, points))

    def test_license_texts(self):
        """CDLA-Permissive-2.0 2.1항: 데이터를 공유할 때 라이선스 전문을 함께 제공한다."""
        for spdx in LICENSE_URLS:
            r = self.client.get(f"/v1/attribution/licenses/{spdx}")
            self.assertEqual(r.status_code, 200, spdx)
            self.assertTrue(r.headers["content-type"].startswith("text/plain"), spdx)
            self.assertEqual(r.text, read("LICENSES", f"{spdx}.txt"), spdx)
        self.assertEqual(self.client.get("/v1/attribution/licenses/ODbL-1.0").status_code, 404)

    def test_attribution_without_files(self):
        """NOTICE·LICENSES/ 가 없으면(개발 환경) 기동은 되고 글만 null, 전문은 503 이다."""
        self.assertIsNone(api._read_text(os.path.join(ROOT, "no-such-NOTICE")))
        manifest = json.loads(read("data", "derived", "places.manifest.json"))
        texts = {spdx: None for spdx in api.LICENSE_IDS}
        body = api._attribution(manifest, None, texts)
        self.assertIsNone(body["notice"])
        self.assertEqual([l["text"] for l in body["sources"][0]["licenses"]], [None, None])
        # Overture 를 근거로 쓴 적용 고침이 없으면 표기할 출처도 없다
        self.assertEqual(api._attribution({"externalSources": {}}, None, texts)["sources"], [])
        self.assertEqual(api._attribution(None, None, texts)["sources"], [])
        saved = dict(api._store)
        try:
            api._store["licenseTexts"] = texts
            self.assertEqual(self.client.get("/v1/attribution/licenses/Apache-2.0").status_code, 503)
            self.assertFalse(self.client.get("/health").json()["loaded"]["licenses"])
        finally:
            api._store.clear()
            api._store.update(saved)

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
