# -*- coding: utf-8 -*-
"""장소 정본 → 소비자 형식 투영기. 웹·analytics 형식 파일은 여기서만 만든다.

    (place_build.py 가 부른다. 따로 돌리지 않는다)

입력은 place_build.build() 가 만든 행(원장 행 + 고침을 적용한 값)과 상세·도시 등록부다.
출력은 {상대 경로: 바이트}. place_build 가 data/derived/ 아래에 쓴다.

웹 파일은 **웹 저장소 파일과 바이트까지 같게** 쓴다. 웹이 `pull-places` 로 그대로 복사하고
`git diff --exit-code` 로 확인하기 때문이다(6단계). 그래서
  - JSON.stringify(x, null, 2) + '\\n' 과 같은 꼴(place_model.js_json)로 쓴다
  - 웹 regions.json 은 prettier 를 거친 꼴이라 regions.core.json 도 그 꼴(pretty_json)로 쓴다
  - 섞인 파일(regions·names·course)은 정본 몫만 따로 낸다. 웹이 키 단위로 합친다
  - 과거 병합이 남긴 키 순서 예외는 places/web-layout.json 을 따른다

analytics 파일은 1단계(PR #31) 형식 그대로다: tour-places.csv 17열(UTF-8 BOM, CRLF),
place_aliases.csv(BOM, LF), place_signgu.json, place_tombstones.csv(BOM, LF).
사용자 결정: 카테고리는 catFinal(웹과 같음), 中文·日本語 열은 공식 이름만 둔다(앱 번역 이름은 웹 번역
파일에만 있다). English 열은 1단계와 같게 nameEnSource=official 인 장소의 en 이나 사람이 고친 영어 이름
(fixes.csv field=name 의 en, place_build.human_en_names)을 쓰고, 둘 다 아니면 한국어 이름을 쓴다(사용자 결정
2026-12-03). 앱(Android)이 만든 고침은 사람이 고친 이름으로 세지 않으므로 nameEnSource=app 장소의 앱 이름은
나가지 않는다. 다만 nameEnSource 는 고침이 en 을 바꿔도 그대로라, official 장소의 en 을 Android 글자 고침이
바꾼 17곳(ctt111·ctt234·ctt281·ctt283·rs2·rs3·rs11·rs46·rs99·rs138·rs186·rs215·rs432·rs503·rs508·rs525·rs548)은
앱이 고른 영어 이름이 English 열에 나간다. 사용자 결정(2026-12-03)대로 이 17곳은 웹과 같게 앱 이름을 쓴다 —
공식 중일 이름을 비운 7곳(rs525·rs186·rs46·rs138·rs508·rs215·rs548)은 그 이름이 상위 시설의 잘못된
공식 영어 이름을 대신한다. 그중 근거 글이 Overture 장소를 쓴 고침의 10곳(rs2·rs11·rs46·rs99·rs138·rs186·rs215·
rs432·rs503·rs548)의 이름은 2026-12-09 에 공식 출처로 다시 확인했다(docs/pipeline.md '공식 출처 재확인').
"""
import csv
import io
import json
from collections import Counter

from . import place_model as pm

WEB_KEYS = ("id", "n", "ko", "en", "locKo", "cat", "lat", "lng", "min", "hrs", "open",
            "close", "yt", "off", "k100", "un", "bf", "auto", "macro", "pickCity")

WEB_FILES = (
    "web/planner/places.json",
    "web/planner/added-places.json",
    "web/planner/place-details.json",
    "web/planner/signgu.json",
    "web/planner/place-aliases.json",
    "web/planner/place-ledger.json",
    "web/planner/place-tombstones.json",
    "web/planner/regions.core.json",
    "web/translations/place-names.en.json",
    "web/names/zh.places.json",
    "web/names/ja.places.json",
    "web/course/places.fields.json",
)
ANALYTICS_FILES = (
    "analytics/tour-places.csv",
    "analytics/place_signgu.json",
    "analytics/place_aliases.csv",
    "analytics/place_tombstones.csv",
)
# 웹 저장소에서 각 투영 파일이 놓일 자리(웹 pull-places 가 쓴다). 합치는 파일은 키를 적는다
WEB_TARGETS = {
    "web/planner/places.json": ("src/features/planner/data/places.json", None),
    "web/planner/added-places.json": ("src/features/planner/data/added-places.json", None),
    "web/planner/place-details.json": ("src/features/planner/data/place-details.json", None),
    "web/planner/signgu.json": ("src/features/planner/data/signgu.json", None),
    "web/planner/place-aliases.json": ("src/features/planner/data/place-aliases.json", None),
    "web/planner/place-ledger.json": ("src/features/planner/data/place-ledger.json", None),
    "web/planner/place-tombstones.json": ("src/features/planner/data/place-tombstones.json", None),
    "web/planner/regions.core.json": ("src/features/planner/data/regions.json",
                                      ("regions", "cities", "placeCounts")),
    "web/translations/place-names.en.json":
        ("src/features/translations/data/place-names.en.json", None),
    "web/names/zh.places.json": ("src/features/names/data/zh.json", ("places",)),
    "web/names/ja.places.json": ("src/features/names/data/ja.json", ("places",)),
    "web/course/places.fields.json": ("src/features/course/data/places.json", "course"),
}


