# -*- coding: utf-8 -*-
"""데이터랩 '인기관광지' 순위를 앱 장소에 붙인다.

    python -m pipeline.popularity

산출: data/derived/popularity.json  — {장소id: 순위}

**이건 정렬 키가 아니라 배지용이다.** 데이터랩을 받아 둔 지역만 순위가 있어서
장소 정본 active 4,855곳 중 173곳(3.6%)에만 값이 붙는다. 이걸로 목록을 정렬하면 나머지
94%가 "순위 없음" 하나로 뭉뚱그려져 뒤로 밀린다. 화면에 "데이터랩 인기 3위"
같은 배지를 다는 데만 쓴다.

지역 CSV를 더 받을수록 커버리지가 는다(한 지역당 20~56곳). 아직 순위가 없는
지역은 원본을 받기 전까지 비어 있다.

산출물은 커밋한다 — 원본 CSV 는 재배포할 수 없어서(CLAUDE.md 1번) 이 결과가
없으면 다른 사람이 받은 데이터랩 없이는 다시 만들 수 없다.

**그래서 원본이 없으면 아무것도 쓰지 않고 멈춘다(종료 코드 1).** 새로 클론한
곳에는 원본이 없다. 예전에는 이때 빈 ranks 로 popularity.json 을 덮어썼고,
`make all` 에서 뒤이어 도는 places 가 popRank 173곳을 전부 지웠다.

**원본이 일부 지역만 있어도 멈춘다.** 커밋된 popularity.json 보다 순위 붙은
장소 수가 줄어드는 지역이 하나라도 있으면 쓰지 않는다. 경주 원본만 받아 두고
돌리면 173곳이 28곳으로 줄고 나머지 지역 배지가 사라지기 때문이다. 새로 받은
순위에서 정말 빠진 곳이 있어 줄이는 것이 맞으면 `--allow-shrink` 를 준다.
"""
import argparse
import json
import os
import sys
from collections import Counter

from .common import DERIVED, datalab_rows, find_match, load_places, norm_name
from .verify import NOT_TOURISM, OUT_OF_SCOPE, app_places_by_region, datalab_regions

# 데이터랩 인기관광지 CSV. '_전체' 는 현지인·외지인을 합친 것이다.
SRC = "인기관광지_전체.csv"


def ranks(by=None):
    """{장소id: 순위}. 같은 장소가 여러 번 걸리면 더 높은 순위를 남긴다.

    by 는 app_places_by_region() 결과다. 주지 않으면 여기서 읽는다.
    """
    if by is None:
        by = app_places_by_region()
    out, per_region = {}, {}
    for region, region_raw in datalab_regions():
        rows = datalab_rows(region_raw, SRC)
        places = by.get(region, [])
        if not rows or not places:
            continue
        idx = {norm_name(p["nameKo"]): p for p in places}
        hit = 0
        for r in rows:
            # 호텔·교통시설·백화점은 앱이 다루는 대상이 아니다. 순위에서도 뺀다.
            if r.get("분류") in NOT_TOURISM or r.get("분류") in OUT_OF_SCOPE:
                continue
            p, _ = find_match(r["관광지명"], idx)
            if not p:
                continue
            rank = int(r["순위"])
            if p["id"] not in out or rank < out[p["id"]]:
                if p["id"] not in out:
                    hit += 1
                out[p["id"]] = rank
        per_region[region] = hit
    return out, per_region


def source_regions():
    """'인기관광지_전체.csv' 를 받아 둔 지역들. 비어 있으면 순위를 매길 원본이 없다."""
    return [region for region, region_raw in datalab_regions()
            if datalab_rows(region_raw, SRC)]


def committed_ranks(dst):
    """지금 있는 popularity.json 의 {장소id: 순위}. 파일이 없으면 {} (처음 만들 때).

    읽을 수 없으면(JSON 이 깨짐 등) 비교할 수 없으니 쓰지 않고 멈춘다.
    """
    if not os.path.exists(dst):
        return {}
    try:
        with open(dst, encoding="utf-8") as f:
            return dict(json.load(f)["ranks"])
    except (ValueError, KeyError, TypeError) as e:
        sys.exit(f"{dst} 를 읽을 수 없습니다({type(e).__name__}).\n"
                 "  지금 순위와 비교할 수 없어 쓰지 않고 멈춥니다. git 으로 되살리거나,"
                 " 새로 쓰는 것이 맞으면 --allow-shrink 를 주세요.")


