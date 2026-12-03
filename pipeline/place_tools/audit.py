# -*- coding: utf-8 -*-
"""장소 정본 점검. 불변식을 돌리고, 병합 후보·대기 고침을 보고하고, 소비자 파일과 대조한다.

    python -m pipeline.place_tools.audit                         # 불변식 + 보고
    python -m pipeline.place_tools.audit --web <웹 클론> [--ref REF]   # 웹 파일과 바이트 대조
    python -m pipeline.place_tools.audit --analytics <analysis 폴더>  # analytics 파일과 대조

--web 은 data/derived/web/* 투영이 웹 <REF> 파일과 바이트까지 같은지 본다. 섞인 파일
(regions·names·course)은 정본 몫을 뽑아 비교하고, 투영을 웹 파일에 합친 결과가 웹 파일과
같은지도 본다(6단계 pull-places 가 할 일을 미리 해 본다). 다르면 종료 코드 1.

--analytics 는 tour-places.csv 를 id·이름·좌표·지역 기준으로 비교한다(4단계 확인 (2)).
中文·日本語·카테고리·권역 차이는 결정(공식 이름만, catFinal)에 따른 것이라 세기만 한다. English 는
1단계와 같은 규칙(공식 이름 또는 사람이 고친 이름, 아니면 한국어 이름)이라 시작값에서는 차이가 없다.
행 순서 차이(rowOrder: 자리를 옮긴 행과 '원래 자리→투영 자리'. 투영은 웹 장소 순서다)도 세기만 한다.
"""
import argparse
import csv
import io
import json
import os
import subprocess
import sys
from collections import Counter

from .. import place_build, place_checks as chk, place_model as pm, project


def compare_web(files, web, ref, theme_owned):
    """[(파일, 같음?, 합친 파일 같음?, 메모)]"""
    out = []
    for rel, (target, _) in project.WEB_TARGETS.items():
        r = subprocess.run(["git", "-C", web, "show", f"{ref}:{target}"], capture_output=True)
        if r.returncode != 0:
            out.append((rel, False, False, f"웹에 {target} 가 없다"))
            continue
        raw = r.stdout
        mine = files[rel]
        same = project.web_reference(rel, raw, theme_owned) == mine
        merged = project.merge_into_web(rel, mine, raw) == raw
        out.append((rel, same, merged, f"{len(mine):,} B, 웹 sha256 {pm.sha256_bytes(raw)[:12]}"))
    return out


