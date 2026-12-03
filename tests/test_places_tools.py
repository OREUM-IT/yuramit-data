# -*- coding: utf-8 -*-
"""장소 도구(add·merge·fix·ledger·seed 보조 함수)와 웹과 같은 직렬화를 본다.

    python -m unittest tests.test_places_tools
"""
import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from pipeline import place_build, place_model as pm
from pipeline.place_tools import add, fix, ledger, merge, seed


def android_clear():
    """사용자 결정 2026-12-03 으로 공식 중일 이름을 비운 장소(place_tools.android.OFFICIAL_NAME_CLEAR)."""
    from pipeline.place_tools import android
    return sorted(android.OFFICIAL_NAME_CLEAR)


class SerializeTest(unittest.TestCase):
    def test_js_json_numbers(self):
        self.assertEqual(pm.js_json({"a": 36, "b": 35.8923, "c": None, "d": [1, "가"]}),
                         '{\n  "a": 36,\n  "b": 35.8923,\n  "c": null,\n  "d": [\n    1,\n'
                         '    "가"\n  ]\n}\n')
        self.assertEqual(pm.json_number(129.0), "129")
        with self.assertRaises(ValueError):
            pm.json_number(1e-7)
        # 정수값 float 는 JS JSON.stringify 처럼 정수로 쓴다(37.0 → 37)
        self.assertEqual(pm.js_json({"a": 37.0, "b": [2.0, 1.5]}),
                         '{\n  "a": 37,\n  "b": [\n    2,\n    1.5\n  ]\n}\n')
        self.assertEqual(pm.pretty_json({"a": 37.0}), '{\n  "a": 37\n}\n')
        with self.assertRaises(ValueError):
            pm.js_json({"a": 1e-7})

    def test_rewrite_csv_keeps_bom_and_line_endings(self):
        """도구가 다시 쓰는 표(lists·allow)는 같은 행이면 같은 바이트다(CRLF·BOM 그대로)."""
        names = [os.path.join(pm.LISTS, n) for n in sorted(os.listdir(pm.LISTS))]
        names += [os.path.join(pm.ALLOW, n) for n in sorted(os.listdir(pm.ALLOW))]
        self.assertIn(b"\r\n", pm.read_bytes(os.path.join(pm.LISTS, "notes.csv")))
        with tempfile.TemporaryDirectory() as d:
            for path in names:
                tmp = os.path.join(d, os.path.basename(path))
                shutil.copyfile(path, tmp)
                pm.rewrite_csv(tmp, pm.read_csv_rows(tmp))
                self.assertEqual(pm.read_bytes(tmp), pm.read_bytes(path), path)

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

    def test_official_zh_ja_name_fix(self):
        """공식 중일 이름도 고침으로 고친다(field=name 의 nameZh·nameJa, 시작값은 details.jsonl zh·ja).
        null 로 비우면 places.json·web names/{zh,ja}·place-details·analytics 中文 에서 빠지고, 다른 상세
        키와 순서는 그대로다. details.jsonl 은 시작값이라 그대로 둔다."""
        r = next(r for r in self.rows if r["status"] == "active" and r["nameZh"] and r["nameJa"]
                 and r["id"] not in android_clear())
        f = fix.make_fix(self.rows, self.inp["fixes"], r["id"], "name", {"nameZh": None},
                         "시험", "요약 · https://example.org", "accepted")
        self.assertEqual((f["was"], f["set"]), ({"nameZh": r["nameZh"]}, {"nameZh": None}))
        inp = copy.deepcopy(self.inp)
        inp["fixes"].append(f)
        files, rows, _ = place_build.produce_from(inp)
        got = next(x for x in rows if x["id"] == r["id"])
        self.assertEqual((got["nameZh"], got["nameJa"]), (None, r["nameJa"]))
        self.assertNotIn(r["id"], json.loads(files["web/names/zh.places.json"]))
        self.assertIn(r["id"], json.loads(files["web/names/ja.places.json"]))
        base = self.inp["details"][r["id"]]
        det = json.loads(files["web/planner/place-details.json"])[r["id"]]
        self.assertEqual(list(det), [k for k in base if k != "zh"])
        self.assertEqual(inp["details"][r["id"]], base)           # 시작값은 그대로
        v2 = next(p for p in json.loads(files["places.json"])["places"] if p["id"] == r["id"])
        self.assertEqual((v2["nameZh"], v2["nameJa"]), (None, r["nameJa"]))
        # 고친 이름이 없는 장소의 상세는 같은 객체 그대로(바이트가 바뀌지 않는다)
        eff = place_build.effective_details(rows, inp["details"])
        fixed = {x["id"] for x in inp["fixes"] if x["field"] == "name"
                 and set(x["set"]) & set(place_build.NAME_DETAIL_KEYS) and x["status"] in pm.APPLIED}
        self.assertEqual({k for k in eff if eff[k] is not inp["details"][k]}, fixed)
        self.assertEqual(fixed, {r["id"], *android_clear()})

    def test_removal_record(self):
        """빼기 기록 행: master.csv 를 removed 로 바꾼 장소에 'active → removed' 를 남긴다."""
        args = (self.rows, self.inp["fixes"])
        rec = fix.make_fix(*args, "nax40", "status", {"status": "removed"}, "s", "e", "history")
        self.assertEqual((rec["was"], rec["set"], rec["status"]),
                         ({"status": "active"}, {"status": "removed"}, "history"))
        with self.assertRaises(ValueError):        # 기록은 history 로만
            fix.make_fix(*args, "nax40", "status", {"status": "removed"}, "s", "e", "accepted")
        with self.assertRaises(ValueError):        # active 장소에는 기록하지 않는다(먼저 master 를 고친다)
            fix.make_fix(*args, "nax26", "status", {"status": "removed"}, "s", "e", "history")


class MergeToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = place_build.load_inputs()

    def assert_builds(self, inp, out):
        """합친 결과가 빌드·불변식을 통과한다. 투영 파일을 돌려준다."""
        new = merge.applied(inp, out)
        files, _, _ = place_build.produce_from(new)
        return files

    def test_merge_moves_values_and_rekeys(self):
        inp = copy.deepcopy(self.inp)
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
        # drop 의 상태 기록 행(active → merged, history)이 끝에 붙는다
        last = out["fixes"][-1]
        self.assertEqual((last["id"], last["field"], last["was"], last["set"], last["status"]),
                         ("gjx1", "status", {"status": "active"}, {"status": "merged"},
                          "history"))
        # 합친 결과도 빌드·불변식을 통과한다(값 옮기기가 맞다)
        files = self.assert_builds(inp, out)
        self.assertEqual(json.loads(files["web/planner/place-aliases.json"])["gjx1"], "gjx5")

    def test_accepted_fix_of_drop_survives_merge(self):
        """합치기 전에 받은 drop 의 accepted 고침이 있어도 합칠 수 있고, 합친 뒤 새 accepted 는 막힌다."""
        inp = copy.deepcopy(self.inp)
        cur = next(r for r in place_build.build(inp) if r["id"] == "gjx1")
        moved = {"lat": round(cur["lat"] + 0.0004, 6), "lng": cur["lng"]}
        f = fix.make_fix(place_build.build(inp), inp["fixes"], "gjx1", "coord", moved, "검토",
                         "요약 · https://example.org", "accepted")
        inp["fixes"].append(f)
        self.assertIsNone(place_build.validate(inp))
        out = merge.plan(inp, "gjx5", "gjx1", "시험", "test", "2026-12-02")
        self.assert_builds(inp, out)
        new = merge.applied(inp, out)
        rows = place_build.build(new)
        self.assertEqual(next(r for r in rows if r["id"] == "gjx1")["coordSource"], f["fixId"])
        with self.assertRaises(ValueError):        # 도구는 합친 id 에 새 accepted 를 넣지 않는다
            fix.make_fix(rows, new["fixes"], "gjx1", "coord", {"lat": 35.79, "lng": 129.33},
                         "s", "e", "accepted")
        late = dict(f, fixId=out["fixes"][-1]["fixId"] + 1, was=moved,
                    set={"lat": moved["lat"] + 0.0001, "lng": moved["lng"]})
        problem = place_build.validate(dict(new, fixes=new["fixes"] + [late]))
        self.assertIn("새 accepted 고침을 넣을 수 없다", problem or "")

    def test_merge_inside_duplicate_group_updates_allow_list(self):
        """같은 좌표 허용 묶음 안에서 합치면 drop 을 묶음에서 빼고, 혼자 남은 묶음은 지운다."""
        groups = {}
        for a in self.inp["allow"]["coord-duplicates"]:
            groups.setdefault(a["group"], []).append(a["id"])
        g, ids = next((g, v) for g, v in sorted(groups.items()) if len(v) == 2)
        # 2곳 묶음: 합치면 혼자 남은 묶음은 지운다
        inp = copy.deepcopy(self.inp)
        out = merge.plan(inp, ids[0], ids[1], "시험", "test", "2026-12-02")
        self.assertEqual([a["id"] for a in out["coordDuplicates"] if a["group"] == g], [])
        self.assert_builds(inp, out)
        # 3곳 묶음(8단계에서 실제 3곳 묶음은 모두 합쳐졌다): 같은 권역의 셋째 장소를 같은 점으로
        # 옮겨 묶음을 만든 뒤 합치면 drop 만 빠진다
        inp = copy.deepcopy(self.inp)
        rows = place_build.build(inp)
        by = {r["id"]: r for r in rows}
        grouped = {i for v in groups.values() for i in v}
        third = next(r for r in rows if r["status"] == "active" and r["id"] not in grouped
                     and r["macro"] == by[ids[0]]["macro"] and r["locKo"] == r["pickCity"])
        spot = {"lat": by[ids[0]]["lat"], "lng": by[ids[0]]["lng"]}
        inp["fixes"].append(fix.make_fix(rows, inp["fixes"], third["id"], "coord", spot, "시험",
                                         "시험 · https://example.org", "accepted"))
        inp["allow"]["coord-duplicates"].append({"group": g, "id": third["id"], "reason": "시험"})
        self.assertIsNone(place_build.validate(inp))
        out = merge.plan(inp, ids[0], ids[1], "시험", "test", "2026-12-02")
        left = [a["id"] for a in out["coordDuplicates"] if a["group"] == g]
        self.assertEqual(left, [ids[0], third["id"]])
        self.assert_builds(inp, out)

    def test_nothing_is_written_when_result_fails(self):
        """합친 결과가 불변식을 통과하지 못하면 plan 은 멈추고 main 은 places/ 에 쓰지 않는다."""
        with mock.patch.object(place_build, "check", return_value=["가짜 실패"]):
            with self.assertRaises(ValueError) as cm:
                merge.plan(copy.deepcopy(self.inp), "gjx5", "gjx1", "시험", "test", "d")
            self.assertIn("가짜 실패", str(cm.exception))
            writers = ("write_master", "write_csv", "write_fixes", "write_details",
                       "rewrite_csv", "atomic_write")
            with mock.patch.multiple(pm, **{w: mock.DEFAULT for w in writers}) as mocks:
                with self.assertRaises(SystemExit):
                    merge.main(["--keep", "gjx5", "--drop", "gjx1", "--reason", "시험"])
            self.assertEqual([w for w, m in mocks.items() if m.called], [])

    def test_rekeyed_list_rewrites_only_changed_rows(self):
        """lists/notes.csv(CRLF) 의 id 를 다시 매겨도 바뀐 행만 바뀐다."""
        notes = self.inp["lists"]["notes"]
        st = {r["id"]: r for r in self.inp["master"]}
        drop = next(r["id"] for r in notes if st.get(r["id"], {}).get("status") == "active")
        city = st[drop]["locKo"]
        keep = next(r["id"] for r in self.inp["master"] if r["status"] == "active"
                    and r["locKo"] == city and r["id"] != drop
                    and r["id"] not in {n["id"] for n in notes})
        out = merge.plan(copy.deepcopy(self.inp), keep, drop, "시험", "test", "2026-12-02")
        with tempfile.TemporaryDirectory() as d:
            tmp = os.path.join(d, "notes.csv")
            shutil.copyfile(os.path.join(pm.LISTS, "notes.csv"), tmp)
            pm.rewrite_csv(tmp, out["lists"]["notes"])
            old = pm.read_bytes(os.path.join(pm.LISTS, "notes.csv")).split(b"\r\n")
            new = pm.read_bytes(tmp).split(b"\r\n")
        self.assertEqual(len(old), len(new))
        changed = [k for k, (a, b) in enumerate(zip(old, new)) if a != b]
        self.assertEqual(len(changed), sum(1 for r in notes if r["id"] == drop))

    def test_merge_does_not_carry_a_cleared_official_name(self):
        """고침으로 비운 drop 의 공식 중일 이름(details.jsonl 에는 시작값이 남아 있다)은 keep 에 옮기지 않는다."""
        rows = {r["id"]: r for r in place_build.build(self.inp)}
        drop = next(i for i in android_clear() if rows[i]["status"] == "active")
        self.assertIsNone(rows[drop]["nameZh"])
        self.assertTrue(self.inp["details"][drop].get("zh"))     # 시작값
        keep = next(i for i, r in rows.items() if r["status"] == "active"
                    and r["macro"] == rows[drop]["macro"]
                    and not (self.inp["details"].get(i) or {}).get("zh")
                    and not (self.inp["details"].get(i) or {}).get("ja"))
        inp = copy.deepcopy(self.inp)
        out = merge.plan(inp, keep, drop, "시험", "test", "2026-12-02")
        self.assertNotIn("zh", out["details"][keep])
        self.assertNotIn("ja", out["details"][keep])
        files = self.assert_builds(inp, out)
        self.assertNotIn(keep, json.loads(files["web/names/zh.places.json"]))

    def test_merge_detail_fills_blanks_only(self):
        out = merge.merge_detail({"desc": {"ko": "k"}, "url": ""},
                                 {"desc": {"ko": "d", "en": "e"}, "url": "u", "ct": True})
        self.assertEqual(out, {"desc": {"ko": "k", "en": "e"}, "url": "u", "ct": True})

    def test_merge_refuses_non_active(self):
        with self.assertRaises(ValueError):
            merge.plan(copy.deepcopy(self.inp), "kdx26", "nax701", "r", "s", "d")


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
        self.assertEqual(self.judge(ko="x", placeId="nope1")[0], "오류")
        self.assertEqual(self.judge(region="서울", ko="사비나미술관"), ("기존(id)", "ctm01279793"))
        # 계산한 id 가 실제로 합친 id(8단계 Android 앱 병합 ctmc9abb537 → nax22)면 남긴 장소
        self.assertEqual(self.judge(region="대전", ko="효월드(뿌리공원)"), ("기존(별칭)", "nax22"))
        # 계산한 id 가 합친 id 면 남긴 장소(별칭), 같은 도시·이름의 뺀 장소면 묘비. 가짜 행으로 본다
        name = "판정 순서 시험 장소"
        cid = pm.manual_id("경주", name)
        keep = next(r for r in self.rows if r["id"] == "gjx1")
        rows = copy.deepcopy(self.rows)
        rows.append({**keep, "id": cid, "ko": name, "locKo": "경주", "status": "merged",
                     "aliasOf": "gjx1"})
        row = {"region": "경주", "ko": name, "lat": "35.0", "lng": "129.9", "nearOk": "1"}
        judge = lambda r, rows: add.judge([r], rows, self.inp["cities"])[0][1:3]
        self.assertEqual(judge(row, rows), ("기존(별칭)", "gjx1"))
        rows[-1].update(status="removed", aliasOf=None)
        self.assertEqual(judge(row, rows), ("뺀 장소(묘비)", cid))
        # placeId 핀은 계산한 id 보다 먼저다
        self.assertEqual(judge(dict(row, placeId="gjx5"), rows), ("기존(핀)", "gjx5"))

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
        """places/manual/ 의 수기 표(시작값 23개 + 그 뒤 place-add 로 넣은 표)를 다시 돌려도
        새 id 가 0개다(보물 표 7행은 placeId 로 고정)."""
        new = []
        for name in sorted(os.listdir(pm.MANUAL)):
            rows = pm.read_csv_rows(os.path.join(pm.MANUAL, name))
            for row, v, pid, note in add.judge(rows, self.rows, self.inp["cities"]):
                if v in ("신규", "확인 필요", "오류"):
                    new.append((name, v, pid, row.get("ko")))
        seed_tables = pm.read_json(pm.SEED)["counts"]["manualFiles"]
        self.assertGreaterEqual(len(os.listdir(pm.MANUAL)), seed_tables)
        self.assertEqual(new, [])


