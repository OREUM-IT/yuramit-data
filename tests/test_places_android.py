# -*- coding: utf-8 -*-
"""8단계 Android 앱 고침 흡수(place_tools.android)와 그 결과가 사용자 결정대로인지 본다.

    python -m unittest tests.test_places_android

Android 레포(private)는 CI 에 없다. 그래서 흡수 결과(places/fixes.csv·review/*.csv·aliases.csv)의
성질과 판정 함수를 가짜 고침으로 본다.
  - 웹이 고친 좌표 위에 Android 가 다시 고친 곳은 Android 값이고, 1km 넘으면 review=needed
  - 근거는 한 줄 요약과 URL 만(Android 근거 원문 흔적이 없다)
  - 판정표가 Android 행을 모두 설명한다(빠진 행 없음, accepted 는 fixes.csv 행이 있다)
  - 앱 병합은 앱과 같은 keep 방향이고, 앱이 옮긴 값만 옮겼다
"""
import copy
import os
import re
import unittest

from pipeline import place_build, place_model as pm
from pipeline.place_tools import android

FIX_DECISIONS = {"accepted", "superseded", "rejected", "deferred"}
TEXT_DECISIONS = {"accepted", "merged", "details", "cities", "projection", "deferred-9",
                  "deferred-12", "rejected"}
# Android 근거 원문에만 나오는 꼴(Overture 장소명 인용·신뢰도·내부 도구 이름)
WHY_TRACES = re.compile(r"Overture '|conf 0\.|where\.py|ov\.py|\[자동 확인|\[검증 동의")


class AbsorbedResultTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()
        cls.rows = place_build.build(cls.inp)
        cls.by = {r["id"]: r for r in cls.rows}
        cls.android = [f for f in cls.inp["fixes"] if f["source"].startswith("android ")]
        cls.coord = pm.read_csv_rows(os.path.join(pm.REVIEW, "android-fixes.csv"))
        cls.text = pm.read_csv_rows(os.path.join(pm.REVIEW, "android-text-fixes.csv"))

    def test_status_split(self):
        st = {}
        for r in self.rows:
            st[r["status"]] = st.get(r["status"], 0) + 1
        self.assertEqual((len(self.rows), st["active"], st["merged"], st["removed"]),
                         (4987, 4827, 118, 42))

    def test_conflicts_use_android_value_and_far_ones_need_review(self):
        """[사용자 결정] 웹 고침 위의 Android 고침도 적용하고, 1km 넘으면 review=needed."""
        last_web = {}
        needed = 0
        for f in sorted(self.inp["fixes"], key=lambda f: f["fixId"]):
            if f["field"] != "coord" or f["status"] not in pm.APPLIED:
                continue
            if f["source"].startswith("web"):
                last_web[f["id"]] = f
            elif f["source"].startswith("android "):
                d = pm.meters(f["was"]["lat"], f["was"]["lng"], f["set"]["lat"], f["set"]["lng"])
                want = "needed" if f["id"] in last_web and d > android.REVIEW_M else ""
                self.assertEqual(f["review"], want, f["fixId"])
                needed += want == "needed"
                # 정본 좌표는 Android 값이다(뒤에 다른 좌표 고침이 없다)
                r = self.by[f["id"]]
                if r["coordSource"] == f["fixId"]:
                    self.assertEqual((r["lat"], r["lng"]), (f["set"]["lat"], f["set"]["lng"]))
        self.assertEqual(needed, 55)
        self.assertEqual({f["review"] for f in self.inp["fixes"]} - set(pm.FIX_REVIEWS), set())

    def test_evidence_is_summary_and_url_only(self):
        """[CLAUDE.md 1번] Android 근거 원문을 옮기지 않았다: 한 줄 요약 + URL."""
        for f in self.android:
            ev = f["evidence"]
            self.assertNotIn("\n", ev)
            self.assertIn("https://", ev, f["fixId"])
            self.assertLess(len(ev), 400, f["fixId"])
            self.assertIsNone(WHY_TRACES.search(ev), (f["fixId"], ev))
        texts = [a["reason"] for a in self.inp["aliases"]]
        texts += [r["note"] for r in self.coord + self.text]
        for name in ("coord-duplicates", "region-shapes", "pickcity"):
            texts += [a["reason"] for a in self.inp["allow"][name]]
        for t in texts:
            self.assertIsNone(WHY_TRACES.search(t), t)

    def test_coord_table_accounts_for_every_row(self):
        self.assertEqual([int(r["row"]) for r in self.coord], list(range(1, len(self.coord) + 1)))
        self.assertEqual({r["decision"] for r in self.coord} - FIX_DECISIONS, set())
        fixes = {f["fixId"]: f for f in self.inp["fixes"]}
        planner = {r["row"]: r for r in self.coord if r["file"] in android.PLANNER}
        for r in self.coord:
            if r["decision"] == "accepted":
                f = fixes[int(r["fixId"])]
                self.assertEqual((f["id"], f["field"], f["status"], f["review"]),
                                 (r["target"], "coord", "accepted", r["review"]))
                self.assertEqual(f["set"], {"lat": float(r["setLat"]), "lng": float(r["setLng"])})
            elif r["decision"] == "superseded":
                ref = re.search(r"#(\d+)", r["note"]).group(1)
                self.assertEqual(planner[ref]["target"], r["target"])
            elif r["decision"] == "deferred":
                self.assertEqual((r["setLat"], r["fixId"]), ("", ""))   # 값을 옮기지 않는다
            if r["decision"] != "accepted":
                self.assertTrue(r["note"], r["row"])

    def test_text_table_accounts_for_every_row(self):
        self.assertEqual([int(r["row"]) for r in self.text], list(range(1, len(self.text) + 1)))
        self.assertEqual({r["decision"] for r in self.text} - TEXT_DECISIONS, set())
        fixes = {f["fixId"]: f for f in self.inp["fixes"]}
        for r in self.text:
            if r["decision"] == "accepted":
                for n in r["fixId"].split():
                    self.assertEqual(fixes[int(n)]["id"], r["target"])
            self.assertIn(r["class"], ("정본", "웹 전용 층", "장소 아님"))

    def test_app_merges_keep_app_direction_and_values(self):
        mine = [a for a in self.inp["aliases"] if a["source"].startswith("android ")]
        self.assertEqual(len(mine), 28)
        for a in mine:
            self.assertEqual(self.by[a["drop"]]["status"], "merged")
            self.assertEqual(self.by[a["keep"]]["status"], "active")
        # 앱이 옮긴 값(설계 8단계): nax1411→ro546 bf·hrs, nax1413→ro889 bf, ro361→nax959 vz
        self.assertTrue(self.by["ro546"]["bf"] and self.by["ro889"]["bf"])
        self.assertEqual(self.by["ro546"]["hrs"], "상시 개방 · 무료")
        self.assertEqual(self.by["ro889"]["hrs"], "")       # 앱은 외앗날의 hrs 를 옮기지 않았다
        self.assertEqual(self.by["nax959"]["vz"], "창원시 관광지 (1986 지정)")
        for name, rows in self.inp["lists"].items():          # 공식 명단 id 는 keep 으로
            cells = " ".join((r.get("id") or "") + " " + (r.get("placeIds") or "") for r in rows)
            for a in mine:
                if name != "theme":
                    self.assertNotIn(a["drop"], cells.split(), name)