def shrunk_regions(before, after, by):
    """순위 붙은 장소 수가 줄어든 지역. [(지역, 전, 후), …] — 비어 있으면 줄지 않았다.

    지역은 장소 정본(active·merged)에서 찾는다. 정본에 없는 id 는 '?' 로 센다(그 순위도 사라진다).
    같은 지역 안에서 장소가 바뀌기만 하고 수가 같으면 줄어든 것으로 보지 않는다.
    """
    region_of = {p["id"]: region for region, places in by.items() for p in places}
    old = Counter(region_of.get(i, "?") for i in before)
    new = Counter(region_of.get(i, "?") for i in after)
    return [(r, old[r], new[r]) for r in sorted(old) if new[r] < old[r]]


def parse_args(argv):
    ap = argparse.ArgumentParser(
        prog="python -m pipeline.popularity",
        description="데이터랩 인기관광지 순위 → data/derived/popularity.json")
    ap.add_argument("--allow-shrink", action="store_true",
                    help="커밋된 결과보다 순위 붙은 장소가 줄어드는 지역이 있어도 쓴다")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    # 원본부터 확인한다. 이 검사보다 앞에서는 아무 파일도 쓰지 않는다.
    have = source_regions()
    if not have:
        sys.exit(f"데이터랩 원본 '{SRC}' 이 data/datalab_raw/ 에 없습니다.\n"
                 "  popularity.json 은 그대로 두고 멈춥니다 — 빈 순위로 덮어쓰면"
                 " popRank 배지가 전부 사라집니다.\n"
                 "  원본은 커밋하지 않으므로(CLAUDE.md 1번) 새로 클론한 곳에는 없습니다."
                 " 받는 법: data/datalab_raw/README.md")

    total = len(load_places())              # active 장소 수(비율 출력용)
    by = app_places_by_region()
    out, per_region = ranks(by)
    for region, n in sorted(per_region.items()):
        print(f"  {region:<6} 순위 붙은 장소 {n:>3}곳")
    if not out:
        sys.exit(f"원본은 있지만 앱 장소와 맞은 순위가 하나도 없습니다(장소 {total}곳).\n"
                 "  popularity.json 은 그대로 두고 멈춥니다. 지역명 변환"
                 "(data/mapping/regions.csv)과 장소 정본(data/derived/places.json, make places)을 확인하세요.")

    dst = os.path.join(DERIVED, "popularity.json")
    # 일부 지역 원본만 있으면 그 지역만 남고 나머지 배지가 조용히 사라진다. 쓰기 전에 막는다.
    shrunk = [] if args.allow_shrink else shrunk_regions(committed_ranks(dst), out, by)
    if shrunk:
        def note(r):
            if r == "?":
                return "  (장소 정본에 없는 id)"
            return "" if r in have else "  (원본 없음)"
        lines = [f"    {r:<6} {a:>3}곳 → {b:>3}곳{note(r)}" for r, a, b in shrunk]
        sys.exit("커밋된 popularity.json 보다 순위 붙은 장소가 줄어드는 지역이 있습니다.\n"
                 + "\n".join(lines) + "\n"
                 "  popularity.json 은 그대로 두고 멈춥니다. '(원본 없음)' 지역은 그 지역의"
                 f" '{SRC}' 를 받아 넣고 다시 돌리세요(data/datalab_raw/README.md).\n"
                 "  새로 받은 순위에서 정말 빠진 곳이라 줄이는 것이 맞으면:"
                 " python -m pipeline.popularity --allow-shrink")

    os.makedirs(DERIVED, exist_ok=True)
    # 임시 파일에 다 쓴 뒤 바꿔 끼운다. 중간에 끊겨도 커밋된 파일이 반쪽이 되지 않는다.
    tmp = dst + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"source": f"한국관광 데이터랩 {SRC}", "count": len(out),
                   "ranks": dict(sorted(out.items(), key=lambda kv: kv[1]))},
                  f, ensure_ascii=False, indent=1)
    os.replace(tmp, dst)

    print(f"\n장소 {total}곳 중 {len(out)}곳에 순위 ({len(out) / total * 100:.1f}%)")
    print(f"완료 → {dst}")


if __name__ == "__main__":
    main()
