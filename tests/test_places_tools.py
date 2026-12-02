# -*- coding: utf-8 -*-
"""장소 도구(add·merge·fix·ledger·seed 보조 함수)와 웹과 같은 직렬화를 본다.

    python -m unittest tests.test_places_tools
"""
import copy
import json
import unittest

from pipeline import place_build, place_model as pm, project
from pipeline.place_tools import add, fix, ledger, merge, seed


class SerializeTest(unittest.TestCase):
    def test_js_json_numbers(self):
        self.assertEqual(pm.js_json({"a": 36, "b": 35.8923, "c": None, "d": [1, "가"]}),
                         '{\n  "a": 36,\n  "b": 35.8923,\n  "c": null,\n  "d": [\n    1,\n'
                         '    "가"\n  ]\n}\n')
        self.assertEqual(pm.json_number(129.0), "129")
        with self.assertRaises(ValueError):
            pm.json_number(1e-7)

    def test_pretty_json_inlines_short_primitive_arrays(self):
        out = pm.pretty_json({"key": "jeju", "cities": ["제주", "서귀포"], "o": {}})
        self.assertEqual(out, '{\n  "key": "jeju",\n  "cities": ["제주", "서귀포"],\n  "o": {}\n}\n')
        long = pm.pretty_json({"cities": ["가나다라마바사"] * 12})
        self.assertIn('"cities": [\n', long)

    def test_master_round_trip(self):
        rows = pm.read_master()
        a = rows[0]
        self.assertIsInstance(a["yt"], bool)
        self.assertIsInstance(a["order"], int)
        enc = {c: pm._enc(c, a[c]) for c in pm.MASTER_COLUMNS}
        self.assertEqual({c: pm._dec(c, enc[c]) for c in pm.MASTER_COLUMNS}, a)
        # 정수 위도(36)와 실수(36.0)는 웹 파일에서 다르게 적힌다 — 그대로 지킨다
        ints = [r for r in rows if isinstance(r["lat0"], int)]
        self.assertTrue(all(pm._enc("lat0", r["lat0"]).isdigit() for r in ints))

    def test_manual_id_matches_web_rule(self):
        # 웹 add-manual-places.mjs manualId: ctm + sha1("도시|이름") 앞 8자
        self.assertEqual(pm.manual_id("대전", "효월드(뿌리공원)"), "ctmc9abb537")
        self.assertNotEqual(pm.manual_id("대전", "효월드(뿌리공원)", 1), "ctmc9abb537")


class FixToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()
        cls.rows = place_build.build(cls.inp)

    def test_was_is_current_value(self):
        f = fix.make_fix(self.rows, self.inp["fixes"], "nax26", "coord",
                         {"lat": 37.2818, "lng": 127.0346}, "검토", "요약 · https://x")
        cur = next(r for r in self.rows if r["id"] == "nax26")
        self.assertEqual(f["was"], {"lat": cur["lat"], "lng": cur["lng"]})
        self.assertEqual(f["fixId"], max(x["fixId"] for x in self.inp["fixes"]) + 1)
        self.assertEqual(f["status"], "pending")
        # accepted 로 더하면 빌드가 그대로 적용한다(was 가 맞는다)
        inp = copy.deepcopy(self.inp)
        inp["fixes"].append(dict(f, status="accepted"))
        r = next(r for r in place_build.build(inp) if r["id"] == "nax26")
        self.assertEqual((r["lat"], r["lng"], r["coordSource"]), (37.2818, 127.0346, f["fixId"]))

    def test_rejections(self):
        args = (self.rows, self.inp["fixes"])
        with self.assertRaises(ValueError):
            fix.make_fix(*args, "nope1", "coord", {"lat": 1, "lng": 1}, "s", "e")
        with self.assertRaises(ValueError):
            fix.make_fix(*args, "nax26", "coord", {"ko": "x"}, "s", "e")
        with self.assertRaises(ValueError):
            fix.make_fix(*args, "nax26", "coord", {"lat": 1, "lng": 1}, "s", "")
        with self.assertRaises(ValueError):        # 합친 id 에 accepted 는 안 된다
            fix.make_fix(*args, "nax701", "coord", {"lat": 1, "lng": 1}, "s", "e", "accepted")
        with self.assertRaises(ValueError):        # 상태 고침은 되살리기만
            fix.make_fix(*args, "nax26", "status", {"status": "removed"}, "s", "e")
        revive = fix.make_fix(*args, "nax40", "status", {"status": "active"}, "s", "e",
                              "accepted")
        self.assertEqual(revive["was"], {"status": "removed"})


class MergeToolTest(unittest.TestCase):
    def test_merge_moves_values_and_rekeys(self):
        inp = place_build.load_inputs()
        # gjx1(불국사)과 gjx5(석굴암)는 실제로 다른 곳이지만 도구 동작만 본다
        out = merge.plan(inp, "gjx5", "gjx1", "시험", "test", "2026-12-02")
        st = {r["id"]: r["status"] for r in out["master"]}
        self.assertEqual(st["gjx1"], "merged")
        self.assertIn({"drop": "gjx1", "keep": "gjx5", "reason": "시험", "source": "test",
                       "decidedAt": "2026-12-02"}, out["aliases"])
        unesco = [r["placeIds"] for r in out["lists"]["unesco"] if "gjx5" in r["placeIds"]]
        self.assertTrue(unesco and all("gjx1" not in c.split() for c in unesco))
        theme = [t for t in out["lists"]["theme"] if t["id"] == "gjx1"]
        self.assertTrue(all(t["owner"] == "theme" for t in theme))
        # 합친 결과도 빌드·불변식을 통과한다(값 옮기기가 맞다)
        new = dict(inp, master=out["master"], aliases=out["aliases"], fixes=out["fixes"],
                   details=out["details"], lists=out["lists"],
                   theme=out["lists"]["theme"])
        rows = place_build.build(new)
        files = project.project(rows, new["details"], new["cities"], new["layout"], new["theme"])
        core = json.loads(files["web/planner/regions.core.json"])
        self.assertEqual(place_build.check(rows, new, core), [])
        self.assertEqual(json.loads(files["web/planner/place-aliases.json"])["gjx1"], "gjx5")

    def test_merge_detail_fills_blanks_only(self):
        out = merge.merge_detail({"desc": {"ko": "k"}, "url": ""},
                                 {"desc": {"ko": "d", "en": "e"}, "url": "u", "ct": True})
        self.assertEqual(out, {"desc": {"ko": "k", "en": "e"}, "url": "u", "ct": True})

    def test_merge_refuses_non_active(self):
        inp = place_build.load_inputs()
        with self.assertRaises(ValueError):
            merge.plan(inp, "kdx26", "nax701", "r", "s", "d")


class AddToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()
        cls.rows = place_build.build(cls.inp)

    def judge(self, **row):
        base = {"region": "경주", "ko": "", "lat": "35.8", "lng": "129.2", "nearOk": ""}
        base.update(row)
        return add.judge([base], self.rows, self.inp["cities"])[0][1:3]

    def test_order_of_rules(self):
        self.assertEqual(self.judge(ko="x", placeId="nax701"), ("기존(핀)", "kdx26"))
        self.assertEqual(self.judge(ko="x", placeId="nax40")[0], "오류")
        self.assertEqual(self.judge(region="대전", ko="효월드(뿌리공원)"), ("기존(id)", "ctmc9abb537"))
        drop = next(r for r in self.rows if r["status"] == "merged" and r["id"].startswith("ctm"))
        removed = next(r for r in self.rows if r["status"] == "removed"
                       and r["id"].startswith("ctm"))
        hit = [h for h in pm.read_csv_rows(f"{pm.MANUAL}/treasure-places.csv")
               if pm.manual_id(h["region"].strip(), h["ko"].strip()) == removed["id"]]
        if hit:
            self.assertEqual(self.judge(region=hit[0]["region"], ko=hit[0]["ko"])[0],
                             "뺀 장소(묘비)")
        self.assertIsNotNone(drop)

    def test_same_name_far_needs_review(self):
        p = next(r for r in self.rows if r["id"] == "gjx1")     # 불국사
        self.assertEqual(self.judge(ko=p["ko"], lat=str(p["lat"] + 0.001),
                                    lng=str(p["lng"]))[0], "기존(이름)")
        self.assertEqual(self.judge(ko=p["ko"], lat=str(p["lat"] + 0.05),
                                    lng=str(p["lng"]))[0], "확인 필요")

    def test_new_id_and_collision(self):
        name = "완전히 새로운 시험 장소"
        v, pid = self.judge(ko=name, lat="35.0", lng="129.9", nearOk="1")
        self.assertEqual((v, pid), ("신규", pm.manual_id("경주", name)))
        # 같은 id 의 뺀 장소가 '다른 장소'(도시·이름이 다름)면 |1 을 붙여 다시 계산한다
        rows = copy.deepcopy(self.rows)
        rows.append({**rows[0], "id": pid, "ko": "다른 곳", "locKo": "부산", "status": "removed"})
        csv_row = {"region": "경주", "ko": name, "lat": "35.0", "lng": "129.9", "nearOk": "1"}
        got = add.judge([csv_row], rows, self.inp["cities"])
        self.assertEqual(got[0][1:3], ("신규", pm.manual_id("경주", name, 1)))
        # 같은 도시·이름의 뺀 장소면 넣지 않고 되살리기를 제안한다
        rows[-1].update(ko=name, locKo="경주")
        self.assertEqual(add.judge([csv_row], rows, self.inp["cities"])[0][1], "뺀 장소(묘비)")
        # 표 안 중복은 한 번만 넣는다
        twice = add.judge([csv_row, dict(csv_row)], self.rows, self.inp["cities"])
        self.assertEqual([t[1] for t in twice], ["신규", "건너뜀"])

    def test_committed_manual_tables_add_nothing(self):
        """시작값의 수기 표 23개를 다시 돌려도 새 id 가 0개다(보물 표 7행은 placeId 로 고정)."""
        import os
        new = []
        for name in sorted(os.listdir(pm.MANUAL)):
            rows = pm.read_csv_rows(os.path.join(pm.MANUAL, name))
            for row, v, pid, note in add.judge(rows, self.rows, self.inp["cities"]):
                if v in ("신규", "확인 필요", "오류"):
                    new.append((name, v, pid, row.get("ko")))
        self.assertEqual(len(os.listdir(pm.MANUAL)), 23)
        self.assertEqual(new, [])


class LedgerToolTest(unittest.TestCase):
    def test_compare_with_web(self):
        rows = [{"id": "a", "status": "active", "aliasOf": "", "firstSeen": "d", "reason": ""}]
        self.assertEqual(ledger.compare_with_web(rows, rows), [])
        other = [dict(rows[0], status="removed")]
        self.assertTrue(ledger.compare_with_web(rows, other))
        self.assertTrue(ledger.compare_with_web(rows, None))

    def test_default_key_order(self):
        p = {k: 0 for k in seed.PLACE_KEYS}
        self.assertEqual(seed.default_keys(p), list(seed.PLACE_KEYS))
        q = dict(p, popRank=1)
        self.assertEqual(seed.macro_order_exceptions([q]), {})


if __name__ == "__main__":
    unittest.main()
