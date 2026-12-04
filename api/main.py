# -*- coding: utf-8 -*-
"""data-server 추천 API.

    uvicorn api.main:app --host 0.0.0.0 --port 8000

파이프라인이 만들어 둔 JSON을 읽어 백엔드에 넘긴다. **계산은 이 안에서 하지 않는다.**
무거운 것(ETL·재분류·군집 학습)은 전부 배치로 끝나 있고, 여기서 도는 것은 요청마다
바뀌는 점수 정렬뿐이다 (5차원 내적).

산출물은 기동 시 한 번 읽어 메모리에 둔다. 파일이 바뀌면 컨테이너를 다시 띄운다 —
데이터랩은 월 단위 갱신이라 그 주기로 충분하다.
"""
import json
import os
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .scoring import CLUSTERS, rank_themes, region_adjust
from .schedule import (assign_days, day_windows, leg_info, optimize_order,
                       stay_min, timeline)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DERIVED = os.path.join(ROOT, "data", "derived")
RECOMMEND = os.path.join(ROOT, "recommend", "data", "derived")
# 외부 데이터 출처 표기. Dockerfile 이 레포 루트의 NOTICE 와 LICENSES/ 를 이미지에 함께 굽는다
NOTICE = os.path.join(ROOT, "NOTICE")
LICENSES = os.path.join(ROOT, "LICENSES")

# 장소 좌표에 들어 있는 Overture Maps 좌표의 표기와 라이선스. NOTICE · README '외부 데이터 출처 표기' 와
# 같은 사실이다. 적용 범위의 수는 산출물 places.manifest.json 의 externalSources.overture(빌드가
# places/fixes.csv 에서 센 값)를 쓴다 — 이 서버는 fixes.csv 를 읽지 않는다. 12단계 도시 중심 3곳(Overture 와
# 대조만 한 도시 좌표)은 이 서버가 주지 않으므로(웹 투영에만 있다) 세지 않고 NOTICE 전문에만 적힌다. 8단계 글자
# 판정표의 관광안내소 주소 글(일부는 Overture 에서 왔을 수 있다)도 이 서버가 주지 않아 NOTICE 에만 적힌다
OVERTURE_LICENSES = (
    {"spdx": "CDLA-Permissive-2.0",
     "name": "Community Data License Agreement - Permissive, Version 2.0",
     "url": "https://cdla.dev/permissive-2-0/",
     "appliesTo": "Overture Maps places theme"},
    {"spdx": "Apache-2.0",
     "name": "Apache License, Version 2.0",
     "url": "https://www.apache.org/licenses/LICENSE-2.0",
     "appliesTo": "places theme records sourced from Foursquare (since 2025-09)"},
)
LICENSE_IDS = tuple(l["spdx"] for l in OVERTURE_LICENSES)

_store: dict = {}


def _load(path, required=True):
    if not os.path.exists(path):
        if required:
            raise RuntimeError(f"산출물이 없습니다: {path}\n"
                               f"`make all` 을 먼저 돌려 주세요.")
        return None
    return json.load(open(path, encoding="utf-8"))


@asynccontextmanager
async def lifespan(_app):
    """기동 시 산출물을 메모리에 올린다. 없으면 여기서 죽어야 한다 —
    반쪽짜리로 떠서 빈 응답을 주는 것보다 배포가 실패하는 편이 낫다."""
    _index_places(_load(os.path.join(DERIVED, "places.json")),
                  # 별칭은 꼭 있어야 한다. 없으면 옛 id 가 404 로 떨어진다(설계 ⑧)
                  _load(os.path.join(DERIVED, "place-aliases.json")))
    _store["datalab"] = _load(os.path.join(DERIVED, "datalab.json"))
    _store["staytime"] = _load(os.path.join(DERIVED, "staytime.json"))
    _store["courses"] = _load(os.path.join(DERIVED, "courses.json"))
    # 추천은 원자료가 있어야 만들어지므로 없을 수도 있다. 그때는 해당 엔드포인트만 막는다.
    _store["calc2"] = _load(os.path.join(RECOMMEND, "calc2.json"), required=False)
    # 출처 표기 글은 없어도 뜬다(개발 환경). 이미지에 들었는지는 cd.yml '이미지 기동 검증' 이 본다
    _store["notice"] = _read_text(NOTICE)
    _store["licenseTexts"] = {spdx: _read_text(os.path.join(LICENSES, f"{spdx}.txt"))
                              for spdx in LICENSE_IDS}
    _store["attribution"] = _attribution(
        _load(os.path.join(DERIVED, "places.manifest.json"), required=False),
        _store["notice"], _store["licenseTexts"])
    yield
    _store.clear()


