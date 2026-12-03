# -*- coding: utf-8 -*-
"""같은 장소 두 id 를 합친다(웹 merge-same-places.mjs 를 옮긴 것).

    python -m pipeline.place_tools.merge --keep kdx26 --drop nax701 --reason "…" [--dry]
    make place-merge KEEP=kdx26 DROP=nax701 REASON="…"

합치기는 네 가지를 함께 한다(설계 ③):
  1. drop 의 status 를 merged 로 바꾸고 aliases.csv 에 한 줄을 더한다
     (drop 을 keep 으로 가리키던 옛 별칭도 새 keep 으로 다시 매겨 연쇄를 편다)
  2. 값을 옮긴다(mergePlace): n·hrs·open/close·vz 는 keep 에 없을 때만, yt·k100·un·bf 는 OR,
     off 는 둘 다 목록 밖일 때만. 옮긴 값은 fixes.csv 에 accepted 고침(source=merge)으로 남긴다.
     popRank 는 빌드가 별칭을 풀어 keep 에 최솟값으로 붙인다
  3. 상세(mergeDetail): keep 의 빈 칸만 drop 값으로 채운다(설명은 언어별, ct·rs 는 OR). drop 의 공식
     중일 이름은 고침(fixes.csv field=name 의 nameZh·nameJa)을 얹은 값이다 — 비운 이름은 옮기지 않는다
  4. id 키 층: lists/*.csv 의 id·placeIds 를 keep 으로 다시 매긴다. 테마 목록(theme.csv)은
     웹 테마 파일이 그 id 를 계속 쓰므로 owner=theme 로 바꾼다(설계 ⑩).
     같은 좌표 허용목록(allow/coord-duplicates.csv)에서는 drop 을 뺀다(active 만 묶음을 이룬다)
그리고 fixes.csv 에 drop 의 상태 기록 행(field=status, active → merged, status=history)을 남긴다.
그 앞의 drop accepted 고침은 '합치기 전에 받은 고침' 으로 그대로 둔다([고침층]).

쓰기 전에 바뀐 입력으로 빌드·불변식(place_build.validate)을 돌린다. 통과하지 못하면 아무것도
쓰지 않고 멈춘다. lists/*.csv 는 원래 줄바꿈(CRLF)·BOM 을 지켜 다시 쓴다.
"""
import argparse
import os
import sys

from .. import place_build, place_model as pm
from .fix import today

MOVE_TEXT = ("n", "hrs", "open", "close")


def merge_place(keep, drop):
    """keep 으로 옮길 값 [(field, {키: 새 값})]. keep 은 바꾸지 않는다(웹 mergePlace 와 같은 규칙)."""
    text, badge = {}, {}
    if keep["n"] is None and drop["n"] is not None:
        text["n"] = drop["n"]
    if not keep["hrs"] and drop["hrs"]:
        text["hrs"] = drop["hrs"]
    if keep["open"] is None and drop["open"] is not None:
        text["open"], text["close"] = drop["open"], drop["close"]
    for k in ("yt",):
        if drop[k] and not keep[k]:
            text[k] = True
    if keep["off"] and not drop["off"]:
        text["off"] = False
    if not keep["vz"] and drop["vz"]:
        badge["vz"] = drop["vz"]
    for k in ("k100", "un", "bf"):
        if drop[k] and not keep[k]:
            badge[k] = True
    out = []
    if text:
        out.append(("text", text))
    if badge:
        out.append(("badge", badge))
    if not keep["pickCity"] and keep["locKo"]:
        out.append(("pickCity", {"pickCity": keep["locKo"]}))
    return out


def merge_detail(keep, drop):
    """웹 mergeDetail: keep 의 빈 칸만 drop 값으로. desc 는 언어별, ct·rs 는 OR."""
    out = dict(keep or {})
    for k, v in (drop or {}).items():
        if k == "desc" and isinstance(v, dict):
            d = dict(out.get("desc") or {})
            for lang, text in v.items():
                if not d.get(lang):
                    d[lang] = text
            out["desc"] = d
        elif k in ("ct", "rs"):
            if v:
                out[k] = True
        elif out.get(k) in (None, ""):
            out[k] = v
    return out


def rekey_cell(cell, drop, keep):
    ids = cell.split()
    if drop not in ids:
        return cell
    new = []
    for i in ids:
        i = keep if i == drop else i
        if i not in new:
            new.append(i)
    return " ".join(new)


