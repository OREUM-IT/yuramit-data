# -*- coding: utf-8 -*-
"""analytics tour-places.csv 의 English 열 규칙(사용자 결정 2026-12-03).

    python -m unittest tests.test_places_analytics

English = 공식 영어 이름(nameEnSource=official) 또는 사람이 고친 영어 이름(fixes.csv field=name 의 en,
seeded·accepted·history). 둘 다 아니면 한국어 이름. 1단계(analytics PR #31) 표와 같은 규칙이다.
앱이 만든 고침(source 가 'android …')은 사람이 고친 이름으로 세지 않아 nameEnSource=app 장소의 앱 이름은
나가지 않는다. nameEnSource 는 고침이 en 을 바꿔도 그대로라, official 장소의 en 을 Android 글자 고침이 바꾼
17곳은 앱이 고른 영어 이름이 English 에 나간다. 사용자 결정(2026-12-03)대로 웹과 같게 쓰며, 공식 중일 이름을 비운
7곳(rs525·rs186·rs46·rs138·rs508·rs215·rs548)은 그 이름이 상위 시설의 잘못된 공식 영어 이름을 대신한다.
그중 10곳의 이름은 2026-12-09 에 공식 출처로 다시 확인했다(docs/pipeline.md '공식 출처 재확인').
아래 시험이 그 17곳 목록을 고정한다.
"""
import copy
import csv
import io
import unittest

from pipeline import place_build, project


def tour(files):
    return {r["id"]: r for r in csv.DictReader(io.StringIO(
        files["analytics/tour-places.csv"].decode("utf-8-sig")))}


def name_fix(fix_id, pid, was_en, new_en, source, status="accepted"):
    return {"fixId": fix_id, "id": pid, "field": "name", "was": {"en": was_en},
            "set": {"en": new_en}, "source": source, "evidence": "예시 근거 · https://example.org",
            "precision": "", "status": status, "decidedBy": "", "decidedAt": "2026-12-03",
            "review": ""}


class HumanEnNamesTest(unittest.TestCase):
    def test_android_source_is_app_made(self):
        self.assertTrue(place_build.app_made({"source": "android 1234abc text-fixes#1"}))
        self.assertTrue(place_build.app_made(
            {"source": "android 1234abc coord-fixes#2 · overture 2026-09-23.1"}))
        self.assertFalse(place_build.app_made({"source": "web d69dab6"}))
        self.assertFalse(place_build.app_made({"source": "카카오맵 확인 · androidish"}))

    def test_which_fixes_count(self):
        fixes = [
            name_fix(1, "ro1", "A", "B", "web abc1234", status="history"),
            name_fix(2, "ro2", "A", "B", "android 1234abc text-fixes#1"),
            name_fix(3, "ro3", "A", "B", "카카오맵 확인", status="pending"),
            name_fix(4, "ro4", "A", "B", "카카오맵 확인", status="rejected"),
            name_fix(6, "ro5", "B", "C", "카카오맵 확인"),
            name_fix(5, "ro5", "A", "B", "web abc1234", status="seeded"),
            dict(name_fix(7, "ro6", "", "", "web abc1234"), was={"ko": "가"}, set={"ko": "나"}),
        ]
        # history·seeded·accepted 만, 앱 고침과 영어가 없는 이름 고침은 빼고, 같은 id 는 fixId 가 큰 것
        self.assertEqual(place_build.human_en_names(fixes), {"ro1": "B", "ro5": "C"})


class AnalyticsEnglishTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()
        cls.files, cls.rows, _ = place_build.produce_from(cls.inp)
        cls.tour = tour(cls.files)

    def test_rule_on_every_row(self):
        human = place_build.human_en_names(self.inp["fixes"])
        active = [r for r in self.rows if r["status"] == "active"]
        self.assertEqual(len(self.tour), len(active))
        for r in active:
            fixed = human.get(r["id"]) == r["en"]
            want = r["en"] if r["nameEnSource"] == "official" or fixed else r["ko"]
            self.assertEqual(self.tour[r["id"]]["English"], want, r["id"])

    def test_human_fixed_names_on_app_rows(self):
        """1단계 표에 있던 사람이 고친 영어 이름 두 곳(웹 고침 history 행)."""
        for pid, en in (("rs119", "High Castle Resort"),
                        ("rs284", "Juwangsan Oncheon Tourist Hotel")):
            row = next(r for r in self.rows if r["id"] == pid)
            self.assertEqual(row["nameEnSource"], "app", pid)
            self.assertTrue(row["nameEnFixed"], pid)
            self.assertEqual(self.tour[pid]["English"], en)

    def test_app_names_without_human_fix_stay_korean(self):
        human = place_build.human_en_names(self.inp["fixes"])
        app = [r for r in self.rows if r["status"] == "active" and r["nameEnSource"] == "app"
               and r["id"] not in human]
        self.assertTrue(app)
        for r in app:
            self.assertEqual(self.tour[r["id"]]["English"], r["ko"], r["id"])

    def test_android_names_on_official_rows_are_listed(self):
        """[사용자 결정 2026-12-03] nameEnSource 는 고침이 en 을 바꿔도 그대로다. official 장소의 en 을 Android 글자
        고침이 바꾼 곳은 앱이 고른 영어 이름이 웹과 같게 English 에 나간다. 문서(docs/contract.md nameEnSource 행
        등)가 적은 17곳이 그 전부다. 이 목록이 바뀌면(새 고침 등) 문서를 같이 고친다."""
        android_en = {f["id"]: f["set"]["en"] for f in self.inp["fixes"]
                      if f["field"] == "name" and "en" in (f["set"] or {})
                      and place_build.app_made(f) and f["status"] in ("seeded", "accepted")}
        shown = sorted(pid for pid, en in android_en.items()
                       if pid in self.tour and self.tour[pid]["English"] == en)
        self.assertEqual(shown, sorted(
            "ctt111 ctt234 ctt281 ctt283 rs2 rs3 rs11 rs46 rs99 rs138 rs186 rs215 rs432 rs503 rs508 "
            "rs525 rs548".split()))
        by = {r["id"]: r for r in self.rows}
        self.assertEqual({by[pid]["nameEnSource"] for pid in shown}, {"official"})
        self.assertEqual({by[pid]["nameEnSource"] for pid in set(android_en) - set(shown)}, {"app"})

    def _with_fix(self, source):
        target = next(r for r in self.rows if r["status"] == "active"
                      and r["nameEnSource"] == "app" and not r["nameEnFixed"])
        inp = copy.copy(self.inp)
        new_id = max(f["fixId"] for f in self.inp["fixes"]) + 1
        inp["fixes"] = self.inp["fixes"] + [
            name_fix(new_id, target["id"], target["en"], "Example Place", source)]
        rows = place_build.build(inp)
        files = project.project(rows, inp["details"], inp["cities"], inp["layout"], inp["theme"])
        return target, tour(files)[target["id"]]

    def test_new_human_fix_shows_english(self):
        target, got = self._with_fix("카카오맵 확인")
        self.assertEqual(got["English"], "Example Place")
        self.assertNotEqual(got["English"], target["ko"])

    def test_app_made_fix_stays_korean(self):
        """nameEnSource=app 장소에 앱(Android)이 고른 영어 이름은 사람이 고친 이름으로 세지 않아 English 에
        나가지 않는다(official 장소의 en 을 바꾼 앱 고침은 test_android_names_on_official_rows_are_listed)."""
        target, got = self._with_fix("android 1234abc text-fixes#1")
        self.assertEqual(got["English"], target["ko"])

    def test_web_projection_does_not_change(self):
        """English 규칙은 analytics 투영만 바꾼다. nameEnFixed 는 places.json 에 나가지 않는다."""
        self.assertNotIn("nameEnFixed", self.files["places.json"].decode("utf-8"))
        for rel in project.WEB_FILES:
            self.assertNotIn(b"nameEnFixed", self.files[rel], rel)


if __name__ == "__main__":
    unittest.main()
