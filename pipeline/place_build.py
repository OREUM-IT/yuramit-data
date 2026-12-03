# -*- coding: utf-8 -*-
"""장소 정본 빌드. `make places` 하나로 정본·웹 형식·analytics 형식을 한 번에 만든다.

    python -m pipeline.place_build [--check] [--out DIR]

읽는 것(사람이 고치는 입력, PoC HTML·데이터랩 원본은 읽지 않는다):
  places/{master.csv, details.jsonl, aliases.csv, fixes.csv, lists/*.csv, web-layout.json,
  allow/*.csv}, data/mapping/{cities.json, region-shapes.json},
  data/derived/{categories.json, popularity.json}(id 를 키로 쓰는 층)

만드는 것(data/derived/):
  places.json(v2: 원장 전 행 + status), place-aliases.json, places.manifest.json,
  web/*(웹 파일과 같은 바이트), analytics/*(analytics 형식)

규칙:
  - 좌표 = 처음 좌표(lat0·lng0) + fixes.csv 의 seeded·accepted 고침을 fixId 순으로.
    적용 직전 값이 was 와 다르면 실패한다(Android 는 조용히 건너뛰지만 정본은 멈춘다)
  - catFinal = 고침(field=cat) > TourAPI 교정(categories.json apply) > catApp
  - 공식 중일 이름(nameZh·nameJa) = details.jsonl 의 zh·ja(시작값) + fixes.csv field=name 의 nameZh·nameJa
    고침. 산출 상세(web place-details.json, places.json)는 고친 값을 쓴다(effective_details)
  - popRank = popularity.json. 합친 id(drop) 의 순위는 별칭을 풀어 keep 에 최솟값으로 붙는다
  - 불변식(place_checks)을 모두 통과해야 쓴다. 임시 파일에 쓴 뒤 바꿔 끼운다
  - --check 는 쓰지 않고 지금 data/derived 와 바이트가 같은지만 본다(CI 용)
"""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

from . import place_checks as chk
from . import place_model as pm
from . import project

CAT_KO = {"herit": "문화유산·전통체험", "heal": "힐링·생태·체험",
          "activity": "테마파크·액티비티", "food": "로컬상권·먹거리",
          "sea": "해양·자연경관", "stay": "숙박"}

# 정본 장소가 이보다 적으면 입력이 깨진 것으로 본다(설계 '상태 분할': 4,800).
MIN_EXPECTED = 4800

# fixes.csv field → 고칠 수 있는 master 값. name 의 nameZh·nameJa 는 공식 중일 이름(시작값은 details.jsonl
# 의 zh·ja)이다. null 로 고치면 공식 이름이 없는 것이 된다(잘못 붙은 공식 이름 비우기, 사용자 결정 2026-12-03)
FIELD_KEYS = {
    "coord": {"lat", "lng"}, "name": {"ko", "en", "nameZh", "nameJa"},
    "region": {"locKo", "pickCity", "macro", "regionEn"}, "pickCity": {"pickCity"},
    "macro": {"macro"}, "signgu": {"signgu"}, "cat": {"cat"},
    "badge": {"k100", "un", "bf", "vz"},
    "text": {"hrs", "min", "open", "close", "auto", "yt", "off", "n"},
    "status": {"status"},
}

NAME_DETAIL_KEYS = {"nameZh": "zh", "nameJa": "ja"}   # 행의 공식 중일 이름 ↔ details.jsonl 키

INPUTS = ("places/master.csv", "places/details.jsonl", "places/aliases.csv", "places/fixes.csv",
          "places/web-layout.json", "data/mapping/cities.json",
          "data/mapping/region-shapes.json", "data/derived/categories.json",
          "data/derived/popularity.json")

LEGACY_KEYS = ("id", "block", "order", "listNo", "nameKo", "nameEn", "region", "regionEn",
               "catApp", "lat", "lng", "stayMin", "hours", "youtubeId", "sourceKo", "sourceEn",
               "descKo", "descEn", "imageUrl", "imageCredit", "kakaoUrl", "k100", "unesco",
               "barrierFree", "zone", "cityTour", "related", "inactive", "popRank", "catFinal",
               "catSource", "catFinalKo")


class BuildError(Exception):
    pass