class SeedPinTest(unittest.TestCase):
    """시작값을 다시 떠도(place-seed) 수기 표의 placeId 핀이 사라지지 않는다."""

    def web_like(self, name):
        """places/manual/<name> 에서 placeId 열을 뺀 바이트(웹 표 꼴)."""
        import csv
        import io
        rows = list(csv.reader(io.StringIO(
            pm.read_bytes(os.path.join(pm.MANUAL, name)).decode("utf-8"), newline="")))
        k = rows[0].index("placeId")
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows([r[:k] + r[k + 1:] for r in rows])
        return buf.getvalue().encode("utf-8")

    def test_pins_are_carried_back(self):
        name = "treasure-places.csv"
        raw = self.web_like(name)
        self.assertNotIn(b"placeId", raw)
        self.assertEqual(seed.carry_pins(name, raw), pm.read_bytes(os.path.join(pm.MANUAL, name)))
        # 핀이 없는 표는 웹 바이트 그대로
        other = next(n for n in sorted(os.listdir(pm.MANUAL)) if n != name)
        b = pm.read_bytes(os.path.join(pm.MANUAL, other))
        self.assertEqual(seed.carry_pins(other, b), b)

    def test_lost_pin_stops(self):
        name = "treasure-places.csv"
        raw = self.web_like(name).decode("utf-8").splitlines(True)
        pinned = {r["ko"] for r in pm.read_csv_rows(os.path.join(pm.MANUAL, name)) if r["placeId"]}
        cut = "".join(l for l in raw if not any(f",{ko}," in l for ko in pinned)).encode("utf-8")
        with self.assertRaises(SystemExit):
            seed.carry_pins(name, cut)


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


