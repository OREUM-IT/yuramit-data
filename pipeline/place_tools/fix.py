# -*- coding: utf-8 -*-
"""고침 한 줄을 places/fixes.csv 에 더한다. was 는 지금 산출값으로 자동으로 채운다.

    python -m pipeline.place_tools.fix --id nax26 --field coord \\
        --set '{"lat": 37.2818, "lng": 127.0346}' --source "카카오맵 확인" \\
        --evidence "주소 기준 좌표 · https://place.map.kakao.com/…" [--status accepted]
    make place-fix ID=nax26 FIELD=coord SET='{"lat":…}' SOURCE=… EVIDENCE=…

규칙(설계 '고침층'):
  - was 는 지금 빌드 값이다(직접 적지 않는다). 그래서 빌드의 'was 대조' 가 처음부터 맞는다
  - set 의 키는 field 가 고칠 수 있는 키여야 한다(place_build.FIELD_KEYS)
  - evidence 는 한 줄 요약과 출처 URL 만 적는다. private 레포 원문·Overture 원문은 옮기지 않는다
  - 기본 상태는 pending(산출물에 영향 없음). 사람이 판정하면 accepted 로 적는다
  - active 가 아닌 장소에는 새 accepted 를 넣을 수 없다. 되살리기는 --field status
    --set '{"status": "active"}' 로만 한다
  - 빼기(master.csv 에 status=removed·removedReason·removedAt)를 하는 장소에 accepted 고침이
    있으면, 그 고침이 빼기 전 것이라는 기록 행을 함께 남긴다:
    --field status --set '{"status": "removed"}' --status history (was 는 active 로 적힌다).
    합치기는 place-merge 가 이 기록 행을 스스로 남긴다
  - 더한 결과가 빌드·불변식(place_build.validate)을 통과하지 못하면 쓰지 않는다
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone

from .. import place_build, place_model as pm


def today():
    return datetime.now(timezone(timedelta(hours=9))).date().isoformat()


def make_fix(rows, fixes, pid, field, new, source, evidence, status="pending",
             precision="", by="", date=None):
    """새 고침 행. 잘못된 요청이면 ValueError."""
    cur = {r["id"]: r for r in rows}.get(pid)
    if cur is None:
        raise ValueError(f"원장에 없는 id: {pid}")
    keys = place_build.FIELD_KEYS.get(field)
    if keys is None:
        raise ValueError(f"모르는 field: {field} (가능: {', '.join(place_build.FIELD_KEYS)})")
    if not new or not set(new) <= keys:
        raise ValueError(f"{field} 로 고칠 수 있는 키는 {sorted(keys)} 다: {sorted(new)}")
    if status not in pm.FIX_STATUSES:
        raise ValueError(f"모르는 상태: {status}")
    if not source.strip() or not evidence.strip():
        raise ValueError("source 와 evidence 는 비울 수 없다")
    if "\n" in evidence:
        raise ValueError("evidence 는 한 줄 요약이다")
    was = {k: cur[k] for k in new}
    if field == "status":
        record = (status == "history" and cur["status"] == "removed"
                  and new == {"status": "removed"})
        if record:
            was = {"status": "active"}      # 빼기 기록: active → removed 가 이 fixId 에서 일어났다
        elif not (cur["status"] == "removed" and new == {"status": "active"}):
            raise ValueError("상태 고침은 뺀 장소 되살리기(removed → active)와 빼기 기록"
                             "(master.csv 를 removed 로 바꾼 뒤 set removed, status=history)만 된다")
    elif status == "accepted" and cur["status"] != "active":
        raise ValueError(f"{pid} 는 {cur['status']} 라 accepted 고침을 넣을 수 없다")
    if was == new:
        raise ValueError(f"지금 값과 같다: {was}")
    return {"fixId": max((f["fixId"] for f in fixes), default=0) + 1, "id": pid,
            "field": field, "was": was, "set": new, "source": source.strip(),
            "evidence": evidence.strip(), "precision": precision, "status": status,
            "decidedBy": by, "decidedAt": date or today(), "review": ""}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.fix")
    ap.add_argument("--id", required=True)
    ap.add_argument("--field", required=True, choices=sorted(place_build.FIELD_KEYS))
    ap.add_argument("--set", required=True, help="새 값 JSON (예: '{\"lat\": 37.1, \"lng\": 127.2}')")
    ap.add_argument("--source", required=True)
    ap.add_argument("--evidence", required=True, help="한 줄 요약 · 출처 URL")
    ap.add_argument("--status", default="pending", choices=pm.FIX_STATUSES)
    ap.add_argument("--precision", default="", choices=("", "exact", "approx"))
    ap.add_argument("--by", default="", help="판정한 사람")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    inp = place_build.load_inputs()
    try:
        rows = place_build.build(inp)
        fix = make_fix(rows, inp["fixes"], a.id, a.field, json.loads(a.set), a.source,
                       a.evidence, a.status, a.precision, a.by)
    except (ValueError, place_build.BuildError) as e:
        sys.exit(f"고침을 더하지 못했습니다: {e}")
    print(f"fix {fix['fixId']} {fix['id']} {fix['field']}: {fix['was']} → {fix['set']} "
          f"({fix['status']})")
    problem = place_build.validate(dict(inp, fixes=inp["fixes"] + [fix]))
    if problem:
        sys.exit(f"이 고침을 넣으면 빌드·불변식을 통과하지 못해 쓰지 않습니다.\n{problem}")
    if a.dry:
        print("--dry: fixes.csv 는 그대로")
        return
    pm.write_fixes(inp["fixes"] + [fix])
    print("places/fixes.csv 에 더했다. `make places` 로 산출물을 다시 만든다.")


if __name__ == "__main__":
    main()
