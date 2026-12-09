# -*- coding: utf-8 -*-
"""8단계가 흡수한 Android 글자 고침 중 근거 글이 Overture 장소를 쓴 고침의 글 값을, Overture 와 상관없는 공식
출처로 다시 확인한 결과를 본다(사용자 결정 2026-12-09, docs/pipeline.md '공식 출처 재확인').

    python -m unittest tests.test_places_official_text
    YURAMIT_ANDROID_DIR=<1a77e1f 가 든 yuramit-android 클론> python -m unittest tests.test_places_official_text

그 고침이 넣던 글 값은 Android 가 Overture 장소에서 옮겼는지 대조만 했는지 기록하지 않아 Overture 이름·주소일 수
있었다. 2026-12-09 에 운영사 누리집·한국관광공사·중앙·지방정부 누리집으로 다시 확인해, 공식 값이 있으면 그 값을
(공식 페이지가 브랜드 없이 시설 이름만 쓰면 같은 페이지에 적힌 브랜드를 붙인 값), 공식 영어 이름이 없으면 운영사 공식
한국어 이름을 이 레포가 옮긴 이름을 둔다. 상세 글은 사실이 모두 공식 출처로 확인되면 그 글을, 확인하지 못한 사실이
있으면 확인한 사실만 이 레포가 새로 쓴 글을 둔다. 흡수 도구(place_tools.android)의 표 OFFICIAL_TEXT·OFFICIAL_DETAILS
가 그 값·근거이고, 8단계 재현(docs/pipeline.md)이 그 표로 지금 places/ 를 바이트까지 다시 만든다. 그래서 NOTICE 의
'Overture 에서 옮긴 것은 좌표 값뿐' 이 맞다.
  - places/fixes.csv 의 그 고침 18행(RECHECKED: 영어 이름 11 · 도시 칸 7)은 source 끝이 'user 2026-12-09' 이고,
    evidence 는 공식 출처 요약과 그 URL 이다(Overture·지도·숙박 예약·블로그·위키 URL 없음). set 이 도구 표와 같고,
    영어 이름 2곳(OFFICIAL_CHANGED)만 Android 값에서 바뀌었다
  - places/details.jsonl 의 상세 글 8개(DETAILS, 각각 ko·en) 중 5개(REWRITTEN)는 도구 표의 글이고 3개는 확인한 그대로다.
    그 근거 URL 을 docs/pipeline.md 가 적는다
  - 바꾼 글 12개(영어 이름 2 · 상세 글 10)는 추적 파일 어디에도 다시 들어오지 않는다. 시험은 글 대신 SHA-256 만 둔다:
    NFC·소문자로 바꾸고 JSON \\uXXXX 를 푼 글의 낱말(영문·숫자·한글) 줄의 해시다. 파일은 같은 낱말 수의 줄마다 해시해
    견주므로 따옴표·쉼표·줄바꿈·대소문자와 JSON·CSV 꼴에 상관없이 잡는다
  - 그 12개는 이전 커밋(develop 에서는 ffc3c9e 까지)에 남아 있어 NOTICE(영어·한국어)·README 의 이력이 그 수·커밋·
    자리(places/fixes.csv·places/details.jsonl·data/derived/)를 적는다. 그 커밋이 클론에 있으면 12개가 모두 그 자리에만
    있는지도 본다(CI 의 얕은 체크아웃에 없으면 그 부분만 건너뛴다)
  - 흡수 도구(place_tools.android)는 근거 글이 Overture 장소를 쓴 글자 고침을 표 없이 쓰지 않고(plan), 장소 값에
    Overture 고침만이 넣은 글이 다시 확인한 자리 밖에 남으면 쓰지 않는다(overture_text_values)
  - manifest·/v1/attribution 은 글 값을 Overture 범위로 세지 않는다(textFixes 없음)
  - YURAMIT_ANDROID_DIR 이 있으면 1a77e1f 에서 Overture 를 근거로 쓴 고침이 새로 넣은 글을 모두 찾아, 지금 추적 파일에
    남은 것은 공식 출처로 확인한 글 15개(영어 이름 9 · 상세 글 6)뿐이고 장소 값으로는 그 고침 행 set·확인한 상세 글과
    data/derived/ 산출물에만 있으며, 8단계가 정본에 넣었던 그런 글 27개 중 나머지 12개의 해시가 DROPPED 와 같은지
    본다(CI 에는 Android 레포(private)가 없어 건너뛴다)
"""
import copy
import hashlib
import json
import os
import re
import subprocess
import unicodedata
import unittest
from urllib.parse import urlsplit