def input_paths(root=pm.ROOT):
    paths = list(INPUTS)
    lists = os.path.join(root, "places", "lists")
    allow = os.path.join(root, "places", "allow")
    for d, rel in ((lists, "places/lists"), (allow, "places/allow")):
        if os.path.isdir(d):
            paths += [f"{rel}/{n}" for n in sorted(os.listdir(d)) if n.endswith(".csv")]
    return sorted(p for p in paths if os.path.exists(os.path.join(root, p)))


def load_inputs(root=pm.ROOT):
    j = lambda rel: pm.read_json(os.path.join(root, rel))
    places = os.path.join(root, "places")
    shapes = os.path.join(root, "data", "mapping", "region-shapes.json")
    return {
        "master": pm.read_master(os.path.join(places, "master.csv")),
        "details": pm.read_details(os.path.join(places, "details.jsonl")),
        "aliases": pm.read_aliases(os.path.join(places, "aliases.csv")),
        "fixes": pm.read_fixes(os.path.join(places, "fixes.csv")),
        "theme": pm.read_csv_rows(os.path.join(places, "lists", "theme.csv")),
        "lists": {n[:-4]: pm.read_csv_rows(os.path.join(places, "lists", n))
                  for n in sorted(os.listdir(os.path.join(places, "lists")))
                  if n.endswith(".csv")},
        "layout": pm.read_web_layout(os.path.join(places, "web-layout.json")),
        "cities": j("data/mapping/cities.json"),
        "shapes": pm.read_json(shapes) if os.path.exists(shapes) else {},
        "categories": j("data/derived/categories.json"),
        "popularity": j("data/derived/popularity.json"),
        "allow": {n: _read_allow(root, n)
                  for n in ("coord-duplicates", "region-shapes", "pickcity")},
    }


def _read_allow(root, name):
    path = os.path.join(root, "places", "allow", f"{name}.csv")
    return pm.read_csv_rows(path) if os.path.exists(path) else []


def apply_fixes(rows, fixes):
    """fixId 순으로 seeded·accepted 고침을 적용한다. 적용 직전 값이 was 와 다르면 실패."""
    by = {r["id"]: r for r in rows}
    errors = []
    for f in sorted(fixes, key=lambda f: f["fixId"]):
        if f["status"] not in pm.APPLIED:
            continue
        r = by.get(f["id"])
        tag = f"fix {f['fixId']} ({f['id']} {f['field']})"
        if r is None:
            errors.append(f"{tag}: 원장에 없는 id")
            continue
        keys = FIELD_KEYS.get(f["field"], set())
        if not set(f["set"]) <= keys:
            errors.append(f"{tag}: {sorted(set(f['set']) - keys)} 는 이 field 로 고칠 수 없다")
            continue
        now = {k: r[k] for k in f["was"]}
        if now != f["was"]:
            errors.append(f"{tag}: 적용 직전 값 {now} 이 was {f['was']} 와 다르다")
            continue
        if f["field"] == "status" and not (f["was"].get("status") == "removed"
                                           and f["set"].get("status") == "active"):
            errors.append(f"{tag}: 상태 고침은 되살리기(removed → active)만 된다")
            continue
        r.update(f["set"])
        if f["field"] == "coord":
            r["coordSource"] = f["fixId"]
            r["coordPrecision"] = f.get("precision") or None
        elif f["field"] == "badge":
            r["badgeSource"] = f["fixId"]
        elif f["field"] == "cat":
            r["catSource"] = "fix"
    return errors


def app_made(fix):
    """앱(Android)이 만든 고침인가 — source 의 한 부분(' · ' 로 나눈)이 'android <커밋> …' 이다."""
    return any(part.split()[:1] == ["android"] for part in fix["source"].split(" · "))


def human_en_names(fixes):
    """{id: 사람이 고친 영어 이름}. field=name 이고 set 에 en 이 있는 seeded·accepted·history 고침 중
    앱이 만든 것(app_made)을 빼고, 같은 id 는 fixId 가 큰 것(나중 것)을 쓴다."""
    out = {}
    for f in sorted(fixes, key=lambda f: f["fixId"]):
        if (f["field"] == "name" and "en" in (f["set"] or {}) and not app_made(f)
                and f["status"] in (*pm.APPLIED, "history")):
            out[f["id"]] = f["set"]["en"]
    return out


