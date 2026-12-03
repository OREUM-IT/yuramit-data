# -*- coding: utf-8 -*-
"""영상 IP 코스 5개 → 순서가 있는 장소 목록 JSON.

    python -m pipeline.courses          # make courses

앱의 핵심 화면이 "영상 속 장소를 순서대로 따라 걷기"라, 코스마다 **장소의 순번**이
있어야 한다. 장소 정본(places.json)에는 순서가 없어서 코스는 따로 원천을 둔다.

  장소 정본(places/)        전체 장소 — data/derived/places.json (make places)
  코스 원천 places/courses.jsonl  코스마다 장소의 순서 — 장소 id 는 정본과 같은 체계(jd1·jd2…)

코스 원천은 한 줄에 코스 장소 하나다: courseId·title·file(코스 화면) + seq·block·coursePlaceId·
nameKo·nameEn·catApp·lat·lng·stayMin·hours·youtubeId·videoTitle·sceneKo(코스 파일 값). 예전에는
PoC 앱(Tour-Navigator-App)의 코스별 `.dc.html` 5개를 APP_REPO 에서 읽었다. 2026-12-03 에 커밋된
courses.json 에서 이 값들만 그대로 옮겨(72행) PoC 레포 없이 돈다 — 같은 입력이면 courses.json 이
바이트까지 같다(tests/test_courses.py). 빈 문자열과 null 이 섞여 있어(youtubeId '' 1곳, videoTitle·
sceneKo null 23곳) CSV 가 아니라 JSONL 이다. 장소 정본 빌드의 입력이 아니므로 inputsSha 와 무관하다.

코스 파일의 id 는 정본 id 와 같다(72곳 모두 coursePlaceId == placeId). 그래서 id 로
바로 잇는다. 합친 id 는 별칭(place-aliases.json)을 풀어 남긴 장소로 잇는다.

산출: data/derived/courses.json
"""
import json
import os
import sys

from .common import DERIVED, ROOT, load_place_aliases, load_places

SOURCE = os.path.join(ROOT, "places", "courses.jsonl")

# 코스 원천 한 줄의 키. 앞 셋은 코스, 나머지는 courses.json places[] 에 이 순서로 나간다
COURSE_KEYS = ("courseId", "title", "file")
PLACE_KEYS = ("seq", "block", "coursePlaceId", "nameKo", "nameEn", "catApp", "lat", "lng",
              "stayMin", "hours", "youtubeId", "videoTitle", "sceneKo")

# 원천이 잘못 줄어 조용히 일부만 빠지지 않도록 최소 개수를 건다.
MIN_PER_COURSE = 3


def read_courses(path=None):
    """코스 원천 → [{courseId, title, file, places: [...]}] (파일에 처음 나온 코스 순서).

    장소는 seq 오름차순(같은 seq 는 파일 순서 그대로)이다. 키가 모자라거나 남으면 멈춘다.
    """
    path = path or SOURCE
    courses = {}
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if set(row) != set(COURSE_KEYS + PLACE_KEYS):
                sys.exit(f"{path}:{no}: 키가 다릅니다: {sorted(set(row) ^ set(COURSE_KEYS + PLACE_KEYS))}")
            c = courses.setdefault(row["courseId"], {k: row[k] for k in COURSE_KEYS} | {"places": []})
            if (c["title"], c["file"]) != (row["title"], row["file"]):
                sys.exit(f"{path}:{no}: {row['courseId']} 의 title·file 이 앞 줄과 다릅니다")
            c["places"].append({k: row[k] for k in PLACE_KEYS})
    for c in courses.values():
        c["places"].sort(key=lambda p: p["seq"])
    return list(courses.values())


def link_to_master(course_places, master, aliases=None):
    """코스 장소를 장소 정본 id 로 잇는다. master 는 active 행이다(load_places()).

    코스 파일 id 가 곧 정본 id 다. 합친 id 는 aliases 로 남긴 장소를 찾는다.
    정본에 없으면 placeId 가 None 으로 남고 개수에서 빠진다(출력으로 알 수 있다).
    """
    by = {m["id"]: m for m in master}
    aliases = aliases or {}
    linked = 0
    for p in course_places:
        p["placeId"] = None
        p["region"] = None
        best = by.get(aliases.get(p["coursePlaceId"], p["coursePlaceId"]))
        if best:
            p["placeId"] = best["id"]
            p["region"] = best["region"]
            # 정본의 교정 카테고리를 그대로 쓴다. 코스 파일의 cat 은 원본이다
            p["catFinal"] = best.get("catFinal") or best["catApp"]
            p["catFinalKo"] = best.get("catFinalKo")
            linked += 1
        p.setdefault("catFinal", p["catApp"])
        p.setdefault("catFinalKo", None)
    return linked


def build(source, master, aliases):
    """코스 원천 + 정본 active 행 + 별칭 → courses.json 문서와 코스별 (title, 장소 수, 연결 수, 지역)."""
    courses, report = [], []
    for c in source:
        places = [dict(p) for p in c["places"]]
        if len(places) < MIN_PER_COURSE:
            sys.exit(f"{c['courseId']}: 장소가 {len(places)}곳뿐입니다. 코스 원천(places/courses.jsonl)을 "
                     f"확인하세요.")
        linked = link_to_master(places, master, aliases)
        regions = sorted({p["region"] for p in places if p["region"]})
        courses.append({
            "courseId": c["courseId"],
            "title": c["title"],
            "file": c["file"],
            "regions": regions,
            "count": len(places),
            "stayMinSum": sum(p["stayMin"] or 0 for p in places),
            "places": places,
        })
        report.append((c["title"], len(places), linked, regions))
    return {"count": len(courses), "courses": courses}, report


def dump(doc):
    """courses.json 바이트(들여쓰기 1, 끝 줄바꿈 없음 — 예전 json.dump 그대로)."""
    return json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")


def main():
    master_path = os.path.join(DERIVED, "places.json")
    if not os.path.exists(master_path):
        sys.exit("data/derived/places.json 이 없습니다. "
                 "먼저 `make places` 를 돌려 주세요.")
    if not os.path.exists(SOURCE):
        sys.exit(f"코스 원천이 없습니다: {SOURCE}\n  courses.json 은 그대로 두고 멈춥니다.")
    source = read_courses(SOURCE)
    if not source:
        # 빈 코스로 덮어쓰면 /v1/courses 와 일정 API 가 코스를 잃는다
        sys.exit(f"코스 원천에 코스가 없습니다: {SOURCE}\n  courses.json 은 그대로 두고 멈춥니다.")
    doc, report = build(source, load_places(), load_place_aliases())   # 정본은 active 만

    total = sum(n for _, n, _, _ in report)
    total_linked = sum(k for _, _, k, _ in report)
    for title, n, linked, regions in report:
        print(f"  {title:18} 장소 {n:3}곳 · 마스터 연결 {linked:3}곳 "
              f"· 지역 {','.join(regions) if regions else '—'}")

    dst = os.path.join(DERIVED, "courses.json")
    tmp = dst + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dump(doc))
    os.replace(tmp, dst)
    print(f"\n코스 {doc['count']}개 · 장소 {total}곳 "
          f"· 마스터 연결 {total_linked}곳 ({total_linked/total*100:.0f}%)")
    print(f"완료 → {dst}")


if __name__ == "__main__":
    main()