def web_order(rows):
    """웹 순서: 기본 장소(places.json)를 order 순으로, 이어서 추가 장소(added-places.json)."""
    act = [r for r in rows if r["status"] == "active"]
    base = sorted((r for r in act if r["block"] != "added"), key=lambda r: r["order"])
    added = sorted((r for r in act if r["block"] == "added"), key=lambda r: r["order"])
    return base, added


def web_place(r, layout):
    p = {k: r[k] for k in WEB_KEYS}
    if r["vz"]:
        p["vz"] = r["vz"]
    if r["popRank"] is not None:
        p["popRank"] = r["popRank"]
    keys = layout.get("placeKeyOrder", {}).get(r["id"])
    if keys and set(keys) == set(p):
        p = {k: p[k] for k in keys}
    return p


def place_counts(ordered, count_order):
    counts = Counter(r["pickCity"] for r in ordered if r["pickCity"])
    out = {k: counts[k] for k in count_order if counts.get(k)}
    for r in ordered:                       # 새 도시는 장소 순서대로 뒤에 붙는다
        c = r["pickCity"]
        if c and c not in out:
            out[c] = counts[c]
    return out


def course_fields(course_lists, by):
    """테마 목록의 정본 장소 좌표·배지 {id: {lat, lng, k100, un, bf}}.

    course_lists 는 [(slug, id)] (places/lists/theme.csv). 테마 층 소유 행(owner=theme,
    합친 id 4개)은 웹 값을 그대로 두므로 넣지 않는다.
    """
    out = {}
    for _, pid in course_lists:
        r = by.get(pid)
        if r is None or pid in out:
            continue
        out[pid] = {"lat": r["lat"], "lng": r["lng"], "k100": r["k100"], "un": r["un"],
                    "bf": r["bf"]}
    return out


def web_course_fields(course, theme_owned=()):
    """웹 course/places.json 에서 같은 꼴을 뽑는다(대조용). 테마 층 소유 행은 뺀다."""
    out = {}
    for lst in course.values():
        for p in lst:
            if p["id"] not in theme_owned:
                out.setdefault(p["id"], {k: p[k] for k in ("lat", "lng", "k100", "un", "bf")})
    return out


def official_names(ordered, lang, layout):
    have = {r["id"]: r["name" + lang.capitalize()] for r in ordered
            if r["name" + lang.capitalize()]}
    out = {}
    for pid in layout.get("officialNameOrder", {}).get(lang, []):
        if pid in have:
            out[pid] = have[pid]
    for r in ordered:
        if r["id"] in have and r["id"] not in out:
            out[r["id"]] = have[r["id"]]
    return out


def web(rows, details, cities, layout, theme):
    base, added = web_order(rows)
    ordered = base + added
    by = {r["id"]: r for r in rows}
    aliases = {r["id"]: r["aliasOf"] for r in rows if r["status"] == "merged"}
    removed = sorted((r for r in rows if r["status"] == "removed"), key=lambda r: r["id"])
    out = {
        "web/planner/places.json": [web_place(r, layout) for r in base],
        "web/planner/added-places.json": [web_place(r, layout) for r in added],
        "web/planner/place-details.json": {r["id"]: details.get(r["id"], {}) for r in ordered},
        "web/planner/signgu.json": {r["id"]: r["signgu"] for r in ordered},
        "web/planner/place-aliases.json": dict(sorted(aliases.items())),
        "web/planner/place-ledger.json": [
            {"id": r["id"], "status": r["status"], "aliasOf": r["aliasOf"] or "",
             "firstSeen": r["firstSeen"],
             "reason": (r["aliasReason"] if r["status"] == "merged" else
                        r["removedReason"] if r["status"] == "removed" else "")}
            for r in rows],                  # 원장 순서(master.csv 행 순서)
        "web/planner/place-tombstones.json": {
            r["id"]: {"ko": r["ko"], "reason": r["removedReason"],
                      "removedAt": r["removedAt"], "removedIn": r["removedIn"]}
            for r in removed},
        "web/translations/place-names.en.json": {
            r["id"]: r["en"] for r in ordered if r["nameEnSource"] == "app"},
        "web/names/zh.places.json": official_names(ordered, "zh", layout),
        "web/names/ja.places.json": official_names(ordered, "ja", layout),
        "web/course/places.fields.json": course_fields(
            [(t["slug"], t["id"]) for t in theme if t["owner"] == "place"], by),
    }
    files = {k: pm.js_json(v).encode("utf-8") for k, v in out.items()}
    core = {"regions": cities["regions"], "cities": cities["cities"],
            "placeCounts": place_counts(ordered, cities.get("countOrder", []))}
    files["web/planner/regions.core.json"] = pm.pretty_json(core).encode("utf-8")
    return {k: files[k] for k in WEB_FILES}