def build(inp):
    """입력 → 행 목록(원장 순서). 실패하면 BuildError."""
    cat_fix = {r["id"]: r["catOfficial"] for r in inp["categories"]["places"] if r.get("apply")}
    alias = {a["drop"]: a for a in inp["aliases"]}
    rows = []
    for m in inp["master"]:
        r = dict(m)
        r["lat"], r["lng"] = m["lat0"], m["lng0"]
        r["coordSource"] = r["coordPrecision"] = r["badgeSource"] = None
        r["aliasOf"] = alias[m["id"]]["keep"] if m["id"] in alias else None
        r["aliasReason"] = alias[m["id"]]["reason"] if m["id"] in alias else ""
        official = cat_fix.get(m["id"])
        r["cat"] = official or m["catApp"]
        r["catSource"] = ("tourapi" if official else
                          "manual" if m["block"] == "added" else "app")
        d = inp["details"].get(m["id"], {})
        r["nameZh"], r["nameJa"] = d.get("zh"), d.get("ja")
        rows.append(r)
    errors = apply_fixes(rows, inp["fixes"])
    if errors:
        raise BuildError("고침을 적용하지 못했습니다:\n  " + "\n  ".join(errors[:30]))
    # 사람이 고친 영어 이름(fixes.csv field=name 의 en, history 포함)은 analytics English 에 쓴다(1단계와 같게,
    # 사용자 결정 2026-12-03). 지금 en 이 그 고침 값일 때만이다. 앱이 만든 고침은 여기에 세지 않는다 — 그래서
    # nameEnSource=app 장소의 앱 이름은 나가지 않지만, official 장소의 en 을 Android 가 바꾼 17곳은 official 이라
    # 웹과 같게 나간다(사용자 결정 2026-12-03, project.py 머리 주석)
    human_en = human_en_names(inp["fixes"])
    for r in rows:
        r["catFinal"] = r["cat"]
        r["nameEnFixed"] = r["id"] in human_en and r["en"] == human_en[r["id"]]

    # popRank: 별칭을 풀어 keep 에 최솟값으로. drop 행 자신은 자기 순위를 보관한다
    st = {r["id"]: r for r in rows}
    ranks = inp["popularity"]["ranks"]
    best = {}
    for pid, rank in ranks.items():
        if pid not in st:
            raise BuildError(f"popularity.json 의 {pid} 가 원장에 없다")
        tgt = st[pid]["aliasOf"] if st[pid]["status"] == "merged" else pid
        best[tgt] = min(rank, best.get(tgt, rank))
    for r in rows:
        r["popRank"] = best.get(r["id"]) if r["status"] == "active" else ranks.get(r["id"])
    return rows


def effective_details(rows, details):
    """details.jsonl 에 공식 중일 이름 고침(fixes.csv field=name 의 nameZh·nameJa)을 얹은 상세.

    details.jsonl 의 zh·ja 는 시작값이다(master.csv 의 lat0·lng0 처럼 고침이 그 위에 얹힌다). 산출물
    (web place-details.json, places.json)과 합치기(place-merge 의 mergeDetail)는 고친 값을 쓴다.
    값이 바뀐 장소만 새 dict 로 바꾸고 다른 키와 그 순서는 그대로 둔다. 비운 이름(null)은 키를 뺀다."""
    out = details
    for r in rows:
        base = details.get(r["id"]) or {}
        change = {k: r[f] for f, k in NAME_DETAIL_KEYS.items() if base.get(k) != r[f]}
        if not change:
            continue
        if out is details:
            out = dict(details)
        d = dict(base)
        for k, v in change.items():
            if v in (None, ""):
                d.pop(k, None)
            else:
                d[k] = v
        out[r["id"]] = d
    return out


