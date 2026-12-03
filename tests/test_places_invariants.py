# -*- coding: utf-8 -*-
"""장소 정본 불변식 검사 함수가 잘못된 데이터를 실제로 잡는지 본다(설계 '불변식' 절).

    python -m unittest tests.test_places_invariants

커밋된 정본이 통과하는지는 test_places_build 가 본다. 여기서는 작은 가짜 행으로
'통과해야 할 것은 통과하고, 깨진 것은 잡는다' 를 확인한다.
"""
import copy
import unittest

from pipeline import place_build, place_checks as chk


def row(pid, **kw):
    r = {"id": pid, "status": "active", "order": 0, "block": "added", "listNo": None,
         "n": None, "ko": pid, "en": pid, "nameEnSource": "official", "locKo": "경주",
         "regionEn": "Gyeongju", "catApp": "heal", "cat": "heal", "catFinal": "heal",
         "lat": 35.8, "lng": 129.2, "lat0": 35.8, "lng0": 129.2, "min": 60, "hrs": "",
         "open": None, "close": None, "yt": False, "youtubeId": "", "off": True,
         "k100": False, "un": False, "bf": False, "auto": False, "macro": "daegyeong",
         "pickCity": "경주", "vz": "", "signgu": "47130", "contentId": "", "popRank": None,
         "aliasOf": None, "aliasReason": "", "firstSeen": "2026-10-01", "removedReason": "",
         "removedAt": "", "removedIn": ""}
    r.update(kw)
    return r


CITIES = {"regions": [{"key": "daegyeong", "ko": "경북권", "en": "", "cities": ["경주"]},
                      {"key": "capital", "ko": "수도권", "en": "", "cities": ["서울"]}],
          "cities": {"경주": {"en": "Gyeongju"}, "서울": {"en": "Seoul"}}}


class StatusSplitTest(unittest.TestCase):
    """[상태 분할] [원장 불감소] [id 불변·발급]"""

    def test_split_and_duplicates(self):
        rows = [row("ctm00000001"), row("ctm00000002", status="merged")]
        self.assertEqual(chk.ledger_split(rows), [])
        self.assertTrue(chk.ledger_split(rows + [row("ctm00000001")]))
        self.assertTrue(chk.ledger_split([row("ctm00000003", status="deleted")]))

    def test_ledger_never_shrinks(self):
        self.assertEqual(chk.ledger_superset({"a", "b", "c"}, {"a", "b"}), [])
        self.assertEqual(chk.ledger_superset({"a"}, {"a", "b"}), ["b: 원장에서 빠졌다"])

    def test_id_shapes(self):
        ok = ["ro1", "nax1524", "na7a", "kdx10", "gzx8", "ctm0f3dbb84", "pop123", "odii9"]
        self.assertEqual(chk.id_shapes([row(i) for i in ok]), [])
        bad = ["ctm0F3DBB84", "ctm123", "xx1", "ro", "1234"]
        self.assertEqual(len(chk.id_shapes([row(i) for i in bad])), len(bad))


class AliasTest(unittest.TestCase):
    """[별칭] merged 마다 하나, keep 은 active, 연쇄·순환 없음, active·removed 에는 없음."""

    def setUp(self):
        self.rows = [row("ro1"), row("ro2", status="merged"), row("ro3", status="removed")]
        self.alias = [{"drop": "ro2", "keep": "ro1"}]

    def test_good(self):
        self.assertEqual(chk.aliases_ok(self.rows, self.alias), [])

    def test_missing_alias_for_merged(self):
        self.assertTrue(chk.aliases_ok(self.rows, []))

    def test_alias_on_active_or_removed(self):
        self.assertTrue(chk.aliases_ok(self.rows, self.alias + [{"drop": "ro3", "keep": "ro1"}]))
        self.assertTrue(chk.aliases_ok(self.rows, self.alias + [{"drop": "ro1", "keep": "ro1"}]))

    def test_keep_must_be_active(self):
        self.assertTrue(chk.aliases_ok(self.rows, [{"drop": "ro2", "keep": "ro3"}]))

    def test_chain_and_cycle(self):
        rows = [row("ro1"), row("ro2", status="merged"), row("ro4", status="merged")]
        chain = [{"drop": "ro2", "keep": "ro4"}, {"drop": "ro4", "keep": "ro1"}]
        self.assertTrue(any("연쇄" in p for p in chk.aliases_ok(rows, chain)))
        cycle = [{"drop": "ro2", "keep": "ro4"}, {"drop": "ro4", "keep": "ro2"}]
        self.assertTrue(chk.aliases_ok(rows, cycle))
        dup = [{"drop": "ro2", "keep": "ro1"}, {"drop": "ro2", "keep": "ro1"}]
        self.assertTrue(chk.aliases_ok(rows[:2], dup))


