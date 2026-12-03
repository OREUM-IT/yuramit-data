# -*- coding: utf-8 -*-
"""8단계 Android 앱 고침 흡수(place_tools.android)와 그 결과가 사용자 결정대로인지 본다.

    python -m unittest tests.test_places_android

Android 레포(private)는 CI 에 없다. 그래서 흡수 결과(places/fixes.csv·review/*.csv·aliases.csv)의
성질과 판정 함수를 가짜 고침으로 본다.
  - 웹이 고친 좌표 위에 Android 가 다시 고친 곳은 Android 값이고, 1km 넘으면 review=needed
  - 근거는 한 줄 요약과 URL 만(Android 근거 원문 흔적이 없다)
  - 판정표가 Android 행을 모두 설명한다(빠진 행 없음, accepted 는 fixes.csv 행이 있다)
  - 앱 병합은 앱과 같은 keep 방향이고, place-merge 규칙대로 옮기되 keep 에 맞지 않는 값(MERGE_SKIP)만 뺐다
  - 앱이 지은 중·일 이름은 정본 공식 이름(details zh·ja)에 들어가지 않았다. 그 고침이 가리킨 7곳의
    잘못 붙은 공식 중일 이름 13개는 사용자 결정(2026-12-03)대로 고침(field=name, null)으로 비웠고, 앱
    이름 26행은 웹 번역 층에 흡수(translations)라 10단계가 Android 에서 지운다
  - precision 은 고친 점의 정밀도이고, Overture 점 좌표를 그대로 쓴 고침은 source 에 point 로 구분된다
  - Android 좌표를 받은 장소의 좌표 근거(src = sourceKo·sourceEn)는 그 고침의 출처·정밀도를 말한다(글자 고침이
    src 를 직접 고친 5곳은 그 글 그대로). 영어(sourceEn)는 있던 곳만 바꾸고 없던 곳은 null 그대로다
  - 결과는 입력·date 로만 정해진다(오늘 날짜를 읽지 않는다)
"""
import copy
import json
import os
import re
import unittest
from unittest import mock

from pipeline import place_build, place_model as pm
from pipeline.place_tools import android

