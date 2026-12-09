# -*- coding: utf-8 -*-
"""웹 전체 이력으로 장소 id 원장을 다시 만들고, 커밋된 원장과 대조한다.

    python -m pipeline.place_tools.ledger --web <웹 클론> [--ref <커밋>] [--also <파일> …]

원장은 develop·main 에 한 번이라도 들어간 플래너 장소 id 전부다(설계 ②). 웹 저장소의
`git log <ref> -- places.json added-places.json` 에 걸리는 모든 커밋에서 두 파일을 읽어
id 마다 처음·마지막으로 보인 커밋을 적는다. 그래서 **얕은 클론이면 멈춘다** — 이력이
잘리면 그 전에 있다 사라진 id(맥도날드 9곳 등)를 놓친다.

대조:
  - 웹에 커밋된 place-ledger.json(2단계)과 id·status·aliasOf·firstSeen·reason 이 같은가
  - places/master.csv 가 있으면 그 id 집합이 원장을 모두 담는가(원장은 줄지 않는다)
  - --also 로 준 파일(다른 저장소의 장소 파일)의 id 가 모두 원장 안에 있는가

seed.py 가 이 모듈의 scan_history() 로 '마지막으로 배포된 값' 과 좌표 고침 사슬을 얻는다.

합친 까닭은 웹 <ref> 의 scripts/data/same-places.csv 에서 읽는다. 웹은 9단계부터 합치기를 이 레포에서
받고(그 뒤 합친 28쌍은 그 표에 없다) 11단계에서 그 표를 지우므로, `make place-ledger` 는 기본 --ref 를
시작값 커밋(868ae22)으로 둔다.

웹 저장소: 웹 앱은 비공개 저장소 yuramit-web 으로 옮겼다(옛 공개 저장소 yuramit-frontend 는 동결). 868ae22 는
yuramit-frontend 의 커밋이라 --web 은 그 커밋이 든 전체 이력 클론이어야 한다 — 공개 yuramit-frontend 클론이나,
웹 이관 PR yuramit-web #31 이 머지 커밋 d6f5662 로 develop 에 들어간 뒤의 yuramit-web 클론. --ref 가 클론에 없으면 웹을 읽기 전에 멈춘다.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from .. import place_model as pm

PLANNER = "src/features/planner/data"
PLACE_FILES = (f"{PLANNER}/places.json", f"{PLANNER}/added-places.json")
KST = timezone(timedelta(hours=9))


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 실패: {r.stderr.strip()}")
    return r.stdout


def require_full_history(repo):
    """얕은 클론이면 멈춘다. 원장과 시작값은 전체 이력이 있어야 맞다."""
    if git(repo, "rev-parse", "--is-shallow-repository").strip() == "true":
        sys.exit(f"{repo} 는 얕은 클론입니다. 원장·시작값은 전체 이력이 있어야 만들 수 있습니다.\n"
                 "  전체 이력을 받은 웹 클론을 주세요(yuramit-web 은 비공개라 권한이 있어야 받습니다. 시작값 커밋\n"
                 "  868ae22 까지는 동결된 공개 저장소로도 됩니다: git clone https://github.com/OREUM-IT/yuramit-frontend.git.\n"
                 "  아직 올리지 않은 브랜치는 git fetch <로컬 클론> <브랜치> 로 더 받습니다).")


def require_ref(repo, ref):
    """ref 가 클론에 없으면 멈춘다. 기본 시작값 868ae22 는 yuramit-frontend 커밋이라 yuramit-web 에는 웹 이관
    PR yuramit-web #31 의 머지 커밋 d6f5662 뒤에만 있다."""
    if git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip():
        return
    sys.exit(f"{repo} 에 커밋 {ref} 가 없습니다. 시작값 868ae22 는 yuramit-frontend 의 커밋입니다 — 그 커밋이 든\n"
             "  전체 이력 클론(공개 yuramit-frontend, 또는 웹 이관 PR #31 머지(d6f5662) 뒤의 yuramit-web)을 주세요.")


