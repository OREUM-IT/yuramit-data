# -*- coding: utf-8 -*-
"""장소 정본 시작값을 뜬다. places/ 와 data/mapping/cities.json 을 만든다(4단계, 한 번).

    python -m pipeline.place_tools.seed --web <웹 전체 이력 클론> --ref <웹 커밋> \\
        [--poc <PoC 클론> --poc-ref f44eb97] [--data-ref 38a55ba] [--mcd-ref ac9eb34]

읽는 것(설계 '4단계 (a)'):
  - 웹 <ref> 의 장소 파일과 scripts/data 표. 화면에 쓰이는 값(n·이름·좌표·체류·운영시간·배지·
    auto·vz·macro·pickCity·signgu·상세)은 웹 값을 시작값으로 쓴다
  - 웹 전체 이력. id 원장(ledger.py), 합치거나 뺀 id 의 '마지막으로 배포된 값',
    좌표 고침 사슬(처음 좌표 → … → 지금 좌표)을 여기서 얻는다. **얕은 클론이면 멈춘다**
  - 이 레포 <data-ref> 의 data/derived/places.json. 웹에 없는 계약 전용 필드
    (block·order·listNo·regionEn·catApp·youtubeId)만 가져온다. 맥도날드 9곳은 <mcd-ref>
  - (선택) PoC <poc-ref> 의 Tour Planner.dc.html. 처음 좌표가 PoC 값과 같은지 대조만 한다

쓰는 것: places/{master.csv, details.jsonl, aliases.csv, fixes.csv, lists/*, manual/*,
review/bed0775-13.csv, web-layout.json, seed.json}, data/mapping/cities.json

시작값을 다시 뜨면 그 뒤에 사람이 고친 places/ 내용은 덮인다. 그래서 places/master.csv 가 이미 있으면
--force 없이는 멈추고, --force 를 줘도 입력이 시작값을 뜬 직후와 다르면(seed.json inputsSha ≠ 지금,
예: 8단계 Android 흡수·합치기·고침 뒤) 멈춘다(refuse_reseed). 정말 처음부터 다시 뜨려면 places/master.csv 를
먼저 지운다. 예외로 places/manual/*.csv 에 사람이 고정한 placeId 핀은 (region, ko) 로 옮겨 붙인다(carry_pins).
"""
import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter

from .. import place_build, place_model as pm
from .ledger import (PLANNER, History, build_ledger, compare_with_web, current_state,
                     git, kst_date, merge_reasons_at, require_full_history, show_json)

WEB_URL = "https://github.com/OREUM-IT/yuramit-frontend/commit/"
DATA_URL = "https://github.com/OREUM-IT/yuramit-data/commit/"

# 웹 places.json 한 행의 기본 키 순서(course/places.ts Place + macro·pickCity, 값이 있으면 vz·popRank)
PLACE_KEYS = ("id", "n", "ko", "en", "locKo", "cat", "lat", "lng", "min", "hrs", "open",
              "close", "yt", "off", "k100", "un", "bf", "auto", "macro", "pickCity")
LIST_FILES = {               # places/lists/<새 이름> ← 웹 scripts/data/<원래 이름>
    "k100.csv": "k100-list.csv",
    "unesco.csv": "unesco-list.csv",
    "open-tourism.csv": "open-tourism-list.csv",
    "notes.csv": "place-notes.csv",
    "popular-manual.csv": "popular-manual.csv",
}
BED0775 = "bed0775"