from pipeline import common, place_build, place_model as pm
from pipeline.place_tools import android
from tests.test_places_address_text import RECHECK_DEVELOP, RECHECK_DROPPED, tracked_files, unescape_json

ANDROID_REF, STEP8_INPUTS = "1a77e1f", "262ad91"
SOURCE_END = " · user 2026-12-09"
# 다시 확인한 고침 행. fixId → (장소, field, Android 고침 번호)
RECHECKED = {
    1598: ("rs432", "name", 90), 1599: ("rs503", "name", 91), 1601: ("rs186", "name", 93),
    1602: ("rs46", "name", 94), 1603: ("rs138", "name", 95), 1604: ("rs2", "name", 96),
    1606: ("rs11", "name", 98), 1608: ("rs215", "name", 100), 1609: ("rs99", "name", 101),
    1615: ("rs245", "name", 166), 1616: ("rs548", "name", 171),
    1612: ("ctm6d0240cd", "region", 134), 1613: ("ctm6d0240cd", "signgu", 134), 1614: ("nax321", "region", 135),
    1617: ("nax704", "pickCity", 315), 1618: ("nax705", "pickCity", 316), 1619: ("ctmcf709ca2", "pickCity", 317),
    1620: ("ctmdeefdf21", "pickCity", 318),
}
# 지금 값
VALUES = {
    1598: {"en": "Hound Hotel Mokpo Peace Plaza"}, 1599: {"en": "Hotel Yaja Mokpo Peace Plaza"},
    1601: {"en": "Windy Hill Resort"}, 1602: {"en": "High1 Resort Hill Condominium"},
    1603: {"en": "High1 Resort Valley Condominium"}, 1604: {"en": "Sono Calm Del Pino"},
    1606: {"en": "Sono Felice Village Del Pino"}, 1608: {"en": "Take Hotel & Resort Inje Speedium"},
    1609: {"en": "Sono Belle Cheonan"}, 1615: {"en": "Ananti Chord"}, 1616: {"en": "Sono Belle Jeju New Building"},
    1612: {"locKo": "울산", "pickCity": "울산", "macro": "dongnam", "regionEn": "Ulsan"},
    1613: {"signgu": "31170"},
    1614: {"locKo": "남양주", "pickCity": "남양주", "regionEn": "Namyangju"},
    1617: {"pickCity": "과천"}, 1618: {"pickCity": "과천"}, 1619: {"pickCity": "과천"}, 1620: {"pickCity": "과천"},
}
OFFICIAL_CHANGED = {1601, 1608}         # 공식 값이 Android 값과 달라 바꾼 영어 이름
# 공식 영어 이름이 없어 운영사 공식 한국어 이름(rs548 은 리조트 이름 + 정본 이름의 '신관')을 이 레포가 옮긴 것
RENDERED = {1598: "공식 영어 이름 없음", 1599: "공식 영어 이름 없음", 1601: "공식 영어 이름 없음",
            1606: "공식 영어 이름 없음", 1616: "신관의 공식 이름 없음"}
# 공식 페이지가 시설 이름만 쓰고 브랜드는 같은 페이지에 적혀 있어 브랜드 + 시설 이름으로 이은 것
COMPOSED = {1602: "Hill Condominium", 1603: "Valley Condominium"}
DETAILS = {("ctm6d0240cd", "desc"), ("ctm8beb23f0", "desc"), ("ywx7", "desc"),
           ("na4", "src"), ("ywx7", "src"), ("ywx9", "src"), ("gjx20", "src"), ("jdx72", "src")}