def v2_record(r, d):
    src, desc = d.get("src") or {}, d.get("desc") or {}
    none = lambda v: v if v not in ("", None) else None
    rec = {
        "id": r["id"], "block": r["block"], "order": r["order"], "listNo": r["listNo"],
        "nameKo": r["ko"], "nameEn": r["en"], "region": r["locKo"],
        "regionEn": none(r["regionEn"]), "catApp": r["catApp"], "lat": r["lat"],
        "lng": r["lng"], "stayMin": r["min"], "hours": none(r["hrs"]),
        "youtubeId": none(r["youtubeId"]), "sourceKo": none(src.get("ko")),
        "sourceEn": none(src.get("en")), "descKo": none(desc.get("ko")),
        "descEn": none(desc.get("en")), "imageUrl": none(d.get("img")),
        "imageCredit": none(d.get("imgCredit")), "kakaoUrl": none(d.get("url")),
        "k100": r["k100"], "unesco": r["un"], "barrierFree": r["bf"], "zone": none(r["vz"]),
        "cityTour": bool(d.get("ct")), "related": bool(d.get("rs")), "inactive": r["off"],
        "popRank": r["popRank"], "catFinal": r["catFinal"], "catSource": r["catSource"],
        "catFinalKo": CAT_KO.get(r["catFinal"], r["catFinal"]),
        # ── v2 에서 더한 필드 ──
        "status": r["status"], "aliasOf": r["aliasOf"],
        "removedReason": none(r["removedReason"]), "removedAt": none(r["removedAt"]),
        "displayNo": r["n"], "macro": none(r["macro"]), "pickCity": none(r["pickCity"]),
        "open": r["open"], "close": r["close"], "auto": r["auto"], "yt": r["yt"],
        "signgu": r["signgu"], "nameZh": r["nameZh"], "nameJa": r["nameJa"],
        "nameEnSource": r["nameEnSource"], "contentId": none(r["contentId"]),
        "coordSource": r["coordSource"], "coordPrecision": r["coordPrecision"],
        "badgeSource": r["badgeSource"], "firstSeen": r["firstSeen"],
        "origin": {"kind": r["originKind"], "file": none(r["originFile"]),
                   "row": r["originRow"], "commit": none(r["originCommit"])},
    }
    assert tuple(rec)[:len(LEGACY_KEYS)] == LEGACY_KEYS
    return rec


def check(rows, inp, core):
    """불변식. 문제 목록(비면 통과)."""
    status = {r["id"]: r["status"] for r in rows}
    theme_owned = {t["id"] for t in inp["theme"] if t["owner"] == "theme"}
    layers = {
        "popularity.json": list(inp["popularity"]["ranks"]),
        "categories.json": [r["id"] for r in inp["categories"]["places"]],
        "lists/theme.csv(place)": [t["id"] for t in inp["theme"] if t["owner"] == "place"],
    }
    for name, lst in inp["lists"].items():
        if name == "theme":
            continue
        ids = []
        for row in lst:
            for col in ("id", "placeIds"):
                ids += (row.get(col) or "").split()
        layers[f"lists/{name}.csv"] = ids
    allow = inp["allow"]
    out = []
    out += chk.ledger_split(rows)
    out += chk.id_shapes(rows)
    out += chk.aliases_ok(rows, inp["aliases"])
    out += chk.carried_values(rows, theme_owned)
    out += chk.key_layers(rows, layers, history_layers=("categories.json",))
    out += [f"lists/theme.csv: {t['id']} 는 owner=theme 인데 merged 가 아니다"
            for t in inp["theme"] if t["owner"] == "theme" and status.get(t["id"]) != "merged"]
    out += chk.tombstones(rows)
    out += chk.coord_range(rows)
    out += chk.region_shapes(rows, inp["shapes"], {a["id"] for a in allow["region-shapes"]})
    groups = {}
    for a in allow["coord-duplicates"]:
        groups.setdefault(a["group"], set()).add(a["id"])
    out += chk.coord_duplicates(rows, [frozenset(g) for g in groups.values()])
    out += chk.fix_layer(inp["fixes"], status)
    out += chk.completeness(rows, {a["id"] for a in allow["pickcity"]})
    out += chk.macro_matches_city(rows, inp["cities"])
    out += chk.place_counts_ok(core, rows)
    n_active = sum(1 for r in rows if r["status"] == "active")
    if n_active < MIN_EXPECTED:
        out.append(f"active {n_active}곳 < MIN_EXPECTED {MIN_EXPECTED}")
    return out


def produce(root=pm.ROOT):
    """입력을 읽어 {data/derived 상대 경로: 바이트} 와 행·요약을 돌려준다(쓰지 않는다)."""
    return produce_from(load_inputs(root))