FIX_DECISIONS = {"accepted", "superseded", "rejected", "deferred"}
TEXT_DECISIONS = {"accepted", "merged", "details", "cities", "projection", "deferred-9",
                  "deferred-12", "translations", "held", "rejected"}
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
        self.assertEqual({a["decidedAt"] for a in mine}, {"2026-12-03"})
        for a in mine:
            self.assertEqual(self.by[a["drop"]]["status"], "merged")
            self.assertEqual(self.by[a["keep"]]["status"], "active")
        # 앱이 옮긴 값(설계 8단계): nax1411→ro546 bf·hrs, nax1413→ro889 bf, ro361→nax959 vz
        self.assertTrue(self.by["ro546"]["bf"] and self.by["ro889"]["bf"])
        self.assertEqual(self.by["ro546"]["hrs"], "상시 개방 · 무료")
        self.assertEqual(self.by["nax959"]["vz"], "창원시 관광지 (1986 지정)")
        # MERGE_SKIP: keep 에 맞지 않는 drop 값은 옮기지 않았다(외얏날의 hrs·desc.en, 연구소의 공식 중일 이름)
        det = self.inp["details"]
        self.assertEqual(self.by["ro889"]["hrs"], "")
        self.assertNotIn("en", det["ro889"].get("desc") or {})
        self.assertEqual((det["nax217"].get("zh"), det["nax217"].get("ja")), (None, None))
        # place-merge 규칙(keep 의 빈 칸을 drop 값으로): 같은 장소의 공식 중일 이름은 keep 에 채웠다
        for keep, drop, langs in (("nax1090", "ro110", ("zh", "ja")), ("nax1196", "ctt132", ("ja",))):
            for lang in langs:
                self.assertTrue(det[keep].get(lang), (keep, lang))
                self.assertEqual(det[keep][lang], det[drop][lang], (keep, lang))
        notes = {r["target"]: r["note"] for r in self.text if r["file"] == "planner/place-aliases.json"}
        self.assertIn("keep 에 맞지 않아 옮기지 않은", notes["ro251"])
        self.assertIn("place-merge 규칙대로 옮긴", notes["ro110"])
        for name, rows in self.inp["lists"].items():          # 공식 명단 id 는 keep 으로
            cells = " ".join((r.get("id") or "") + " " + (r.get("placeIds") or "") for r in rows)
            for a in mine:
                if name != "theme":
                    self.assertNotIn(a["drop"], cells.split(), name)


    def test_app_made_zh_ja_names_are_not_official(self):
        """[사용자 결정] 정본 중일 이름(details zh·ja → analytics 中文·日本語)은 공식 이름만.
        앱이 지은 이름(names/zh·ja.json 고침과 그 place-details 사본)은 정본 공식 이름에 넣지 않는다.
        [사용자 결정 2026-12-03] 그 고침이 가리킨 7곳의 공식 중일 이름은 상위 시설 이름이라 비우고(고침),
        앱 이름은 웹 번역 층(translations/place-names.{zh,ja}.json)에 둔다 — 판정 translations, 10단계가
        Android text-fixes 에서 지운다."""
        rows = [r for r in self.text if r["file"] in android.APP_NAME_FILES
                or (r["file"] == "planner/place-details.json" and r["keys"] in ("zh", "ja")
                    and r["decision"] != "merged")]
        self.assertEqual(len(rows), 26)
        fixes = {f["fixId"]: f for f in self.inp["fixes"]}
        cleared = set()
        for r in rows:
            self.assertEqual((r["class"], r["decision"]), ("웹 전용 층", "translations"), r["row"])
            self.assertIn("웹 번역 층에 흡수", r["note"])
            self.assertIn("지운다(10단계)", r["note"])
            self.assertNotIn("held", r["note"])
            lang = r["keys"] if r["keys"] in ("zh", "ja") else android.APP_NAME_FILES[r["file"]]
            self.assertIn(lang, android.OFFICIAL_NAME_CLEAR[r["target"]][1], r["row"])
            # fixId 는 그 장소의 공식 이름을 비운 고침이다
            f = fixes[int(r["fixId"])]
            key = android.NAME_KEY[lang]
            self.assertEqual((f["id"], f["field"], f["status"], f["set"][key]),
                             (r["target"], "name", "accepted", None), r["row"])
            self.assertEqual(f["was"][key], self.inp["details"][r["target"]][lang])   # 시작값
            self.assertIn(f"fix {f['fixId']} 으로 비웠다", r["note"])
            self.assertIsNone(self.by[r["target"]][key], r["row"])                       # 빌드는 비웠다
            cleared.add((r["target"], lang))
        self.assertEqual(cleared, {(i, l) for i, (_, ls) in android.OFFICIAL_NAME_CLEAR.items()
                                   for l in ls})
        self.assertEqual(len(cleared), 13)
        self.assertFalse([r for r in self.text if r["decision"] == "held"])
        # deferred-9 는 웹 전용 층 파일(9단계 웹 PR 이 직접 반영한 112건)뿐이다
        web = [r for r in self.text if r["decision"] == "deferred-9"]
        self.assertEqual(len(web), 112)
        self.assertEqual({r["file"] for r in web} - android.WEB_LAYER, set())
        # 정본 공식 이름(details zh·ja)으로 간 Android 글자 고침이 없다(병합 빈 칸 채우기는 drop 의 공식 이름)
        self.assertFalse([r for r in self.text if r["decision"] == "details" and r["keys"] in
                          ("zh", "ja")])

    def test_wrong_official_names_are_cleared_by_user_fixes(self):
        """[사용자 결정 2026-12-03] 공식 중일 이름 비우기는 장소마다 고침 하나(field=name, set null, accepted,
        decidedBy user). 근거는 한 줄 요약과 URL 이고, 웹 names/{zh,ja}·place-details 와 analytics 에서 빠졌다."""
        user = [f for f in self.inp["fixes"] if f["decidedBy"] == "user"]
        self.assertEqual(sorted(f["id"] for f in user), sorted(android.OFFICIAL_NAME_CLEAR))
        for f in user:
            self.assertEqual((f["field"], f["status"], f["decidedAt"]),
                             ("name", "accepted", android.OFFICIAL_NAME_CLEAR_DATE), f["fixId"])
            langs = android.OFFICIAL_NAME_CLEAR[f["id"]][1]
            self.assertEqual(set(f["set"]), {android.NAME_KEY[l] for l in langs})
            self.assertEqual(set(f["set"].values()), {None})
            self.assertTrue(f["source"].startswith(f"user {android.OFFICIAL_NAME_CLEAR_DATE} · "
                                                   "review/android-text-fixes.csv #"))
            self.assertNotIn("\n", f["evidence"])
            self.assertIn("https://map.kakao.com/", f["evidence"])
            self.assertFalse(WHY_TRACES.search(f["evidence"]), f["fixId"])
        derived = os.path.join(pm.DERIVED, "web")
        with open(os.path.join(derived, "planner", "place-details.json"), encoding="utf-8") as fh:
            det = json.load(fh)
        for lang in ("zh", "ja"):
            with open(os.path.join(derived, "names", f"{lang}.places.json"), encoding="utf-8") as fh:
                names = json.load(fh)
            for pid, (_, langs) in android.OFFICIAL_NAME_CLEAR.items():
                if lang in langs:
                    self.assertNotIn(pid, names, (pid, lang))
                    self.assertNotIn(lang, det[pid], (pid, lang))

    def test_precision_is_about_the_new_point(self):
        """precision=approx 는 고친 점이 대략 위치인 것(좌표 찾기 태그·반경 문장)뿐이다."""
        coord = [f for f in self.android if f["field"] == "coord"]
        got = {f["precision"] for f in coord}
        self.assertEqual(got, {"exact", "approx"})
        approx = [r for r in self.coord if r["decision"] == "accepted" and r["precision"] == "approx"]
        self.assertEqual(len(approx), 76)
        # 자동 확인(Overture 점 0m 등)으로 고친 점은 대략 위치가 아니다
        self.assertFalse([r for r in approx if r["check"] == "자동 확인"])
        self.assertEqual(sum(1 for f in coord if f["precision"] == "approx"), 76)
        self.assertEqual(sum(1 for r in self.rows if r["coordPrecision"] == "approx"
                             and r["status"] == "active"), 76)

    def test_overture_point_coords_are_marked(self):
        """고친 좌표가 Overture 점 그대로인 고침은 source 끝이 point 이고 근거가 그렇게 말한다."""
        coord = [f for f in self.android if f["field"] == "coord"]
        point = [f for f in coord if f["source"].endswith(f"overture {android.OVERTURE_RELEASE} point")]
        cmp_ = [f for f in coord if f["source"].endswith(f"overture {android.OVERTURE_RELEASE}")]
        self.assertEqual((len(point), len(cmp_)), (693, 499))
        for f in point:
            self.assertIn("장소 점", f["evidence"])
            self.assertIn("https://overturemaps.org", f["evidence"])
        for f in cmp_:
            self.assertIn("대조", f["evidence"])
        src = place_build.fix_sources(self.inp["fixes"])["overture"]
        self.assertEqual(src["releases"], {android.OVERTURE_RELEASE: 1192})
        self.assertEqual(src["pointCoords"], {android.OVERTURE_RELEASE: 693})
        with open(os.path.join(pm.DERIVED, "places.manifest.json"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["externalSources"]["overture"], src)

    def test_notice_names_every_file_with_overture_points(self):
        """Overture 장소 점 좌표(위도·경도 한 쌍이 한 줄에)가 들어 있는 places/·data/mapping/ 파일은 NOTICE 가
        모두 이름으로 적는다(data/derived/ 산출물은 폴더로 적는다)."""
        lngs = {}
        for f in self.android:
            if f["field"] == "coord" and f["status"] in pm.APPLIED and f["source"].endswith(" point"):
                lngs.setdefault(pm.json_number(f["set"]["lat"]), set()).add(
                    pm.json_number(f["set"]["lng"]))
        num = re.compile(r"(?<![\d.])\d{2,3}\.\d+")
        found = set()
        for base in ("places", os.path.join("data", "mapping")):
            for dirpath, _, names in os.walk(os.path.join(pm.ROOT, base)):
                for n in names:
                    path = os.path.join(dirpath, n)
                    with open(path, encoding="utf-8") as fh:
                        for line in fh:
                            toks = set(num.findall(line))
                            if any(lngs.get(t, set()) & toks for t in toks):
                                found.add(os.path.relpath(path, pm.ROOT).replace(os.sep, "/"))
                                break
        self.assertEqual(found, {"places/fixes.csv", "places/review/android-fixes.csv",
                                 "places/review/coord-over-1km.csv", "places/review/bed0775-13.csv"})
        with open(os.path.join(pm.ROOT, "NOTICE"), encoding="utf-8") as fh:
            notice = fh.read()
        for rel in sorted(found) + ["data/derived/"]:
            self.assertIn(rel, notice)

    def test_absorbed_rows_share_the_absorb_date(self):
        """새 행의 decidedAt 은 --date 하나(2026-12-03)다. 다시 돌릴 때 같은 날짜를 주면 같은 바이트."""
        dates = {f["decidedAt"] for f in self.inp["fixes"]
                 if f["source"].startswith("android ") or f["decidedBy"] == "merge/android"}
        self.assertEqual(dates, {"2026-12-03"})

    def test_coord_basis_follows_the_android_fix(self):
        """웹 시트 「좌표 기준」(places.json sourceKo·sourceEn)이 지금 좌표를 얻은 방법을 말한다. Android 좌표가
        지금 좌표인 active 1,207곳 중 1,202곳은 끝 조각이 고침의 출처·정밀도 문구(COORD_BASIS)이고, 앞 조각에
        옛 좌표 근거(주소 기준 좌표·지오코딩·대략 위치 등)가 남지 않았다. 나머지 5곳은 Android 글자 고침이 src 를
        직접 고친 곳이라 그 글 그대로다. sourceEn 은 웹 시작값에 영어가 있던 214곳만 영어 문구로 끝나고, 영어가
        없던 988곳은 null 그대로다(외국어 화면은 sourceKo 조각을 번역표 sources.json 으로 옮긴다)."""
        fx = {f["fixId"]: f for f in self.inp["fixes"]}
        by_text = {r["target"].split("/")[0] for r in self.text
                   if r["decision"] == "details" and r["target"].endswith("/src")}
        self.assertEqual(len(by_text), 5)
        with open(os.path.join(pm.DERIVED, "places.json"), encoding="utf-8") as fh:
            out = {p["id"]: p for p in json.load(fh)["places"]}
        phrases_ko = {ko for ko, _ in android.COORD_BASIS.values()}
        phrases_en = {en for _, en in android.COORD_BASIS.values()}
        seen = changed = no_en = 0
        for r in self.rows:
            f = fx.get(r["coordSource"])
            if r["status"] != "active" or f is None or not f["source"].startswith("android "):
                continue
            seen += 1
            p = out[r["id"]]
            ko_parts, en_parts = p["sourceKo"].split(" · "), (p["sourceEn"] or "").split(" · ")
            if r["id"] in by_text:
                self.assertNotIn(ko_parts[-1], phrases_ko, r["id"])
                continue
            point = f["source"].endswith(f"overture {android.OVERTURE_RELEASE} point")
            ko, en = android.COORD_BASIS[(point, f["precision"])]
            self.assertEqual(ko_parts[-1], ko, r["id"])
            self.assertFalse([s for s in ko_parts[:-1] if android.BASIS_KO.search(s)], p["sourceKo"])
            if p["sourceEn"] is None:
                no_en += 1
            else:
                self.assertEqual(en_parts[-1], en, r["id"])
                self.assertFalse([s for s in en_parts[:-1] if android.BASIS_EN.search(s)], p["sourceEn"])
            changed += 1
        self.assertEqual((seen, changed, no_en), (1207, 1202, 988))
        # 영어 문구는 영어가 있던 곳의 sourceEn 끝에만 있다(214곳). 한국어 문구는 sourceEn 에 없다
        self.assertEqual(sum(1 for p in out.values()
                             if (p["sourceEn"] or "").split(" · ")[-1] in phrases_en), 214)
        self.assertFalse([p["id"] for p in out.values()
                          if set((p["sourceEn"] or "").split(" · ")) & phrases_ko])
        # 웹 고침이 지금 좌표인 곳의 좌표 기준은 웹이 쓴 그대로다(새 문구가 없다)
        for r in self.rows:
            f = fx.get(r["coordSource"])
            if r["status"] == "active" and f is not None and f["source"].startswith("web"):
                p = out[r["id"]]
                self.assertNotIn(p["sourceKo"].split(" · ")[-1], phrases_ko, r["id"])
                self.assertNotIn((p["sourceEn"] or "").split(" · ")[-1], phrases_en, r["id"])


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

    def test_precision_of(self):
        """'대략' 이 고치기 전 좌표를 설명하면 exact, 고친 점을 대략 위치로 두면 approx."""
        cases = [   # 지어낸 문장. 앱 근거 글을 옮기지 않는다
            ("0.9km 이동 · 옮기기 전 좌표는 대략값이라 520m 서쪽 [검증 동의]", "exact"),
            ("옛 좌표(3자리 대략)는 2.7 km 떨어짐 [자동 확인: 제안점 0m 안에 Overture 'x']", "exact"),
            ("옛 좌표 둘레 반경 350 m 안에 같은 이름이 없음 [검증 동의]", "exact"),
            ("입구가 여러 곳이라 반경 150m로 둔다. [좌표 찾기: 대략 150m 안]", "approx"),
            ("[3차 · 좌표 찾기: 대략 280m 안]", "approx"),
            ("가운데 광장을 반경 220m로 잡음 [좌표 찾기: 대략 220m", "approx"),          # 잘린 태그
            ("주차장 위치를 찾지 못해 반경 260m로 둔다. [3차 · 검증 동의]", "approx"),
            ("본관 건물을 가리지 못해 반경 180m [3차", "approx"),
            ("[좌표 찾기] 주소 번지 점", "exact"),
            ("", "exact"),
        ]
        for why, want in cases:
            self.assertEqual(android.precision_of(why), want, why)

    def test_overture_point(self):
        def f(why, lat=36.1234, lng=128.5678):   # 지어낸 좌표
            return {"why": why, "set": {"lat": lat, "lng": lng}}
        self.assertTrue(android.overture_point(f("[자동 확인: 자동 확인: 제안점 0m 안에 Overture 'x']")))
        self.assertFalse(android.overture_point(f("[자동 확인: 제안점 12m 안에 Overture 'x']")))
        self.assertTrue(android.overture_point(f("Overture '전망대'(가상리) 36.1234,128.5678을 씀")))
        self.assertFalse(android.overture_point(f("카카오 좌표 36.1234,128.5678을 씀")))
        self.assertFalse(android.overture_point(f("Overture '전망대' 36.1228,128.5678에서 50m")))

    def test_app_name_fix(self):
        keep = {"nax1090": "ro110"}
        names = {"file": "names/zh.json", "set": {"rs1": "앱 이름"}, "was": {"rs1": "공식"}}
        copy_ = {"file": "planner/place-details.json", "path": ["rs1"], "set": {"zh": "앱 이름"},
                 "was": {"zh": "공식"}}
        fill = {"file": "planner/place-details.json", "path": ["nax1090"], "set": {"zh": "공식"},
                "was": {"zh": None}}
        desc = {"file": "planner/place-details.json", "path": ["rs1", "desc"], "set": {"en": "x"},
                "was": {"en": None}}
        self.assertEqual([android.app_name_fix(x, keep) for x in (names, copy_, fill, desc)],
                         [True, True, False, False])

    def test_plan_uses_given_date_not_today(self):
        """decidedAt 은 date 인자다. today() 를 부르지 않는다(다른 날 다시 돌려도 같은 바이트)."""
        inp = copy.deepcopy(self.inp)
        for f in inp["fixes"]:                  # 흡수 전처럼 보이게(한 번만 흡수 검사를 비킨다)
            f["source"] = f["source"].replace("android ", "android-test ")
        r = self.by["gjx5"]
        cur = {"lat": r["lat"], "lng": r["lng"]}
        coord = [self.fake("gjx5", cur, {"lat": r["lat"] + 0.001, "lng": r["lng"]})]
        with mock.patch.object(android, "today", side_effect=AssertionError("today() 를 불렀다")):
            out = android.plan(inp, coord, [], "0000000", "1999-01-02")
        new = out["fixes"][len(inp["fixes"]):]
        self.assertEqual([(f["id"], f["decidedAt"]) for f in new], [("gjx5", "1999-01-02")])

    def test_app_names_clear_only_the_decided_official_names(self):
        """앱 이름 행 중 OFFICIAL_NAME_CLEAR 의 (id, 언어)만 translations 가 되고 그 장소마다 비우기 고침
        하나가 붙는다(decidedAt 은 사용자 결정 날, --date 가 아니다). 표에 없는 것은 held 로 남는다."""
        inp = copy.deepcopy(self.inp)
        inp["fixes"] = [f for f in inp["fixes"] if f["decidedBy"] != "user"]       # 비우기 전으로
        for f in inp["fixes"]:                  # 흡수 전처럼 보이게(한 번만 흡수 검사를 비킨다)
            f["source"] = f["source"].replace("android ", "android-test ")
        by = {r["id"]: r for r in place_build.build(inp)}
        other = next(r["id"] for r in self.rows if r["status"] == "active" and r["nameZh"]
                     and r["id"] not in android.OFFICIAL_NAME_CLEAR)
        text = [
            {"file": "names/zh.json", "set": {"rs186": "앱 이름"},
             "was": {"rs186": by["rs186"]["nameZh"]}},
            {"file": "planner/place-details.json", "path": ["rs186"], "set": {"ja": "앱 이름"},
             "was": {"ja": by["rs186"]["nameJa"]}},
            {"file": "names/zh.json", "set": {other: "앱 이름"}, "was": {other: by[other]["nameZh"]}},
        ]
        out = android.plan(inp, [], text, "0000000", "1999-01-02")
        self.assertEqual([d["decision"] for _, _, d in out["text"]],
                         ["translations", "translations", "held"])
        new = out["fixes"][len(inp["fixes"]):]
        self.assertEqual([(f["id"], f["field"], f["set"], f["decidedAt"], f["decidedBy"])
                          for f in new],
                         [("rs186", "name", {"nameZh": None, "nameJa": None},
                           android.OFFICIAL_NAME_CLEAR_DATE, "user")])
        self.assertEqual([d["fixId"] for _, _, d in out["text"]], [str(new[0]["fixId"])] * 2 + [""])
        rows = {r["id"]: r for r in place_build.build(android.applied(inp, out))}
        self.assertEqual((rows["rs186"]["nameZh"], rows["rs186"]["nameJa"]), (None, None))
        self.assertEqual(rows[other]["nameZh"], by[other]["nameZh"])

    def test_coord_basis_src(self):
        """좌표 근거 조각만 고침의 출처·정밀도 문구로 바꾸고 명단 조각은 둔다. 영어는 있던 곳만 바꾸고, 없던 곳에는
        적지 않는다(외국어 화면이 한국어 조각을 번역표로 옮기므로). (지어낸 src. 앱 근거 글을 옮기지 않는다)"""
        cases = [
            ({"ko": "가상 명단(보기 2건) · 주소 기준 좌표 · 대략 위치"}, True, "exact",
             {"ko": "가상 명단(보기 2건) · Overture 장소 좌표"}),
            ({"ko": "가상 명단 · 주소 기준 좌표", "en": None}, False, "approx",
             {"ko": "가상 명단 · 앱 점검 기준 대략 위치", "en": None}),
            ({"ko": "가나군 다라면 마바리 구글 지오코딩", "en": "Google geocoding: 가나군 다라면 마바리"},
             False, "approx",
             {"ko": "앱 점검 기준 대략 위치", "en": "App-checked approximate location"}),
            ({"ko": "가상시 관광 안내 · 사아동 12 지오코딩 확인", "en": "Imaginary city listing; geocoded"},
             False, "exact",
             {"ko": "가상시 관광 안내 · 앱 점검 좌표",
              "en": "Imaginary city listing · App-checked coordinates"}),
            ({"ko": "가상 순위(20대 · 30대 1위) · 위키백과 좌표",
              "en": "Inside Imaginary Park, 1 Sample-ro · Coordinates corrected to public data (verify)"},
             True, "approx",
             {"ko": "가상 순위(20대 · 30대 1위) · Overture 장소 기준 대략 위치",
              "en": "Approximate location from an Overture Maps place"}),
            (None, False, "exact", {"ko": "앱 점검 좌표"}),
        ]
        for src, point, precision, want in cases:
            self.assertEqual(android.coord_basis_src(src, point, precision), want, src)
        # approx 는 대략 위치라고 쓰고, Overture 점을 그대로 쓴 고침은 출처로 Overture 를 밝힌다
        for (point, precision), (ko, en) in android.COORD_BASIS.items():
            self.assertEqual("대략" in ko, precision == "approx", ko)
            self.assertEqual("pproximate" in en, precision == "approx", en)
            self.assertEqual("Overture" in ko and "Overture" in en, point, (ko, en))
            self.assertTrue(android.BASIS_KO.search(ko) and android.BASIS_EN.search(en), (ko, en))
        self.assertEqual(len(set(android.COORD_BASIS.values())), 4)

    def test_plan_rewrites_coord_basis_unless_a_text_fix_set_it(self):
        """흡수가 좌표를 바꾼 장소의 src(좌표 기준)를 고침의 출처·정밀도로 바꾼다. 같은 흡수의 글자 고침이 src 를
        직접 고친 장소는 그 글을 둔다. 좌표를 받지 않은 장소의 src 는 그대로다."""
        inp = copy.deepcopy(self.inp)
        for f in inp["fixes"]:                  # 흡수 전처럼 보이게(한 번만 흡수 검사를 비킨다)
            f["source"] = f["source"].replace("android ", "android-test ")
        a, b, c = (self.by[pid] for pid in ("gjx5", "gjx6", "gjx7"))
        cur = lambda r: {"lat": r["lat"], "lng": r["lng"]}
        coord = [self.fake(a["id"], cur(a), {"lat": a["lat"] + 0.001, "lng": a["lng"]}),
                 self.fake(b["id"], cur(b), {"lat": b["lat"] + 0.001, "lng": b["lng"]})]
        old_b = inp["details"][b["id"]].get("src") or {}
        text = [{"file": "planner/place-details.json", "path": [b["id"], "src"],
                 "set": {"ko": "가상 매표소 기준 · 공개 자료 좌표", "en": "Imaginary ticket office"},
                 "was": {"ko": old_b.get("ko"), "en": old_b.get("en")}}]
        out = android.plan(inp, coord, text, "0000000", "1999-01-02")
        det = out["details"]
        self.assertEqual(det[a["id"]]["src"]["ko"].split(" · ")[-1], "앱 점검 좌표")
        self.assertEqual(det[a["id"]]["src"]["en"].split(" · ")[-1], "App-checked coordinates")
        self.assertEqual(det[b["id"]]["src"], text[0]["set"])
        self.assertEqual(det[c["id"]], self.inp["details"][c["id"]])
        self.assertEqual((out["coordBasis"], out["srcByText"]), ([a["id"]], [b["id"]]))
        # 영어가 없던 장소에는 영어를 적지 않는다(명단 조각은 한국어로 두어 번역표가 옮긴다)
        e = self.by["ctm02be4a85"]
        old_e = inp["details"][e["id"]]["src"]
        self.assertNotIn("en", old_e)
        moved = self.fake(e["id"], cur(e), {"lat": e["lat"] + 0.001, "lng": e["lng"]})
        out = android.plan(copy.deepcopy(inp), [moved], [], "0000000", "1999-01-02")
        self.assertEqual(out["coordBasis"], [e["id"]])
        self.assertEqual(out["details"][e["id"]]["src"],
                         {"ko": " · ".join(old_e["ko"].split(" · ")[:-1] + ["앱 점검 좌표"])})
        # 다른 상세 키와 그 순서는 그대로다(웹 place-details.json 바이트)
        self.assertEqual(list(det[a["id"]]), list(self.inp["details"][a["id"]]))
        self.assertEqual({k: v for k, v in det[a["id"]].items() if k != "src"},
                         {k: v for k, v in self.inp["details"][a["id"]].items() if k != "src"})
        # 정밀도가 approx 면 대략 위치라고 쓴다
        coord[0]["why"] = "가상 설명 [좌표 찾기: 대략 170m 안]"
        out = android.plan(copy.deepcopy(inp), coord[:1], [], "0000000", "1999-01-02")
        self.assertEqual(out["details"][a["id"]]["src"]["ko"].split(" · ")[-1], "앱 점검 기준 대략 위치")

    def test_date_argument(self):
        self.assertEqual(android.iso_date("2026-12-03"), "2026-12-03")
        for bad in ("2026-13-01", "20261203", "2026-1-3", "today"):
            with self.assertRaises(Exception):
                android.iso_date(bad)

    def test_check_label_never_returns_source_text(self):
        why = "긴 근거 글 Overture '어떤 장소'(conf 0.9) … [검증 동의]"
        self.assertEqual(android.check_label(why), "검증 동의")
        self.assertEqual(android.check_label("태그 없는 글"), "태그 없음")


if __name__ == "__main__":
    unittest.main()