# 확인하지 못한 사실이 있어 이 레포가 확인한 사실만으로 다시 쓴 상세 글(나머지 3개는 사실이 모두 확인돼 그대로 둔다)
REWRITTEN = {("ctm8beb23f0", "desc"), ("ywx7", "desc"), ("ywx7", "src"), ("gjx20", "src"), ("jdx72", "src")}
PLACE_FIELDS = {"desc": ("descKo", "descEn"), "src": ("sourceKo", "sourceEn")}
# 근거로 쓰지 않는 곳(사용자 결정 2026-12-09): Overture, OpenStreetMap, 지도, 숙박 예약, 블로그, 위키
NOT_SOURCES = re.compile(r"overturemaps|openstreetmap|osm\.org|map\.naver|map\.kakao|kakaomap|maps\.google|"
                         r"google\.[a-z.]+/maps|booking|expedia|hotels\.com|agoda|trip\.com|hotelscombined|"
                         r"yanolja|goodchoice|blog|tistory|wikipedia|namu\.wiki", re.I)
# 바꾼 글 12개(영어 이름 2: 1601·1608 의 Android 값, 상세 글 10: REWRITTEN 의 ko·en Android 글)의 해시 → 낱말 수
# (파일에서 견줄 줄 길이)
DROPPED = {
    "12c29c7db4eea47a3b4d9787a79edc03ca112361501481a43bb8039c0a0337ab": 3,
    "1c8b6a6549e1ef55cc60a0d103bc40ebd8c0ead29b8028e5c972557645edec8e": 8,
    "255f8300184eafb6824fd91809b3d25f8c335f0fb075671a78b92dbfca6392c5": 11,
    "27c74e76a55bb43870e14cfaa1f38f168ecfc3e6a4bffc29dc1de551f22349c8": 4,
    "30bd32828247e514466da11bc399d5a259e14db7ef8fd432fb3f07b8c022a39e": 8,
    "35c7624a71df6198ea5327a797fe2589b19459831dde173a9e795093883a0d6c": 8,
    "3beff528f723b7fb5ba64134d25ef635d0285620ab86bd84e50c70397a11b96d": 13,
    "3d45da8f75d28d211ab7ccd945dde4a6384ba35faad8d9a2d9cb214e18cfce13": 15,
    "483500855eb4c2066dbbe08850978294011d8f43aa214ef668936b077c382c13": 14,
    "9ed295d9176cf742c5e06858ba8ef2b08d4b6b607def3dde56e55c7c6192b786": 11,
    "b52ccdaeecb86e37e4d8318cc2b62064e2ab60af4bef1c0f34ad4477603b90ce": 15,
    "db2fc3ab0ef613760ae615e9ffd872f50606a48c21fb077cfc0b7d7cff3e29e4": 17,
}
# 그 글들의 첫 낱말 해시(파일에서 이 낱말로 시작하는 줄만 견준다)
DROPPED_FIRST = frozenset({
    "09fc67a8bd000f787b8ce326e50646efe5ad3117034bfe230d91e26d0bba7661",
    "0b0713c6941f8bd40b1268d701c3480e3e3d2e4fe818672add165b6d26712a6a",
    "106b086224a4d945eae25f7be3805a931a873270326dd868b0e41f71ee9fff72",
    "138488c145aed0bf7059a70aeb054861cbaf8fce5d7b1efc1019f77e7bc79a4b",
    "1848ad268b24913e0f28b2daa97be7633cb7601ab458ebb965c68d283e59fcd5",
    "61cf5cae22682ec73b9fd931f9747ce4988fcd73c1aaf73558af5869bee3c921",
    "806653a37253d4b3db9708067e95d8e0affff438b464c37d3bbb9c92e050ce80",
    "87480c5a4819536e47c0b0f7156db26c575c1e2ec6f47177ee59f175877bb459",
    "90067953113dee6a5e74f6cb131eb8481596b274eb65b4820592c0b8a3243f47",
    "c0eb66ae9cb5276bfd4716495127bc9c18192f79c0c9a488c985a9175aae423f",
    "cd60e22b053a532aebf85489bbf6f0882669276919e4cf24847b64253ac16fef",
    "ea325d761f98c6b73320e442b67f2a3574d9924716d788ddc0dbbdcaca853fe7",
})
WORD = re.compile(r"[0-9a-z가-힣]+")


def words(text):
    return WORD.findall(unicodedata.normalize("NFC", text).lower())


def digest(text):
    return hashlib.sha256(" ".join(words(text)).encode("utf-8")).hexdigest()