def show_json(repo, sha, path):
    """커밋의 JSON 파일. 없거나 깨졌으면 None."""
    r = subprocess.run(["git", "-C", repo, "show", f"{sha}:{path}"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


def kst_date(iso):
    return datetime.fromisoformat(iso).astimezone(KST).date().isoformat()


class History:
    """웹 이력 한 번 훑은 결과.

    commits      [(sha, iso)] 오래된 것부터. `git log <ref> -- 장소 파일` 전부(옆 가지 포함)
    first_parent [(sha, iso)] 위 중 ref 의 첫 부모 줄기(develop 이 실제로 가졌던 상태)
    rows         {sha: {id: (파일 이름, 장소 dict, 파일 안 위치)}}
    """

    def __init__(self, repo, ref):
        self.repo, self.ref = repo, ref
        def log(*extra):
            out = git(repo, "log", "--format=%H %cI", *extra, ref, "--", *PLACE_FILES)
            return [tuple(x.split()) for x in reversed(out.split("\n")) if x.strip()]
        self.commits = log()
        # 머지 커밋은 기본 이력 단순화에서 빠진다. 첫 부모 줄기는 따로 묻는다
        self.first_parent = log("--first-parent")
        self.rows = {}
        for sha, _ in dict.fromkeys(self.commits + self.first_parent):
            got = {}
            for path in PLACE_FILES:
                data = show_json(repo, sha, path)
                if not isinstance(data, list):
                    continue
                name = os.path.basename(path)
                for k, p in enumerate(data):
                    if isinstance(p, dict) and p.get("id"):
                        got.setdefault(p["id"], (name, p, k))
            self.rows[sha] = got

    def seen(self):
        """{id: {firstSha, firstIso, lastSha, lastIso}} — 모든 커밋 기준."""
        out = {}
        for sha, iso in self.commits:
            for pid in self.rows[sha]:
                o = out.setdefault(pid, {"firstSha": sha, "firstIso": iso})
                o["lastSha"], o["lastIso"] = sha, iso
        return out

    def last_row(self, pid):
        """id 가 마지막으로 들어 있던 커밋과 그 행. 첫 부모 줄기를 먼저 본다."""
        for seq in (self.first_parent, self.commits):
            for sha, iso in reversed(seq):
                if pid in self.rows[sha]:
                    return sha, iso, self.rows[sha][pid]
        return None

    def coord_chain(self, pid):
        """첫 부모 줄기에서 본 좌표 변화 [(lat, lng, sha, iso), …]. 첫 항목이 처음 좌표다.

        옆 가지에서만 잠깐 있던 값(머지 전에 다시 바뀐 값)은 develop 에 배포된 적이 없어
        넣지 않는다. 각 변화의 sha 는 그 값을 처음 만든 커밋(옆 가지 포함)이다.
        """
        chain = []
        when = datetime.fromisoformat
        prev = None
        for sha, iso in self.first_parent:
            hit = self.rows[sha].get(pid)
            if not hit:
                continue
            c = (hit[1].get("lat"), hit[1].get("lng"))
            if chain and (chain[-1][0], chain[-1][1]) == c:
                prev = when(iso)
                continue
            src, src_iso = sha, iso
            if chain:   # 이 값을 처음 만든 커밋을 옆 가지에서 찾는다(앞 상태 뒤, 이 머지 전)
                for s2, i2 in self.commits:
                    if not (prev < when(i2) <= when(iso)):
                        continue
                    h2 = self.rows[s2].get(pid)
                    if h2 and (h2[1].get("lat"), h2[1].get("lng")) == c:
                        src, src_iso = s2, i2
                        break
            chain.append((c[0], c[1], src, src_iso))
            prev = when(iso)
        return chain


def current_state(repo, ref):
    """ref 의 장소·별칭·묘비·원장 파일."""
    get = lambda name: show_json(repo, ref, f"{PLANNER}/{name}")
    return {
        "places": get("places.json") or [],
        "added": get("added-places.json") or [],
        "aliases": get("place-aliases.json") or {},
        "tombstones": get("place-tombstones.json") or {},
        "ledger": get("place-ledger.json"),
    }


def build_ledger(hist, state, merge_reasons):
    """원장 행 [{id, status, aliasOf, firstSeen, reason, firstSha, lastSha}] (id 순)."""
    active = {p["id"] for p in state["places"] + state["added"]}
    aliases, tombs = state["aliases"], state["tombstones"]
    rows, problems = [], []
    for pid, s in sorted(hist.seen().items()):
        if pid in active:
            st, alias, reason = "active", "", ""
        elif pid in aliases:
            st, alias, reason = "merged", aliases[pid], merge_reasons.get(pid, "")
        elif pid in tombs:
            st, alias, reason = "removed", "", tombs[pid].get("reason", "")
        else:
            problems.append(f"{pid}: 장소에서 빠졌는데 별칭·묘비가 없다")
            st, alias, reason = "missing", "", ""
        rows.append({"id": pid, "status": st, "aliasOf": alias,
                     "firstSeen": kst_date(s["firstIso"]), "reason": reason,
                     "firstSha": s["firstSha"][:7], "lastSha": s["lastSha"][:7]})
    known = {r["id"] for r in rows}
    for pid in list(aliases) + list(tombs):
        if pid not in known:
            problems.append(f"{pid}: 이력에 없는 id 가 별칭·묘비에 있다")
    for pid in active - known:
        problems.append(f"{pid}: 지금 장소인데 이력에 없다")
    return rows, problems


def merge_reasons_at(repo, ref):
    r = subprocess.run(["git", "-C", repo, "show", f"{ref}:scripts/data/same-places.csv"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return {}
    text = r.stdout.lstrip("﻿")
    return {row["drop"].strip(): (row.get("reason") or "").strip()
            for row in csv.DictReader(text.splitlines())}


def compare_with_web(rows, web_ledger):
    """웹 place-ledger.json 과 다른 행. 없으면 []."""
    if web_ledger is None:
        return ["웹 place-ledger.json 이 없습니다"]
    keys = ("id", "status", "aliasOf", "firstSeen", "reason")
    mine = [{k: r[k] for k in keys} for r in rows]
    web_initial = [{k: r[k] for k in keys} for r in web_ledger]
    if mine == web_initial:
        return []
    a = {r["id"]: r for r in mine}
    b = {r["id"]: r for r in web_initial}
    out = [f"{i}: 웹 원장에만 있다" for i in sorted(set(b) - set(a))]
    out += [f"{i}: 이력에만 있다" for i in sorted(set(a) - set(b))]
    out += [f"{i}: {a[i]} ≠ 웹 {b[i]}" for i in sorted(set(a) & set(b)) if a[i] != b[i]]
    return out or ["행 순서가 다릅니다"]


def ids_in_file(path):
    """다른 저장소 장소 파일의 id. JSON(list·{places}·{slug: [..]}) 이나 CSV(id 열)."""
    if path.endswith(".csv"):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return {r["id"] for r in csv.DictReader(f)}
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, dict) and "places" in d and isinstance(d["places"], list):
        d = d["places"]
    if isinstance(d, dict):
        return {p["id"] for v in d.values() if isinstance(v, list) for p in v}
    return {p["id"] for p in d}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.ledger",
                                 description="웹 전체 이력으로 장소 id 원장을 다시 만들고 대조한다")
    ap.add_argument("--web", required=True,
                    help="웹 전체 이력 클론(yuramit-web, 비공개. 옛 yuramit-frontend 는 동결). --ref 가 든 클론이어야 "
                         "한다 — 시작값 868ae22 는 yuramit-frontend 커밋이라 yuramit-web 에는 웹 이관 PR #31 머지(d6f5662) 뒤에 있다")
    ap.add_argument("--ref", default="HEAD",
                    help="원장을 만들 커밋(기본 HEAD. make place-ledger 는 시작값 868ae22)")
    ap.add_argument("--also", action="append", default=[],
                    help="id 가 모두 원장 안에 있어야 하는 파일(여러 번)")
    ap.add_argument("--out", help="원장 행을 JSON 으로 쓸 곳(선택)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)

    require_full_history(a.web)
    require_ref(a.web, a.ref)
    hist = History(a.web, a.ref)
    state = current_state(a.web, a.ref)
    rows, problems = build_ledger(hist, state, merge_reasons_at(a.web, a.ref))
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"웹 {a.ref} 이력 커밋 {len(hist.commits)}개(첫 부모 {len(hist.first_parent)}개)"
          f" → 원장 {len(rows)}행 {counts}")
    diff = compare_with_web(rows, state["ledger"])
    print(f"  웹 place-ledger.json 과 대조: {'같음' if not diff else f'{len(diff)}건 다름'}")
    for d in diff[:20]:
        print(f"    {d}")
    known = {r["id"] for r in rows}
    if os.path.exists(pm.MASTER):
        master = {r["id"] for r in pm.read_master()}
        lost = sorted(known - master)
        print(f"  places/master.csv {len(master)}행: 원장에서 빠진 id {len(lost)}개"
              + (f" {lost[:10]}" if lost else ""))
        problems += [f"{i}: master.csv 에 없다" for i in lost]
    for path in a.also:
        miss = sorted(ids_in_file(path) - known)
        print(f"  {path}: 원장 밖 id {len(miss)}개" + (f" {miss[:10]}" if miss else ""))
        problems += [f"{i}: {path} 에만 있다" for i in miss]
    for p in problems[:20]:
        print(f"  ! {p}")
    if a.out:
        pm.atomic_write(a.out, (json.dumps(rows, ensure_ascii=False, indent=1) + "\n").encode())
    if problems or diff:
        sys.exit(1)


if __name__ == "__main__":
    main()