class CarriedValuesTest(unittest.TestCase):
    """[값 옮기기] keep.popRank ≤ drop.popRank, 배지 OR, vz 채움."""

    def rows(self, keep, drop):
        return [row("ro1", **keep), row("ro2", status="merged", aliasOf="ro1", **drop)]

    def test_good(self):
        self.assertEqual(chk.carried_values(self.rows(
            {"popRank": 3, "k100": True, "vz": "관광특구"},
            {"popRank": 5, "k100": True, "vz": "관광특구"})), [])

    def test_pop_badge_vz_lost(self):
        self.assertTrue(chk.carried_values(self.rows({"popRank": 9}, {"popRank": 5})))
        self.assertTrue(chk.carried_values(self.rows({"popRank": None}, {"popRank": 5})))
        self.assertTrue(chk.carried_values(self.rows({}, {"bf": True})))
        self.assertTrue(chk.carried_values(self.rows({}, {"vz": "관광단지"})))

    def test_theme_owned_rows_are_skipped(self):
        rows = self.rows({}, {"bf": True})
        self.assertEqual(chk.carried_values(rows, theme_owned={"ro2"}), [])


class KeyLayerTest(unittest.TestCase):
    """[교차 참조·id 키 층] 원장 id 이고 active 에 닿아야 한다."""

    def setUp(self):
        self.rows = [row("ro1"), row("ro2", status="merged", aliasOf="ro1"),
                     row("ro3", status="removed")]

    def test_good(self):
        self.assertEqual(chk.key_layers(self.rows, {"lists/k100.csv": ["ro1", "ro2"]}), [])

    def test_unknown_and_removed(self):
        self.assertTrue(chk.key_layers(self.rows, {"popularity.json": ["ro9"]}))
        self.assertTrue(chk.key_layers(self.rows, {"popularity.json": ["ro3"]}))

    def test_history_layer_may_keep_removed(self):
        self.assertEqual(chk.key_layers(self.rows, {"categories.json": ["ro3"]},
                                        history_layers=("categories.json",)), [])


class TombstoneAndRangeTest(unittest.TestCase):
    """[묘비] [좌표 범위]"""

    def test_tombstone_needs_reason_and_date(self):
        ok = row("ro3", status="removed", removedReason="폐장", removedAt="2026-10-04")
        self.assertEqual(chk.tombstones([ok]), [])
        self.assertEqual(len(chk.tombstones([row("ro3", status="removed")])), 2)

    def test_coord_range(self):
        self.assertEqual(chk.coord_range([row("ro1", lat=38.5867, lng=124.6203)]), [])
        self.assertTrue(chk.coord_range([row("ro1", lat=38.8)]))
        self.assertTrue(chk.coord_range([row("ro1", lng=124.4)]))
        # active 가 아니면 보지 않는다
        self.assertEqual(chk.coord_range([row("ro1", lat=0, status="removed")]), [])