class JudgeTest(unittest.TestCase):
    """판정 함수를 가짜 고침으로 본다(Android 레포 없이)."""

    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()
        cls.rows = place_build.build(cls.inp)
        cls.by = {r["id"]: r for r in cls.rows}

    def fake(self, pid, was, new, file="planner/places.json"):
        return {"file": file, "match": {"id": pid}, "name": self.by[pid]["ko"], "was": was,
                "set": new, "why": "시험 [검증 동의]"}

    def test_coord_rules(self):
        r = self.by["gjx5"]
        cur = {"lat": r["lat"], "lng": r["lng"]}
        near = {"lat": r["lat"] + 0.001, "lng": r["lng"]}
        coord = [
            self.fake("gjx5", cur, near),                                   # was 일치
            self.fake("gjx5", cur, near, file="course/places.json"),        # 테마 사본
            self.fake("gjx5", {"lat": 1.0, "lng": 1.0}, near),              # 설명 못 하는 was
            self.fake("gjx5", cur, {"lat": 40.0, "lng": 127.0}),            # 한국 범위 밖
            {"file": "planner/tic.json", "match": {"name": "x"}, "name": "x",
             "was": {"lat": 1, "lng": 1}, "set": {"lat": 2, "lng": 2}, "why": ""},
        ]
        got = [d["decision"] for _, _, d in android.judge_coord(self.inp, self.by, coord)]
        self.assertEqual(got, ["accepted", "superseded", "rejected", "rejected", "deferred"])

    def test_was_rebased_only_when_a_web_fix_explains_it(self):
        """Android 스냅숏 뒤 웹이 고친 곳: 정본 값이 웹 고침 하나로 그 was 에서 바뀐 것이면 accepted."""
        inp = copy.deepcopy(self.inp)
        web = next(f for f in sorted(inp["fixes"], key=lambda f: -f["fixId"])
                   if f["field"] == "coord" and f["status"] == "seeded"
                   and self.by[f["id"]]["coordSource"] == f["fixId"])
        new = {"lat": web["set"]["lat"] + 0.001, "lng": web["set"]["lng"]}
        _, _, d = android.judge_coord(inp, self.by, [self.fake(web["id"], web["was"], new)])[0]
        self.assertEqual(d["decision"], "accepted")
        self.assertTrue(d["note"].startswith("was 다시 잡음"))
        self.assertEqual(d["canon"], web["set"])

    def test_far_conflict_needs_review(self):
        web = next(f for f in self.inp["fixes"] if f["field"] == "coord"
                   and f["status"] == "seeded" and self.by[f["id"]]["coordSource"] == f["fixId"])
        r = self.by[web["id"]]
        cur = {"lat": r["lat"], "lng": r["lng"]}
        for dlat, review in ((0.005, ""), (0.02, "needed")):       # 약 550m · 2.2km
            new = {"lat": r["lat"] + dlat, "lng": r["lng"]}
            _, _, d = android.judge_coord(self.inp, self.by, [self.fake(r["id"], cur, new)])[0]
            self.assertEqual((d["decision"], d["review"]), ("accepted", review))

    def test_region_polygon(self):
        jeju = next(r for r in self.rows if r["status"] == "active" and r["macro"] == "jeju")
        self.assertEqual(android.outside_other_region(self.inp["shapes"], jeju["lat"],
                                                      jeju["lng"], "capital"), "jeju")
        self.assertIsNone(android.outside_other_region(self.inp["shapes"], jeju["lat"],
                                                       jeju["lng"], "jeju"))

    def test_runs_once(self):
        with self.assertRaises(ValueError):
            android.plan(self.inp, [], [], "0000000", "2026-12-02")

    def test_check_label_never_returns_source_text(self):
        why = "긴 근거 글 Overture '어떤 장소'(conf 0.9) … [검증 동의]"
        self.assertEqual(android.check_label(why), "검증 동의")
        self.assertEqual(android.check_label("태그 없는 글"), "태그 없음")


if __name__ == "__main__":
    unittest.main()
