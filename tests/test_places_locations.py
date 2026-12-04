# -*- coding: utf-8 -*-
"""12단계 판정표 places/review/android-locations.csv 가 8단계가 미룬 Android 고침을 모두 설명하는지 본다.

    python -m unittest tests.test_places_locations

8단계(Android 1a77e1f 흡수)는 장소가 아닌 위치 레코드(도시 중심·관문·출발지·역·안내소·숙소 표본·배편)의
고침을 12단계로 미뤘다: 좌표 판정표 android-fixes.csv 의 deferred 467행과 글자 판정표 android-text-fixes.csv 의
deferred-12 189행. 12단계(사용자 결정 2026-12-03)는 그 행마다 판정을 이 표에 적는다(값만, 근거 글 없음).
  - 8단계 판정표의 미룬 행이 한 번씩, 같은 순서·파일·대상·이름으로 나온다(8단계 판정표는 고치지 않는다).
    번역표 addresses.en.json 36행만 target·keys 를 비운다: 그 키는 Android 고침이 새로 넣은 안내소 주소 글이고
    그 고침(또는 같은 주소를 넣은 안내소 고침)이 Overture 를 근거로 써 일부는 Overture 주소 원문일 수 있다.
    8단계 글자 판정표의 target·keys 에 이미 있으므로(8단계 재현이 바이트까지 같게 만든다) 이 표는 다시 옮기지
    않고 sheet·row 로만 찾으며, NOTICE·README 가 그 8단계 판정표 칸을 Overture 범위로 적는다
  - cities-accepted 3행(예산·신안·안산 도시 중심): set 이 data/mapping/cities.json 과 산출물 regions.core.json 의
    좌표와 같다. 정본이 소유하는 레코드라 이 3행만 was·set 값을 적는다. 도시 중심 기준(장소 평균점, 바다·다른
    시군이면 시청·군청)에서 신안·안산은 기준대로이고 예산은 사용자가 따로 정한 예외라고 문서가 적는다
  - web-12 652행: 웹이 소유하는 위치 레코드(D2)라 값은 웹이 받아 웹 파일에 둔다. 이 표는 값을 옮기지 않고
    거리·Overture 구분만 적는다(웹 값과 1km 넘게 다른 좌표 248행, 50km 넘는 안내소 14행)
  - history 1행: 웹 값이 이미 같아 10단계에서 Android 가 지운 고침
  - NOTICE 는 도시 좌표 3곳을 Overture 와 대조만 한 값으로 적는다. data API 는 도시 좌표를 주지 않으므로
    GET /v1/attribution 의 수(manifest externalSources.overture)는 장소 고침만 센다
"""
import csv
import json
import os
import re
import subprocess
import unittest
from collections import Counter

from pipeline import place_model as pm

SHEET = os.path.join(pm.REVIEW, "android-locations.csv")
COLUMNS = ["sheet", "row", "file", "target", "name", "keys", "wasLat", "wasLng", "setLat", "setLng",
           "distanceM", "overture", "decision", "verdict"]
VALUES = ("wasLat", "wasLng", "setLat", "setLng")
DECISIONS = {"cities-accepted": 3, "web-12": 652, "history": 1}
CITY_CENTERS = {"예산", "신안", "안산"}
# 도시 중심 기준(장소 평균점, 평균점이 바다이거나 다른 시군이면 시청·군청)에서 각 도시의 자리.
# 과천(8단계)은 평균점, 신안(평균점이 섬 사이 바다)·안산(평균점이 시화호 쪽)은 기준대로 시청·군청 쪽,
# 예산은 평균점이 예산군 안 육지라 기준대로면 평균점이지만 사용자가 군청 쪽 값을 받기로 따로 정한 예외다
CITY_CENTER_BASIS = {"과천": "mean", "신안": "rule", "안산": "rule", "예산": "exception"}
# Android 고침이 새로 넣은 안내소 주소 글을 키로 쓰는 번역표. 이 표는 그 글을 옮기지 않는다(target·keys 빈칸)
ADDRESS_TABLE = "translations/addresses.en.json"
# 8단계 판정표와 그 미룬 판정
STEP8 = {"android-fixes.csv": "deferred", "android-text-fixes.csv": "deferred-12"}
# Android 근거 원문에만 나오는 꼴(tests/test_places_android.py WHY_TRACES 와 같은 뜻) + 검증 태그 괄호
WHY_TRACES = re.compile(r"Overture '|conf 0\.|where\.py|ov\.py|\[자동 확인|\[검증 동의|\[좌표 찾기")


