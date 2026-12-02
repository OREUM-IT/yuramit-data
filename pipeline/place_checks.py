# -*- coding: utf-8 -*-
"""장소 정본 불변식. place_build 가 쓰기 전에 돌리고, 테스트(tests/test_places_*.py)도 같은 함수를 쓴다.

각 함수는 문제 목록(문자열)을 돌려준다. 비어 있으면 통과다. 설계 '불변식' 절의 이름을
함수 이름 옆에 적었다.
"""
import json
import os
import re
from collections import Counter, defaultdict

from . import place_model as pm

LAT_RANGE = (33.0, 38.7)     # [좌표 범위] Android 범위로 통일
LNG_RANGE = (124.5, 132.0)
DUP_M = 1.0                  # [권역 면·중복] 1m 안 같은 좌표 묶음
MERGE_HINT_M = 150.0         # 정규화 이름이 같고 150m 안이면 병합 후보(보고만)
ESCAPE_RE = re.compile(r"\\'|\\u[0-9a-fA-F]{4}")


def ledger_split(rows):
    """[상태 분할] total = active + merged + removed, 상태 값은 셋 중 하나."""
    bad = [f"{r['id']}: 모르는 상태 {r['status']}" for r in rows if r["status"] not in pm.STATUSES]
    ids = [r["id"] for r in rows]
    dup = [i for i, n in Counter(ids).items() if n > 1]
    return bad + [f"{i}: 원장에 두 번 있다" for i in dup]


def ledger_superset(ids, previous):
    """[원장 불감소] 직전 원장의 id 는 모두 새 원장에 있어야 한다."""
    return [f"{i}: 원장에서 빠졌다" for i in sorted(set(previous) - set(ids))]


def id_shapes(rows):
    """[id 불변·발급] id 꼴."""
    return [f"{r['id']}: id 꼴이 아니다" for r in rows if not pm.valid_id(r["id"])]


def aliases_ok(rows, alias_rows):
    """[별칭] merged 마다 별칭 하나, keep 은 active, 연쇄·순환 없음, active·removed 에는 없음."""
    st = {r["id"]: r["status"] for r in rows}
    out = []
    drops = Counter(a["drop"] for a in alias_rows)
    for d, n in drops.items():
        if n > 1:
            out.append(f"{d}: 별칭이 {n}개")
    amap = {a["drop"]: a["keep"] for a in alias_rows}
    for r in rows:
        if r["status"] == "merged" and r["id"] not in amap:
            out.append(f"{r['id']}: merged 인데 별칭이 없다")
        if r["status"] != "merged" and r["id"] in amap:
            out.append(f"{r['id']}: {r['status']} 인데 별칭이 있다")
    for d, k in amap.items():
        if d == k:
            out.append(f"{d}: 자기 자신을 가리킨다")
        elif k in amap:
            out.append(f"{d} → {k}: 연쇄(keep 도 별칭이다)")
        elif st.get(k) != "active":
            out.append(f"{d} → {k}: keep 이 active 가 아니다({st.get(k)})")
    return out


def carried_values(rows, theme_owned=()):
    """[값 옮기기] merged 행의 drop 값이 keep 에 반영됐는가: popRank ≤, 배지 OR, vz 채움.

    테마 층 소유 행(theme_owned, 설계 ⑩)은 웹 테마 파일의 값이라 보지 않는다.
    """
    by = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        if r["status"] != "merged" or r["id"] in theme_owned:
            continue
        k = by[r["aliasOf"]]
        if r["popRank"] is not None and (k["popRank"] is None or k["popRank"] > r["popRank"]):
            out.append(f"{r['id']} → {k['id']}: popRank {r['popRank']} 이 keep({k['popRank']})에 없다")
        for b in ("k100", "un", "bf"):
            if r[b] and not k[b]:
                out.append(f"{r['id']} → {k['id']}: 배지 {b} 가 keep 에 없다")
        if r["vz"] and not k["vz"]:
            out.append(f"{r['id']} → {k['id']}: vz 가 keep 에 없다")
    return out


def key_layers(rows, layers, history_layers=()):
    """[교차 참조·id 키 층] 층의 id 는 모두 원장 id 이고, 별칭을 따라 active 에 닿아야 한다.

    layers: {이름: [id …]}. 테마 층 소유 행처럼 merged 그대로 두는 것은 부른 쪽이 뺀다.
    history_layers: 뺀 장소(removed)의 행이 남아도 되는 층 이름. categories.json 은
    TourAPI 조회 기록이라 폐장한 nax40 의 행이 남아 있다(적용 대상이 아니라 기록이다).
    """
    st = {r["id"]: r for r in rows}
    out = []
    for name, ids in layers.items():
        for i in ids:
            r = st.get(i)
            if r is None:
                out.append(f"{name}: {i} 가 원장에 없다")
            elif r["status"] == "removed":
                if name not in history_layers:
                    out.append(f"{name}: {i} 는 뺀 장소다")
            elif r["status"] == "merged" and st[r["aliasOf"]]["status"] != "active":
                out.append(f"{name}: {i} 의 별칭이 active 에 닿지 않는다")
    return out


