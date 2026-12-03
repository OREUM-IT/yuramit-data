# -*- coding: utf-8 -*-
"""웹 고침과 1km 넘게 다른 Android 좌표의 판정표(places/review/coord-over-1km.csv)가 fixes.csv 와 맞는지 본다.

    python -m unittest tests.test_places_review

8단계에서 웹이 이미 고친 곳의 Android 고침도 받았고(사용자 결정), 두 값이 1km 넘게 떨어진 곳은 fixes.csv
`review=needed` 로 표시했다. 사람은 이 판정표를 보고 verdict 를 적는다.
  - 판정표 행 = review 가 needed·done 인 Android 좌표 고침. needed 인 고침이 빠지지 않는다
  - 웹 값(webFixId 의 set)·Android 값(androidFixId 의 set)·거리·정밀도·Overture 구분이 fixes.csv 와 같다
  - verdict 가 빈 행(아직 안 봄)의 고침은 review=needed 이고, 정본 좌표는 Android 값이다
"""
import csv
import os
import unittest

from pipeline import place_build, place_model as pm

SHEET = os.path.join(pm.REVIEW, "coord-over-1km.csv")


class CoordOver1kmSheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(SHEET, encoding="utf-8", newline="") as f:
            cls.sheet = list(csv.DictReader(f))
        cls.fixes = {f["fixId"]: f for f in pm.read_fixes()}
        cls.rows = {r["id"]: r for r in place_build.build(place_build.load_inputs())}

    def test_sheet_covers_every_needed_android_fix(self):
        self.assertIn("verdict", self.sheet[0])
        got = [int(r["androidFixId"]) for r in self.sheet]
        self.assertEqual(len(got), len(set(got)))
        needed = {i for i, f in self.fixes.items() if f["review"] == "needed"}
        self.assertLessEqual(needed, set(got))
        for i in got:
            self.assertIn(self.fixes[i]["review"], ("needed", "done"), i)
        self.assertEqual(len(got), 55)

    def test_values_match_fixes(self):
        for r in self.sheet:
            a, w = self.fixes[int(r["androidFixId"])], self.fixes[int(r["webFixId"])]
            self.assertEqual((a["id"], w["id"], a["field"], w["field"]),
                             (r["id"], r["id"], "coord", "coord"), r["id"])
            self.assertTrue(a["source"].startswith("android "), r["id"])
            self.assertEqual(w["source"], r["webSource"], r["id"])
            self.assertLess(w["fixId"], a["fixId"], r["id"])
            self.assertEqual(a["set"], {"lat": float(r["androidLat"]), "lng": float(r["androidLng"])})
            self.assertEqual(w["set"], {"lat": float(r["webLat"]), "lng": float(r["webLng"])})
            dist = pm.meters(w["set"]["lat"], w["set"]["lng"], a["set"]["lat"], a["set"]["lng"])
            self.assertGreater(dist, 1000, r["id"])
            self.assertEqual(int(r["distanceM"]), round(dist), r["id"])
            self.assertEqual(a["precision"] or "exact", r["precision"], r["id"])
            ov = ("point" if a["source"].endswith(" point") else
                  "대조" if " overture " in f" {a['source']}" else "")
            self.assertEqual(ov, r["overture"], r["id"])
            p = self.rows[r["id"]]
            self.assertEqual((p["ko"], p["locKo"], p["macro"]), (r["name"], r["region"], r["macro"]))

    def test_unjudged_rows_wait_for_a_person_and_serve_android_values(self):
        for r in self.sheet:
            if r["verdict"]:
                continue
            a = self.fixes[int(r["androidFixId"])]
            self.assertEqual(a["review"], "needed", r["id"])
            p = self.rows[r["id"]]
            self.assertEqual((p["status"], p["coordSource"]), ("active", a["fixId"]), r["id"])


if __name__ == "__main__":
    unittest.main()