def read_tour(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def row_order(mine, ref):
    """행 순서 차이 요약. 두 목록에 같이 있는 id 중 순서를 지킨 가장 긴 줄(LIS) 밖의 행을
    '자리를 옮긴 행' 으로 센다. 7단계에서 analytics 파일을 바꿀 때 diff 에 나올 행이다."""
    pos = {i: k for k, i in enumerate(ref)}
    seq = [(pos[i], k, i) for k, i in enumerate(mine) if i in pos]
    tails, idx, prev = [], [], [None] * len(seq)
    for n, (p, _, _) in enumerate(seq):           # 가장 긴 증가 부분열(patience)
        lo, hi = 0, len(tails)
        while lo < hi:
            mid = (lo + hi) // 2
            if tails[mid] < p:
                lo = mid + 1
            else:
                hi = mid
        if lo == len(tails):
            tails.append(p)
            idx.append(n)
        else:
            tails[lo], idx[lo] = p, n
        prev[n] = idx[lo - 1] if lo else None
    keep, n = set(), idx[-1] if idx else None
    while n is not None:
        keep.add(n)
        n = prev[n]
    moved = [(i, p, k) for n, (p, k, i) in enumerate(seq) if n not in keep]
    return {"same": mine == ref, "moved": len(moved),
            "rows": [f"{i}({p}→{k})" for i, p, k in moved[:20]]}


def compare_analytics(files, folder):
    """tour-places.csv 대조 요약과 나머지 파일 바이트 대조."""
    mine = {r["id"]: r for r in csv.DictReader(io.StringIO(
        files["analytics/tour-places.csv"].decode("utf-8-sig")))}
    ref = read_tour(os.path.join(folder, "tour-places.csv"))
    out = {"ids": {"mine": len(mine), "ref": len(ref), "same": set(mine) == set(ref),
                   "onlyMine": sorted(set(mine) - set(ref))[:10],
                   "onlyRef": sorted(set(ref) - set(mine))[:10]}}
    diff = Counter()
    examples = {}
    both = sorted(set(mine) & set(ref))
    for i in both:
        a, b = mine[i], ref[i]
        for col in project.TOUR_COLUMNS[1:]:
            if col in ("위도", "경도"):
                same = float(a[col]) == float(b[col])
                if same and a[col] != b[col]:
                    diff[f"{col}(표기만 다름)"] += 1
            else:
                same = a[col] == b[col]
            if not same:
                diff[col] += 1
                examples.setdefault(col, (i, a[col][:40], b[col][:40]))
    out["columns"] = dict(sorted(diff.items()))
    out["examples"] = examples
    out["rowOrder"] = row_order(list(mine), list(ref))
    for rel in ("analytics/place_aliases.csv", "analytics/place_signgu.json",
                "analytics/place_tombstones.csv"):
        p = os.path.join(folder, os.path.basename(rel))
        if os.path.exists(p):
            raw = pm.read_bytes(p)
            if raw == files[rel]:
                out[rel] = "바이트 같음"
            else:
                same_data = (json.loads(raw) == json.loads(files[rel]) if rel.endswith(".json")
                             else list(csv.reader(io.StringIO(raw.decode("utf-8-sig")))) ==
                             list(csv.reader(io.StringIO(files[rel].decode("utf-8-sig")))))
                out[rel] = "내용 같음(바이트 다름)" if same_data else "다름"
        else:
            out[rel] = "없음"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.audit")
    ap.add_argument("--web", help="웹 클론(얕아도 된다)")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--analytics", help="analytics analysis 폴더")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        files, rows, inp = place_build.produce()
    except place_build.BuildError as e:
        sys.exit(str(e))
    st = Counter(r["status"] for r in rows)
    print(f"불변식 통과 · 원장 {len(rows)} = active {st['active']} + merged {st['merged']} + "
          f"removed {st['removed']}")
    fx = Counter((f["field"], f["status"]) for f in inp["fixes"])
    print(f"  고침 {dict(sorted(fx.items()))}")
    cands = chk.merge_candidates(rows)
    print(f"  병합 후보(정규화 이름 같고 {chk.MERGE_HINT_M:.0f}m 안) {len(cands)}쌍"
          + (f": {cands[:5]}" if cands else ""))
    failed = False
    if a.web:
        theme_owned = {t["id"] for t in inp["theme"] if t["owner"] == "theme"}
        res = compare_web(files, a.web, a.ref, theme_owned)
        print(f"\n웹 {a.ref} 와 대조 (투영 파일 / 웹 파일에 합친 결과)")
        for rel, same, merged, note in res:
            print(f"  {'같음' if same else '다름'} / {'같음' if merged else '다름'}  {rel}  {note}")
            failed |= not (same and merged)
        print(f"  → 다른 파일 {sum(1 for r in res if not (r[1] and r[2]))}개")
    if a.analytics:
        res = compare_analytics(files, a.analytics)
        print(f"\nanalytics {a.analytics} 와 대조")
        print(json.dumps(res, ensure_ascii=False, indent=1))
        ids_ok = res["ids"]["same"]
        core = [c for c in ("이름(한국어)", "위도", "경도", "지역") if res["columns"].get(c)]
        print(f"  → id 집합 {'같음' if ids_ok else '다름'}, 이름·좌표·지역 차이 "
              f"{sum(res['columns'].get(c, 0) for c in ('이름(한국어)', '위도', '경도', '지역'))}건, "
              f"자리를 옮긴 행 {res['rowOrder']['moved']}개(웹 장소 순서로 바뀜)")
        failed |= not ids_ok or bool(core)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