def dropped_text_in(text, digests=DROPPED, first=DROPPED_FIRST):
    """text 에 든 바꾼 글의 해시 집합(글은 돌려주지 않는다). digests: {해시: 낱말 수}, first: 첫 낱말 해시(None 이면 모든
    자리를 본다). \\uXXXX 로 적은 JSON 도 풀어서 본다."""
    plain = unescape_json(text)
    toks = words(text if plain == text else text + "\n" + plain)
    lengths = sorted(set(digests.values()))
    seen = {}
    found = set()
    for i in range(len(toks)):
        if first is not None:
            t = toks[i]
            if t not in seen:
                seen[t] = hashlib.sha256(t.encode("utf-8")).hexdigest() in first
            if not seen[t]:
                continue
        for n in lengths:
            if i + n > len(toks):
                break
            h = hashlib.sha256(" ".join(toks[i:i + n]).encode("utf-8")).hexdigest()
            if h in digests:
                found.add(h)
    return found


def read_text(*parts):
    with open(os.path.join(pm.ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


class OfficialRecheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixes = {f["fixId"]: f for f in pm.read_fixes()}
        cls.details = pm.read_details()
        cls.places = {p["id"]: p for p in common.load_places()}

    def test_rechecked_rows_cite_official_sources(self):
        """18행: source 끝이 'user 2026-12-09', evidence 는 한 줄 요약과 공식 출처 URL 뿐이고 Overture·지도·숙박
        예약·블로그·위키 URL 이 없다. 공식 영어 이름이 없어 옮긴 이름과 브랜드를 이은 이름은 evidence 가 그렇다고 적는다.
        그 밖의 행에는 그 source 끝이 없다."""
        tagged = {n for n, f in self.fixes.items() if f["source"].endswith(SOURCE_END)}
        self.assertEqual(tagged, set(RECHECKED))
        for n, (pid, field, row) in RECHECKED.items():
            f = self.fixes[n]
            self.assertEqual((f["id"], f["field"], f["status"]), (pid, field, "accepted"), n)
            self.assertEqual(f["source"], f"android {ANDROID_REF} text-fixes#{row}{SOURCE_END}", n)
            ev = f["evidence"]
            self.assertNotIn("\n", ev)
            self.assertLess(len(ev), 400, n)
            urls = re.findall(r"https?://\S+", ev)
            self.assertTrue(urls, n)
            for u in urls:
                self.assertIsNone(NOT_SOURCES.search(u), (n, u))
            self.assertNotIn("Overture", ev, n)
            self.assertEqual(ev.split(" · ")[-1], urls[-1], n)
            if n in RENDERED:
                self.assertTrue(ev.startswith(RENDERED[n]), n)
                self.assertIn("이 레포가", ev, n)
            if n in COMPOSED:
                self.assertIn(f"시설 이름 {COMPOSED[n]} 앞에 같은 페이지에 적힌 브랜드 High1 Resort 를 붙임", ev, n)
                self.assertEqual(f["set"]["en"], f"High1 Resort {COMPOSED[n]}", n)

    def test_values_are_the_rechecked_ones(self):
        """set 이 VALUES 이고 지금 장소 값(places.json)이다. Android 값에서 바뀐 것은 영어 이름 2곳뿐이다."""
        for n, want in VALUES.items():
            f = self.fixes[n]
            self.assertEqual(f["set"], want, n)
            p = self.places[f["id"]]
            for k, v in want.items():
                self.assertEqual(p[{"locKo": "region", "en": "nameEn"}.get(k, k)], v, (n, k))
        changed = {n for n in RECHECKED if "set" in android.OFFICIAL_TEXT[RECHECKED[n][:2]]}
        self.assertEqual(changed, OFFICIAL_CHANGED)

    def test_english_names_tell_places_apart(self):
        """다시 확인한 영어 이름은 전국 목록에서 그 장소를 가린다: 다른 active 장소의 영어 이름과 겹치지 않는다."""
        names = {}
        for p in self.places.values():
            if p["status"] == "active" and p.get("nameEn"):
                names.setdefault(p["nameEn"].casefold(), set()).add(p["id"])
        for n, (pid, field, _) in RECHECKED.items():
            if field == "name":
                self.assertEqual(names[VALUES[n]["en"].casefold()], {pid}, n)

    def test_tool_tables_match_places(self):
        """흡수 도구 표 = places/: OFFICIAL_TEXT 의 evidence·set 이 그 고침 행과, OFFICIAL_DETAILS 의 다시 쓴 글이
        details.jsonl·places.json 과 같다(8단계 재현이 이 표로 지금 places/ 를 다시 만든다). 상세 글의 근거 URL 은
        docs/pipeline.md 에 있고 근거로 쓰지 않는 곳이 아니다."""
        self.assertEqual(set(android.OFFICIAL_TEXT), {v[:2] for v in RECHECKED.values()})
        by_key = {v[:2]: n for n, v in RECHECKED.items()}
        for key, rc in android.OFFICIAL_TEXT.items():
            f = self.fixes[by_key[key]]
            self.assertEqual(f["evidence"], rc["evidence"], key)
            if "set" in rc:
                self.assertEqual({k: f["set"][k] for k in rc["set"]}, rc["set"], key)
        self.assertEqual(set(android.OFFICIAL_DETAILS), DETAILS)
        self.assertEqual({k for k, rc in android.OFFICIAL_DETAILS.items() if "set" in rc}, REWRITTEN)
        docs = read_text("docs", "pipeline.md")
        for (pid, field), rc in android.OFFICIAL_DETAILS.items():
            d = self.details[pid][field]
            self.assertTrue(d.get("ko") and d.get("en"), (pid, field))
            if "set" in rc:
                self.assertEqual(d, rc["set"], (pid, field))
            ko, en = PLACE_FIELDS[field]
            self.assertEqual((self.places[pid][ko], self.places[pid][en]), (d["ko"], d["en"]), (pid, field))
            self.assertTrue(rc["sources"])
            for u in rc["sources"]:
                self.assertTrue(urlsplit(u).netloc, u)
                self.assertIsNone(NOT_SOURCES.search(u), u)
                self.assertIn(u, docs, (pid, field))

    def test_dropped_text_is_nowhere(self):
        """바꾼 글 12개가 추적 파일 어디에도 없다. 검출기는 대소문자·따옴표·줄바꿈·JSON \\uXXXX 와 상관없이 잡는다."""
        self.assertEqual(len(DROPPED), 12)
        self.assertEqual(len(set(DROPPED.values())) > 1, True)
        fake = {digest("Imaginary Hill Hotel & Resort"): 4, digest("가상 언덕 호텔 설명이다."): 4}
        for text in ('{"en": "Imaginary Hill Hotel & Resort"}', 'a,"imaginary hill\nHOTEL & resort",b',
                     '"Imaginary Hill Hotel \\u0026 Resort"', json.dumps({"ko": "가상 언덕 호텔 설명이다."}),
                     json.dumps(["가상 언덕", "호텔 설명이다"])):
            self.assertEqual(len(dropped_text_in(text, fake, None)), 1, text)
        firsts = {hashlib.sha256(w.encode("utf-8")).hexdigest() for w in ("imaginary", "가상")}
        self.assertEqual(len(dropped_text_in('x "Imaginary Hill Hotel & Resort" y', fake, firsts)), 1)
        self.assertEqual(dropped_text_in('x "Imaginary Hill Hotel & Resort" y', fake, set()), set())
        self.assertNotIn("가상", json.dumps({"ko": "가상 언덕 호텔 설명이다."}))
        self.assertEqual(dropped_text_in("Imaginary Hill Resort", fake, None), set())
        found = {}
        for rel in tracked_files(self):
            try:
                text = read_text(*rel.split("/"))
            except UnicodeDecodeError:
                continue
            for h in dropped_text_in(text):
                found.setdefault(h, set()).add(rel)
        self.assertEqual(found, {})

    def test_tool_needs_the_table_for_overture_text_fixes(self):
        """plan: Overture 를 근거로 쓴 글자 고침은 표(OFFICIAL_TEXT)에 없으면 흡수하지 않고, 표에 있으면 표의 근거와
        source 끝 'user 2026-12-09' 를 쓴다(값은 표에 set 이 있으면 그 값, 없으면 확인한 Android 값). 상세 글은
        OFFICIAL_DETAILS 에 set 이 있으면 그 글, 없으면 확인한 Android 글을 쓴다."""
        inp = copy.deepcopy(place_build.load_inputs())
        for f in inp["fixes"]:                  # 흡수 전처럼 보이게(한 번만 흡수 검사를 비킨다)
            f["source"] = f["source"].replace("android ", "android-test ")
        by = {r["id"]: r for r in place_build.build(inp)}
        plain = {"file": "planner/places.json", "match": {"id": "gjx5"}, "was": {"en": by["gjx5"]["en"]},
                 "set": {"en": "Imaginary Name"}, "why": "가상 근거"}
        self.assertEqual(android.plan(copy.deepcopy(inp), [], [plain], "0000000", "1999-01-02")["fixes"][-1]["set"],
                         {"en": "Imaginary Name"})
        with self.assertRaises(ValueError):
            android.plan(copy.deepcopy(inp), [], [dict(plain, why="가상 근거 Overture 장소")], "0000000", "1999-01-02")

        def name(pid):
            return {"file": "planner/places.json", "match": {"id": pid}, "was": {"en": by[pid]["en"]},
                    "set": {"en": "Imaginary Android Name"}, "why": "가상 근거 Overture 장소"}

        def detail(pid, field):
            old = inp["details"][pid][field]
            return {"file": "planner/place-details.json", "path": [pid, field],
                    "set": {"ko": "가상 글", "en": "Imaginary text"}, "was": {"ko": old["ko"], "en": old["en"]}}
        out = android.plan(copy.deepcopy(inp), [], [name("rs186"), name("rs46"), detail("ywx7", "desc"),
                                                    detail("na4", "src")], "0000000", "1999-01-02")
        rows = {f["id"]: f for f in out["fixes"][-2:]}
        for pid, i, want in (("rs186", 1, {"en": "Windy Hill Resort"}), ("rs46", 2, {"en": "Imaginary Android Name"})):
            f = rows[pid]
            self.assertEqual((f["set"], f["source"], f["evidence"]),
                             (want, f"android 0000000 text-fixes#{i}{SOURCE_END}",
                              android.OFFICIAL_TEXT[(pid, "name")]["evidence"]), pid)
        self.assertEqual(out["details"]["ywx7"]["desc"], android.OFFICIAL_DETAILS[("ywx7", "desc")]["set"])
        self.assertEqual(out["details"]["na4"]["src"], {"ko": "가상 글", "en": "Imaginary text"})
        self.assertEqual(out["official"], [("detail", "na4", "src"), ("detail", "ywx7", "desc"),
                                           ("text", "rs186", "name"), ("text", "rs46", "name")])

    def test_tool_refuses_overture_only_text_in_place_values(self):
        """main 의 쓰기 전 검사: 새 고침 행 set 이나 바뀐 상세 글에 Overture 고침만이 넣은 글이 있으면 그 자리를 짚는다.
        공식 출처로 다시 확인한 행(source 끝 'user 2026-12-09')·상세 글(OFFICIAL_DETAILS)과 바뀌지 않은 상세 글은
        짚지 않는다."""
        inp = {"fixes": [{"fixId": 1, "set": {"en": "Imaginary Overture Name"}, "source": "web x"}],
               "details": {"p1": {"desc": {"ko": "가상 Overture 글"}}, "p2": {"desc": {"ko": "옛 글"}},
                           "na4": {"src": {"ko": "옛 글"}}}}
        out = {"fixes": inp["fixes"] + [
            {"fixId": 2, "set": {"en": "Imaginary Overture Name"}, "source": "android 0000000 text-fixes#1"},
            {"fixId": 3, "set": {"en": "Imaginary Overture Name"}, "source": f"android 0000000 text-fixes#2{SOURCE_END}"},
            {"fixId": 4, "set": {"en": "Other"}, "source": "android 0000000 text-fixes#3"}],
            "details": {"p1": {"desc": {"ko": "가상 Overture 글"}}, "p2": {"desc": {"ko": "새 가상 Overture 글 붙임"}},
                        "na4": {"src": {"ko": "가상 Overture 글"}}}}
        new = {"Imaginary Overture Name", "가상 Overture 글"}
        self.assertEqual(android.overture_text_values(out, inp, new),
                         [("places/fixes.csv", "fixId 2"), ("places/details.jsonl", "p2/desc")])

    def test_manifest_counts_no_text_fixes(self):
        """manifest externalSources.overture 는 좌표 고침만 센다(글자 고침 textFixes 없음). source 에 overture 가 든
        행은 좌표 고침뿐이다."""
        with open(os.path.join(pm.DERIVED, "places.manifest.json"), encoding="utf-8") as fh:
            over = json.load(fh)["externalSources"]["overture"]
        self.assertNotIn("textFixes", over)
        self.assertEqual(sorted({f["field"] for f in self.fixes.values() if "overture" in f["source"]}), ["coord"])

    def test_notice_history_covers_the_dropped_text_in_earlier_commits(self):
        """바꾼 글 12개는 지금 추적 파일에는 없지만 이전 커밋(develop 에서는 RECHECK_DEVELOP 까지)에 남아 있다. NOTICE
        (영어·한국어)·README 의 이력이 그 수와 커밋, 그 글이 있던 자리(places/fixes.csv·places/details.jsonl·
        data/derived/)를 적는다. 그 커밋이 이 클론에 있으면 12개가 모두 그 커밋에 있고 그 자리에만 있는지(파일별 수는
        docs/pipeline.md '공식 출처 재확인' 의 이력 줄과 같다)도 본다 — CI 의 얕은 체크아웃에 그 커밋이 없으면 그
        부분만 건너뛴다."""
        self.assertEqual(len(DROPPED), RECHECK_DROPPED)
        notice = read_text("NOTICE")
        en, ko = (" ".join(part.split()) for part in notice.split("한국어 요약"))
        en_hist, ko_hist = en.split("History:")[1], ko.split("이력:")[1]
        places = ("places/fixes.csv", "places/details.jsonl", "data/derived/")
        for hist, says in ((en_hist, f"held {RECHECK_DROPPED} text values"),
                           (ko_hist, f"글 값 {RECHECK_DROPPED}개")):
            self.assertIn(says, hist)
            self.assertIn(f"commit {RECHECK_DEVELOP}" if hist is en_hist else f"커밋 {RECHECK_DEVELOP}", hist)
            for p in places:
                self.assertIn(p, hist)
        readme = " ".join(read_text("README.md").split())
        self.assertIn(f"develop 에서는 커밋 `{RECHECK_DEVELOP}` 까지", readme)
        # docs/pipeline.md 이력 줄의 파일별 수(빈칸·줄바꿈은 빼고 견준다)
        counts = {"places/fixes.csv": 2, "places/details.jsonl": 10, "data/derived/places.json": 12,
                  "data/derived/web/planner/place-details.json": 10, "data/derived/web/planner/places.json": 2,
                  "data/derived/analytics/tour-places.csv": 7}
        doc = "".join(read_text("docs", "pipeline.md").split())
        self.assertIn("`places/fixes.csv`(2)·`places/details.jsonl`(10),산출물`data/derived/places.json`(12)·"
                      "`web/planner/place-details.json`(10)·`web/planner/places.json`(2)·"
                      "`analytics/tour-places.csv`(7)", doc)
        have = subprocess.run(["git", "-C", pm.ROOT, "cat-file", "-e", f"{RECHECK_DEVELOP}^{{commit}}"],
                              capture_output=True).returncode == 0
        if not have:
            self.skipTest(f"{RECHECK_DEVELOP} 가 이 클론에 없다(CI 의 얕은 체크아웃)")
        found = {}
        for rel in git_files(pm.ROOT, RECHECK_DEVELOP):
            text = git_text(pm.ROOT, RECHECK_DEVELOP, rel)
            if text is None:
                continue
            hits = dropped_text_in(text)
            if hits:
                found[rel] = hits
        self.assertEqual(set().union(*found.values()), set(DROPPED))
        self.assertEqual({rel: len(h) for rel, h in found.items()}, counts)
        self.assertTrue(all(rel.startswith(places) for rel in found))

    @unittest.skipUnless(os.environ.get("YURAMIT_ANDROID_DIR"),
                         "YURAMIT_ANDROID_DIR(1a77e1f 가 든 yuramit-android 클론)가 없다 — CI 에는 없다")
    def test_overture_fix_text_left_is_only_the_officially_rechecked_text(self):
        """1a77e1f 에서 Overture 를 근거로 쓴 고침(uses_overture)이 새로 넣은 글 — set 값(was 와 다른 것)·경로·{키: 값}
        표의 새 키 중 1a77e1f 의 웹 공개 사본(assets/data)과 흡수 전 추적 파일(262ad91)에 없는 글 — 중 지금 추적
        파일에 있는 것은 공식 출처로 확인한 글 15개(영어 이름 9 · 다시 쓰지 않은 상세 글 3개의 ko·en)뿐이고, 장소
        값으로는 그 고침 행의 set·그 상세 글과 data/derived/ 산출물에만 있다.
        8단계가 정본에 넣었던 그런 글 27개(영어 이름 11 · 상세 글 16) 중 나머지 12개의 해시가 DROPPED 다."""
        clone = os.environ["YURAMIT_ANDROID_DIR"]
        _, coord, text = android.read_android(clone, ANDROID_REF)
        old = [git_text(clone, ANDROID_REF, rel) for rel in git_files(clone, ANDROID_REF, "assets/data")]
        old += [git_text(pm.ROOT, STEP8_INPUTS, rel) for rel in git_files(pm.ROOT, STEP8_INPUTS)]
        old = "\n".join(t for t in old if t is not None)
        new = set()
        for f in coord + text:
            if not android.uses_overture(f.get("why")):
                continue
            was = f.get("was") or {}
            cand = [p for p in f.get("path") or [] if isinstance(p, str)]
            for k, v in (f.get("set") or {}).items():
                if v != was.get(k):
                    cand.extend(android._strings(v))
                if not f.get("match") and not f.get("path"):
                    cand.append(k)
            new.update(s for s in cand if len(s) >= 2 and s not in old)
        # 8단계가 정본에 넣었던 글 27개: 영어 이름 고침 11행의 en 과 상세 글 8개의 ko·en(Android 값)
        put = {text[row - 1]["set"]["en"] for _, field, row in RECHECKED.values() if field == "name"}
        for f in text:
            if f["file"] == "planner/place-details.json" and tuple(f.get("path") or ()) in DETAILS:
                put.update((f["set"]["ko"], f["set"]["en"]))
        self.assertEqual(len(put), 27)
        self.assertLessEqual(put, new)
        kept = {VALUES[n]["en"] for n, v in RECHECKED.items() if v[1] == "name" and n not in OFFICIAL_CHANGED}
        kept_details = DETAILS - REWRITTEN
        kept |= {self.details[pid][field][k] for pid, field in kept_details for k in ("ko", "en")}
        self.assertEqual(len(kept), 15)
        self.assertLessEqual(kept, put)
        self.assertEqual({digest(s): len(words(s)) for s in put - kept}, DROPPED)
        self.assertEqual({hashlib.sha256(words(s)[0].encode("utf-8")).hexdigest() for s in put - kept},
                         DROPPED_FIRST)
        found, bad = set(), []
        for rel in tracked_files(self):
            try:
                body = read_text(*rel.split("/"))
            except UnicodeDecodeError:
                continue
            plain = unescape_json(body)
            hits = {s for s in new if s in body or s in plain}
            if not hits:
                continue
            found |= hits
            if rel.startswith("data/derived/"):
                continue
            if rel == "places/fixes.csv":
                for f in self.fixes.values():
                    if any(s in v for v in android._strings(f["set"]) for s in hits) and f["fixId"] not in RECHECKED:
                        bad.append((rel, f["fixId"]))
            elif rel == "places/details.jsonl":
                for pid, d in self.details.items():
                    for field, v in d.items():
                        if any(s in t for t in android._strings(v) for s in hits) and (pid, field) not in kept_details:
                            bad.append((rel, pid, field))
        self.assertEqual(bad, [])
        self.assertEqual(found, kept)


def git_files(repo, ref, *paths):
    out = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", ref, "--", *paths],
                         capture_output=True, text=True, check=True).stdout
    return out.splitlines()


def git_text(repo, ref, rel):
    raw = subprocess.run(["git", "-C", repo, "show", f"{ref}:{rel}"], capture_output=True).stdout
    if b"\0" in raw[:8000]:
        return None
    text = raw.decode("utf-8", "replace")
    if rel.endswith(".json"):
        try:
            text += "\n" + json.dumps(json.loads(text), ensure_ascii=False)
        except ValueError:
            pass
    return text


if __name__ == "__main__":
    unittest.main()