def validate(inp):
    """도구(add·merge·fix)가 places/ 에 쓰기 전에 부른다. 바꾼 입력으로 빌드·불변식을 돌려
    문제를 문자열 하나로 돌려준다(통과하면 None). 통과하지 못하면 도구는 아무것도 쓰지 않는다."""
    try:
        produce_from(inp)
    except BuildError as e:
        return str(e)
    return None


def produce_from(inp):
    """load_inputs() 꼴의 입력 → (파일, 행, 입력). 불변식을 통과하지 못하면 BuildError."""
    rows = build(inp)
    details = effective_details(rows, inp["details"])
    files = project.project(rows, details, inp["cities"], inp["layout"], inp["theme"])
    core = json.loads(files["web/planner/regions.core.json"])
    problems = check(rows, inp, core)
    ordered = sorted(rows, key=lambda r: r["order"])
    places = {"schemaVersion": 2,
              "count": sum(1 for r in rows if r["status"] == "active"),
              "places": [v2_record(r, details.get(r["id"], {})) for r in ordered]}
    problems += chk.no_escape_literals(places)
    if problems:
        raise BuildError(f"불변식 {len(problems)}건 실패:\n  " + "\n  ".join(problems[:40]))
    files["places.json"] = (json.dumps(places, ensure_ascii=False, indent=1) + "\n").encode()
    files["place-aliases.json"] = files["web/planner/place-aliases.json"]
    return files, rows, inp


def inputs_sha(root):
    items = []
    for rel in input_paths(root):
        with open(os.path.join(root, rel), "rb") as f:
            b = f.read()
        items.append({"path": rel, "sha256": pm.sha256_bytes(b), "rows": _rows(rel, b)})
    joined = "".join(f"{i['path']}\0{i['sha256']}\n" for i in items).encode()
    return pm.sha256_bytes(joined), items


def _rows(rel, b):
    if rel.endswith(".csv"):
        return max(0, b.decode("utf-8").count("\n") - 1)
    if rel.endswith(".jsonl"):
        return b.decode("utf-8").count("\n")
    if rel.endswith(".json"):
        d = json.loads(b)
        if isinstance(d, list):
            return len(d)
        for k in ("places", "ranks", "courses"):
            if isinstance(d.get(k), (list, dict)):
                return len(d[k])
        return len(d)
    return None


def manifest(files, rows, inp, root, previous=None):
    sha, items = inputs_sha(root)
    seed_path = os.path.join(root, "places", "seed.json")
    seed = pm.read_json(seed_path) if os.path.exists(seed_path) else {}
    st = Counter(r["status"] for r in rows)
    fx = Counter(f["status"] for f in inp["fixes"])
    out_files = {}
    for rel in sorted(files):
        out_files[f"data/derived/{rel}"] = {"sha256": pm.sha256_bytes(files[rel]),
                                            "rows": _rows(rel, files[rel]) if not rel.endswith(
                                                ".csv") else files[rel].count(b"\n") - 1}
    cats = inp["categories"]["places"]
    # 같은 입력이면 같은 바이트를 낸다. 생성 시각은 입력이 바뀔 때만 새로 적는다
    gen = os.environ.get("PLACES_BUILD_TIME")
    if not gen and previous and previous.get("inputsSha") == sha:
        gen = previous.get("generatedAt")
    if not gen:
        gen = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return {
        "schemaVersion": 1,
        "buildCmd": "make places",
        "inputsSha": sha,
        "inputs": items,
        "files": out_files,
        "seed": {"web": seed.get("web", {}).get("commit"), "webFullHistory":
                 seed.get("web", {}).get("fullHistory"), "data": seed.get("data", {}).get(
                     "contract"), "poc": seed.get("poc", {}).get("commit")},
        "counts": {"total": len(rows), **{s: st[s] for s in pm.STATUSES},
                   "fixes": dict(sorted(fx.items())), "aliases": len(inp["aliases"])},
        "externalSources": {
            "tourapi": {"file": "data/derived/categories.json", "rows": len(cats),
                        "applied": sum(1 for r in cats if r.get("apply"))},
            "datalab": {"file": "data/derived/popularity.json",
                        "places": len(inp["popularity"]["ranks"])},
            "signgu": "웹 build-signgu.mjs(카카오 coord2RegionCode) 값을 시작값으로 옮김",
            **fix_sources(inp["fixes"]),
        },
        "generatedAt": gen,
    }