def tombstones(rows):
    """[묘비] removed 행에는 removedReason·removedAt 이 꼭 있다."""
    return [f"{r['id']}: 묘비에 {k} 가 없다" for r in rows if r["status"] == "removed"
            for k in ("removedReason", "removedAt") if not r[k]]


def coord_range(rows):
    """[좌표 범위] active 는 위도 33.0~38.7, 경도 124.5~132.0."""
    return [f"{r['id']}: 좌표 {r['lat']},{r['lng']} 가 범위 밖" for r in rows
            if r["status"] == "active" and not (LAT_RANGE[0] <= r["lat"] <= LAT_RANGE[1]
                                                and LNG_RANGE[0] <= r["lng"] <= LNG_RANGE[1])]


def _in_polygon(lat, lng, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def region_shapes(rows, shapes, allow):
    """[권역 면] 자기 권역이 아닌 다른 권역 면 안에 있으면 실패(허용목록 제외).

    shapes: {권역: [[ [lat,lng], … ], …]}. 자기 권역 면 밖이라도 다른 면 안이 아니면
    통과다(바다·경계 근처는 어느 면에도 들지 않는다).
    """
    out = []
    for r in rows:
        if r["status"] != "active" or r["id"] in allow:
            continue
        for key, polys in shapes.items():
            if key == r["macro"]:
                continue
            if any(_in_polygon(r["lat"], r["lng"], p) for p in polys):
                out.append(f"{r['id']} {r['ko']}: 권역 {r['macro']} 인데 {key} 면 안에 있다")
                break
    return out


def coord_duplicates(rows, allow_groups):
    """[중복] 1m 안 같은 좌표 묶음은 허용목록에 있을 때만 된다.

    allow_groups: 허용한 묶음(id frozenset)들. 묶음은 좌표를 1e-5 도(약 1m) 칸으로 나눠 찾는다.
    """
    cells = defaultdict(list)
    for r in rows:
        if r["status"] == "active":
            cells[(round(r["lat"], 5), round(r["lng"], 5))].append(r["id"])
    groups = [frozenset(v) for v in cells.values() if len(v) > 1]
    allowed = set(allow_groups)
    return [f"같은 좌표 묶음 {sorted(g)} 이 허용목록에 없다" for g in groups if g not in allowed]


def norm_name(s):
    s = re.sub(r"\(.*?\)|\[.*?\]", "", pm.NFC(s))
    return re.sub(r"[^가-힣A-Za-z0-9]", "", s).lower()


def merge_candidates(rows):
    """정규화 이름이 같고 150m 안인 active 쌍(보고용, 실패 아님)."""
    by = defaultdict(list)
    for r in rows:
        if r["status"] == "active":
            by[norm_name(r["ko"])].append(r)
    out = []
    for name, group in by.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                d = pm.meters(a["lat"], a["lng"], b["lat"], b["lng"])
                if d <= MERGE_HINT_M:
                    out.append((a["id"], b["id"], name, round(d)))
    return out


def fix_layer(fixes, rows_status):
    """[고침층] 형식 검사. 적용 직전 값 대조(was)는 place_build 가 적용하면서 한다.

    - fixId 는 겹치지 않고 늘어난다, field·status 는 정한 값
    - set 의 키는 was 의 키와 같다
    - source·evidence 는 비어 있지 않다, review 는 ''·needed·done
    - active 가 아닌 id 에 **새** accepted 고침을 넣을 수 없다(되살리기는 field=status 로만).
      합치기·빼기 전에 들어간 고침은 그대로 둔다. 그 순서는 상태가 바뀐 기록 행
      (field=status, set 이 merged·removed 인 history 행. place-merge 가 남긴다)의 fixId 로 가른다.
      기록 행보다 앞선 fixId 의 accepted 는 허용하고, 기록 행이 없거나 그 뒤의 accepted 는 막는다
    """
    out = []
    ids = [f["fixId"] for f in fixes]
    if ids != sorted(ids) or len(set(ids)) != len(ids):
        out.append("fixId 가 겹치거나 늘어나는 순서가 아니다")
    off_at = {}                     # id → 상태가 active 에서 바뀐 마지막 기록 행의 fixId
    for f in fixes:
        if (f["field"] == "status" and isinstance(f.get("set"), dict)
                and f["set"].get("status") in ("merged", "removed")):
            off_at[f["id"]] = max(off_at.get(f["id"], 0), f["fixId"])
    for f in fixes:
        tag = f"fix {f['fixId']} ({f['id']})"
        if f["field"] not in pm.FIX_FIELDS:
            out.append(f"{tag}: 모르는 field {f['field']}")
        if f["status"] not in pm.FIX_STATUSES:
            out.append(f"{tag}: 모르는 status {f['status']}")
        if f.get("review", "") not in pm.FIX_REVIEWS:
            out.append(f"{tag}: review 는 {'·'.join(r or '(빈칸)' for r in pm.FIX_REVIEWS)} 중 하나다")
        if not isinstance(f["was"], dict) or not isinstance(f["set"], dict):
            out.append(f"{tag}: was·set 은 JSON 객체여야 한다")
        elif set(f["was"]) != set(f["set"]):
            out.append(f"{tag}: set 의 키 {sorted(f['set'])} 가 was 의 키 {sorted(f['was'])} 와 다르다")
        elif f["field"] == "status" and not (
                f["was"].get("status") in pm.STATUSES and f["set"].get("status") in pm.STATUSES):
            out.append(f"{tag}: 상태 고침의 값은 {'·'.join(pm.STATUSES)} 중 하나다")
        if not (f.get("source") or "").strip() or not (f.get("evidence") or "").strip():
            out.append(f"{tag}: source·evidence 가 비었다")
        st = rows_status.get(f["id"])
        if st is None:
            out.append(f"{tag}: 원장에 없는 id")
        elif (f["status"] == "accepted" and f["field"] != "status" and st != "active"
              and f["fixId"] > off_at.get(f["id"], 0)):
            out.append(f"{tag}: {st} 인 id 에 새 accepted 고침을 넣을 수 없다(되살리기는 "
                       "field=status). 합치기·빼기 전에 받은 고침이면 그 뒤에 상태 기록 행"
                       "(field=status, status=history)이 있어야 한다")
    return out


def completeness(rows, pickcity_allow):
    """[필드 완전성] active 필수 필드, order 겹침, pickCity == locKo(허용목록 제외), 이스케이프 원문."""
    out = []
    orders = Counter(r["order"] for r in rows)
    out += [f"order {o} 가 {n}번 쓰였다" for o, n in orders.items() if n > 1]
    for r in rows:
        if r["status"] != "active":
            continue
        for k in ("ko", "locKo", "pickCity", "macro", "catFinal"):
            if not r[k]:
                out.append(f"{r['id']}: {k} 가 비었다")
        if not isinstance(r["auto"], bool):
            out.append(f"{r['id']}: auto 가 boolean 이 아니다")
        if r["min"] is None or r["min"] < 0:
            out.append(f"{r['id']}: min(stayMin) 이 0 이상이 아니다")
        if not (r["signgu"] == "" or re.fullmatch(r"\d{5}", r["signgu"])):
            out.append(f"{r['id']}: signgu {r['signgu']!r} 가 5자리도 '' 도 아니다")
        if r["pickCity"] != r["locKo"] and r["id"] not in pickcity_allow:
            out.append(f"{r['id']}: pickCity {r['pickCity']} ≠ locKo {r['locKo']}")
    return out


def no_escape_literals(obj, where="places.json"):
    """[필드 완전성] 문자열에 \\' 나 \\uXXXX 원문이 없다(v1 data 에 38개 있었다)."""
    out = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
        elif isinstance(o, str) and ESCAPE_RE.search(o):
            out.append(f"{path}: 이스케이프 원문 {o[:40]!r}")
    walk(obj, where)
    return out


def macro_matches_city(rows, cities):
    """active 의 macro 는 도시 등록부에서 pickCity 의 권역이다."""
    m = pm.macro_of(cities)
    return [f"{r['id']}: macro {r['macro']} ≠ 등록부 {m.get(r['pickCity'])} ({r['pickCity']})"
            for r in rows if r["status"] == "active" and m.get(r["pickCity"]) != r["macro"]]


def place_counts_ok(core, rows):
    """[필드 완전성] placeCounts 는 active pickCity 수와 같다."""
    want = Counter(r["pickCity"] for r in rows if r["status"] == "active")
    return [] if dict(want) == core["placeCounts"] else ["placeCounts 가 pickCity 수와 다르다"]


def load_shapes():
    path = os.path.join(pm.ROOT, "data", "mapping", "region-shapes.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)