# ── analytics ────────────────────────────────────────────────────────────
TOUR_COLUMNS = ("id", "권역", "지역", "이름(한국어)", "English", "中文", "日本語", "카테고리",
                "카테고리명", "위도", "경도", "추천 체류(분)", "유네스코", "지정구역", "출처",
                "설명", "링크")
BLOCK_MACRO = {"gyeongju": "경주", "geoje": "거제"}   # analytics '권역': PoC 전용 화면 블록


def analytics_macro(ordered):
    """analytics '권역' 열. PoC 행은 전용 화면 블록(경주·거제, 나머지 '전국'),
    추가 행은 같은 지역 PoC 행에 가장 많은 값(analytics tools region_macro 와 같은 뜻)."""
    tally = {}
    for r in ordered:
        if r["block"] != "added":
            tally.setdefault(r["locKo"], Counter())[BLOCK_MACRO.get(r["block"], "전국")] += 1
    out = {}
    for r in ordered:
        if r["block"] != "added":
            out[r["id"]] = BLOCK_MACRO.get(r["block"], "전국")
        else:
            c = tally.get(r["locKo"])
            out[r["id"]] = max(sorted(c), key=lambda k: c[k]) if c else "전국"
    return out


def _csv_bytes(columns, rows, crlf):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n" if crlf else "\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([r[c] for c in columns])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def analytics(rows, details):
    base, added = web_order(rows)
    ordered = base + added
    macro = analytics_macro(ordered)
    tour = []
    for r in ordered:
        d = details.get(r["id"], {})
        official_en = r["en"] if r["nameEnSource"] == "official" or r.get("nameEnFixed") else r["ko"]
        tour.append({
            "id": r["id"], "권역": macro[r["id"]], "지역": r["locKo"],
            "이름(한국어)": r["ko"], "English": official_en,
            "中文": r["nameZh"] or "", "日本語": r["nameJa"] or "",
            "카테고리": r["catFinal"], "카테고리명": "",
            "위도": pm.json_number(r["lat"]), "경도": pm.json_number(r["lng"]),
            "추천 체류(분)": "" if r["min"] is None else str(r["min"]),
            "유네스코": "Y" if r["un"] else "", "지정구역": r["vz"],
            "출처": (d.get("src") or {}).get("ko", ""),
            "설명": (d.get("desc") or {}).get("ko", ""), "링크": d.get("url", ""),
        })
    signgu = "{\n" + ",\n".join(f"{json.dumps(r['id'])}: {json.dumps(r['signgu'])}"
                                for r in ordered) + "\n}"
    aliases = sorted((r for r in rows if r["status"] == "merged"), key=lambda r: r["id"])
    removed = sorted((r for r in rows if r["status"] == "removed"), key=lambda r: r["id"])
    return {
        "analytics/tour-places.csv": _csv_bytes(TOUR_COLUMNS, tour, crlf=True),
        "analytics/place_signgu.json": signgu.encode("utf-8"),
        "analytics/place_aliases.csv": _csv_bytes(
            ("drop", "keep", "reason"),
            [{"drop": r["id"], "keep": r["aliasOf"], "reason": r["aliasReason"]}
             for r in aliases], crlf=False),
        "analytics/place_tombstones.csv": _csv_bytes(
            ("id", "ko", "reason", "removedAt"),
            [{"id": r["id"], "ko": r["ko"], "reason": r["removedReason"],
              "removedAt": r["removedAt"]} for r in removed], crlf=False),
    }


def project(rows, details, cities, layout, theme):
    return {**web(rows, details, cities, layout, theme), **analytics(rows, details)}


# ── 웹 파일과 대조 ─────────────────────────────────────────────────────────
def web_reference(rel, raw, theme_owned=()):
    """웹 저장소 파일 바이트에서 투영 파일과 같은 꼴을 만든다(대조·6단계 pull 의 거꾸로).

    통째 파일은 그대로, 섞인 파일은 정본 몫만 뽑아 같은 직렬화로 다시 쓴다.
    theme_owned: 테마 층 소유 id(places/lists/theme.csv owner=theme). 정본 몫이 아니다.
    """
    target, keys = WEB_TARGETS[rel]
    if keys is None:
        return raw
    data = json.loads(raw)
    if keys == "course":
        return pm.js_json(web_course_fields(data, set(theme_owned))).encode("utf-8")
    if keys == ("places",):
        return pm.js_json(data["places"]).encode("utf-8")
    return pm.pretty_json({k: data[k] for k in keys}).encode("utf-8")


def merge_into_web(rel, projected, web_raw):
    """투영 파일을 웹 파일에 합친 결과(6단계 pull-places 가 할 일). 대조용."""
    target, keys = WEB_TARGETS[rel]
    if keys is None:
        return projected
    web_data = json.loads(web_raw)
    mine = json.loads(projected)
    if keys == "course":
        for lst in web_data.values():
            for p in lst:
                if p["id"] in mine:
                    p.update(mine[p["id"]])
        return pm.js_json(web_data).encode("utf-8")
    if keys == ("places",):
        web_data["places"] = mine
        return pm.js_json(web_data).encode("utf-8")
    for k in keys:
        web_data[k] = mine[k]
    return pm.pretty_json(web_data).encode("utf-8")