class ReseedGuardTest(unittest.TestCase):
    """시작값 다시 뜨기(place-seed)는 places/ 가 시작값 뒤에 고쳐졌으면 --force 를 줘도 멈춘다."""

    def test_refuses_after_step8(self):
        """지금 입력은 시작값 뒤에 고쳐졌다(8단계 Android 흡수 등). 다시 뜨면 그것이 사라진다."""
        seed_sha = pm.read_json(pm.SEED)["inputsSha"]
        self.assertNotEqual(place_build.inputs_sha(pm.ROOT)[0], seed_sha)
        why = seed.refuse_reseed()
        self.assertIsNotNone(why)
        self.assertIn(seed_sha[:12], why)

    def test_allows_when_inputs_are_the_seed(self):
        seed_sha = pm.read_json(pm.SEED)["inputsSha"]
        with mock.patch.object(place_build, "inputs_sha", return_value=(seed_sha, [])):
            self.assertIsNone(seed.refuse_reseed())

    def test_allows_without_master(self):
        """사람이 places/master.csv 를 일부러 지웠으면 처음부터 뜨는 것이라 막지 않는다."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        os.makedirs(os.path.join(tmp, "places"))
        shutil.copy(pm.SEED, os.path.join(tmp, "places", "seed.json"))
        self.assertIsNone(seed.refuse_reseed(tmp))

    def test_main_stops_before_reading_web(self):
        """--force 를 줘도 웹 클론을 읽기 전에 멈춘다(아무것도 쓰지 않는다)."""
        with mock.patch.object(seed, "require_full_history") as web, \
                self.assertRaises(SystemExit) as stop:
            seed.main(["--web", "/nonexistent", "--ref", "HEAD", "--force"])
        web.assert_not_called()
        self.assertIn("시작값을 뜬 뒤 고쳐졌습니다", str(stop.exception.code))


if __name__ == "__main__":
    unittest.main()
