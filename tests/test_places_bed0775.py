# -*- coding: utf-8 -*-
"""data bed0775 좌표 고침 판정표(places/review/bed0775-13.csv)가 fixes.csv 와 맞는지 본다.

    python -m unittest tests.test_places_bed0775

data bed0775 는 배포된 data API(develop)의 좌표 13곳을 바꾼 커밋이다. 정본은 웹 좌표를 시작값으로 두고
bed0775 값은 pending 고침으로 남겼다(사용자 결정 2026-12-03: 웹 값을 유지하고 사람이 판정한다).
  - 판정표 행 = fixes.csv 의 source 'data bed0775' 고침. 상태·웹 값(was)·data 값(set)·거리가 같다
  - pending 행은 verdict 가 비어 있고, 산출물(places.json, API 가 읽는 파일)의 좌표는 웹 값이다
  - history 행은 웹 값과 data 값이 같다
"""
import os
import unittest

from pipeline import common, place_model as pm

SHEET = os.path.join(pm.REVIEW, "bed0775-13.csv")
SOURCE = "data bed0775"


def num(s):
    return float(s)


class Bed0775SheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheet = pm.read_csv_rows(SHEET)
        cls.fixes = {f["id"]: f for f in pm.read_fixes() if f["source"] == SOURCE}
        cls.places = {p["id"]: p for p in common.load_places(active_only=False)}

    def test_sheet_rows_are_the_bed0775_fixes(self):
        self.assertIn("verdict", self.sheet[0])
        ids = [r["id"] for r in self.sheet]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(sorted(ids), sorted(self.fixes))
        self.assertEqual(len(ids), 13)

    def test_values_and_status_match_fixes(self):
        for r in self.sheet:
            f = self.fixes[r["id"]]
            self.assertEqual(r["status"], f["status"], r["id"])
            self.assertEqual((num(r["webLat"]), num(r["webLng"])),
                             (f["was"]["lat"], f["was"]["lng"]), r["id"])
            self.assertEqual((num(r["dataLat"]), num(r["dataLng"])),
                             (f["set"]["lat"], f["set"]["lng"]), r["id"])
            self.assertEqual(int(r["distanceM"]),
                             round(pm.meters(f["was"]["lat"], f["was"]["lng"],
                                             f["set"]["lat"], f["set"]["lng"])), r["id"])

    def test_pending_rows_wait_for_a_person_and_serve_web_values(self):
        pending = [r for r in self.sheet if r["status"] == "pending"]
        self.assertTrue(pending)
        for r in pending:
            self.assertEqual(r["verdict"], "", f"{r['id']}: 판정하면 fixes.csv 상태도 함께 바꾼다")
            p = self.places[r["id"]]
            self.assertEqual(p["status"], "active", r["id"])
            self.assertEqual((p["lat"], p["lng"]), (num(r["webLat"]), num(r["webLng"])), r["id"])
            self.assertNotEqual(p["coordSource"], self.fixes[r["id"]]["fixId"], r["id"])

    def test_history_rows_had_no_change(self):
        for r in self.sheet:
            if r["status"] == "history":
                self.assertEqual((r["webLat"], r["webLng"]), (r["dataLat"], r["dataLng"]), r["id"])
                self.assertEqual(r["distanceM"], "0", r["id"])


if __name__ == "__main__":
    unittest.main()