def show_text(repo, ref, path):
    r = subprocess.run(["git", "-C", repo, "show", f"{ref}:{path}"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"{repo} {ref}:{path} 를 읽지 못했습니다: {r.stderr.decode().strip()}")
    return r.stdout


def parse_csv_bytes(b):
    return list(csv.DictReader(io.StringIO(b.decode("utf-8").lstrip("﻿"))))


def same_coord(csv_row, c):
    """수기 표 행의 좌표가 c(lat, lng)와 같은가. 표는 '37.50' 처럼 적기도 해서 수로 비교한다."""
    try:
        return (float(csv_row.get("lat")), float(csv_row.get("lng"))) == (c[0], c[1])
    except (TypeError, ValueError):
        return False


def subject(repo, sha):
    return git(repo, "log", "-1", "--format=%s", sha).strip()


def one_line(s):
    return " ".join((s or "").split())


def default_keys(p):
    keys = list(PLACE_KEYS)
    if "vz" in p:
        keys.append("vz")
    if "popRank" in p:
        keys.append("popRank")
    return keys


def macro_order_exceptions(rows):
    """기본 키 순서와 다른 행 {id: [키…]} — 과거 병합이 pickCity 를 popRank 뒤에 붙인 행."""
    return {p["id"]: list(p) for p in rows if list(p) != default_keys(p)}


def poc_coords(poc, ref):
    """PoC ref 의 Tour Planner.dc.html 좌표 {id: (lat, lng)} (대조용)."""
    from .. import places as legacy
    html = show_text(poc, ref, "Tour Planner.dc.html")
    with tempfile.NamedTemporaryFile("wb", suffix=".html", delete=False) as f:
        f.write(html)
        path = f.name
    try:
        return {p["id"]: (p["lat"], p["lng"]) for p in legacy.extract(path)}
    finally:
        os.unlink(path)


def manual_rows(web, ref):
    """웹 scripts/data/*-places.csv 각 행의 ctm id → [(파일, 줄 번호, 행)]."""
    # same-places.csv 는 장소 추가 표가 아니라 합치기 표다(aliases.csv 로 옮긴다)
    names = sorted(n for n in git(web, "ls-tree", "--name-only", ref, "scripts/data/").split()
                   if re.search(r"-places(-\d+)?\.csv$", n) and not n.endswith("/same-places.csv"))
    out, files = {}, {}
    for path in names:
        raw = show_text(web, ref, path)
        files[os.path.basename(path)] = raw
        for k, r in enumerate(parse_csv_bytes(raw)):
            ko, region = (r.get("ko") or "").strip(), (r.get("region") or "").strip()
            if ko and region:
                out.setdefault(pm.manual_id(region, ko), []).append(
                    (os.path.basename(path), k + 2, r))
    return out, files


def carry_pins(name, raw, manual_dir=pm.MANUAL):
    """웹 수기 표 raw(바이트)에 지금 places/manual/<name> 의 placeId 핀을 옮겨 붙인 바이트.

    웹 표에는 placeId 열이 없어서, 시작값을 다시 뜨면 사람이 고정한 행(보물 표 7행 등)이
    사라지고 place-add 가 새 id 를 낸다. 그래서 (region, ko) 로 핀을 찾아 placeId 열을 끝에
    붙인다. 핀이 없으면 웹 바이트 그대로다. 웹 표가 이미 placeId 열을 가지면 웹 값을 쓴다.
    옮기지 못한 핀(웹 표에서 그 행이 사라짐)이 있거나 웹 표를 같은 바이트로 다시 쓸 수 없으면 멈춘다.
    """
    path = os.path.join(manual_dir, name)
    if not os.path.exists(path):
        return raw
    old = pm.read_csv_rows(path)
    pins = {}
    for r in old:
        pid = (r.get("placeId") or "").strip()
        if pid:
            pins.setdefault(((r.get("region") or "").strip(), (r.get("ko") or "").strip()),
                            []).append(pid)
    if not pins:
        return raw
    text = raw.decode("utf-8")
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    eol = "\r\n" if "\r\n" in text.split("\n", 1)[0] + "\n" else "\n"
    rows = list(csv.reader(io.StringIO(text[len(bom):], newline="")))
    if "placeId" in rows[0]:
        return raw
    buf = io.StringIO()
    csv.writer(buf, lineterminator=eol).writerows(rows)
    if bom + buf.getvalue() != text:
        sys.exit(f"{name}: 웹 표를 같은 바이트로 다시 쓸 수 없어 placeId 핀 {sum(map(len, pins.values()))}개를 "
                 "옮기지 못합니다. 웹 표에 placeId 열을 먼저 더하세요")
    ri, ki = rows[0].index("region"), rows[0].index("ko")
    out = [rows[0] + ["placeId"]]
    for r in rows[1:]:
        key = (r[ri].strip(), r[ki].strip()) if len(r) > max(ri, ki) else None
        got = pins.get(key)
        out.append(r + [got.pop(0) if got else ""])
    lost = [f"{k[0]}|{k[1]}={v}" for k, vs in pins.items() for v in vs]
    if lost:
        sys.exit(f"{name}: placeId 핀 {len(lost)}개를 옮길 행이 웹 표에 없습니다: {', '.join(lost[:5])}")
    buf = io.StringIO()
    csv.writer(buf, lineterminator=eol).writerows(out)
    return (bom + buf.getvalue()).encode("utf-8")


def ledger_digest(master):
    """원장 행 목록의 id 순서·order 해시. seed.json 'ledger' 와 테스트가 같은 식을 쓴다."""
    return {"count": len(master),
            "idsSha256": pm.sha256_bytes("\n".join(r["id"] for r in master).encode()),
            "orderSha256": pm.sha256_bytes(
                "".join(f"{r['id']}\t{r['order']}\n" for r in master).encode())}


def build_cities(web, ref, regions, place_counts):
    names = parse_csv_bytes(show_text(web, ref, "scripts/data/city-names.csv"))
    manual = json.loads(show_text(web, ref, "scripts/data/manual-regions.json"))
    return {
        "note": ("유람잇 도시 등록부. 권역(regions)·도시(cities: en·lat·lng)·도시 이름(names)은 웹 "
                 "regions.json · scripts/data/city-names.csv · manual-regions.json 에서 옮겼다. "
                 "countOrder 는 웹 regions.json placeCounts 의 키 순서다(새 도시는 끝에 붙는다). "
                 "관문·출발지(hubs·origins)는 12단계까지 웹에 둔다."),
        "regions": regions["regions"],
        "cities": regions["cities"],
        "names": {r["ko"]: {k: r[k] for k in ("en", "zh", "ja", "es", "source")} for r in names},
        "manualCities": list(manual.get("cities", {})),
        "countOrder": list(place_counts),
    }


def refuse_reseed(root=pm.ROOT):
    """places/ 가 시작값을 뜬 뒤 고쳐졌으면 그 까닭(글), 아니면 None.

    seed.json 의 inputsSha 는 시작값을 뜬 직후의 입력 해시다. 지금 입력 해시와 다르면 그 뒤에 사람이
    고친 것(고침·합치기·8단계 Android 흡수 등)이 있고, 다시 뜨면 웹 <ref> 값으로 덮여 사라진다.
    master.csv 가 없으면(사람이 일부러 지웠으면) 막지 않는다.
    """
    master = os.path.join(root, "places", "master.csv")
    seed_path = os.path.join(root, "places", "seed.json")
    if not (os.path.exists(master) and os.path.exists(seed_path)):
        return None
    recorded = pm.read_json(seed_path).get("inputsSha")
    now = place_build.inputs_sha(root)[0]
    if not recorded or now == recorded:
        return None
    return (f"places/ 가 시작값을 뜬 뒤 고쳐졌습니다(inputsSha {now[:12]} ≠ 시작값 {recorded[:12]}).\n"
            "  다시 뜨면 그 뒤 고침(8단계 Android 흡수·합치기·고침 등)이 웹 시작값으로 덮여 사라집니다.\n"
            "  정말 처음부터 다시 뜨려면 places/master.csv 를 먼저 지우고(git rm) 돌리세요.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.seed",
                                 description="웹·data·PoC 에서 장소 정본 시작값을 뜬다")
    ap.add_argument("--web", required=True, help="웹 전체 이력 클론")
    ap.add_argument("--ref", required=True, help="시작값을 뜰 웹 커밋")
    ap.add_argument("--data-ref", default="38a55ba", help="계약 필드를 읽을 이 레포 커밋")
    ap.add_argument("--mcd-ref", default="ac9eb34",
                    help="맥도날드 9곳 계약 필드를 읽을 이 레포 커밋(426a540 에서 빠지기 전)")
    ap.add_argument("--poc", help="PoC(Tour-Navigator-App) 클론. 처음 좌표 대조용")
    ap.add_argument("--poc-ref", default="f44eb97")
    ap.add_argument("--force", action="store_true", help="places/master.csv 가 있어도 덮어쓴다")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)

    if os.path.exists(pm.MASTER) and not a.force:
        sys.exit("places/master.csv 가 이미 있습니다. 시작값을 다시 뜨면 사람이 고친 내용이 덮입니다.\n"
                 "  정말 다시 뜨려면 --force 를 주세요.")
    why = refuse_reseed()
    if why:
        sys.exit(why)
    require_full_history(a.web)
    web_sha = git(a.web, "rev-parse", a.ref).strip()
    print(f"웹 {web_sha[:7]} 이력을 읽습니다…")
    hist = History(a.web, web_sha)
    state = current_state(a.web, web_sha)
    reasons = merge_reasons_at(a.web, web_sha)
    ledger, problems = build_ledger(hist, state, reasons)
    diff = compare_with_web(ledger, state["ledger"])
    if problems or diff:
        sys.exit("원장이 웹 place-ledger.json 과 맞지 않아 멈춥니다:\n  "
                 + "\n  ".join((problems + diff)[:20]))

    get = lambda name: show_json(a.web, web_sha, f"{PLANNER}/{name}")
    base, added = state["places"], state["added"]
    details, signgu = get("place-details.json"), get("signgu.json")
    regions = get("regions.json")
    names_en = show_json(a.web, web_sha, "src/features/translations/data/place-names.en.json")
    course = show_json(a.web, web_sha, "src/features/course/data/places.json")
    names_off = {l: show_json(a.web, web_sha, f"src/features/names/data/{l}.json")["places"]
                 for l in ("zh", "ja")}
    tombs = state["tombstones"]
    fixes_web = parse_csv_bytes(show_text(a.web, web_sha, "scripts/data/place-fixes.csv"))

    root = pm.ROOT
    data_now = {p["id"]: p for p in json.loads(
        show_text(root, a.data_ref, "data/derived/places.json"))["places"]}
    data_mcd = {p["id"]: p for p in json.loads(
        show_text(root, a.mcd_ref, "data/derived/places.json"))["places"]}
    cats = pm.read_json(os.path.join(pm.DERIVED, "categories.json"))
    cat_fix = {r["id"]: r["catOfficial"] for r in cats["places"] if r.get("apply")}

    cur = {p["id"]: p for p in base + added}
    web_pos = {p["id"]: k for k, p in enumerate(base + added)}
    csv_rows, manual_files = manual_rows(a.web, web_sha)
    # 사람이 places/manual/ 표에 고정한 placeId 핀을 옮겨 붙인다(쓰기 전에, 잃으면 멈춘다)
    manual_out = {name: carry_pins(name, raw) for name, raw in manual_files.items()}
    cities_en = {k: v.get("en", "") for k, v in regions["cities"].items()}

    # 마지막으로 배포된 상세·signgu·영어 이름표(합치거나 뺀 id)
    at_cache = {}

    def at(sha, rel):
        key = (sha, rel)
        if key not in at_cache:
            at_cache[key] = show_json(a.web, sha, rel) or {}
        return at_cache[key]

    master, det_out, chains, last_rows = [], {}, {}, {}
    for L in ledger:
        pid, st = L["id"], L["status"]
        if st == "active":
            row, sha = cur[pid], web_sha
            det = details.get(pid, {})
            sg = signgu.get(pid, "")
            en_src = "app" if pid in names_en else "official"
        else:
            sha, _, (fname, row, _) = hist.last_row(pid)
            det = at(sha, f"{PLANNER}/place-details.json").get(pid, {})
            sg = at(sha, f"{PLANNER}/signgu.json").get(pid, "")
            en_src = ("app" if pid in at(sha, "src/features/translations/data/place-names.en.json")
                      else "official")
        last_rows[pid] = (sha, row)
        contract = data_now.get(pid) or data_mcd.get(pid)
        chain = hist.coord_chain(pid) or [(row["lat"], row["lng"], sha, "")]
        chains[pid] = chain
        if (chain[-1][0], chain[-1][1]) != (row["lat"], row["lng"]):
            sys.exit(f"{pid}: 이력 마지막 좌표가 지금 값과 다릅니다 {chain[-1][:2]} ≠ "
                     f"{(row['lat'], row['lng'])}")
        loc = row.get("locKo") or ""
        if contract and contract.get("region") == loc:
            region_en = contract.get("regionEn") or ""
        else:
            region_en = cities_en.get(loc, "")
        if contract:
            origin = ("poc", "Tour Planner.dc.html", None, a.poc_ref)
        elif pid in csv_rows:
            hits = csv_rows[pid]
            pick = next((h for h in hits if same_coord(h[2], chain[0])), hits[0])
            origin = ("manual", f"places/manual/{pick[0]}", pick[1], web_sha[:7])
        else:
            s = L["firstSha"]
            fname0, _, k0 = hist.rows[next(c for c, _ in hist.commits if c.startswith(s))][pid]
            origin = ("web-history", f"{PLANNER}/{fname0}", k0 + 1, s)
        tomb = tombs.get(pid, {}) if st == "removed" else {}
        master.append({
            "id": pid, "status": st,
            "order": data_now[pid]["order"] if pid in data_now else None,
            "block": contract["block"] if contract else "added",
            "listNo": contract.get("listNo") if contract else None,
            "n": row.get("n"), "ko": row["ko"], "en": row.get("en") or "",
            "nameEnSource": en_src, "locKo": loc, "regionEn": region_en,
            "catApp": contract["catApp"] if contract else row["cat"],
            "lat0": chain[0][0], "lng0": chain[0][1],
            "min": row.get("min"), "hrs": row.get("hrs") or "",
            "open": row.get("open"), "close": row.get("close"),
            "yt": bool(row.get("yt")), "youtubeId": (contract or {}).get("youtubeId") or "",
            "off": bool(row.get("off")), "k100": bool(row.get("k100")),
            "un": bool(row.get("un")), "bf": bool(row.get("bf")),
            "auto": bool(row.get("auto")),
            "macro": row.get("macro") or "", "pickCity": row.get("pickCity") or "",
            "vz": row.get("vz") or "", "signgu": sg, "contentId": "",
            "firstSeen": L["firstSeen"],
            "removedReason": tomb.get("reason", ""), "removedAt": tomb.get("removedAt", ""),
            "removedIn": tomb.get("removedIn", ""),
            "originKind": origin[0], "originFile": origin[1], "originRow": origin[2],
            "originCommit": origin[3],
        })
        det_out[pid] = det

    # order: data 의 0~3108 은 그대로, 나머지는 끝에 붙인다(맥도날드 → 지금 추가 장소 웹 순서 → 그 밖)
    top = max(r["order"] for r in master if r["order"] is not None)
    rest = [r for r in master if r["order"] is None]
    rest.sort(key=lambda r: (0 if r["id"] in data_mcd else 1 if r["status"] == "active" else 2,
                             data_mcd[r["id"]]["order"] if r["id"] in data_mcd
                             else web_pos.get(r["id"], 0), r["id"]))
    for k, r in enumerate(rest, top + 1):
        r["order"] = k
    by = {r["id"]: r for r in master}

    # 검사: 분류(catApp + TourAPI 교정)가 웹 cat 과 같아야 한다
    bad_cat = [pid for pid, p in cur.items()
               if cat_fix.get(pid, by[pid]["catApp"]) != p["cat"]]
    if bad_cat:
        sys.exit(f"분류가 웹과 다릅니다: {bad_cat[:10]}")

    # ── 고침 사슬 ──────────────────────────────────────────────────────────
    fx_by = {r["id"]: r for r in fixes_web}
    fixes = []
    for pid, chain in chains.items():
        for k in range(1, len(chain)):
            (la0, ln0, _, _), (la1, ln1, src, iso) = chain[k - 1], chain[k]
            last = k == len(chain) - 1
            f = fx_by.get(pid)
            if (last and f and (f.get("lat") or "").strip()
                    and (float(f["lat"]), float(f["lng"])) == (la1, ln1)):
                ev = f"{one_line(f.get('reason'))} (웹 scripts/data/place-fixes.csv)"
            else:
                ev = f"{one_line(subject(a.web, src))} · {WEB_URL}{src}"
            fixes.append({"id": pid, "field": "coord", "was": {"lat": la0, "lng": ln0},
                          "set": {"lat": la1, "lng": ln1}, "source": f"web {src[:7]}",
                          "evidence": ev, "precision": "", "status": "seeded",
                          "decidedBy": "web", "decidedAt": kst_date(iso), "_iso": iso})
    fixes.sort(key=lambda r: (r["_iso"], r["id"]))

    def first_change(pid, keys):
        """첫 부모 줄기에서 keys 값이 바뀐 마지막 변화 (was, set, sha, iso). 없으면 None."""
        prev, out = None, None
        for sha, iso in hist.first_parent:
            hit = hist.rows[sha].get(pid)
            if not hit:
                continue
            v = {k: hit[1].get(k) for k in keys}
            if prev is not None and v != prev:
                out = (prev, v, sha, iso)
            prev = v
        return out

    hist_rows = []
    for f in fixes_web:
        pid = f["id"]
        reason = one_line(f.get("reason"))
        if (f.get("lat") or "").strip() and len(chains[pid]) == 1:
            c = {"lat": by[pid]["lat0"], "lng": by[pid]["lng0"]}
            hist_rows.append({"id": pid, "field": "coord", "was": c, "set": c,
                              "source": "web scripts/data/place-fixes.csv",
                              "evidence": f"{reason} (처음 들어올 때 이미 이 좌표)",
                              "status": "history", "decidedAt": ""})
        if (f.get("city") or "").strip():
            ch = first_change(pid, ("locKo", "pickCity", "macro"))
            p = cur[pid]
            now = {"locKo": p["locKo"], "pickCity": p["pickCity"], "macro": p["macro"]}
            was, src, iso = (ch[0], ch[2], ch[3]) if ch else (now, web_sha, "")
            hist_rows.append({"id": pid, "field": "region", "was": was, "set": now,
                              "source": f"web {src[:7]}", "evidence":
                              f"{reason} (웹 scripts/data/place-fixes.csv)",
                              "status": "history", "decidedAt": kst_date(iso) if iso else ""})
        for k in ("ko", "en"):
            if (f.get(k) or "").strip():
                ch = first_change(pid, (k,))
                now = {k: cur[pid][k]}
                was, src, iso = (ch[0], ch[2], ch[3]) if ch else (now, web_sha, "")
                hist_rows.append({"id": pid, "field": "name", "was": was, "set": now,
                                  "source": f"web {src[:7]}", "evidence":
                                  f"{reason or '이름 고침'} (웹 scripts/data/place-fixes.csv)",
                                  "status": "history",
                                  "decidedAt": kst_date(iso) if iso else ""})

    # data bed0775: 주소와 어긋난 좌표 13곳. 웹 값과 다르면 pending, 같으면 history
    before = {p["id"]: p for p in json.loads(
        show_text(root, f"{BED0775}^", "data/derived/places.json"))["places"]}
    after = {p["id"]: p for p in json.loads(
        show_text(root, BED0775, "data/derived/places.json"))["places"]}
    bed_sha = git(root, "rev-parse", BED0775).strip()
    bed_date = kst_date(git(root, "log", "-1", "--format=%cI", BED0775).strip())
    bed_ev = f"{one_line(subject(root, BED0775))} · {DATA_URL}{bed_sha}"
    bed_ids = sorted(i for i in after if i in before and
                     (before[i]["lat"], before[i]["lng"]) != (after[i]["lat"], after[i]["lng"]))
    review = []
    for pid in bed_ids:
        p = cur.get(pid) or last_rows[pid][1]
        web_c = {"lat": p["lat"], "lng": p["lng"]}
        data_c = {"lat": after[pid]["lat"], "lng": after[pid]["lng"]}
        same = web_c == data_c
        hist_rows.append({"id": pid, "field": "coord", "was": web_c, "set": data_c,
                          "source": f"data {BED0775}", "evidence": bed_ev,
                          "status": "history" if same else "pending", "decidedAt": bed_date})
        review.append({"id": pid, "ko": p["ko"], "webLat": pm.json_number(web_c["lat"]),
                       "webLng": pm.json_number(web_c["lng"]),
                       "dataLat": pm.json_number(data_c["lat"]),
                       "dataLng": pm.json_number(data_c["lng"]),
                       "distanceM": round(pm.meters(web_c["lat"], web_c["lng"],
                                                    data_c["lat"], data_c["lng"])),
                       "status": "history" if same else "pending", "verdict": ""})

    out_fixes = []
    for k, r in enumerate(fixes + hist_rows, 1):
        r.pop("_iso", None)
        out_fixes.append({"fixId": k, "precision": "", "decidedBy": r.get("decidedBy") or
                          ("data" if r["source"].startswith("data") else "web"), **r})

    # ── 별칭 ────────────────────────────────────────────────────────────────
    alias_rows = []
    for L in ledger:
        if L["status"] != "merged":
            continue
        pid = L["id"]
        gone = None
        seen_once = False
        for sha, iso in hist.first_parent:
            if pid in hist.rows[sha]:
                seen_once, gone = True, None
            elif seen_once and gone is None:
                gone = (sha, iso)
        sha, iso = gone or (web_sha, "")
        alias_rows.append({"drop": pid, "keep": L["aliasOf"], "reason": L["reason"],
                           "source": f"web {sha[:7]} (scripts/data/same-places.csv)",
                           "decidedAt": kst_date(iso) if iso else ""})

    # ── 웹 바이트 재현용 순서 예외 ─────────────────────────────────────────
    layout = {
        "note": ("웹 파일을 바이트까지 같게 다시 쓰기 위한 순서 예외. 과거 병합"
                 "(merge-same-places.mjs)이 남긴 키 순서라 새 행에는 쓰지 않는다."),
        "placeKeyOrder": macro_order_exceptions(base + added),
        # names/data/{zh,ja}.json 의 places 키 순서. PoC 블록 순서(서울·부산·제주·영월·경주·
        # 거제·전국)에 병합 때 끝으로 옮겨진 9개가 붙어 있다. 여기 없는 새 id 는 order 순으로 뒤에 붙는다
        "officialNameOrder": {l: list(names_off[l]) for l in ("zh", "ja")},
    }
    for l in ("zh", "ja"):
        # 공식 이름은 상세의 zh·ja 와 같아야 한다
        if {i: details[i][l] for i in details if l in details[i]} != names_off[l]:
            sys.exit(f"names/data/{l}.json 과 place-details.json {l} 이 다릅니다")

    # ── 쓰기 ────────────────────────────────────────────────────────────────
    os.makedirs(pm.PLACES, exist_ok=True)
    pm.write_master(master)
    pm.write_details(det_out, [r["id"] for r in master])
    pm.write_csv(pm.ALIASES, pm.ALIAS_COLUMNS, alias_rows)
    pm.write_fixes(out_fixes)
    for new, old in LIST_FILES.items():
        pm.atomic_write(os.path.join(pm.LISTS, new), show_text(a.web, web_sha, f"scripts/data/{old}"))
    theme = [{"slug": slug, "seq": k + 1, "id": p["id"],
              "owner": "place" if by.get(p["id"], {}).get("status") == "active" else "theme"}
             for slug, lst in course.items() for k, p in enumerate(lst)]
    pm.write_csv(os.path.join(pm.LISTS, "theme.csv"), ("slug", "seq", "id", "owner"), theme)
    for name, raw in manual_out.items():
        pm.atomic_write(os.path.join(pm.MANUAL, name), raw)
    pm.write_csv(os.path.join(pm.REVIEW, "bed0775-13.csv"),
                 ("id", "ko", "webLat", "webLng", "dataLat", "dataLng", "distanceM", "status",
                  "verdict"), review)
    pm.atomic_write(pm.WEB_LAYOUT, pm.js_json(layout).encode())
    # 권역 면(검사용)은 웹 파일을 그대로 옮긴다
    shapes_raw = show_text(a.web, web_sha, f"{PLANNER}/region-shapes.json")
    pm.atomic_write(os.path.join(pm.ROOT, "data", "mapping", "region-shapes.json"), shapes_raw)
    # 허용목록: 시작값에 이미 있는 예외를 그대로 적는다(검토 전). 새 예외는 사람이 더한다
    now_rows = [{"id": p["id"], "status": "active", "ko": p["ko"], "lat": p["lat"],
                 "lng": p["lng"], "macro": p["macro"]} for p in base + added]
    cells = {}
    for p in now_rows:
        cells.setdefault((round(p["lat"], 5), round(p["lng"], 5)), []).append(p["id"])
    dup_rows = [{"group": f"g{k:02d}", "id": i, "reason": "웹 시작값에 있던 같은 좌표 묶음(검토 전)"}
                for k, ids in enumerate(sorted(sorted(v) for v in cells.values() if len(v) > 1), 1)
                for i in ids]
    pm.write_csv(os.path.join(pm.ALLOW, "coord-duplicates.csv"), ("group", "id", "reason"),
                 dup_rows)
    from .. import place_checks as chk
    shape_bad = chk.region_shapes(now_rows, json.loads(shapes_raw), set())
    shape_rows = [{"id": b.split()[0], "reason": "웹 시작값에서 다른 권역 면 안(검토 전): "
                   + b.split(": ", 1)[1]} for b in shape_bad]
    pm.write_csv(os.path.join(pm.ALLOW, "region-shapes.csv"), ("id", "reason"), shape_rows)
    pm.write_csv(os.path.join(pm.ALLOW, "pickcity.csv"), ("id", "reason"),
                 [{"id": p["id"], "reason": "웹 시작값에서 pickCity ≠ locKo(검토 전)"}
                  for p in base + added if p["pickCity"] != p["locKo"]])
    pm.atomic_write(pm.CITIES, pm.js_json(
        build_cities(a.web, web_sha, regions, regions["placeCounts"])).encode())

    # ── 대조와 출처 ─────────────────────────────────────────────────────────
    report = Counter()
    poc = poc_coords(a.poc, a.poc_ref) if a.poc else {}
    for r in master:
        if r["originKind"] == "poc" and poc:
            same = poc.get(r["id"]) == (r["lat0"], r["lng0"])
            report["처음 좌표 = PoC " + a.poc_ref if same else "처음 좌표 ≠ PoC " + a.poc_ref] += 1
        elif r["originKind"] == "manual":
            hit = next(h for h in csv_rows[r["id"]] if f"places/manual/{h[0]}" == r["originFile"])
            same = same_coord(hit[2], (r["lat0"], r["lng0"]))
            report["처음 좌표 = 수기 표" if same else "처음 좌표 ≠ 수기 표(지금 표 값은 고친 뒤 값)"] += 1
        report[f"origin {r['originKind']}"] += 1
    status_counts = Counter(r["status"] for r in master)
    fix_counts = Counter((f["field"], f["status"]) for f in out_fixes)
    web_files = {}
    for rel in ("src/features/planner/data/places.json",
                "src/features/planner/data/added-places.json",
                "src/features/planner/data/place-details.json",
                "src/features/planner/data/signgu.json",
                "src/features/planner/data/place-aliases.json",
                "src/features/planner/data/place-ledger.json",
                "src/features/planner/data/place-tombstones.json",
                "src/features/planner/data/regions.json",
                "src/features/translations/data/place-names.en.json",
                "src/features/names/data/zh.json", "src/features/names/data/ja.json",
                "src/features/course/data/places.json"):
        web_files[rel] = pm.sha256_bytes(show_text(a.web, web_sha, rel))
    # 투영 파일과 같은 꼴로 뽑은 웹 파일의 sha256. 테스트가 data/derived/web/* 와 비교한다
    # ([시작값 동치]: 시작값을 뜬 뒤 accepted 고침이 없으면 투영은 이 값과 같아야 한다)
    from .. import project
    theme_owned = {t["id"] for t in theme if t["owner"] == "theme"}
    projection = {rel: pm.sha256_bytes(project.web_reference(
        rel, show_text(a.web, web_sha, target), theme_owned))
        for rel, (target, _) in project.WEB_TARGETS.items()}
    seed = {
        "note": "places/ 시작값을 뜬 기록. 이 파일은 seed.py 만 쓴다.",
        "web": {"repo": "OREUM-IT/yuramit-frontend", "commit": web_sha, "fullHistory": True,
                "historyCommits": len(hist.commits), "files": web_files,
                "projection": projection},
        "data": {"contract": git(root, "rev-parse", a.data_ref).strip(),
                 "mcdonalds": git(root, "rev-parse", a.mcd_ref).strip(), "bed0775": bed_sha},
        "poc": {"repo": "TourLabOrganization/Tour-Navigator-App", "commit": a.poc_ref,
                "compared": bool(poc)},
        "counts": {"total": len(master), **{s: status_counts[s] for s in pm.STATUSES},
                   "fixes": {f"{k[0]}/{k[1]}": v for k, v in sorted(fix_counts.items())},
                   "aliases": len(alias_rows), "manualFiles": len(manual_files),
                   "themeRows": len(theme)},
        # 시작 원장(master.csv 앞 count 행)의 id 순서와 order. 테스트가 git 없이 '지우거나 바꾸지
        # 않았다' 를 본다. idsSha256 은 웹 data.test.ts SEED.sha256 과 같은 식(id 를 \n 으로 이음)이다
        "ledger": ledger_digest(master),
        # 시작값을 뜬 직후의 place_build 입력 해시. 지금 입력이 이 값과 같을 때만 테스트가
        # web/* 을 웹 파일과 바이트로 대조한다([시작값 동치]). 그 뒤 변경은 웹 CI 의 pull·diff 가 본다
        "inputsSha": place_build.inputs_sha(pm.ROOT)[0],
        "checks": dict(sorted(report.items())),
    }
    pm.atomic_write(pm.SEED, pm.js_json(seed).encode())

    print(f"원장 {len(master)}행 {dict(status_counts)} · 별칭 {len(alias_rows)} · "
          f"고침 {len(out_fixes)}행 {dict(fix_counts)}")
    for k, v in sorted(report.items()):
        print(f"  {k}: {v}")
    print(f"  수기 표 {len(manual_files)}개 · 테마 목록 {len(theme)}행 · "
          f"키 순서 예외 {len(layout['placeKeyOrder'])}행 · 허용목록: 같은 좌표 "
          f"{len({r['group'] for r in dup_rows})}묶음, 권역 면 {len(shape_rows)}곳")
    print("완료 → places/, data/mapping/cities.json. 이어서 `make places` 로 빌드한다.")


if __name__ == "__main__":
    main()
