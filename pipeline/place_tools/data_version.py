# -*- coding: utf-8 -*-
"""소비자(웹·analytics)가 받은 장소 파일 옆에 둘 DATA_VERSION.json 을 만든다.

    python -m pipeline.place_tools.data_version --consumer web --tag places-v2026.12.02
    python -m pipeline.place_tools.data_version --consumer analytics --tag … --check <폴더>

DATA_VERSION.json = {tag, commit, inputsSha, files{소비자 쪽 경로: sha256}} (설계 '출처').
manifest 는 자기를 담은 커밋 sha 를 적을 수 없어서, 태그·커밋은 받는 쪽이 적는다.
files 의 sha256 은 data/derived 의 투영 파일 해시다. 웹이 키 단위로 합치는 파일
(regions·names·course)은 투영 파일 해시를 그대로 적는다 — 받은 쪽은 pull 할 때 같은
투영 파일을 내려받아 이 해시로 확인한다.

--check <폴더> 는 그 폴더 아래 같은 경로의 파일을 다시 해시해 DATA_VERSION 과 맞는지 본다
(설계 '소비자 고정' 불변식, 6·7단계 CI 가 쓴다).
"""
import argparse
import json
import os
import subprocess
import sys

from .. import place_model as pm, project

ANALYTICS_TARGETS = {rel: f"analysis/{os.path.basename(rel)}" for rel in project.ANALYTICS_FILES}


def targets(consumer):
    if consumer == "web":
        return {rel: tgt for rel, (tgt, _) in project.WEB_TARGETS.items()}
    if consumer == "analytics":
        return dict(ANALYTICS_TARGETS)
    raise ValueError(f"모르는 소비자: {consumer}")


def data_version(manifest, consumer, tag, commit):
    files = {}
    for rel, tgt in sorted(targets(consumer).items()):
        meta = manifest["files"][f"data/derived/{rel}"]
        files[rel] = {"target": tgt, "sha256": meta["sha256"]}
    return {"tag": tag, "commit": commit, "inputsSha": manifest["inputsSha"], "files": files}


def check(dv, folder):
    """폴더 안 투영 파일(data/derived 와 같은 상대 경로)을 다시 해시해 다른 것 목록."""
    bad = []
    for rel, meta in dv["files"].items():
        p = os.path.join(folder, rel)
        if not os.path.exists(p) or pm.sha256_file(p) != meta["sha256"]:
            bad.append(rel)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.data_version")
    ap.add_argument("--consumer", required=True, choices=("web", "analytics"))
    ap.add_argument("--tag", required=True, help="data 태그(예: places-v2026.12.02)")
    ap.add_argument("--commit", help="태그 커밋. 없으면 HEAD")
    ap.add_argument("--check", metavar="DIR", help="DIR 아래 투영 파일 해시를 대조한다")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    commit = a.commit or subprocess.run(["git", "-C", pm.ROOT, "rev-parse", "HEAD"],
                                        capture_output=True, text=True).stdout.strip()
    man = pm.read_json(os.path.join(pm.DERIVED, "places.manifest.json"))
    dv = data_version(man, a.consumer, a.tag, commit)
    if a.check:
        bad = check(dv, a.check)
        if bad:
            sys.exit(f"DATA_VERSION 과 다른 파일 {len(bad)}개: {', '.join(bad)}")
        print(f"{len(dv['files'])}개 파일이 DATA_VERSION 과 같다")
        return
    sys.stdout.write(pm.js_json(dv))


if __name__ == "__main__":
    main()