def fix_sources(fixes):
    """고침 출처 요약(manifest externalSources). source 의 'overture <릴리스>[ point]'·'android <커밋>' 을
    센다. seeded·accepted(빌드가 적용한 고침)만 센다. overture 의 pointCoords 는 고친 좌표가 Overture
    장소 점 좌표 그대로인 고침 수(source 끝이 point)다 — 그 좌표를 이 레포와 산출물이 다시 배포한다."""
    over, points, android = Counter(), Counter(), Counter()
    for f in fixes:
        if f["status"] not in pm.APPLIED:
            continue
        for part in f["source"].split(" · "):
            w = part.split()
            if len(w) >= 2 and w[0] == "overture":
                over[w[1]] += 1
                if w[2:] == ["point"]:
                    points[w[1]] += 1
            if len(w) >= 2 and w[0] == "android":
                android[w[1]] += 1
    out = {}
    if over:
        out["overture"] = {"releases": dict(sorted(over.items())), "theme": "places",
                           "url": "https://overturemaps.org"}
        if points:
            out["overture"]["pointCoords"] = dict(sorted(points.items()))
    if android:
        out["android"] = {"repo": "OREUM-IT/yuramit-android",
                          "commits": dict(sorted(android.items()))}
    return out


def dirty_inputs(root):
    """커밋 안 된 입력 변경(git status). git 이 없으면 []."""
    try:
        out = subprocess.run(["git", "-C", root, "status", "--porcelain", "--", "places",
                              "data/mapping", "data/derived/categories.json",
                              "data/derived/popularity.json"],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [l for l in out.splitlines() if l.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_build",
                                 description="장소 정본 → places.json v2 · 웹 · analytics 투영")
    ap.add_argument("--check", action="store_true",
                    help="쓰지 않고 커밋된 data/derived 와 바이트가 같은지만 본다")
    ap.add_argument("--out", help="data/derived 대신 쓸 폴더(결정성 확인용)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    root = pm.ROOT
    dirty = dirty_inputs(root)
    if dirty:
        msg = f"커밋 안 된 입력 변경 {len(dirty)}건: " + ", ".join(d[3:] for d in dirty[:5])
        if os.environ.get("CI"):
            sys.exit(msg + "\n  CI 에서는 작업 트리가 깨끗해야 빌드한다.")
        print(f"  ⚠️ {msg} (로컬이라 경고만 한다)")
    try:
        files, rows, inp = produce(root)
    except BuildError as e:
        sys.exit(str(e))
    out_dir = a.out or pm.DERIVED
    man_path = os.path.join(out_dir, "places.manifest.json")
    prev = pm.read_json(man_path) if os.path.exists(man_path) else None
    files["places.manifest.json"] = pm.js_json(manifest(files, rows, inp, root, prev)).encode()

    if a.check:
        stale = []
        for rel, b in files.items():
            p = os.path.join(pm.DERIVED, rel)
            if not os.path.exists(p) or pm.read_bytes(p) != b:
                stale.append(rel)
        if stale:
            sys.exit(f"커밋된 산출물이 입력과 다릅니다({len(stale)}개): {', '.join(stale[:8])}\n"
                     "  `make places` 를 돌리고 산출물을 같이 커밋하세요.")
        print(f"산출물 {len(files)}개가 입력과 같습니다.")
        return
    for rel, b in sorted(files.items()):
        pm.atomic_write(os.path.join(out_dir, rel), b)
    st = Counter(r["status"] for r in rows)
    fx = Counter(f["status"] for f in inp["fixes"])
    print(f"장소 정본 {len(rows)}행 = active {st['active']} + merged {st['merged']} + "
          f"removed {st['removed']} · 고침 {dict(fx)}")
    print(f"  web {sum(1 for k in files if k.startswith('web/'))}개 · analytics "
          f"{sum(1 for k in files if k.startswith('analytics/'))}개 · inputsSha "
          f"{json.loads(files['places.manifest.json'])['inputsSha'][:12]}")
    print(f"완료 → {out_dir}")


if __name__ == "__main__":
    main()