def _read_text(path):
    """NOTICE·LICENSES/ 글. 없으면 None 을 돌려주고 기동은 막지 않는다."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        print(f"[경고] 출처 표기 파일이 없습니다: {path} — /v1/attribution 이 이 글을 null 로 준다")
        return None


def _attribution(manifest, notice, texts):
    """GET /v1/attribution 응답. 기동 때 한 번 만든다.

    Overture 항목은 manifest 의 externalSources.overture 가 있을 때만 넣는다(Overture 를 근거로 쓴 적용
    고침이 없으면 표기할 것도 없다). fixes 는 Overture 를 근거로 쓴 좌표 고침 수, pointCoords 는 그중 고친
    좌표가 Overture 장소 점 좌표 그대로인 수, checkedOnly 는 대조만 한 수다. 고침마다 그 좌표가 지금
    좌표(coordSource)인 active 장소가 하나씩이다(tests/test_places_api.py 가 fixes.csv 로 확인한다).
    """
    over = ((manifest or {}).get("externalSources") or {}).get("overture")
    sources = []
    if over:
        fixes = sum(over["releases"].values())
        points = sum((over.get("pointCoords") or {}).values())
        sources.append({
            "id": "overture",
            "name": "Overture Maps Foundation",
            "attribution": "© Overture Maps Foundation",
            "url": over.get("url") or "https://overturemaps.org",
            "theme": over.get("theme"),
            "releases": sorted(over["releases"]),
            "licenses": [{**l, "text": (f"/v1/attribution/licenses/{l['spdx']}"
                                        if texts.get(l["spdx"]) is not None else None)}
                         for l in OVERTURE_LICENSES],
            "covers": {
                "data": "/v1/places",
                "fields": ["lat", "lng"],
                "description": "Coordinates (lat, lng) of active places whose current coordinate "
                               "(coordSource) is an Overture-based coordinate fix in places/fixes.csv. "
                               "For these places only the coordinate values come from Overture: no "
                               "Overture names, addresses, categories or other attributes.",
                "fixes": fixes,
                "pointCoords": points,
                "checkedOnly": fixes - points,
            },
        })
    return {"sources": sources, "notice": notice}


def _index_places(doc, aliases):
    """places.json(v2: 원장 전 행) → active 목록과 id 찾기 표.

    /v1/places 는 active 만 돌려준다. 원장에 있는 id 는 어떤 읽기 경로에서도 404 를
    받지 않는다: merged 는 남긴 장소(keep)로 풀고, removed 는 410 과 사유를 준다.
    """
    rows = doc["places"]
    _store["places"] = {**doc, "places": [p for p in rows
                                          if p.get("status", "active") == "active"]}
    ledger = {p["id"]: p for p in rows}
    _store["ledger"] = ledger
    _store["aliases"] = aliases
    # 별칭이 깨졌으면 기동에서 죽는다(요청 때 KeyError 500 이 나는 것보다 낫다).
    # drop 은 원장의 merged 행, keep 은 원장의 active 행이어야 하고, merged 행은 모두 별칭이 있어야 한다
    bad = [f"{d} → {k}" for d, k in aliases.items()
           if ledger.get(d, {}).get("status") != "merged"
           or k not in ledger or ledger[k].get("status", "active") != "active"]
    bad += [f"{p['id']} → (별칭 없음)" for p in rows
            if p.get("status") == "merged" and p["id"] not in aliases]
    if bad:
        raise RuntimeError(f"별칭이 원장의 merged → active 가 아닙니다: {bad[:5]}")


class PlaceGone(Exception):
    """원장에서 뺀 장소(removed). 410 으로 답한다."""

    def __init__(self, rows):
        self.rows = rows


def resolve_place(pid):
    """장소 id → (active 장소, 풀린 id 또는 None). 모르는 id 는 (None, None).

    merged 는 별칭을 풀어 남긴 장소를 준다. removed 는 PlaceGone 을 던진다.
    """
    row = _store["ledger"].get(pid)
    if row is None:
        return None, None
    st = row.get("status", "active")
    if st == "active":
        return row, None
    if st == "merged":
        keep = _store["aliases"][pid]           # 기동 때 모든 merged 에 별칭이 있음을 확인했다
        return _store["ledger"][keep], keep
    raise PlaceGone([row])


app = FastAPI(
    title="Tour Navigator data-server",
    description="데이터랩·TourAPI 파이프라인 산출물과 테마 추천을 제공한다.",
    version="1.0.0",
    lifespan=lifespan,
)


# ── 헬스체크 ─────────────────────────────────────────────────────────────
@app.get("/health", summary="헬스체크")
def health():
    """배포 스크립트가 이걸 본다. 산출물이 다 올라왔는지까지 확인한다."""
    loaded = {k: _store.get(k) is not None
              for k in ("places", "aliases", "datalab", "staytime", "courses", "calc2", "notice")}
    texts = _store.get("licenseTexts") or {}
    loaded["licenses"] = bool(texts) and all(v is not None for v in texts.values())
    ready = loaded["places"] and loaded["datalab"] and loaded["courses"]
    return {"status": "ok" if ready else "degraded", "loaded": loaded}


# ── 파이프라인 산출물 ─────────────────────────────────────────────────────
@app.get("/v1/places", summary="장소 정본(active 장소만)")
def places(region: Optional[str] = None, course: Optional[str] = None,
           offset: int = 0, limit: Optional[int] = None):
    """`catApp`(앱 원본) 이 아니라 **`catFinal`** 을 쓴다. docs/contract.md 참고.

    **active 장소만 돌려준다.** places.json v2 는 합친(merged)·뺀(removed) 장소 행도
    담지만 목록에는 넣지 않는다. 옛 id 는 `/v1/itinerary` 가 풀어 준다.

    코스에 속한 장소에는 `courses` 가 붙는다 — `[{courseId, title, seq}, …]`.
    한 장소가 여러 코스에 나올 수 있어 배열이다. **순서대로 걷는 화면을 만들 때는
    `/v1/courses` 를 쓰는 편이 낫다** — 그쪽이 코스 단위로 정렬돼 있다.

    전체를 거르지 않고 받으면 약 6.1MB(6,114,464바이트, 압축 없이, active 4,827곳)다. 화면에 뿌릴
    때는 `region` 으로 거르거나 `offset`·`limit` 으로 나눠 받는 편이 낫다. `count` 는 거른 뒤의
    전체 수이고 `places` 는 그중 잘라 보낸 조각이다.

    **순서는 언제나 같다** — `order` 오름차순(앱 파일에 적힌 순서)으로 고정이며
    언어에 따라 달라지지 않는다. 화면에서 이름순으로 다시 정렬하면 한국어와 영어의
    순서가 갈린다.
    """
    rows = _store["places"]["places"]
    membership = _course_membership()
    rows = [{**p, "courses": membership.get(p["id"], [])} for p in rows]
    if region:
        rows = [p for p in rows if p["region"] == region]
    if course:
        rows = [p for p in rows
                if any(c["courseId"] == course for c in p["courses"])]
    total = len(rows)
    offset = max(0, offset)
    rows = rows[offset:] if limit is None else rows[offset:offset + max(0, limit)]
    return {"count": total, "offset": offset, "places": rows}


def _course_membership():
    """{장소 정본 id: [{courseId, title, seq}, …]}. 매 요청 만들기엔 가벼우나
    코스가 바뀌지 않으므로 한 번만 만들어 둔다."""
    if "membership" not in _store:
        m = {}
        for c in _store["courses"]["courses"]:
            for p in c["places"]:
                if p["placeId"]:
                    # 코스를 다시 잇기 전(make courses)에 합친 id 가 남아 있어도 남긴 장소에 붙인다
                    pid = _store["aliases"].get(p["placeId"], p["placeId"])
                    m.setdefault(pid, []).append(
                        {"courseId": c["courseId"], "title": c["title"],
                         "seq": p["seq"]})
        for v in m.values():
            v.sort(key=lambda x: (x["courseId"], x["seq"]))
        _store["membership"] = m
    return _store["membership"]


@app.get("/v1/courses", summary="영상 IP 코스와 순서대로의 장소")
def courses(courseId: Optional[str] = None, withPlaces: bool = True):
    """앱의 핵심 화면("영상 속 장소를 순서대로 따라 걷기")이 쓰는 데이터.

    장소는 `seq` 오름차순으로 들어 있다. `placeId` 로 장소 정본과 이어진다
    (코스 파일 id 가 곧 정본 id 다. 합친 id 는 남긴 장소로 이었다).
    목록만 필요하면 `withPlaces=false`.
    """
    rows = _store["courses"]["courses"]
    if courseId:
        rows = [c for c in rows if c["courseId"] == courseId]
        if not rows:
            raise HTTPException(
                404, f"없는 코스입니다: {courseId}. 가능한 값: "
                     f"{', '.join(c['courseId'] for c in _store['courses']['courses'])}")
    if not withPlaces:
        rows = [{k: v for k, v in c.items() if k != "places"} for c in rows]
    return {"count": len(rows), "courses": rows}


@app.get("/v1/tfi", summary="지역×테마 강도(TFI)")
def tfi(region: Optional[str] = None):
    """지역을 추가하면 **기존 지역 값도 바뀐다**(평균이 기준). 통째로 다시 읽을 것.

    `null` 은 '약하다'가 아니라 '모른다'는 뜻이다. 0으로 치환하지 말 것.
    """
    d = _store["datalab"]
    if region:
        if region not in d["tfi"]:
            raise HTTPException(404, f"TFI가 없는 지역입니다: {region}")
        return {"region": region, "themes": d["themes"],
                "tfi": d["tfi"][region], "detail": d["detail"][region]}
    return {"themes": d["themes"], "themeLabels": d["themeLabels"],
            "regions": d["regions"], "tfi": d["tfi"]}


@app.get("/v1/staytime", summary="지역 체류시간과 전국 대비 지수")
def staytime(region: Optional[str] = None):
    """`index`(전국 평균 대비 배수)만 쓰는 것을 권한다.

    `stayMinutes` 는 지역 1회 방문 총량(분)이고 places 의 `stayMin` 은 장소당
    관람시간이다. **단위가 다르니 나누거나 빼지 말 것.**
    """
    rows = _store["staytime"]["regions"]
    if region:
        rows = [r for r in rows if r["region"] == region]
        if not rows:
            raise HTTPException(404, f"체류시간 데이터가 없는 지역입니다: {region}")
    return {"latestYear": _store["staytime"]["latestYear"],
            "source": _store["staytime"]["source"], "regions": rows}


# ── 출처 표기 ─────────────────────────────────────────────────────────────
@app.get("/v1/attribution", summary="외부 데이터 출처 표기(Overture Maps)와 라이선스")
def attribution():
    """`/v1/places` 의 좌표 일부는 Overture Maps places 테마의 좌표다. 이 데이터를 화면에 보여 주거나
    다시 배포하는 쪽(백엔드·웹·앱)은 여기의 표기를 함께 보여 준다.

    `sources[]` 마다 `attribution`(그대로 보여 줄 표기 `© Overture Maps Foundation`), `licenses[]`
    (`spdx`·`name`·`url`·`appliesTo`, 전문 경로 `text`), `covers`(어느 데이터에 해당하는지와 수)를 준다.
    `notice` 는 레포 루트 `NOTICE` 전문이다. 라이선스 전문은 `GET /v1/attribution/licenses/{spdx}`
    (text/plain)로 받는다 — CDLA-Permissive-2.0 은 데이터를 공유할 때 전문을 함께 제공하라고 요구한다(2.1항).

    이미지에 NOTICE·LICENSES/ 가 없으면(개발 환경) `notice`·`text` 가 `null` 이다. 기동은 막지 않는다.
    """
    return _store["attribution"]


@app.get("/v1/attribution/licenses/{spdx}", summary="라이선스 전문(text/plain)",
         response_class=PlainTextResponse)
def license_text(spdx: str):
    """`LICENSES/<spdx>.txt` 원문. `spdx` 는 `/v1/attribution` 의 `licenses[].spdx` 값이다."""
    if spdx not in LICENSE_IDS:
        raise HTTPException(404, f"없는 라이선스입니다: {spdx}. 가능한 값: {', '.join(LICENSE_IDS)}")
    text = _store["licenseTexts"].get(spdx)
    if text is None:
        raise HTTPException(503, f"LICENSES/{spdx}.txt 가 이 서버에 없습니다.")
    return PlainTextResponse(text)


# ── 일정 ─────────────────────────────────────────────────────────────────
class ItineraryRequest(BaseModel):
    courseId: Optional[str] = Field(
        None, description="코스 id. 주면 그 코스의 장소를 seq 순서로 쓴다",
        examples=["jeju-k-drama-route"])
    placeIds: Optional[List[str]] = Field(
        None, description="장소 id 목록. courseId 대신 쓴다. **주는 순서가 곧 동선**. "
                          "합친 옛 id 는 남긴 장소로 풀고(응답 resolvedIds), 뺀 장소면 410")
    days: int = Field(1, ge=1, le=10, description="여행 일수")
    mode: str = Field("transit", description="이동수단: transit · driving · own")
    depTime: str = Field("08:00", description="출발지 출발 시각")
    retTime: str = Field("19:00", description="여행지 출발(귀가) 시각")
    accessMin: int = Field(
        0, ge=0, description="출발지→지역 관문 광역 이동(분). 첫날 창을 줄인다")
    optimizeOrder: bool = Field(
        False,
        description="장소를 이동시간이 짧은 순서로 다시 이어서 일정을 짠다. "
                    "코스 순서는 영상 장면 순서라 동선이 아니다 — RESCENE 은 "
                    "대본대로 3일을 돌면 6곳, 재배열하면 14곳이 들어간다. "
                    "원래 순서가 더 짧으면 그대로 둔다. 응답의 `reordered` 로 확인한다.")


@app.post("/v1/itinerary", summary="코스 → 일자별 도착·출발 시각")
def itinerary(req: ItineraryRequest):
    """장소 순서 + 여행 조건 → "09:00–10:10" 형태의 일정.

    계산은 `api/schedule.py` 가 한다. 앱 레포의 `체류시간 산정/stay_schedule.js`
    를 옮긴 것이고, 원본과 같은 값이 나오는 것을 대조로 확인했다.

    **근거가 있는 것은 이동시간 쪽이다** — 한국도로공사 고속도로 표정속도 92km/h,
    KTX 200km/h, 고속버스 110km/h. 장소별 체류시간은 편집 추정치다.

    창(하루 720분)을 넘기는 경유지는 다음 날로 넘어가고, 마지막 날에도 못 들어가면
    잘린다(`dropped`).

    `optimizeOrder` 를 켜면 **일정만** 가까운 순으로 다시 잇는다. 화면에 보여 주는
    코스 순서(`seq`)는 영상 장면 순서라 그대로 둬야 한다 — 바꾸면 이야기가 깨진다.
    """
    if not req.courseId and not req.placeIds:
        raise HTTPException(400, "courseId 또는 placeIds 중 하나는 있어야 합니다.")

    resolved, duplicates = {}, []
    if req.courseId:
        hit = [c for c in _store["courses"]["courses"]
               if c["courseId"] == req.courseId]
        if not hit:
            raise HTTPException(404, f"없는 코스입니다: {req.courseId}")
        items = list(hit[0]["places"])          # 이미 seq 순
    else:
        items, missing, gone, seen = [], [], [], set()
        for i in req.placeIds:                  # 준 순서가 곧 동선
            try:
                row, keep = resolve_place(i)
            except PlaceGone as e:
                gone += e.rows
                continue
            if row is None:
                missing.append(i)
                continue
            if keep:
                resolved[i] = keep
            # 풀린 id 로 같은 장소는 처음 나온 것만 둔다(웹 course-store 와 같은 규칙).
            # 옛 id 와 남긴 id 를 함께 저장한 계획이 같은 곳을 두 번 들르지 않게 한다
            if row["id"] in seen:
                duplicates.append(i)
                continue
            seen.add(row["id"])
            items.append(row)
        if gone:
            # 원장에 있는 id 라 404 가 아니다. 뺀 까닭을 같이 준다(앱은 조용히 빼고 다시 부른다)
            raise HTTPException(410, {
                "message": "뺀 장소가 있습니다: " + ", ".join(g["id"] for g in gone[:5]),
                "removed": [{"id": g["id"], "nameKo": g.get("nameKo"),
                             "reason": g.get("removedReason"),
                             "removedAt": g.get("removedAt")} for g in gone]})
        if missing:
            raise HTTPException(404, f"없는 장소 id: {', '.join(missing[:5])}")

    # 체류시간이 0인 장소(숙소 등)는 일정에 넣지 않는다 — 앱과 같은 규칙
    items = [p for p in items if stay_min(p) > 0]
    if not items:
        raise HTTPException(400, "체류시간이 있는 장소가 없습니다.")

    windows = day_windows(req.days, req.depTime, req.retTime, req.accessMin)
    leg = lambda a, b: leg_info(a, b, req.mode)
    reordered = False
    if req.optimizeOrder:
        best = optimize_order(items, leg)
        # 코스 장소는 'id' 가 아니라 'placeId'·'coursePlaceId' 를 쓴다.
        # 같은 dict 를 다시 배열한 것이라 동일성으로 비교한다.
        reordered = any(a is not b for a, b in zip(best, items))
        items = best
    buckets, keep = assign_days(items, windows, leg)
    rows = timeline(items, buckets, leg, req.depTime, req.accessMin)

    move_sum = sum(r["moveMin"] for r in rows)
    stay_sum = sum(r["stayMin"] for r in rows)
    return {
        "courseId": req.courseId,
        # 합친 옛 id → 남긴 id. placeIds 로 옛 id 를 준 경우에만 값이 있다
        "resolvedIds": resolved,
        # 별칭을 풀어 보니 앞의 장소와 같아 뺀 placeIds 값(준 순서). 없으면 []
        "duplicateIds": duplicates,
        "days": req.days, "mode": req.mode,
        "dayWindows": windows,
        # 순서를 실제로 바꿨는지. 원래 순서가 더 짧으면 켜도 False 다
        "reordered": reordered,
        "placed": keep, "dropped": len(items) - keep,
        "totals": {"stayMin": stay_sum, "moveMin": move_sum,
                   "waitMin": sum(r["waitMin"] for r in rows),
                   "totalMin": stay_sum + move_sum},
        "schedule": rows,
    }


# ── 추천 ─────────────────────────────────────────────────────────────────
class RecommendRequest(BaseModel):
    cluster: str = Field(..., description="군집 C1~C10", examples=["C4"])
    interests: List[int] = Field(
        default_factory=list,
        description="관심 카테고리 인덱스 (cats 기준 0~4)", examples=[[0, 1]])
    night: bool = Field(False, description="야경 선호")
    region: Optional[str] = Field(
        None,
        description="여행 지역명. 주면 그 지역의 데이터랩 TFI를 지역 보정(±0.05)에 "
                    "반영한다. /v1/tfi 의 regions 에 있는 이름이어야 하고, 없으면 "
                    "400 을 돌려준다. 생략하면 보정 없이(0) 계산한다.",
        examples=["경주"])


@app.get("/v1/personas", summary="미리 계산해 둔 사용자 유형 8종")
def personas():
    """`calc2.py` 가 배치로 계산해 둔 결과. 설문 없이 바로 보여줄 때 쓴다."""
    c = _store["calc2"]
    if not c:
        raise HTTPException(503, "calc2.json 이 없습니다. recommend/run_all.py 를 돌려 주세요.")
    return {"cats": c["cats"], "clusters": c["userc"], "rankings": c["U"]}


@app.post("/v1/recommend", summary="설문 응답 → 테마 추천 순위")
def recommend(req: RecommendRequest):
    """점수 = fit + interest + region.

    **`region` 항이 한국관광 데이터랩이 추천에 들어가는 지점이다.**

      fit       군집 선호 × 코스 구성      (국민여행조사·외래관광객조사 기반)
      interest  관심 카테고리 보너스        (사용자 입력)
      region    그 지역의 테마 강도 TFI     ← 데이터랩 (카드소비·통신 방문 실측)

    앞의 둘은 "우리가 코스에 무엇을 넣었나"와 "사용자가 무엇을 골랐나"라서 외부
    근거가 없다. `region` 만이 외부 실측이다 — "이 코스가 역사 40%인데 그 지역이
    실제로 역사 강세인가"를 데이터랩으로 확인해 ±0.05 를 더한다.

    **`region` 을 주지 않으면 데이터랩이 점수에 들어가지 않는다.** 응답의
    `regionApplied` 와 `sources` 로 확인할 수 있다.
    """
    c = _store["calc2"]
    if not c:
        raise HTTPException(503, "calc2.json 이 없습니다. recommend/run_all.py 를 돌려 주세요.")
    if req.cluster not in CLUSTERS:
        raise HTTPException(400, f"군집은 {CLUSTERS[0]}~{CLUSTERS[-1]} 중 하나여야 합니다.")

    region_adj, coverage = None, None
    if req.region:
        tfi_all = _store["datalab"]["tfi"]
        if req.region not in tfi_all:
            # 조용히 0으로 넘어가면 호출한 쪽이 "반영됐다"고 오해한다. 명시적으로 막는다.
            raise HTTPException(
                400, f"TFI가 없는 지역입니다: {req.region}. "
                     f"가능한 지역: {', '.join(sorted(tfi_all))}")
        tfi = tfi_all[req.region]
        region_adj, coverage = {}, {}
        for theme, p in c["P"].items():
            adj, den = region_adjust(c["cats"], p["share"], tfi)
            region_adj[theme] = adj
            coverage[theme] = round(den, 4)

    themes = rank_themes(c, req.cluster, req.interests, req.night, region_adj)
    if coverage:
        for t in themes:
            # 코스 구성 중 TFI로 덮인 비율. 해양·자연은 TFI 축이 없어 빠진다.
            t["regionCoverage"] = coverage[t["theme"]]

    # 이 점수에 무엇이 들어갔는지 응답에 남긴다. 호출하는 쪽이 "데이터랩이
    # 반영됐나"를 되묻지 않아도 되고, 심사 때 근거로도 쓸 수 있다.
    sources = ["국민여행조사", "외래관광객조사"]
    if region_adj is not None:
        sources.append("한국관광 데이터랩 (지역×테마 강도 TFI)")

    return {"cluster": req.cluster, "cats": c["cats"],
            "region": req.region,
            "regionApplied": region_adj is not None,
            "sources": sources,
            "themes": themes}