class ShapeAndDuplicateTest(unittest.TestCase):
    """[권역 면·중복]"""

    SHAPES = {"daegyeong": [[[35, 128], [36, 128], [36, 130], [35, 130]]],
              "capital": [[[37, 126], [38, 126], [38, 128], [37, 128]]]}

    def test_other_region_polygon_fails(self):
        inside_capital = row("ro1", lat=37.5, lng=127.0)       # 권역은 daegyeong
        self.assertTrue(chk.region_shapes([inside_capital], self.SHAPES, set()))
        self.assertEqual(chk.region_shapes([inside_capital], self.SHAPES, {"ro1"}), [])
        self.assertEqual(chk.region_shapes([row("ro2")], self.SHAPES, set()), [])
        sea = row("ro3", lat=34.0, lng=131.0)                   # 어느 면에도 없다
        self.assertEqual(chk.region_shapes([sea], self.SHAPES, set()), [])

    def test_same_coordinate_groups_need_allowlist(self):
        rows = [row("ro1"), row("ro2"), row("ro3", lat=35.9)]
        self.assertTrue(chk.coord_duplicates(rows, []))
        self.assertEqual(chk.coord_duplicates(rows, [frozenset({"ro1", "ro2"})]), [])

    def test_merge_candidates_are_reported(self):
        rows = [row("ro1", ko="불국사"), row("ro2", ko="불국사 (경주)", lat=35.8005)]
        self.assertEqual([c[:2] for c in chk.merge_candidates(rows)], [("ro1", "ro2")])


class FixLayerTest(unittest.TestCase):
    """[고침층] 형식 검사와 적용(was 대조)."""

    def fix(self, **kw):
        f = {"fixId": 1, "id": "ro1", "field": "coord", "was": {"lat": 35.8, "lng": 129.2},
             "set": {"lat": 35.81, "lng": 129.21}, "source": "web abc", "evidence": "요약",
             "precision": "", "status": "seeded", "decidedBy": "", "decidedAt": ""}
        f.update(kw)
        return f

    def test_format(self):
        st = {"ro1": "active", "ro2": "merged", "ro3": "removed"}
        self.assertEqual(chk.fix_layer([self.fix()], st), [])
        self.assertTrue(chk.fix_layer([self.fix(set={"lat": 1})], st))         # 키가 다르다
        self.assertTrue(chk.fix_layer([self.fix(evidence="")], st))
        self.assertTrue(chk.fix_layer([self.fix(source=" ")], st))
        self.assertTrue(chk.fix_layer([self.fix(field="color")], st))
        self.assertTrue(chk.fix_layer([self.fix(status="maybe")], st))
        self.assertTrue(chk.fix_layer([self.fix(id="ro2", status="accepted")], st))
        self.assertTrue(chk.fix_layer([self.fix(fixId=2), self.fix(fixId=1)], st))
        revive = self.fix(id="ro3", field="status", was={"status": "removed"},
                          set={"status": "active"}, status="accepted")
        self.assertEqual(chk.fix_layer([revive], st), [])
        self.assertTrue(chk.fix_layer([self.fix(id="ro3", field="status", was={"status": "x"},
                                                set={"status": "active"})], st))

    def test_accepted_before_merge_or_removal_is_kept(self):
        """[고침층] active 가 아닌 id 에 '새' accepted 만 막는다. 상태 기록 행보다 앞선 고침은 둔다."""
        st = {"ro1": "active", "ro2": "merged", "ro3": "removed"}
        before = self.fix(id="ro2", status="accepted")
        merged = self.fix(fixId=2, id="ro2", field="status", was={"status": "active"},
                          set={"status": "merged"}, status="history")
        after = self.fix(fixId=3, id="ro2", status="accepted")
        self.assertEqual(chk.fix_layer([before, merged], st), [])
        errs = chk.fix_layer([before, merged, after], st)
        self.assertEqual(len(errs), 1)
        self.assertIn("fix 3 (ro2)", errs[0])
        # 빼기도 같다. 기록 행이 없으면 언제 받은 고침인지 몰라 막는다
        gone = self.fix(id="ro3", status="accepted")
        self.assertTrue(chk.fix_layer([gone], st))
        removed = self.fix(fixId=2, id="ro3", field="status", was={"status": "active"},
                           set={"status": "removed"}, status="history")
        self.assertEqual(chk.fix_layer([gone, removed], st), [])

    def test_apply_checks_was_and_skips_history_pending(self):
        rows = [row("ro1")]
        fixes = [self.fix(),
                 self.fix(fixId=2, was={"lat": 35.81, "lng": 129.21},
                          set={"lat": 1.0, "lng": 2.0}, status="pending"),
                 self.fix(fixId=3, was={"lat": 9.0, "lng": 9.0},
                          set={"lat": 3.0, "lng": 4.0}, status="history"),
                 self.fix(fixId=4, was={"lat": 35.81, "lng": 129.21},
                          set={"lat": 35.82, "lng": 129.22}, status="accepted")]
        self.assertEqual(place_build.apply_fixes(rows, fixes), [])
        self.assertEqual((rows[0]["lat"], rows[0]["lng"]), (35.82, 129.22))
        self.assertEqual(rows[0]["coordSource"], 4)

    def test_apply_fails_when_was_differs(self):
        rows = [row("ro1")]
        errs = place_build.apply_fixes(rows, [self.fix(was={"lat": 35.0, "lng": 129.2})])
        self.assertTrue(errs and "was" in errs[0])
        self.assertEqual(rows[0]["lat"], 35.8)              # 적용하지 않았다

    def test_apply_rejects_keys_outside_field(self):
        rows = [row("ro1")]
        f = self.fix(field="coord", was={"ko": "ro1"}, set={"ko": "새 이름"})
        self.assertTrue(place_build.apply_fixes(rows, [f]))

    def test_status_fix_only_revives(self):
        rows = [row("ro1", status="removed")]
        bad = self.fix(field="status", was={"status": "removed"}, set={"status": "merged"})
        self.assertTrue(place_build.apply_fixes(copy.deepcopy(rows), [bad]))
        ok = self.fix(field="status", was={"status": "removed"}, set={"status": "active"})
        self.assertEqual(place_build.apply_fixes(rows, [ok]), [])
        self.assertEqual(rows[0]["status"], "active")


