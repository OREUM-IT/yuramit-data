# -*- coding: utf-8 -*-
"""수기 장소 표(CSV)를 장소 정본에 더한다(웹 add-manual-places.mjs, analytics add_manual_places.py 를 옮긴 것).

    python -m pipeline.place_tools.add <표.csv> [--apply]
    make place-add CSV=<표.csv> [APPLY=1]

표 열: region(도시) · ko · en · cat · lat · lng · signgu · desc · descEn · nearOk · source · coord
      · placeId(선택: 이미 있는 장소로 고정)

판정 순서(analytics 1단계 리뷰에서 정한 규칙과 같다):
  1. placeId 핀       표에 적힌 id. 합친 id 는 남긴 장소로, 모르는 id·뺀 id 는 오류
  2. 계산한 id        ctm+sha1(region|ko) 가 원장에 있으면 그 장소(합쳤으면 남긴 장소)
  3. 뺀 장소(묘비)    계산한 id 가 같은 도시·이름의 removed 면 넣지 않고 되살리기를 제안한다
                     (fix --field status). 도시·이름이 다르면 다른 장소라 6 의 |n 규칙으로 새 id
  4. 같은 이름        같은 도시·정규화 이름이 같은 active 장소가 1km 안이면 그 장소, 1km 밖이면 '확인 필요'
  5. 위치 대조        250m 안, 또는 1km 안에서 이름 글자쌍이 절반 넘게 겹치면 기존 장소(nearOk=1 이면 건너뜀)
  6. 신규             id 는 처음 넣을 때 한 번만 계산한다. 원장의 다른 장소와 겹치면 sha1(region|ko|n)
'확인 필요' 행이 있으면 --apply 는 아무것도 쓰지 않고 종료 코드 1 로 멈춘다. 더한 결과가
빌드·불변식(place_build.validate)을 통과하지 못해도 쓰지 않는다.
처음 좌표 대조(표의 옛 좌표로 기존 장소를 찾는 것)는 하지 않는다 — 지금 좌표와 이번 행만 본다.
"""
import argparse
import os
import re
import shutil
import statistics
import sys

from .. import place_build, place_checks as chk, place_model as pm
from .fix import today

SAME_SPOT_M = 250
NEAR_SPOT_M = 1000
NEAR_SPOT_OVERLAP = 0.5


def spot_name(v):
    v = re.sub(r"\[.*?\]|\(.*?\)", "", v or "")
    v = re.sub(r"[\s·]", "", v)
    v = re.sub(r"(해수욕장|해안)$", "해변", v)
    return re.sub(r"(전통시장|재래시장)$", "시장", v)


def name_overlap(a, b):
    def pairs(s):
        n = spot_name(s)
        return [n[i:i + 2] for i in range(len(n) - 1)]
    x, y = pairs(a), pairs(b)
    if not x or not y:
        return 0
    rest, hit = list(y), 0
    for p in x:
        if p in rest:
            hit += 1
            rest.remove(p)
    return 2 * hit / (len(x) + len(y))


def judge(rows_csv, places, cities):
    """표 행마다 판정 [(행, 판정, id, 메모)]. places 는 place_build.build() 결과(원장 전 행)."""
    by = {r["id"]: r for r in places}
    macro = pm.macro_of(cities)
    active = [r for r in places if r["status"] == "active"]
    live = list(active)
    taken = set(by)
    fresh = set()                           # 이번 표에서 새로 계산한 id
    out = []
    for row in rows_csv:
        ko, region = (row.get("ko") or "").strip(), (row.get("region") or "").strip()
        try:
            lat, lng = float(row["lat"]), float(row["lng"])
        except (KeyError, TypeError, ValueError):
            out.append((row, "건너뜀", None, "빈 이름·도시·좌표"))
            continue
        if not ko or not region:
            out.append((row, "건너뜀", None, "빈 이름·도시"))
            continue
        pin = (row.get("placeId") or "").strip()
        if pin:
            r = by.get(pin)
            if r is None or r["status"] == "removed":
                out.append((row, "오류", pin, "모르는 id" if r is None else "뺀 장소 id 로 고정했다"))
            else:
                out.append((row, "기존(핀)", r["aliasOf"] or pin, ""))
            continue
        cid = pm.manual_id(region, ko)
        r = by.get(cid)
        if r is not None and r["status"] == "active":
            out.append((row, "기존(id)", cid, ""))
            continue
        if r is not None and r["status"] == "merged":
            out.append((row, "기존(별칭)", r["aliasOf"], f"{cid} 는 합친 id"))
            continue
        if r is not None and r["status"] == "removed" and (r["locKo"], r["ko"]) == (region, ko):
            out.append((row, "뺀 장소(묘비)", cid,
                        f"되살리려면 fix --id {cid} --field status --set '{{\"status\": \"active\"}}'"))
            continue
        # (removed 인데 도시·이름이 다르면 다른 장소다. 아래에서 |n 을 붙여 새 id 를 만든다)
        if cid in fresh:
            out.append((row, "건너뜀", cid, "표 안 중복"))
            continue
        same = [p for p in active if p["locKo"] == region
                and chk.norm_name(p["ko"]) == chk.norm_name(ko)]
        if same:
            p = min(same, key=lambda p: pm.meters(lat, lng, p["lat"], p["lng"]))
            d = pm.meters(lat, lng, p["lat"], p["lng"])
            if d <= NEAR_SPOT_M:
                out.append((row, "기존(이름)", p["id"], f"{d:.0f}m"))
            else:
                out.append((row, "확인 필요", p["id"],
                            f"같은 이름이 {d / 1000:.1f}km 떨어져 있다. 같은 곳이면 placeId, "
                            "다른 곳이면 이름을 구별되게 고친다"))
            continue
        if region not in macro:
            out.append((row, "오류", None, f"도시 등록부(cities.json)에 없는 도시 {region}"))
            continue
        if (row.get("nearOk") or "").strip() != "1":
            best, best_d = None, float("inf")
            for p in live:
                d = pm.meters(lat, lng, p["lat"], p["lng"])
                if d > NEAR_SPOT_M or d >= best_d:
                    continue
                if d > SAME_SPOT_M and name_overlap(ko, p["ko"]) < NEAR_SPOT_OVERLAP:
                    continue
                best, best_d = p, d
            if best:
                out.append((row, "기존(위치)", best["id"], f"{best['ko']} {best_d:.0f}m"))
                continue
        n, pid = 0, cid
        while pid in taken:                 # 원장의 다른 장소와 겹치면 결정적으로 다시 계산
            n += 1
            pid = pm.manual_id(region, ko, n)
        taken.add(pid)
        fresh.add(cid)
        live.append({"id": pid, "ko": ko, "lat": lat, "lng": lng})
        out.append((row, "신규", pid, ""))
    return out


