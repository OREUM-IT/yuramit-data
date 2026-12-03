# -*- coding: utf-8 -*-
"""[공식 중일 이름] 그 장소가 아닌 공식 중·일 이름이 정본과 산출물에 다시 들어오지 않는다.

    python -m unittest tests.test_places_official_names

웹 scripts/official-name-fixes.mjs(WRONG_OFFICIAL_NAMES)의 검사를 옮겼다(11단계). 원천(한국관광공사
다국어 항목)이 좌표로 가장 가까운 항목을 붙여, 근처 가게·안에 든 시설·두 곳을 묶은 항목의 이름이 공식
이름으로 들어온 곳이 있었다. 웹은 그 (id, 언어) 를 목록으로 두고 받은 이름표에 다시 들어오지 않는지
보았는데, 장소 정본 이관(6단계) 뒤로 공식 중일 이름은 이 레포가 내므로 검사도 여기로 옮긴다.
목록은 id 와 언어만 둔다(입력 파일이 아니라 시험 코드라 inputsSha 가 바뀌지 않는다). 그 장소의 중일
이름은 웹 번역 층(translations/place-names.{zh,ja}.json)이 갖는다.

  - places.json(원장 전 행)의 nameZh·nameJa 가 비어 있다
  - 웹 투영 names/{zh,ja}.places.json 에 그 id 가 없고, place-details.json 의 그 id 에 zh·ja 키가 없다
  - analytics tour-places.csv 의 中文·日本語 열이 비어 있다
  - 공식 중일 이름에는 한글이 섞이지 않는다(웹 isOfficialName 의 다른 규칙)
"""
import csv
import io
import json
import os
import re
import unittest

from pipeline import place_model as pm

# 웹 official-name-fixes.mjs WRONG_OFFICIAL_NAMES 의 (언어, id). ja 20 · zh 18
WRONG_OFFICIAL_NAMES = {
    "ja": ("ctt155 nax102 nax607 nax717 kdx66 bcx56 bcx61 ctu67 ro929 ctt200 kdx46 nax604 nax714 "
           "nax114 nax277 nax279 nax642 nax852 rs432 rs503").split(),
    "zh": ("ro14 kdx76 rs432 rs503 nax894 ctt155 nax717 kdx66 bcx61 ro879 ctu67 nax711 ro929 ctt200 "
           "nax604 nax277 nax279 nax852").split(),
}
FIELD = {"zh": "nameZh", "ja": "nameJa"}
COLUMN = {"zh": "中文", "ja": "日本語"}
HANGUL = re.compile(r"[ㄱ-ㆎ가-힣]")


def derived(*parts):
    return os.path.join(pm.DERIVED, *parts)


class WrongOfficialNamesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = {p["id"]: p for p in pm.read_json(derived("places.json"))["places"]}
        cls.names = {lang: pm.read_json(derived("web", "names", f"{lang}.places.json"))
                     for lang in FIELD}
        cls.details = pm.read_json(derived("web", "planner", "place-details.json"))
        with open(derived("analytics", "tour-places.csv"), encoding="utf-8-sig", newline="") as fh:
            cls.tour = {r["id"]: r for r in csv.DictReader(io.StringIO(fh.read()))}

    def test_list_size(self):
        self.assertEqual({lang: len(ids) for lang, ids in WRONG_OFFICIAL_NAMES.items()},
                         {"ja": 20, "zh": 18})
        for ids in WRONG_OFFICIAL_NAMES.values():
            self.assertEqual(len(ids), len(set(ids)))

    def test_not_in_canonical_rows(self):
        for lang, ids in WRONG_OFFICIAL_NAMES.items():
            for pid in ids:
                self.assertIn(pid, self.places, pid)            # 원장 id 다(지우지 않는다)
                self.assertIsNone(self.places[pid].get(FIELD[lang]), (lang, pid))

    def test_not_in_web_projection(self):
        for lang, ids in WRONG_OFFICIAL_NAMES.items():
            for pid in ids:
                self.assertFalse(pid in self.names[lang], (lang, pid, "names"))
                self.assertFalse(lang in self.details.get(pid, {}), (lang, pid, "place-details"))

    def test_not_in_analytics_projection(self):
        for lang, ids in WRONG_OFFICIAL_NAMES.items():
            for pid in ids:
                if pid in self.tour:                            # active 만 나간다
                    self.assertEqual(self.tour[pid][COLUMN[lang]], "", (lang, pid))

    def test_official_names_have_no_hangul(self):
        bad = [(p["id"], k) for p in self.places.values() for k in FIELD.values()
               if p.get(k) and (HANGUL.search(p[k]) or not p[k].strip())]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