def read_json(*parts):
    with open(os.path.join(pm.ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


class AndroidLocationsSheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(SHEET, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            cls.columns = reader.fieldnames
            cls.sheet = list(reader)
        cls.step8 = {name: pm.read_csv_rows(os.path.join(pm.REVIEW, name)) for name in STEP8}

    def test_columns_hold_values_only(self):
        self.assertEqual(self.columns, COLUMNS)
        for r in self.sheet:
            for k, v in r.items():
                self.assertIsNone(WHY_TRACES.search(v), (r["sheet"], r["row"], k))
                self.assertNotIn("\n", v)

    def test_every_deferred_row_appears_once(self):
        """8단계가 미룬 행(좌표 deferred · 글자 deferred-12)이 빠짐없이 한 번씩, 8단계 판정표 순서대로 나온다."""
        want = [(name, r["row"]) for name, decision in STEP8.items()
                for r in self.step8[name] if r["decision"] == decision]
        got = [(r["sheet"], r["row"]) for r in self.sheet]
        self.assertEqual(len(got), len(set(got)))
        self.assertEqual(got, want)
        self.assertEqual(Counter(s for s, _ in got), {"android-fixes.csv": 467, "android-text-fixes.csv": 189})
        by = {(name, r["row"]): r for name in STEP8 for r in self.step8[name]}
        for r in self.sheet:
            old = by[(r["sheet"], r["row"])]
            if r["file"] == ADDRESS_TABLE:
                # 주소 키 행은 sheet·row 로만 찾는다(target·keys 빈칸, 아래 test_no_android_address_text)
                self.assertEqual((r["file"], r["name"]), (old["file"], old["name"]), r["row"])
                self.assertEqual((r["target"], r["keys"]), ("", ""), r["row"])
                self.assertTrue(old["target"], r["row"])
                continue
            self.assertEqual((r["file"], r["target"], r["name"]), (old["file"], old["target"], old["name"]),
                             (r["sheet"], r["row"]))
            if r["sheet"] == "android-text-fixes.csv":
                self.assertEqual(r["keys"], old["keys"], r["row"])

    def test_no_android_address_text(self):
        """[D7] 번역표 addresses.en.json 의 새 키는 Android 고침이 새로 넣은 안내소 주소 글이다(36개 중 33개는 웹
        공개 데이터에 없다). 그 고침이 Overture 를 근거로 써 일부는 Overture 주소 원문일 수 있다. 그 글은 8단계
        글자 판정표에 이미 있고 NOTICE 가 그 칸을 범위로 적으므로(test_step8_address_text_is_in_the_notice_scope),
        이 표는 그 글을 어느 칸에도 다시 옮기지 않는다. 웹은 그 글을 받아 웹 NOTICE 에 적는다."""
        rows = [r for r in self.sheet if r["file"] == ADDRESS_TABLE]
        self.assertEqual(len(rows), 36)
        addresses = {r["target"] for r in self.step8["android-text-fixes.csv"]
                     if r["decision"] == "deferred-12" and r["file"] == ADDRESS_TABLE}
        self.assertEqual(len(addresses), 36)
        for r in self.sheet:
            for k, v in r.items():
                for a in addresses:
                    self.assertNotIn(a, v, (r["sheet"], r["row"], k))

    def test_step8_address_text_is_in_the_notice_scope(self):
        """[D7] 8단계 글자 판정표 android-text-fixes.csv 의 addresses.en.json 36행 target·keys 에는 Android 고침이 넣은
        안내소 주소 글이 있다. 36행 모두 그 고침이나 같은 주소를 넣은 안내소 고침이 Overture 를 근거로 썼고(Android
        레포가 있어야 셀 수 있어 여기서는 보지 않는다), 주소를 그대로 옮겼는지 대조만 했는지 기록하지 않았다. 8단계
        재현이 그 판정표를 바이트까지 같게 만들므로 칸은 그대로 두고, NOTICE(영어 본문·한국어 요약)와 README 가 그
        칸을 Overture 범위로 적는지 본다. 그 글은 추적 파일 중 그 판정표 밖에는 웹 공개 데이터에서 받은 장소 주소와
        같은 3개만 나오고(places/details.jsonl 과 그 산출물), 33개는 다른 곳에 없다 — 다른 파일에 새로 퍼지면 NOTICE
        범위를 다시 정해야 하므로 이 시험이 멈춘다. 공식 주소를 대조만 한 것으로 확인되면(사용자 결정) 이 시험과
        NOTICE 를 함께 고친다."""
        rows = [r for r in self.step8["android-text-fixes.csv"] if r["file"] == ADDRESS_TABLE]
        self.assertEqual(len(rows), 36)
        for r in rows:
            self.assertEqual((r["decision"], r["keys"]), ("deferred-12", r["target"]), r["row"])
        addresses = {r["target"] for r in rows}
        tracked = None
        try:
            out = subprocess.run(["git", "-C", pm.ROOT, "ls-files", "-z"], capture_output=True)
            if out.returncode == 0:
                tracked = sorted(filter(None, out.stdout.decode("utf-8").split("\0")))
        except OSError:
            pass
        if tracked is None:
            if os.environ.get("CI"):
                self.fail("CI 에서 git ls-files 를 돌리지 못했다(추적 파일 목록이 없으면 주소 글을 찾을 수 없다)")
            self.skipTest("git 체크아웃이 아니라 추적 파일 목록을 구할 수 없다")
        elsewhere = {}
        for rel in tracked:
            path = os.path.join(pm.ROOT, *rel.split("/"))
            if rel == "places/review/android-text-fixes.csv" or not os.path.isfile(path):
                continue
            try:
                with open(path, encoding="utf-8") as fh:
                    text = fh.read()
            except UnicodeDecodeError:
                continue
            for a in addresses:
                if a in text:
                    elsewhere.setdefault(a, set()).add(rel)
        self.assertEqual(len(addresses) - len(elsewhere), 33)
        for a, files in elsewhere.items():
            self.assertIn("places/details.jsonl", files)
            self.assertLessEqual(files, {"places/details.jsonl", "data/derived/places.json",
                                         "data/derived/web/planner/place-details.json",
                                         "data/derived/analytics/tour-places.csv"})
        with open(os.path.join(pm.ROOT, "NOTICE"), encoding="utf-8") as fh:
            en, ko = (" ".join(part.split()) for part in fh.read().split("한국어 요약"))
        n, alone = len(addresses), len(addresses) - len(elsewhere)
        for s in ("and address text of tourist information centers part of which may come from Overture Maps data",
                  f"places/review/android-text-fixes.csv (`target` and `keys` of its {n} rows for "
                  "translations/addresses.en.json",
                  "possibly some address text of tourist information centers",
                  "some of this address text may come from Overture Maps data, and this notice applies to it",
                  f"{alone} of the {n} address strings appear nowhere else in this repository"):
            self.assertIn(s, en)
        self.assertNotIn("No Overture names, addresses", en)
        for s in (f"places/review/android-text-fixes.csv 의 번역표 translations/addresses.en.json {n}행 target·keys",
                  "그 주소 글 일부는 Overture 에서 왔을 수 있어 이 표기를 적용한다",
                  f"{n}개 중 {alone}개는 이 레포의 다른 곳에 없고"):
            self.assertIn(s, ko)
        self.assertNotIn("주소·카테고리 없음", ko)
        with open(os.path.join(pm.ROOT, "README.md"), encoding="utf-8") as fh:
            readme = " ".join(fh.read().split())
        self.assertIn(f"`places/review/android-text-fixes.csv` 의 번역표 `addresses.en.json` {n}행 `target`·`keys`",
                      readme)
        self.assertIn("예외는 위 8단계 판정표의 관광안내소 주소 글(Overture 에서 왔을 수 있다)뿐이다", readme)
        self.assertNotIn("옮긴 것은 위 좌표 값뿐이다", readme)

    def test_decision_counts(self):
        self.assertEqual(Counter(r["decision"] for r in self.sheet), DECISIONS)
        self.assertEqual(Counter((r["sheet"], r["decision"]) for r in self.sheet), {
            ("android-fixes.csv", "cities-accepted"): 3, ("android-fixes.csv", "web-12"): 464,
            ("android-text-fixes.csv", "web-12"): 188, ("android-text-fixes.csv", "history"): 1})
        (hist,) = [r for r in self.sheet if r["decision"] == "history"]
        self.assertEqual((hist["sheet"], hist["file"]), ("android-text-fixes.csv", "translations/names.en.json"))
        for r in self.sheet:
            city = r["file"] == "planner/regions.json" and r["target"].startswith("cities/")
            self.assertEqual(city, r["decision"] == "cities-accepted", (r["sheet"], r["row"]))

    def test_city_centers_match_registry_and_projection(self):
        """[D1] 도시 중심 3곳의 set = data/mapping/cities.json = 산출물 web/planner/regions.core.json."""
        cities = read_json("data", "mapping", "cities.json")["cities"]
        core = read_json("data", "derived", "web", "planner", "regions.core.json")["cities"]
        rows = [r for r in self.sheet if r["decision"] == "cities-accepted"]
        self.assertEqual({r["target"].split("/", 1)[1] for r in rows}, CITY_CENTERS)
        for r in rows:
            name = r["target"].split("/", 1)[1]
            self.assertEqual((r["name"], r["keys"], r["overture"]), (name, "lat lng", "compared"), name)
            want = {"lat": float(r["setLat"]), "lng": float(r["setLng"])}
            self.assertEqual({k: cities[name][k] for k in ("lat", "lng")}, want, name)
            self.assertEqual({k: core[name][k] for k in ("lat", "lng")}, want, name)
            self.assertEqual((pm.json_number(want["lat"]), pm.json_number(want["lng"])),
                             (r["setLat"], r["setLng"]), name)
            was = (float(r["wasLat"]), float(r["wasLng"]))
            self.assertNotEqual(was, (want["lat"], want["lng"]), name)
            self.assertEqual(int(r["distanceM"]), round(pm.meters(*was, want["lat"], want["lng"])), name)

    def test_city_center_basis_is_documented(self):
        """[D1] 도시 중심 기준에서 네 도시의 자리(CITY_CENTER_BASIS)가 값과 문서에 맞다. 과천은 지금 장소 평균점과
        같고, 나머지 셋은 평균점이 아니다(시청·군청 쪽). 예산은 평균점 바로 곁 장소가 예산 장소(평균점이 예산 땅)라
        기준대로면 평균점이므로, cities.json note · docs/pipeline.md · docs/contract.md 가 사용자가 정한 예외라고
        적는지 본다 — 기준을 다시 적용하는 사람이 예산을 평균점으로 되돌리지 않게 한다."""
        cities = read_json("data", "mapping", "cities.json")
        places = [p for p in read_json("data", "derived", "places.json")["places"]
                  if p["status"] == "active" and p.get("lat") is not None]

        def city(p):
            return p.get("pickCity") or p["region"]

        for name, basis in CITY_CENTER_BASIS.items():
            own = [p for p in places if city(p) == name]
            mean = (sum(p["lat"] for p in own) / len(own), sum(p["lng"] for p in own) / len(own))
            gap = pm.meters(*mean, cities["cities"][name]["lat"], cities["cities"][name]["lng"])
            if basis == "mean":
                self.assertLess(gap, 100, name)
            else:
                self.assertGreater(gap, 5000, name)
            if basis == "exception":
                nearest = min(places, key=lambda p: pm.meters(*mean, p["lat"], p["lng"]))
                self.assertEqual(city(nearest), name, name)
        note = cities["note"]
        self.assertIn("신안", note)
        self.assertIn("안산", note)
        self.assertIn("예산(12단계)은 기준의 예외다", note)
        with open(os.path.join(pm.ROOT, "docs", "pipeline.md"), encoding="utf-8") as fh:
            pipeline = fh.read()
        for name, basis in CITY_CENTER_BASIS.items():
            row = re.search(rf"^\| {name}\((8|12)단계\) \|.*$", pipeline, re.M)
            self.assertIsNotNone(row, name)
            self.assertEqual("**예외**" in row.group(0), basis == "exception", name)
        with open(os.path.join(pm.ROOT, "docs", "contract.md"), encoding="utf-8") as fh:
            self.assertIn("예산은 사용자가 정한 예외", fh.read())

    def test_web_owned_rows_carry_no_values(self):
        """[D2] 웹 소유 레코드의 값은 웹 파일에 있다. 이 표는 정본 몫(도시 3곳)만 값을 적는다."""
        for r in self.sheet:
            if r["decision"] != "cities-accepted":
                self.assertEqual([r[k] for k in VALUES], ["", "", "", ""], (r["sheet"], r["row"]))

    def test_distance_and_overture_labels(self):
        """거리는 좌표를 옮기는 고침에만(새로 넣는 좌표·글자 고침은 빈칸), Overture 구분은 좌표 판정표 행에만."""
        for r in self.sheet:
            self.assertIn(r["overture"], ("point", "compared", ""), r["row"])
            if r["sheet"] == "android-text-fixes.csv":
                self.assertEqual(r["overture"], "", r["row"])
            else:
                self.assertTrue(r["distanceM"].isdigit(), r["row"])
            if r["distanceM"]:
                self.assertTrue(r["distanceM"].isdigit(), r["row"])
        web = [r for r in self.sheet if r["decision"] == "web-12" and r["distanceM"]]
        # [D3] 웹 값과 1km 넘게 다른 웹 몫 좌표 248행, 그중 안내소가 50km 넘게 옮기는 14행
        self.assertEqual(sum(int(r["distanceM"]) > 1000 for r in web), 248)
        self.assertEqual(sum(int(r["distanceM"]) > 50000 for r in web if r["file"] == "planner/tic.json"), 14)
        self.assertEqual(Counter(r["overture"] for r in self.sheet if r["sheet"] == "android-fixes.csv"),
                         {"compared": 257, "point": 201, "": 9})

    def test_notice_names_the_city_centers_and_the_api_counts_place_fixes_only(self):
        """[D7] NOTICE 가 도시 중심 좌표(대조만 한 값)와 그 파일을 적는다. data API 는 도시 좌표를 주지 않으므로
        /v1/attribution 의 수(manifest)는 fixes.csv 의 장소 고침만 센다 — 도시 좌표를 API 로 주게 되면 그 수에
        넣고 이 시험을 고친다."""
        n = sum(1 for r in self.sheet if r["decision"] == "cities-accepted" and r["overture"] == "compared")
        self.assertEqual(n, 3)
        with open(os.path.join(pm.ROOT, "NOTICE"), encoding="utf-8") as fh:
            en, ko = (" ".join(part.split()) for part in fh.read().split("한국어 요약"))
        for path in ("data/mapping/cities.json", "places/review/android-locations.csv"):
            self.assertIn(path, en)
            self.assertIn(path, ko)
        self.assertIn(f"the city-center coordinates of {n} cities (Yesan, Sinan and Ansan)", en)
        self.assertIn(f"All {n} were only checked against Overture places", en)
        self.assertIn(f"도시 중심 {n}곳(예산·신안·안산)", ko)
        self.assertIn("셋 다 Overture 장소와 대조만 했고", ko)
        over = read_json("data", "derived", "places.manifest.json")["externalSources"]["overture"]
        fixes = [f for f in pm.read_fixes() if f["field"] == "coord" and f["status"] == "accepted"
                 and " · overture " in f["source"]]
        self.assertEqual(sum(over["releases"].values()), len(fixes))
        # API 가 기동 때 읽는 산출물(_load) 중에 도시 좌표가 든 것이 없다
        with open(os.path.join(pm.ROOT, "api", "main.py"), encoding="utf-8") as fh:
            loaded = re.findall(r"_load\(os\.path\.join\(([^)]*)\)", fh.read())
        self.assertIn('DERIVED, "places.json"', loaded)
        for args in loaded:
            self.assertIsNone(re.search(r"cities|regions|web", args), args)


if __name__ == "__main__":
    unittest.main()