def new_rows(verdicts, places, cities, csv_name, line_of):
    """신규 판정 행 → (master 행, 상세) 목록."""
    active = [r for r in places if r["status"] == "active"]
    med = {}
    for cat in {r["cat"] for r in active}:
        v = sorted(r["min"] for r in active if r["cat"] == cat and r["min"] is not None)
        med[cat] = v[len(v) // 2] if len(v) % 2 else round(statistics.mean(v[len(v) // 2 - 1:
                                                                              len(v) // 2 + 1]))
    macro = pm.macro_of(cities)
    top = max(r["order"] for r in places)
    out = []
    for row, verdict, pid, _ in verdicts:
        if verdict != "신규":
            continue
        top += 1
        region, ko = row["region"].strip(), row["ko"].strip()
        cat = (row.get("cat") or "").strip() or "heal"
        signgu = (row.get("signgu") or "").strip()
        m = {c: None for c in pm.MASTER_COLUMNS}
        m.update({
            "id": pid, "status": "active", "order": top, "block": "added", "ko": ko,
            "en": (row.get("en") or "").strip() or ko, "nameEnSource": "official",
            "locKo": region, "regionEn": cities["cities"].get(region, {}).get("en", ""),
            "catApp": cat, "lat0": float(row["lat"]), "lng0": float(row["lng"]),
            "min": med.get(cat, 60), "hrs": "", "yt": False, "youtubeId": "", "off": True,
            "k100": False, "un": False, "bf": False, "auto": False, "macro": macro[region],
            "pickCity": region, "vz": "", "signgu": signgu if re.fullmatch(r"\d{5}", signgu) else "",
            "contentId": "", "firstSeen": today(), "removedReason": "", "removedAt": "",
            "removedIn": "", "originKind": "manual", "originFile": f"places/manual/{csv_name}",
            "originRow": line_of[id(row)], "originCommit": "",
        })
        src = (row.get("source") or "").strip() or "수기 장소 표"
        coord = (row.get("coord") or "").strip() or f"좌표 수기 입력(지도 검증 필요, {today()})"
        desc = {"ko": (row.get("desc") or "").strip() or f"{region} 수기 추가 장소"}
        if (row.get("descEn") or "").strip():
            desc["en"] = row["descEn"].strip()
        out.append((m, {"desc": desc, "src": {"ko": f"{src} · {coord}"}}))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.add")
    ap.add_argument("csv")
    ap.add_argument("--apply", action="store_true", help="판정대로 places/ 에 쓴다")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    inp = place_build.load_inputs()
    try:
        places = place_build.build(inp)
    except place_build.BuildError as e:
        sys.exit(str(e))
    rows = pm.read_csv_rows(a.csv)
    line_of = {id(r): k + 2 for k, r in enumerate(rows)}
    verdicts = judge(rows, places, inp["cities"])
    count = {}
    for row, v, pid, note in verdicts:
        count[v] = count.get(v, 0) + 1
        if v != "기존(id)":
            print(f"  {v:8} {pid or '-':12} {row.get('region', '')} {row.get('ko', '')} {note}")
    act = sum(1 for r in places if r["status"] == "active")
    new = new_rows(verdicts, places, inp["cities"], os.path.basename(a.csv), line_of)
    print(f"표 {len(rows)}행 {count} · 장소 {act} → {act + len(new)}곳")
    bad = [v for _, v, _, _ in verdicts if v in ("확인 필요", "오류")]
    if bad:
        sys.exit(f"확인 필요·오류 {len(bad)}행이 있어 쓰지 않습니다.")
    if not a.apply or not new:
        print("--apply 없이 돌렸거나 새 장소가 없어 places/ 는 그대로")
        return
    master = inp["master"] + [m for m, _ in new]
    details = dict(inp["details"], **{m["id"]: d for m, d in new})
    problem = place_build.validate(dict(inp, master=master, details=details))
    if problem:
        sys.exit(f"더한 결과가 빌드·불변식을 통과하지 못해 쓰지 않습니다.\n{problem}")
    pm.write_master(master)
    pm.write_details(details, [r["id"] for r in master])
    dst = os.path.join(pm.MANUAL, os.path.basename(a.csv))
    if os.path.abspath(a.csv) != os.path.abspath(dst):
        shutil.copyfile(a.csv, dst)
    print(f"썼다(신규 {len(new)}곳, 표는 places/manual/ 에 보관). `make places` 로 산출물을 만든다.")


if __name__ == "__main__":
    main()