class CompletenessTest(unittest.TestCase):
    """[필드 완전성]"""

    def test_good(self):
        rows = [row("ro1", order=0), row("ro2", order=1)]
        self.assertEqual(chk.completeness(rows, set()), [])
        self.assertEqual(chk.macro_matches_city(rows, CITIES), [])
        core = {"placeCounts": {"경주": 2}}
        self.assertEqual(chk.place_counts_ok(core, rows), [])

    def test_failures(self):
        self.assertTrue(chk.completeness([row("ro1"), row("ro2")], set()))     # order 겹침
        self.assertTrue(chk.completeness([row("ro1", signgu="4713")], set()))
        self.assertTrue(chk.completeness([row("ro1", min=-1)], set()))
        self.assertTrue(chk.completeness([row("ro1", auto=None)], set()))
        self.assertTrue(chk.completeness([row("ro1", macro="")], set()))
        moved = row("ro1", pickCity="서울")
        self.assertTrue(chk.completeness([moved], set()))
        self.assertEqual(chk.completeness([moved], {"ro1"}), [])
        self.assertTrue(chk.macro_matches_city([row("ro1", macro="capital")], CITIES))
        self.assertTrue(chk.place_counts_ok({"placeCounts": {"경주": 3}}, [row("ro1")]))

    def test_escape_literals(self):
        self.assertEqual(chk.no_escape_literals({"a": "Yeonhee's"}), [])
        self.assertTrue(chk.no_escape_literals({"a": ["Yeonhee\\'s"]}))
        self.assertTrue(chk.no_escape_literals({"a": {"b": "x\\u2019y"}}))


if __name__ == "__main__":
    unittest.main()
