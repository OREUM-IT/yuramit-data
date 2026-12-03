# -*- coding: utf-8 -*-
"""API 기동 검증. ci.yml(PR)과 cd.yml(배포 전)이 같은 이 스크립트를 돈다.

    pip install -r requirements-api.txt httpx2
    python -m tests.smoke_api

unittest 가 아니다(파일 이름이 test_ 로 시작하지 않는다). fastapi 가 있어야 돈다.
장소 정본 검사(설계 '배포' 불변식): /v1/places 수 == manifest active, 합친 옛 id(nax701)는
남긴 장소(kdx26)로 풀려 200, 추가 장소(ctm) id 200, 뺀 장소(nax40) 410.
출처 표기: /v1/attribution 이 Overture 표기·라이선스 두 개·NOTICE 전문을 주고, 라이선스 전문이 200 이다.
"""
import json
import os

from fastapi.testclient import TestClient

from api.main import app

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CTM_ID = "ctm01279793"      # 사비나미술관, 추가 장소. 체류시간이 있어 일정에 들어간다


def main():
    with open(os.path.join(ROOT, "data", "derived", "places.manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    active = manifest["counts"]["active"]
    overture = manifest["externalSources"]["overture"]
    with open(os.path.join(ROOT, "NOTICE"), encoding="utf-8") as f:
        notice = f.read()
    with TestClient(app) as c:
        assert c.get("/health").json()["status"] == "ok"
        assert c.get("/v1/tfi").status_code == 200
        places = c.get("/v1/places").json()
        assert places["count"] == active, (places["count"], active)
        assert all(p["status"] == "active" for p in places["places"])
        assert c.get("/v1/courses").json()["count"] == 5
        it = c.post("/v1/itinerary", json={"courseId": "jeju-k-drama-route", "days": 2})
        assert it.json()["placed"] > 0
        # 순서 최적화는 기본보다 나빠지면 안 된다 (원래 순서로 되돌린다)
        base = c.post("/v1/itinerary",
                      json={"courseId": "rescene-route", "days": 3}).json()
        opt = c.post("/v1/itinerary",
                     json={"courseId": "rescene-route", "days": 3,
                           "optimizeOrder": True}).json()
        assert opt["placed"] >= base["placed"]
        # 원장에 있는 id 는 404 가 아니다: merged 는 keep 으로 200, removed 는 410
        old = c.post("/v1/itinerary", json={"placeIds": ["nax701"]})
        assert old.status_code == 200, old.text
        assert old.json()["resolvedIds"] == {"nax701": "kdx26"}
        ctm = c.post("/v1/itinerary", json={"placeIds": [CTM_ID]})
        assert ctm.status_code == 200 and ctm.json()["placed"] == 1, ctm.text
        gone = c.post("/v1/itinerary", json={"placeIds": ["nax40"]})
        assert gone.status_code == 410, gone.text
        assert gone.json()["detail"]["removed"][0]["reason"]
        assert c.post("/v1/itinerary", json={"placeIds": ["nope1"]}).status_code == 404
        # 출처 표기(Overture): 표기 한 줄·라이선스 두 개·적용 범위 수·NOTICE 전문, 라이선스 전문
        attr = c.get("/v1/attribution").json()
        assert attr["notice"] == notice
        (src,) = attr["sources"]
        assert src["attribution"] == "© Overture Maps Foundation" and src["attribution"] in notice
        assert [l["spdx"] for l in src["licenses"]] == ["CDLA-Permissive-2.0", "Apache-2.0"]
        assert src["covers"]["fixes"] == sum(overture["releases"].values()), src["covers"]
        assert src["covers"]["pointCoords"] == sum(overture["pointCoords"].values()), src["covers"]
        for l in src["licenses"]:
            assert c.get(l["text"]).status_code == 200, l
        assert c.get("/health").json()["loaded"]["notice"]
    print("기동 검증 통과")


if __name__ == "__main__":
    main()