def plan(inp, keep_id, drop_id, reason, source, date, check=True):
    """합치기 결과(새 master·aliases·fixes·details·lists). 잘못된 요청이면 ValueError.

    check=False 는 여러 쌍을 잇달아 합치는 도구(place_tools.android)가 쓴다. 중간 상태는 검사하지
    않고, 부른 쪽이 마지막에 한 번 place_build.validate 를 돌려야 한다.
    """
    by = {r["id"]: r for r in inp["master"]}
    keep, drop = by.get(keep_id), by.get(drop_id)
    if keep is None or drop is None:
        raise ValueError(f"원장에 없는 id: {keep_id if keep is None else drop_id}")
    if keep_id == drop_id:
        raise ValueError("keep 과 drop 이 같다")
    for r, name in ((keep, "keep"), (drop, "drop")):
        if r["status"] != "active":
            raise ValueError(f"{name} {r['id']} 는 {r['status']} 다(active 끼리만 합친다)")
    rows = place_build.build(inp)
    cur = {r["id"]: r for r in rows}
    master = [dict(r) for r in inp["master"]]
    for r in master:
        if r["id"] == drop_id:
            r["status"] = "merged"
    aliases = [dict(a, keep=keep_id) if a["keep"] == drop_id else dict(a)
               for a in inp["aliases"]]
    aliases.append({"drop": drop_id, "keep": keep_id, "reason": reason,
                    "source": source, "decidedAt": date})
    aliases.sort(key=lambda a: a["drop"])
    fixes = list(inp["fixes"])
    for field, new in merge_place(cur[keep_id], cur[drop_id]):
        fixes.append({"fixId": max((f["fixId"] for f in fixes), default=0) + 1,
                      "id": keep_id, "field": field,
                      "was": {k: cur[keep_id][k] for k in new}, "set": new,
                      "source": f"merge {drop_id}", "evidence": f"{drop_id} 를 합치며 옮긴 값: {reason}",
                      "precision": "", "status": "accepted", "decidedBy": "merge",
                      "decidedAt": date, "review": ""})
    details = dict(inp["details"])
    # drop 의 상세는 고친 공식 중일 이름을 얹은 값으로 본다(고침으로 비운 이름을 keep 에 옮기지 않는다)
    drop_detail = place_build.effective_details([cur[drop_id]], inp["details"]).get(drop_id)
    details[keep_id] = merge_detail(details.get(keep_id), drop_detail)
    fixes.append({"fixId": max((f["fixId"] for f in fixes), default=0) + 1,
                  "id": drop_id, "field": "status", "was": {"status": "active"},
                  "set": {"status": "merged"}, "source": f"merge → {keep_id}",
                  "evidence": f"{keep_id} 로 합쳤다: {reason}", "precision": "",
                  "status": "history", "decidedBy": "merge", "decidedAt": date,
                  "review": ""})
    lists = {}
    for name, rows_ in inp["lists"].items():
        new_rows = []
        for row in rows_:
            row = dict(row)
            if name == "theme":
                if row["id"] == drop_id:
                    row["owner"] = "theme"
            else:
                for col in ("id", "placeIds"):
                    if row.get(col):
                        row[col] = rekey_cell(row[col], drop_id, keep_id)
            new_rows.append(row)
        lists[name] = new_rows
    dups = [dict(a) for a in inp["allow"]["coord-duplicates"] if a["id"] != drop_id]
    size = {}
    for a in dups:
        size[a["group"]] = size.get(a["group"], 0) + 1
    dups = [a for a in dups if size[a["group"]] > 1]       # 혼자 남은 묶음은 묶음이 아니다
    out = {"master": master, "aliases": aliases, "fixes": fixes, "details": details,
           "lists": lists, "coordDuplicates": dups}
    problem = place_build.validate(applied(inp, out)) if check else None
    if problem:
        raise ValueError(f"합친 결과가 빌드·불변식을 통과하지 못해 쓰지 않습니다.\n{problem}")
    return out


def applied(inp, out):
    """plan() 결과를 반영한 load_inputs() 꼴의 입력."""
    allow = dict(inp["allow"], **{"coord-duplicates": out["coordDuplicates"]})
    return dict(inp, master=out["master"], aliases=out["aliases"], fixes=out["fixes"],
                details=out["details"], lists=out["lists"], theme=out["lists"]["theme"],
                allow=allow)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.merge")
    ap.add_argument("--keep", required=True)
    ap.add_argument("--drop", required=True)
    ap.add_argument("--reason", required=True, help="같은 장소로 본 까닭(한 줄)")
    ap.add_argument("--source", default="place_tools.merge")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    inp = place_build.load_inputs()
    try:
        out = plan(inp, a.keep, a.drop, a.reason, a.source, today())
    except (ValueError, place_build.BuildError) as e:
        sys.exit(f"합치지 못했습니다: {e}")
    moved = [f for f in out["fixes"][len(inp["fixes"]):] if f["id"] == a.keep]
    print(f"{a.keep} ← {a.drop}: 옮길 값 {[(f['field'], f['set']) for f in moved]}")
    if a.dry:
        print("--dry: places/ 는 그대로")
        return
    pm.write_master(out["master"])
    pm.write_csv(pm.ALIASES, pm.ALIAS_COLUMNS, out["aliases"])
    pm.write_fixes(out["fixes"])
    pm.write_details(out["details"], [r["id"] for r in out["master"]])
    for name, rows in out["lists"].items():
        path = os.path.join(pm.LISTS, f"{name}.csv")
        if rows != inp["lists"][name]:
            pm.rewrite_csv(path, rows)
    if out["coordDuplicates"] != inp["allow"]["coord-duplicates"]:
        pm.rewrite_csv(os.path.join(pm.ALLOW, "coord-duplicates.csv"), out["coordDuplicates"])
    print("썼다. `make places` 로 산출물을 다시 만든다.")


if __name__ == "__main__":
    main()
