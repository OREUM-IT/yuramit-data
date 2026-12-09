# -*- coding: utf-8 -*-
"""Android 앱 고침(yuramit-android assets/data_app)을 판정해 장소 정본에 흡수한다(설계 8단계).

    python -m pipeline.place_tools.android --android <yuramit-android 클론> [--ref HEAD]
        [--date YYYY-MM-DD] [--apply]
    make place-android ANDROID=<클론> [REF=<커밋>] [DATE=YYYY-MM-DD] [APPLY=1]

--date 는 새 행의 decidedAt(fixes.csv·aliases.csv)이다. 없으면 오늘(KST). 결과는 입력·ref·date 로만
정해진다 — 커밋된 흡수(1a77e1f)는 --date 2026-12-03 으로 돌린 것이다(docs/pipeline.md 재현 방법).

읽는 것: <클론>@<ref> 의 assets/data_app/{coord-fixes,text-fixes}.json (git show 로 읽어 커밋을 고정한다)
쓰는 것(--apply): places/{fixes,aliases,master}.csv, details.jsonl, lists/*.csv, allow/*.csv,
  manual/*.csv(placeId 핀), review/{android-fixes,android-text-fixes,bed0775-13}.csv,
  data/mapping/cities.json

판정 규칙(사용자 결정 2026-12-02):
  - 좌표 고침(플래너 장소 1,207행): was 가 정본 지금 값과 같으면 accepted.
    웹이 이미 고친 곳(seeded 웹 고침 위)도 Android 값을 쓴다. 두 값이 1km 넘게 떨어지면
    fixes.csv `review=needed` 로 표시하고 사람이 카카오맵으로 표본 확인한다(판정표 places/review/
    coord-over-1km.csv — 이 도구가 쓰지 않는 사람용 표다)
  - was 가 다르면, 정본 값이 웹 고침 하나로 그 was 에서 바뀐 것일 때만(Android 스냅숏 뒤 웹이 고침)
    was 를 지금 값으로 다시 잡아 accepted. 설명할 수 없으면 rejected
  - 불변식을 어기는 고침은 rejected(한국 좌표 범위 밖, 다른 권역 면 안 — 허용목록 REGION_ALLOW 제외)
  - 테마 사본(course/places.json 79행): 플래너 고침과 같은 값이면 superseded, 테마 층 소유 행이면
    rejected(9단계에서 웹 테마 파일에 직접)
  - 장소가 아닌 위치 레코드(관문·역·안내소·숙소 표본)는 deferred(12단계)
  - 좌표 정밀도(precision): 고친 점이 대략 위치인 것만 approx — 검증 태그 '[좌표 찾기: 대략 N m 안]' 이나
    고친 점을 반경으로 둔다는 문장. 근거 글의 다른 '대략' 은 대개 고치기 전 좌표를 설명하는 말이라 보지 않는다
  - Overture: 고친 점이 Overture 장소 점 그대로인 고침(자동 확인 '제안점 0m', 근거에 적힌 Overture 점 좌표와
    같은 값)은 source 에 'overture <릴리스> point', 그 밖에 Overture 와 대조한 고침은 'overture <릴리스>'
  - 좌표 근거(details src = places.json sourceKo·sourceEn, 웹 시트의 「좌표 기준」): 웹이 좌표를 고칠 때 대개 src 의
    좌표 근거 조각을 새 근거로 바꿔 쓴 것처럼, Android 좌표를 받은 장소는 근거 조각을 고침의 출처(Overture 점
    그대로인가)·정밀도로 정한 짧은 문구(COORD_BASIS)로 바꾸고 앞의 명단 조각은 둔다. 영어(en)는 있던 곳만
    바꾸고, 없던 곳은 없는 채로 둔다 — 웹·앱의 외국어 화면은 영어가 없으면 한국어 조각을 4개 언어 번역표
    (translations/sources.json)로 옮기므로, 새 한국어 문구 4개와 영어 문구 4개는 9단계 웹이 그 표에 넣었다.
    Android 글자 고침이 src 를 직접 고친 곳(그 글이 새 좌표의 근거다)은 COORD_BASIS 로 바꾸지 않는다
  - 글자 고침 440건: 정본 몫(영어 이름·도시·상세·별칭·과천 좌표)은 흡수하고, 웹 전용 층
    (place-names es·zh·ja, citytour url, theme extras)은 9단계, 장소가 아닌 레코드는 12단계로 미룬다.
    앱이 지은 중·일 이름(names/zh·ja.json, place-details zh·ja 사본)은 공식 이름이 아니라 정본 공식 이름
    (details zh·ja = nameZh·nameJa)에 넣지 않는다(사용자 결정: 공식 이름만). 이 고침이 가리킨 7곳의
    공식 중·일 이름 13개는 그 장소가 아니라 상위 시설의 이름이었다. 사용자 결정(2026-12-03)대로
    OFFICIAL_NAME_CLEAR 의 공식 이름은 fixes.csv 고침(field=name, nameZh·nameJa → null, accepted)으로 비우고,
    앱 이름은 웹 번역 층(translations/place-names.{zh,ja}.json, 9단계 웹)에 둔다 — 판정 translations
    (웹 번역 층에 흡수, 10단계가 Android 에서 지운다). 표에 없는 앱 이름은 held(보류)로 Android 에 남긴다
  - 앱 병합 28쌍은 앱과 같은 keep 방향으로 place-merge 규칙대로 합친다(별칭·상태 기록 행·값 옮기기·상세
    빈 칸 채우기·명단 다시 매기기). 규칙이 옮기지만 keep 에 맞지 않는 drop 값(다른 시설의 값)만 MERGE_SKIP
    으로 빼고 판정표 메모에 남긴다. 앱이 옮긴 값은 이 결과와 같아야 한다(verify)
  - 흡수 뒤 수기 표(places/manual) 행이 '신규' 로 바뀌면 흡수 전 붙던 장소로 placeId 핀을 단다
  - 판정표 name 열에는 원장 이름이나 웹 공개 파일에 있는 이름만 쓴다(Android 가 쓴 꼬리표는 뺀다)
  - 판정표 식별 칸(target·name·keys·note)에는 Overture 를 근거로 쓴 고침만이 새로 넣은 글을 쓰지 않는다(CLAUDE.md
    1번). 번역표 addresses.en.json(키가 Android 고침이 넣은 관광안내소 주소 글) 행은 target·name·keys 를 비우고
    판정표·row 로만 찾는다. 쓰기 전에 overture_text_cells 로 확인하고, 그런 칸이 있으면 쓰지 않는다(12단계)
  - Overture 를 근거로 쓴 글자 고침이 정본에 넣는 글 값(영어 이름·도시 칸·상세 글)은 Android 값 대신 공식 출처로
    다시 확인한 값·근거(OFFICIAL_TEXT·OFFICIAL_DETAILS, 사용자 결정 2026-12-09)를 쓴다. 표 없이는 흡수하지 않고,
    쓰기 전에 overture_text_values 로 장소 값에 Overture 고침만이 넣은 글이 남지 않았는지 본다

근거(evidence)는 한 줄 요약과 URL(카카오맵 링크, Overture 를 근거로 쓴 좌표 고침은 overturemaps.org, 공식 출처로
다시 확인한 글자 고침은 그 공식 출처)만 적는다. Android 근거 원문(why)은 옮기지 않는다(CLAUDE.md 1번) — 태그를 짧은 분류명으로 바꿔 쓴다.
쓰기 전에 바뀐 입력 전체로 빌드·불변식(place_build.validate)을 돌리고, 통과하지 못하면 쓰지 않는다.
"""
import argparse
import copy
import datetime
import json
import os
import re
import subprocess
import sys
from collections import Counter, OrderedDict
from urllib.parse import quote

from .. import place_build, place_checks as chk, place_model as pm
from . import add as add_tool, merge as merge_tool
from .fix import today

PLANNER = ("planner/places.json", "planner/added-places.json")
COURSE = "course/places.json"
OVERTURE_RELEASE = "2026-09-23.1"      # Android tool/coord_audit/fetch_refs.py 기본 릴리스
REVIEW_M = 1000                        # 웹 고침과 Android 고침이 이보다 멀면 review=needed

# 다른 권역 면 안으로 들어가지만 받아들이는 고침(사람이 정한 예외). id → 사유(allow/region-shapes.csv)
REGION_ALLOW = {
    "nax1275": "하동 송림공원: 섬진강 동쪽(하동읍) 강변. 단순화한 권역 면에서 호남 면 309m 안·동남 면 "
               "199m 밖으로 잡힌다(면 경계 오차, 설계 8단계 허용목록)",
}
# pickCity 가 locKo 와 다른 곳(과천 도시). id → 사유(allow/pickcity.csv)
PICKCITY_ALLOW_REASON = "주소가 과천시라 도시 고르기는 과천, 지역(locKo)은 웹 값 서울을 그대로 둔다(Android 고침)"
# 도시를 바꾼 장소의 시군구 코드(Android 는 signgu 를 고치지 않았다). id → (코드, 근거 장소)
SIGNGU_WITH_REGION = {
    "ctm6d0240cd": ("31170", "nax307"),   # 대왕별 아이누리 → 울산 동구(대왕암공원과 같은 공원)
    "ctm8311c78e": ("41820", "ro223"),    # 어비계곡 → 가평군(국립유명산자연휴양림 1.3km)
}
# 흡수 뒤 새로 생기는 같은 좌표 묶음 중 서로 다른 장소로 두는 것. frozenset(ids) → 사유
# (allow/coord-duplicates.csv). 같은 유적·단지 안의 다른 시설이거나 같은 대략 위치다
_DUP = "Android 고침이 같은 점에 둔 서로 다른 장소: "
DUP_ALLOW = {
    frozenset({"ctm44de223a", "ctm55486293"}): _DUP + "나주 문화재 둘, 같은 대략 위치(좌표 찾기 approx)",
    frozenset({"ctm627dd296", "ctm96cbf9d5"}): _DUP + "통제이공 수군대첩비와 타루비는 고소대에 함께 있다",
    frozenset({"ctma5fdd348", "ctt63"}): _DUP + "매향리 평화생태공원과 화성시공예문화관(review=needed 표본 확인)",
    frozenset({"ctmafaaa38e", "nax525"}): _DUP + "이효석문학관은 봉평 이효석문화마을 안에 있다",
    frozenset({"ctmb77241d0", "ctmc1153456"}): _DUP + "여주 하리·창리 삼층석탑, 같은 터로 본 검증 동의 값(표본 확인 권장)",
    frozenset({"ctmbaacb1cd", "ctmf8166651"}): _DUP + "일붕사는 의령 봉황대 기슭에 있다",
    frozenset({"ctmd468ca27", "ro310"}): _DUP + "청풍 한벽루는 청풍문화유산단지 안에 있다",
    frozenset({"nax978", "nax990"}): _DUP + "하늘억새길 대표점을 간월재로 잡았다",
}
# 앱 병합에서 place-merge 규칙이 옮기지만 keep 에 맞지 않아 옮기지 않는 drop 값. (keep, 무엇) → 사유.
# 무엇: place 필드 이름(hrs 등) 또는 '상세 <키>[.<언어>]'
_NOT_KEEP = "drop 값이 keep 과 다른 시설을 가리킨다: "
MERGE_SKIP = {
    ("ro889", "hrs"): _NOT_KEEP + "옥정호 외얏날 전망 언덕의 운영 정보라 붕어섬생태공원 운영 정보가 아니다",
    ("ro889", "상세 desc.en"): _NOT_KEEP + "외얏날 전망 언덕 설명이라 붕어섬생태공원 설명이 아니다",
    ("nax217", "상세 zh"): _NOT_KEEP + "ro251 의 공식 중국어 이름은 국립해양유산연구소(연구소) 이름이다",
    ("nax217", "상세 ja"): _NOT_KEEP + "ro251 의 공식 일본어 이름은 국립해양유산연구소(연구소) 이름이다",
}
APP_NAME_FILES = {"names/zh.json": "zh", "names/ja.json": "ja"}   # 웹 공식 중일 이름 파일
# 앱이 지은 중·일 이름 고침이 가리킨, 잘못 붙은 공식 중·일 이름(사용자 결정 2026-12-03). 공식 이름이 이
# 장소가 아니라 상위 시설의 이름이라 정본에서 비우고(fixes.csv field=name, set null, accepted), 앱 이름은 웹
# 번역 층에 둔다. id → (상위 시설, 비울 언어). 앱 이름 고침이 있는 (id, 언어)만 비운다
OFFICIAL_NAME_CLEAR = {
    "rs525": ("킨텍스 전시장", ("zh",)),
    "rs186": ("바람의언덕 관광지", ("zh", "ja")),
    "rs46": ("하이원리조트 단지", ("zh", "ja")),
    "rs138": ("하이원리조트 단지", ("zh", "ja")),
    "rs508": ("상주은모래비치 해변", ("zh", "ja")),
    "rs215": ("인제스피디움 단지", ("zh", "ja")),
    "rs548": ("소노벨제주 리조트 전체", ("zh", "ja")),
}
OFFICIAL_NAME_CLEAR_DATE = "2026-12-03"     # 사용자가 정한 날(--date 와 상관없이 이 날짜)
LANG_KO = {"zh": "중국어", "ja": "일본어"}
NAME_KEY = {"zh": "nameZh", "ja": "nameJa"}

# ── 공식 출처 재확인(사용자 결정 2026-12-09) ─────────────────────────────────────
# 근거 글이 Overture 장소를 쓴 Android 글자 고침(uses_overture)이 넣던 글 값은 Overture 이름·주소일 수 있다. 그 값을
# Overture 와 상관없는 공식 출처(운영사 누리집·한국관광공사·중앙·지방정부 누리집)로 다시 확인했다. 흡수는 Android 값
# 대신 이 표의 값·근거를 쓴다 — 그래서 NOTICE 의 'Overture 에서 옮긴 것은 좌표 값뿐' 이 맞다(docs/pipeline.md
# '공식 출처 재확인'). 근거로 쓰지 않는 곳: Overture·OpenStreetMap·지도(네이버·카카오·구글)·숙박 예약·블로그·위키백과.
#   - 고침 행(fixes.csv): source 끝에 ' · user 2026-12-09', evidence 는 공식 출처 요약과 URL. 공식 값이 Android 값과
#     다르면 set 을 그 값으로(대소문자만 다르면 지금 꼴). 영어 이름은 전국 목록에서 그 장소를 가려야 한다: 공식 페이지가
#     브랜드 없이 시설 이름만 쓰면 그 같은 페이지에 적힌 글로만 브랜드 + 시설 이름을 잇고 evidence 에 그렇게 적는다.
#     공식 영어 이름이 없으면 운영사 공식 한국어 이름을 웹 번역 원칙(yuramit-web docs/i18n.md: 국어의 로마자 표기법 +
#     한국관광공사 영문 표기 관례, 브랜드·호텔은 그 브랜드의 영문 표기)대로 이 레포가 옮기고 그 한국어 페이지를 적는다
#   - 상세 글(details.jsonl): 글의 사실이 모두 공식 출처로 확인되면 그 글을 두고("set" 없음), 확인하지 못한 사실이
#     있으면 확인한 사실만 이 레포가 새로 쓴 글("set")이다 — 확인하지 못한 도로명 주소·길 안내·'공원 안' 은 빼고
#     읍면·동네까지 둔다. "sources" 는 근거 URL(details.jsonl 에는 근거 칸이 없어 docs/pipeline.md 표에 적는다)
# Overture 를 근거로 쓴 글자 고침이 이 표 없이 정본 값을 쓰려 하면 흡수하지 않는다(plan). 표의 항목은 모두 쓰여야
# 한다(main)
OFFICIAL_RECHECK_DATE = "2026-12-09"
OFFICIAL_SOURCE = f"user {OFFICIAL_RECHECK_DATE}"      # 재확인한 고침 행 source 의 끝 조각
_UIC = "https://www.uic.or.kr/UimcPageLink.do?link=open_content/inuri/info/info04&bbsId=info04"
_GWD_MUSEUMS = "https://state.gwd.go.kr/portal/partinfo/culturePhysical/culture/museum"
_KTO_KO = "https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid="
_HIGH1_ROOM = "https://www.high1.com/eng/tnrummanage/RumDetail.do?rumInnb="
_PEACE_PLAZA = "평화광장은 원천 영어 이름의 Peace Plaza, 지점 '점' 은 뺌"
_GWACHEON = "고르는 도시 과천(지역 locKo 는 웹 값 그대로): "
# (id, field) → {"set": 공식 값(Android 값과 다를 때만), "evidence": 한 줄 요약 · URL}
OFFICIAL_TEXT = {
    ("rs432", "name"): {
        "evidence": "공식 영어 이름 없음 — 운영사 누리집의 공식 한국어 이름 '하운드호텔 목포 평화광장점'을 이 레포가 옮김"
                    f"(브랜드는 누리집 주소의 영문 hound, {_PEACE_PLAZA}) · "
                    "http://www.mokpo-hound.com/homepage/KOR/rules/email · "
                    "https://tour.mokpo.go.kr/tour/amusement/accommodations/fee"},
    ("rs503", "name"): {
        "evidence": "공식 영어 이름 없음 — 호텔 누리집의 공식 한국어 이름 '호텔야자 목포평화광장점'을 이 레포가 옮김"
                    f"(브랜드는 누리집 주소의 영문 yaja, {_PEACE_PLAZA}) · https://yajamokpo.wywh.co.kr/"},
    ("rs186", "name"): {
        "set": {"en": "Windy Hill Resort"},
        "evidence": "공식 영어 이름 없음(관광공사 영문의 Resort Bluemau 는 옛 이름) — 운영사 누리집·관광공사 한국어 "
                    "페이지의 공식 이름 '바람의언덕 리조트'를 이 레포가 옮김(바람의언덕은 관광공사 영문 표기 Windy Hill) · "
                    "https://xn--bn1by3foxedsmo4b.com/ · " + _KTO_KO + "ba62da89-eb0f-4bcc-8220-b74ae100202e"},
    ("rs46", "name"): {
        "evidence": "운영사 하이원리조트 영문 누리집의 시설 이름 Hill Condominium 앞에 같은 페이지에 적힌 브랜드 "
                    "High1 Resort 를 붙임(페이지 제목은 시설 이름만) · " + _HIGH1_ROOM + "257&key=1549&pageIndex=1"},
    ("rs138", "name"): {
        "evidence": "운영사 하이원리조트 영문 누리집의 시설 이름 Valley Condominium 앞에 같은 페이지에 적힌 브랜드 "
                    "High1 Resort 를 붙임(페이지 제목은 시설 이름만) · " + _HIGH1_ROOM + "237&key=1548&pageIndex=1"},
    ("rs2", "name"): {
        "evidence": "운영사 소노호텔앤리조트 영문 누리집의 공식 영어 이름 SONO CALM DEL PINO(대소문자만 다르다) · "
                    "https://hotel.sonohotelsresorts.com/daemyung.mvl.yeosu.eng.main.ds/dmparse.dm"},
    ("rs11", "name"): {
        "evidence": "공식 영어 이름 없음 — 운영사 누리집의 공식 한국어 이름 '소노펠리체 빌리지 델피노'를 이 레포가 옮김"
                    "(소노펠리체·델피노는 관광공사·운영사 영문 표기 Sono Felice·Del Pino) · "
                    "https://www.sonohotelsresorts.com/village_dp/location"},
    ("rs215", "name"): {
        "set": {"en": "Take Hotel & Resort Inje Speedium"},
        "evidence": "운영사 인제스피디움 호텔·콘도 영문 누리집의 공식 영어 이름 Take Hotel & Resort Inje Speedium · "
                    "https://hc.speedium.co.kr/view/index.do?SS_SVC_LANG_CODE=ENG"},
    ("rs99", "name"): {
        "evidence": "운영사 소노호텔앤리조트 위치 안내의 공식 영어 이름 SONO BELLE CHEONAN(대소문자만 다르다. 관광공사 "
                    "영문 Sono Belle Cheonan Ocean Adventure 도 같은 표기) · "
                    "https://www.sonohotelsresorts.com/daemyung.saupjang.ca.introduce.location.ds/dmparse.dm · "
                    "https://english.visitkorea.or.kr/svc/contents/contentsView.do?vcontsId=89151"},
    ("rs245", "name"): {
        "evidence": "Ananti Chord 는 한국관광공사 영문 VISITKOREA 가 쓰는 공식 영어 이름(운영사 영문 주소 안내의 ANANTI "
                    "CHORD (Penthouse) 가 이 장소 주소) · "
                    "https://english.visitkorea.or.kr/svc/contents/contentsViewCid.do?cmsCid=1526656 · "
                    "https://ananti.kr/en/board/addressAndCall"},
    ("rs548", "name"): {
        "evidence": "신관의 공식 이름 없음(운영사는 리조트를 A·B·C 동으로 나눈다) — 운영사 누리집의 리조트 이름 "
                    "'소노벨 제주'(SONO BELLE JEJU, rs30 의 영어 이름 Sono Belle Jeju)에 정본 이름의 '신관'을 이 레포가 "
                    "New Building 으로 옮겨 붙임 · "
                    "https://www.sonohotelsresorts.com/daemyung.front.saupjang.jeju.facility_group.ds/dmparse.dm"
                    "?menuNo=02"},
    ("ctm6d0240cd", "region"): {
        "evidence": "도시 바로잡기: 운영사 울산시설공단의 오시는 길 주소가 울산광역시 동구 등대로 100 · " + _UIC},
    ("ctm6d0240cd", "signgu"): {
        "evidence": "도시 고침(울산)에 맞춘 시군구 코드: 운영사 주소의 울산광역시 동구 = 같은 동구 nax307(대왕암공원)의 "
                    "31170 · " + _UIC},
    ("nax321", "region"): {
        "evidence": "도시 바로잡기: 남양주시 문화관광 누리집의 주소가 남양주시 조안면 북한강로 398 · "
                    "https://www.nyj.go.kr/culture/viewTnResrceU.do?resrceNo=365&rcpp=6&si1=2&si2=2&cpn=3&key=253"},
    ("nax704", "pickCity"): {
        "evidence": _GWACHEON + "운영사 서울대공원의 오시는 길 주소가 과천시 대공원광장로 102 · "
                    "https://grandpark.seoul.go.kr/map/directions/ko/S001001001003.do"},
    ("nax705", "pickCity"): {
        "evidence": _GWACHEON + "운영사 서울랜드 누리집의 주소가 과천시 광명로 181 · https://www.seoulland.co.kr/main.asp"},
    ("ctmcf709ca2", "pickCity"): {
        "evidence": _GWACHEON + "국립과천과학관 찾아오시는 길의 주소가 과천시 상하벌로 110 · "
                    "https://smart.sciencecenter.go.kr/gcsci/info/info_map.php"},
    ("ctmdeefdf21", "pickCity"): {
        "evidence": _GWACHEON + "국립현대미술관 과천 관람정보의 주소가 과천시 광명로 313 · "
                    "https://www.mmca.go.kr/visitingInfo/gwacheonInfo.do"},
}
# (id, 칸) → {"set": 이 레포가 다시 쓴 글 {"ko", "en"}(Android 글에 확인하지 못한 사실이 있을 때만), "sources": 근거 URL}
OFFICIAL_DETAILS = {
    ("ctm6d0240cd", "desc"): {
        "sources": ("https://www.uic.or.kr/UimcPageLink.do?link=open_content%2Fthemepark%2Finfo%2Finfo01&bbsId=info01",
                    _UIC)},
    ("ctm8beb23f0", "desc"): {
        "set": {"ko": "동남구 성남면에 있는 천안시 공립 미술관. 천안예술의전당미술관으로 공립미술관에 등록했다가 2019년 "
                      "지금 이름으로 바꿨다.",
                "en": "Cheonan's public art museum in Seongnam-myeon, Dongnam-gu. First registered as the Cheonan Arts "
                      "Center Art Museum, it took its current name in 2019."},
        "sources": ("https://www.cfac.or.kr/intro/OperativeGoals.php",
                    _KTO_KO + "9a24ba2d-ffe6-4561-b943-51e3ad27c239")},
    ("ywx7", "desc"): {
        "set": {"ko": "곤충 3,000여 점을 전시하는 박물관으로 2002년에 문을 열었다. 표는 동강생태정보센터에서 판다.",
                "en": "An insect museum showing about 3,000 exhibits, opened in 2002. Tickets are sold at the Donggang "
                      "Eco Information Center."},
        "sources": (_KTO_KO + "0b633010-4b4b-4519-9fde-af4d6d05246e", "http://www.insectarium.co.kr/")},
    ("na4", "src"): {
        "sources": ("https://www.high1.com/waterworld/contents.do?key=1839",
                    "https://www.high1.com/waterworld/contents.do?key=695")},
    ("ywx7", "src"): {
        "set": {"ko": "영월읍 동강로 716 · 공개 자료 좌표",
                "en": "716 Donggang-ro, Yeongwol-eup · Coordinates corrected to public data"},
        "sources": (_GWD_MUSEUMS,)},
    ("ywx9", "src"): {
        "sources": (_GWD_MUSEUMS, _KTO_KO + "3934f063-71c0-4dfa-829e-ba0a349e9e9b")},
    ("gjx20", "src"): {
        "set": {"ko": "경주 한옥호텔 라궁 기준 · 공개 자료 좌표",
                "en": "Ragung hanok hotel, Gyeongju · Coordinates corrected to public data"},
        "sources": ("https://korean.visitkorea.or.kr/detail/rem_detail.do"
                    "?cotid=9d562813-5d76-4635-9191-546ef9bbabf7",)},
    ("jdx72", "src"): {
        "set": {"ko": "제주시 한림읍 금악리 · 대략 위치 (반경 300m)",
                "en": "Geumak-ri, Hallim-eup, Jeju · Approximate location (300 m radius)"},
        "sources": (_KTO_KO + "dace357c-7543-4dac-ad0d-c4603477242c",)},
}

TEXT_PLACE_FIELDS = {          # text-fixes set 키 → fixes.csv field
    frozenset({"en"}): "name",
    frozenset({"locKo", "pickCity"}): "region",
    frozenset({"locKo", "pickCity", "macro"}): "region",
    frozenset({"pickCity"}): "pickCity",
}
WEB_LAYER = {                  # 웹 전용 층 → 9단계 웹 PR 에서 직접 반영
    "translations/place-names.es.json", "translations/place-names.zh.json",
    "translations/place-names.ja.json", "home/citytour.json", "theme/extras.json",
}
NOT_PLACE = {                  # 장소가 아닌 위치 레코드 → 12단계
    "planner/tic.json", "translations/addresses.en.json", "course/hubs.json",
    "planner/stays.json", "planner/ferry.json", "translations/names.en.json",
    "planner/wide.json",
}
# 키가 Android 고침이 새로 넣은 관광안내소 주소 글인 번역표(웹 영어 주소표). 1a77e1f 의 36행 모두 그 고침이나 같은
# 주소를 tic.json 에 넣은 고침이 Overture 를 근거로 썼고, 주소를 Overture 에서 옮겼는지 대조만 했는지 기록하지
# 않았다. 그래서 CLAUDE.md 1번(Overture 주소 원문을 옮기지 않는다)대로 판정표에 target·name·keys 를 쓰지 않고
# 판정표·row(= 고침 번호)로만 찾는다(12단계. 12단계 판정표 android-locations.csv 도 같다)
ADDRESS_KEY_TABLE = "translations/addresses.en.json"
# 판정표의 식별 칸. Overture 를 근거로 쓴 고침만이 새로 넣은 글은 이 칸에 들어가지 않는다(overture_text_cells)
IDENTITY_COLUMNS = ("target", "name", "keys", "note")

ANDROID_FIX_COLUMNS = ("row", "file", "target", "name", "decision", "fixId", "review",
                       "wasLat", "wasLng", "setLat", "setLng", "canonLat", "canonLng",
                       "distanceM", "webFix", "webFixSource", "precision", "check", "note")
ANDROID_TEXT_COLUMNS = ("row", "file", "target", "name", "keys", "class", "decision", "fixId",
                        "note")
BED_COLUMNS = ("id", "ko", "webLat", "webLng", "dataLat", "dataLng", "distanceM", "status",
               "verdict", "androidLat", "androidLng", "androidDistanceM")


# ── 읽기 ─────────────────────────────────────────────────────────────────
def git_show(repo, ref, path):
    return subprocess.run(["git", "-C", repo, "show", f"{ref}:{path}"], capture_output=True,
                          check=True).stdout


def read_android(repo, ref):
    commit = subprocess.run(["git", "-C", repo, "rev-parse", "--short=7", ref],
                            capture_output=True, text=True, check=True).stdout.strip()
    coord = json.loads(git_show(repo, ref, "assets/data_app/coord-fixes.json"))["fixes"]
    text = json.loads(git_show(repo, ref, "assets/data_app/text-fixes.json"))["fixes"]
    return commit, coord, text


def read_web_copy(repo, ref, files):
    """Android 레포의 assets/data(웹 공개 파일 사본) 텍스트. 판정표에 옮길 이름을 거르는 데만 쓴다."""
    out = {}
    for fl in sorted(files):
        try:
            out[fl] = git_show(repo, ref, f"assets/data/{fl}").decode("utf-8")
        except subprocess.CalledProcessError:
            out[fl] = ""
    return out


def public_names(out, by, web_copy):
    """판정표 name 열: 원장 id 면 정본 이름, 아니면 웹 공개 파일에 그대로 있는 이름만 둔다.
    Android 가 쓴 꼬리표('이름 영어: …', '… → …' 등)는 웹 값이 아니라 옮기지 않는다."""
    for key in ("coord", "text"):
        for _, f, d in out[key]:
            pid = next((p for p in d["target"].split("/") if p in by), None)
            if pid:
                d["name"] = by[pid]["ko"]
            elif d["name"]:
                quoted = json.dumps(d["name"], ensure_ascii=False)
                if quoted not in web_copy.get(d["file"], ""):
                    d["name"] = ""


def _strings(v):
    """값 안의 글(dict 의 값과 list 의 원소를 따라 들어간다. 안쪽 dict 의 키는 필드 이름이라 보지 않는다)."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, list):
        for x in v:
            yield from _strings(x)


def overture_only_text(out, web_copy, names):
    """Overture 를 근거로 쓴 고침(uses_overture)만이 새로 넣은 글: 그 고침의 set 값(was 와 다른 것) 안의 글과 새
    키·경로 중 웹 공개 파일 사본(고치기 전 웹 값)에 없고 정본 장소 이름도 아닌 것. 그 고침이 글을 Overture 에서
    옮겼는지 대조만 했는지 기록하지 않았으므로 판정표에 옮기지 않는다(CLAUDE.md 1번). names: 정본 이름(ko·en)."""
    web = "".join(web_copy.values())
    new = set()
    for key in ("coord", "text"):
        for _, f, _ in out[key]:
            if not uses_overture(f.get("why")):
                continue
            was = f.get("was") or {}
            cand = [p for p in f.get("path") or [] if isinstance(p, str)]
            for k, v in (f.get("set") or {}).items():
                if v != was.get(k):
                    cand.extend(_strings(v))
                if not f.get("match") and not f.get("path"):    # {키: 값} 표의 키
                    cand.append(k)
            for s in cand:
                if len(s) >= 2 and json.dumps(s, ensure_ascii=False) not in web and s not in names:
                    new.add(s)
    return new


def overture_text_cells(out, new):
    """판정표 식별 칸(IDENTITY_COLUMNS) 중 new(overture_only_text) 의 글이 든 칸 [(판정표, row, 열)]. 비어야 한다."""
    cells = []
    for sheet, rows in (("android-fixes.csv", coord_table(out["coord"])),
                        ("android-text-fixes.csv", text_table(out["text"]))):
        for r in rows:
            for col in IDENTITY_COLUMNS:
                v = str(r.get(col) or "")
                if v and any(s in v for s in new):
                    cells.append((sheet, r["row"], col))
    return cells


def overture_text_values(out, inp, new):
    """흡수가 새로 쓰는 장소 값 중 new(overture_only_text) 의 글이 든 자리 [(파일, 자리)]. 비어야 한다. 새 고침 행의
    set 과 바뀐 상세 글을 본다. 공식 출처로 다시 확인한 고침 행(source 끝이 OFFICIAL_SOURCE)과 상세 글
    (OFFICIAL_DETAILS)은 보지 않는다 — 그 값은 공식 출처로 확인한 값이거나 이 레포가 공식 출처로 쓴 값이라, Android
    값과 같아도 근거가 공식 출처다."""
    old_ids = {f["fixId"] for f in inp["fixes"]}
    bad = []
    for f in out["fixes"]:
        if f["fixId"] in old_ids or f["source"].endswith(f" · {OFFICIAL_SOURCE}"):
            continue
        if any(s in v for v in _strings(f["set"]) for s in new):
            bad.append(("places/fixes.csv", f"fixId {f['fixId']}"))
    for pid, d in out["details"].items():
        before = inp["details"].get(pid) or {}
        for field, v in d.items():
            if (pid, field) in OFFICIAL_DETAILS:
                continue
            if v != before.get(field) and any(s in t for t in _strings(v) for s in new):
                bad.append(("places/details.jsonl", f"{pid}/{field}"))
    return bad


# ── 짧은 분류명 (근거 원문은 옮기지 않는다) ────────────────────────────────
def check_label(why):
    """Android 근거 글의 검증 태그를 짧은 분류명으로. 글 자체는 쓰지 않는다."""
    tags = re.findall(r"\[([^\]]*)\]", why or "")
    for t in tags:
        if "검증 동의" in t:
            return "검증 동의"
        if t.startswith("세 번째 판정"):
            return "세 번째 판정"
        if t.startswith("검증자가 좌표를 다시"):
            return "검증자가 다시 잡음"
        if t.startswith("판정자는 좌표를 못 찾"):
            return "검증자가 찾음"
        if t.startswith("좌표 찾기"):
            return "좌표 찾기"
        if t.startswith("자동 확인"):
            return "자동 확인"
    return "태그 없음"


def uses_overture(why):
    return "overture" in (why or "").lower()


# 고친 점이 대략 위치라는 표시. (1) 좌표 찾기 태그(닫히지 않고 잘린 태그도), (2) 고친 점을 반경 N m 로
# 둔다는 문장('…반경 N m로 둠', '…찾지 못해 반경 N m'). 고치기 전 좌표가 대략값이었다는 '대략' 과
# 옛 좌표 둘레를 반경으로 설명하는 문장은 보지 않는다
APPROX_TAG = re.compile(r"\[(?:[^\[\]]*· )?좌표 찾기: 대략")
APPROX_RADIUS = re.compile(r"반경 ?\d+ ?m(?:로 (?:둠|둔다|잡음|잡았음)| 안으로 봄)"
                           r"|(?:못해|못 찾아) 반경 ?\d+ ?m")


def precision_of(why):
    """고친 점의 정밀도(fixes.csv precision): approx | exact."""
    why = why or ""
    return "approx" if APPROX_TAG.search(why) or APPROX_RADIUS.search(why) else "exact"


OVERTURE_POINT_TAG = re.compile(r"\[자동 확인: (?:자동 확인: )?제안점 0m 안에 Overture")
COORD_PAIR = re.compile(r"(3[3-8]\.\d{3,7}) ?[,/] ?(1(?:2[4-9]|3[0-2])\.\d{3,7})")


def overture_point(f):
    """고친 점이 Overture 장소 점 좌표 그대로인가. 자동 확인 '제안점 0m 안에 Overture' 이거나, 근거 글에서
    Overture 장소를 든 바로 뒤(60자 안)에 적힌 좌표가 고친 값과 같으면 그렇다."""
    why = f.get("why") or ""
    if OVERTURE_POINT_TAG.search(why):
        return True
    lat, lng = f["set"]["lat"], f["set"]["lng"]
    for m in COORD_PAIR.finditer(why):
        if (abs(float(m.group(1)) - lat) < 1e-9 and abs(float(m.group(2)) - lng) < 1e-9
                and "overture" in why[max(0, m.start() - 60):m.start()].lower()):
            return True
    return False


# ── 좌표 근거 (details src) ───────────────────────────────────────────────
# 웹 시트 「좌표 기준」 줄의 글(places.json sourceKo·sourceEn). 웹은 좌표를 고칠 때 대개 src 의 좌표 근거 조각을
# 「위키백과 좌표」 같은 새 근거로 바꿔 썼다(앞의 명단 조각은 두었다. 좌표만 고치고 src 를 둔 곳도 있다 —
# docs/pipeline.md). Android 좌표를 받은 장소는 이 도구가 그렇게 한다.
# 근거는 고침의 구조화된 값(Overture 점 그대로인가 · precision)으로만 정한다 — Android 근거 원문은 쓰지 않는다.
# 뒤에 그 장소의 좌표를 다시 고치면 사람이 src 도 고친다(tests/test_places_android.py coord_basis_problems 가 본다).
# (Overture 점 그대로인가, precision) → (한국어, 영어)
COORD_BASIS = {
    (True, "exact"): ("Overture 장소 좌표", "Overture Maps place coordinates"),
    (True, "approx"): ("Overture 장소 기준 대략 위치",
                       "Approximate location from an Overture Maps place"),
    (False, "exact"): ("앱 점검 좌표", "App-checked coordinates"),
    (False, "approx"): ("앱 점검 기준 대략 위치", "App-checked approximate location"),
}
# 좌표 근거 조각(바꿔 쓸 것). 그 밖의 조각은 장소가 들어온 명단이라 둔다(「국가유산 보물 소재지(보물 1건)」 등)
BASIS_KO = re.compile(r"좌표|위치|지오코딩|기준")
BASIS_EN = re.compile(r"Address-based|[Gg]eocod|[Cc]oordinates|[Aa]pproximate|\b[Ii]nside\b|\(verify\)")


def _non_basis(text, basis):
    """' · ' 조각(조각 안의 '; ' 부분까지) 중 좌표 근거가 아닌 것."""
    out = []
    for seg in (text or "").split(" · "):
        parts = [p for p in seg.split("; ") if p.strip() and not basis.search(p)]
        if parts:
            out.append("; ".join(parts))
    return out


def coord_basis_src(src, point, precision):
    """Android 좌표를 받은 장소의 새 src. 좌표 근거 조각을 COORD_BASIS 문구로 바꾸고 명단 조각은 둔다.
    영어(en)는 있던 곳만 같은 방법으로 바꾸고, 없던 곳에는 적지 않는다. 웹·앱의 외국어 화면(sourceText)은
    `en ?? ko` 를 조각으로 나눠 번역표(translations/sources.json)로 옮긴다. 영어를 새로 적으면 중·일·스페인어
    화면이 번역표로 옮기던 한국어 조각(「한국관광공사 연관 관광지」 같은 명단, 좌표 근거) 대신 영어 문구만 보인다.
    그래서 새 문구는 한국어 4개 · 영어 4개(영어가 있던 곳) 모두 9단계 웹이 sources.json 에 4개 언어로 넣었다."""
    ko, en = COORD_BASIS[(bool(point), precision)]
    src = dict(src or {})
    src["ko"] = " · ".join(_non_basis(src.get("ko"), BASIS_KO) + [ko])
    if src.get("en"):
        src["en"] = " · ".join(_non_basis(src["en"], BASIS_EN) + [en])
    return src


def app_name_fix(f, merges_keep):
    """앱이 지은 중·일 이름 고침인가 — 웹 공식 이름 파일(names/zh·ja.json)이나 그 사본인 place-details
    zh·ja 를 고친 것. 앱은 공식 이름의 출처가 아니므로 정본 공식 이름(details zh·ja)에 넣지 않는다.
    앱 병합에서 drop 의 공식 이름으로 빈 칸을 채우는 것(was 가 모두 빈 값)은 아니다."""
    if f["file"] in APP_NAME_FILES:
        return True
    if f["file"] != "planner/place-details.json" or len(f.get("path") or []) != 1:
        return False
    keys = set(f.get("set") or {})
    if not keys or not keys <= set(APP_NAME_FILES.values()):
        return False
    return not (f["path"][0] in merges_keep and all(v is None for v in f["was"].values()))


def km(m):
    return f"{m / 1000:.2f}km" if m >= 1000 else f"{round(m)}m"


def url_text(s):
    """URL 에 넣을 이름. 사람이 읽게 한글은 두고 URL 을 끊는 글자만 바꾼다."""
    return "".join(ch if ord(ch) > 127 else quote(ch, safe="()-_.~") for ch in str(s))


def kakao_link(label, lat, lng):
    return f"https://map.kakao.com/link/map/{url_text(label)},{lat},{lng}"


def kakao_search(name):
    return f"https://map.kakao.com/?q={url_text(name)}"


def target_of(f):
    m = f.get("match") or {}
    if "id" in m:
        return m["id"]
    if f.get("path"):
        return "/".join(str(p) for p in f["path"])
    if not m and len(f.get("set") or {}) == 1:      # {키: 값} 하나만 고치는 표(이름표 등)
        return next(iter(f["set"]))
    return " ".join(f"{k}={v}" for k, v in m.items()) or ""


def _same(a, b):
    """was 비교. 웹 JSON 은 빈 vz·hrs 를 빼 null 로 적는다 — 빈 문자열과 같게 본다."""
    return (a in (None, "") and b in (None, "")) or a == b


# ── 판정 ─────────────────────────────────────────────────────────────────
def _web_fix(inp, pid):
    """pid 의 좌표를 지금 값으로 만든 웹 고침(seeded) 중 마지막 것."""
    out = None
    for f in sorted(inp["fixes"], key=lambda f: f["fixId"]):
        if f["id"] == pid and f["field"] == "coord" and f["status"] in pm.APPLIED:
            out = f
    return out


def judge_coord(inp, by, coord):
    """좌표 고침 판정 [(행 번호, 고침, 판정 dict)]. 권역 면 검사는 나중에(글자 고침의 macro 반영 뒤)."""
    planner = {}
    out = []
    for i, f in enumerate(coord, 1):
        d = {"row": i, "file": f["file"], "target": target_of(f), "name": f.get("name", ""),
             "decision": "", "fixId": "", "review": "", "note": ""}
        if f["file"] in PLANNER:
            pid = f["match"]["id"]
            r = by.get(pid)
            d["check"] = check_label(f.get("why"))
            d["precision"] = precision_of(f.get("why"))
            d["overture"] = uses_overture(f.get("why"))
            d["overturePoint"] = overture_point(f)
            if r is None or r["status"] != "active":
                d.update(decision="rejected", note=f"정본에 active 로 없다({r and r['status']})")
                out.append((i, f, d))
                continue
            cur = {"lat": r["lat"], "lng": r["lng"]}
            d["canon"] = cur
            d["dist"] = pm.meters(cur["lat"], cur["lng"], f["set"]["lat"], f["set"]["lng"])
            web = _web_fix(inp, pid)
            if web is not None and web["source"].startswith("web"):
                d["webFix"] = web
            if f["was"] == cur:
                d["decision"] = "accepted"
            elif web is not None and web["was"] == f["was"] and web["set"] == cur:
                d.update(decision="accepted",
                         note=f"was 다시 잡음: Android 는 웹 fix {web['fixId']}({web['source']}) "
                              "이전 값을 기준으로 고쳤다. 사용자 결정대로 Android 값")
            else:
                d.update(decision="rejected", note=f"was {f['was']} 가 정본 {cur} 와 다르고 설명할 "
                                                   "고침이 없다")
            lat, lng = f["set"]["lat"], f["set"]["lng"]
            if d["decision"] == "accepted" and not (
                    chk.LAT_RANGE[0] <= lat <= chk.LAT_RANGE[1]
                    and chk.LNG_RANGE[0] <= lng <= chk.LNG_RANGE[1]):
                d.update(decision="rejected", note="한국 좌표 범위 밖")
            if d["decision"] == "accepted" and "webFix" in d and d["dist"] > REVIEW_M:
                d["review"] = "needed"
            planner[pid] = (f, d)
        elif f["file"] == COURSE:
            pid = f["match"]["id"]
            p = planner.get(pid)
            if p and p[0]["set"] == f["set"]:
                d.update(decision="superseded",
                         note=f"테마 사본: 플래너 고침 #{p[1]['row']} 과 같은 값(정본은 id 하나)")
            else:
                d.update(decision="rejected",
                         note="테마 층 소유 행(설계 ⑩): 9단계 웹 테마 파일에 직접 넣는다")
        else:
            d.update(decision="deferred", note="장소가 아닌 위치 레코드: 12단계")
        out.append((i, f, d))
    return out


def text_class(f):
    fl = f["file"]
    if fl in WEB_LAYER:
        return "웹 전용 층"
    if fl in NOT_PLACE:
        return "장소 아님"
    if fl == "planner/regions.json":
        p = f.get("path") or []
        return "정본" if p and p[0] in ("cities", "placeCounts") else "장소 아님"
    return "정본"


def judge_text(inp, by, text, merges_keep):
    """글자 고침 판정 [(행, 고침, 판정 dict)]. 정본 고침 후보는 d['apply'] 에 담는다."""
    out = []
    details = inp["details"]
    for i, f in enumerate(text, 1):
        cls = text_class(f)
        keys = "drop" if f.get("drop") else " ".join(sorted(f.get("set") or {}))
        d = {"row": i, "file": f["file"], "target": target_of(f), "name": f.get("name", ""),
             "keys": keys, "class": cls, "decision": "", "fixId": "", "note": ""}
        fl = f["file"]
        if cls == "정본" and app_name_fix(f, merges_keep):
            if fl in APP_NAME_FILES:
                d["target"], lang = next(iter(f["set"])), APP_NAME_FILES[fl]
            else:
                d["target"], lang = f["path"][0], next(iter(f["set"]))
            clear = OFFICIAL_NAME_CLEAR.get(d["target"])
            if clear and lang in clear[1]:
                # translations: 잘못 붙은 공식 이름은 plan() 6) 의 고침이 비우고(fixId 는 거기서 채운다),
                # 앱 이름은 웹 번역 층으로. 정본·웹이 받았으므로 10단계가 Android 에서 지운다
                d.update(**{"class": "웹 전용 층"}, decision="translations", lang=lang,
                         note=f"웹 번역 층에 흡수. 앱이 지은 {lang} 이름(공식 이름 아님)은 웹 "
                              f"translations/place-names.{lang}.json 에 둔다(9단계 웹). 같은 id 의 공식 "
                              f"{lang} 이름은 상위 시설({clear[0]}) 이름이라 fixId 의 고침으로 비웠다(사용자 "
                              f"결정 {OFFICIAL_NAME_CLEAR_DATE}). Android text-fixes 에서 이 행을 지운다(10단계)")
            else:
                # held: 정본 공식 이름에도(사용자 결정) 웹 앱 이름표에도(같은 id 에 공식 이름이 있으면 웹은
                # 공식 이름을 쓴다) 넣을 수 없다. 사람이 정할 때까지 앱에 남긴다
                d.update(**{"class": "웹 전용 층"}, decision="held",
                         note=f"보류. 앱이 지은 {lang} 이름(공식 이름 아님, 사용자 결정: 정본 중일 이름은 "
                              f"공식 이름만)이라 정본 공식 이름(details {lang})은 그대로 두고, 같은 id 에 공식 "
                              f"이름이 있어 웹 번역 층 translations/place-names.{lang}.json 에도 넣지 않는다. "
                              "잘못 붙은 공식 이름을 비울지 사람이 정하기 전까지 Android text-fixes 에서 이 행을 "
                              "지우지 않는다(10단계)")
        elif cls == "웹 전용 층":
            d.update(decision="deferred-9", note="웹 전용 층: 9단계 웹 PR 에서 웹 파일에 직접")
        elif cls == "장소 아님":
            d.update(decision="deferred-12", note="장소가 아닌 레코드: 12단계(places/locations.csv)")
            if fl == ADDRESS_KEY_TABLE:
                d.update(target="", name="", keys="")     # 주소 글을 옮기지 않는다(판정표·row 로 찾는다)
        elif fl in PLANNER:
            pid = f["match"]["id"]
            r = by.get(pid)
            if f.get("drop"):
                d.update(decision="merged", note="앱 병합: place-merge 로 합친다(별칭 행 참고)")
            elif pid in merges_keep and set(f["set"]) <= {"vz", "hrs", "bf"}:
                d.update(decision="merged", note=f"합친 {merges_keep[pid]} 의 값 옮기기: "
                                                 "place-merge 가 옮긴 값과 같은지 확인")
                d["expect"] = (pid, f["set"])
            else:
                field = TEXT_PLACE_FIELDS.get(frozenset(f["set"]))
                bad = [k for k in f["was"] if not _same(r.get(k), f["was"][k])]
                if field is None:
                    d.update(decision="rejected", note=f"정본 field 로 옮길 수 없는 키 {keys}")
                elif bad:
                    d.update(decision="rejected", note=f"was 가 정본과 다르다: {bad}")
                else:
                    d.update(decision="accepted")
                    d["apply"] = (pid, field, dict(f["was"]), dict(f["set"]))
                    if field == "name" and r["nameEnSource"] == "official":
                        d["note"] = ("앱이 고른 영어 이름. nameEnSource 는 official 그대로 둔다(analytics "
                                     "English 열에 웹과 같게 나간다. 사용자 결정 2026-12-03)")
        elif fl == "planner/place-aliases.json":
            drop, keep = next(iter(f["set"].items()))
            d["target"] = drop
            d.update(decision="merged", note=f"{drop} → {keep}")
            d["alias"] = (drop, keep)
        elif fl == "planner/place-details.json":
            path = f["path"]
            pid = path[0]
            cur = details.get(pid, {})
            if len(path) > 1:
                cur = cur.get(path[1]) or {}
            bad = [k for k in f["was"] if not _same(cur.get(k), f["was"][k])]
            if pid in merges_keep and all(f["was"][k] is None for k in f["was"]):
                d.update(decision="merged", note=f"합친 {merges_keep[pid]} 의 상세 빈 칸 채우기: "
                                                 "place-merge(mergeDetail) 결과와 같은지 확인")
                d["expectDetail"] = (path, f["set"])
            elif bad:
                d.update(decision="rejected", note=f"was 가 정본 상세와 다르다: {bad}")
            else:
                d.update(decision="details", note="places/details.jsonl 에 직접 반영")
                d["detail"] = (path, f["set"])
        elif fl == "translations/place-names.en.json":
            pid, val = next(iter(f["set"].items()))
            d["target"] = pid
            d.update(decision="projection",
                     note="웹 place-names.en.json 은 nameEnSource=app 장소의 en 을 투영한다. "
                          "같은 장소의 en 고침이 이 값을 만든다")
            d["expectEn"] = (pid, val)
        elif fl == "planner/regions.json":
            p = f["path"]
            if p[0] == "cities":
                d.update(decision="cities", note="data/mapping/cities.json 도시 좌표")
                d["city"] = (p[1], f["was"], f["set"])
            else:
                d.update(decision="projection",
                         note="placeCounts 는 place_build 투영이 active pickCity 로 센다")
                d["expectCounts"] = f["set"]
        else:
            d.update(decision="rejected", note="분류하지 못한 파일")
        out.append((i, f, d))
    return out


def outside_other_region(shapes, lat, lng, macro):
    for key, polys in shapes.items():
        if key != macro and any(chk._in_polygon(lat, lng, p) for p in polys):
            return key
    return None


# ── 계획 ─────────────────────────────────────────────────────────────────
def plan(inp, coord, text, commit, date):
    """흡수 결과. inp 는 place_build.load_inputs() 꼴. 잘못되면 ValueError."""
    if any(f["source"].startswith("android ") for f in inp["fixes"]):
        raise ValueError("fixes.csv 에 Android 고침이 이미 있다(한 번만 흡수한다). 새 Android 고침은 "
                         "place-fix 로 pending 행을 더한다")
    rows = place_build.build(inp)
    by = {r["id"]: r for r in rows}

    aliases = OrderedDict()
    for f in text:
        if f["file"] == "planner/place-aliases.json":
            drop, keep = next(iter(f["set"].items()))
            aliases[drop] = keep
    drops = {f["match"]["id"] for f in text if f["file"] in PLANNER and f.get("drop")}
    if set(aliases) != drops:
        raise ValueError(f"앱 별칭과 앱이 뺀 행이 다르다: {sorted(set(aliases) ^ drops)}")
    keep_of = {}
    for drop, keep in aliases.items():
        keep_of.setdefault(keep, drop)

    cj = judge_coord(inp, by, coord)
    tj = judge_text(inp, by, text, keep_of)

    # 글자 고침이 바꾸는 권역(macro)을 먼저 반영해 권역 면을 본다
    macro = {r["id"]: r["macro"] for r in rows}
    for _, f, d in tj:
        if "apply" in d and "macro" in d["apply"][3]:
            macro[d["apply"][0]] = d["apply"][3]["macro"]
    allow_region = {a["id"] for a in inp["allow"]["region-shapes"]}
    used_region_allow = {}
    for _, f, d in cj:
        if f["file"] in PLANNER and d["decision"] == "accepted":
            pid = f["match"]["id"]
            other = outside_other_region(inp["shapes"], f["set"]["lat"], f["set"]["lng"],
                                         macro[pid])
            if other and pid not in allow_region:
                if pid in REGION_ALLOW:
                    used_region_allow[pid] = REGION_ALLOW[pid]
                    d["note"] = (d["note"] + " · " if d["note"] else "") + \
                        f"{other} 면 안: 권역 면 허용목록에 넣음"
                else:
                    d.update(decision="rejected", review="",
                             note=f"권역 {macro[pid]} 인데 고친 점이 {other} 면 안")

    fixes = [dict(f) for f in inp["fixes"]]
    next_id = [max((f["fixId"] for f in fixes), default=0)]

    def add_fix(**kw):
        next_id[0] += 1
        row = {"fixId": next_id[0], "precision": "", "status": "accepted",
               "decidedBy": "android/user-rule", "decidedAt": date, "review": ""}
        row.update(kw)
        fixes.append(row)
        return next_id[0]

    # 1) 좌표 고침 (Android 파일 순서)
    for i, f, d in cj:
        if f["file"] not in PLANNER or d["decision"] != "accepted":
            continue
        pid = f["match"]["id"]
        src = f"android {commit} coord-fixes#{i}"
        ev = [f"Android 좌표 점검 채택({d['check']}) · {km(d['dist'])} 이동"]
        if d.get("overturePoint"):
            src += f" · overture {OVERTURE_RELEASE} point"
            ev.append(f"좌표는 Overture Maps Foundation 장소 점(places {OVERTURE_RELEASE}) 그대로 "
                      "https://overturemaps.org")
        elif d.get("overture"):
            src += f" · overture {OVERTURE_RELEASE}"
            ev.append("Overture Maps Foundation 장소 데이터와 대조 https://overturemaps.org")
        if "webFix" in d:
            ev.append(f"웹 고침 fix {d['webFix']['fixId']} 위에 다시 고침")
        if d["note"].startswith("was 다시 잡음"):
            ev.append(f"Android 는 웹 fix {d['webFix']['fixId']} 이전 값 기준")
        ev.append("카카오맵 " + kakao_link(pid, f["set"]["lat"], f["set"]["lng"]))
        d["fixId"] = add_fix(id=pid, field="coord", was=dict(d["canon"]),
                             set={"lat": f["set"]["lat"], "lng": f["set"]["lng"]},
                             source=src, evidence=" · ".join(ev), precision=d["precision"],
                             review=d["review"])

    # 2) 글자 고침 → master 값 (이름·도시·고르는 도시). Overture 를 근거로 쓴 고침은 공식 출처로 다시 확인한 값·근거
    #    (OFFICIAL_TEXT)를 쓴다
    official = set()        # 쓴 OFFICIAL_TEXT·OFFICIAL_DETAILS 키 (종류, id, 칸)

    def recheck(pid, field, f, new, src, ev):
        rc = OFFICIAL_TEXT.get((pid, field))
        if rc is None:
            if uses_overture(f.get("why")):
                raise ValueError(f"Overture 를 근거로 쓴 글자 고침({pid} {field})의 값은 공식 출처로 다시 확인한 값만 "
                                 "쓴다(OFFICIAL_TEXT 에 넣는다)")
            return new, src, ev
        official.add(("text", pid, field))
        return {**new, **rc.get("set", {})}, f"{src} · {OFFICIAL_SOURCE}", rc["evidence"]

    summary = {"name": "영어 이름 바로잡기: 다른 장소와 겹치거나 한글을 글자대로 옮긴 값을 시설 이름으로",
               "region": "도시 바로잡기: 주소와 고친 핀이 {to} 행정구역",
               "pickCity": "고르는 도시 {to}: 주소가 {to} 행정구역(지역 locKo 는 웹 값 그대로)"}
    for i, f, d in tj:
        if "apply" not in d:
            continue
        pid, field, was, new = d["apply"]
        r = by[pid]
        if field == "region":
            en = (inp["cities"]["cities"].get(new["locKo"]) or {}).get("en")
            if en and r["regionEn"] != en:
                was["regionEn"], new["regionEn"] = r["regionEn"], en
        to = new.get("locKo") or new.get("pickCity")
        ev = summary[field].format(to=to) + f" (Android 글자 점검 채택) · {kakao_search(r['ko'])}"
        new, src, ev = recheck(pid, field, f, new, f"android {commit} text-fixes#{i}", ev)
        d["fixId"] = add_fix(id=pid, field=field, was=was, set=new, source=src, evidence=ev)
        if pid in SIGNGU_WITH_REGION:
            code, ref = SIGNGU_WITH_REGION[pid]
            if r["signgu"] != code:
                code_set, src, ev = recheck(pid, "signgu", f, {"signgu": code}, f"android {commit} text-fixes#{i}",
                                            f"도시 고침({to})에 맞춘 시군구 코드: 가까운 {ref}"
                                            f"({by[ref]['ko']})와 같은 {code} · {kakao_search(r['ko'])}")
                n = add_fix(id=pid, field="signgu", was={"signgu": r["signgu"]}, set=code_set, source=src,
                            evidence=ev, decidedBy="data/user-rule")
                d["fixId"] = f"{d['fixId']} {n}"

    # 3) 상세 직접 반영. 공식 출처로 다시 확인한 상세 글(OFFICIAL_DETAILS)은 확인한 Android 글이거나 이 레포가
    #    다시 쓴 글("set")
    details = copy.deepcopy(inp["details"])
    for i, f, d in tj:
        if "detail" not in d:
            continue
        path, new = d["detail"]
        rc = OFFICIAL_DETAILS.get(tuple(path[:2]))
        if rc is not None:
            if "set" in rc:
                new = {k: rc["set"][k] for k in new}
            official.add(("detail", *path[:2]))
        tgt = details.setdefault(path[0], {})
        if len(path) > 1:
            tgt = tgt.setdefault(path[1], {})
        tgt.update(new)

    # 4) 앱 병합 28쌍. 앱과 같은 keep 방향으로 place-merge 규칙(mergePlace·mergeDetail: keep 의 빈 칸을
    #    drop 값으로 채움)대로 합친다(별칭·상태 기록 행·명단 다시 매기기·같은 좌표 허용목록 포함).
    #    규칙이 옮기지만 keep 에 맞지 않는 drop 값(다른 시설의 값)만 MERGE_SKIP 으로 빼고, 앱이 옮기지
    #    않았지만 규칙대로 옮긴 값(같은 장소의 공식 중일 이름 등)과 함께 판정표 메모에 남긴다.
    #    앱이 옮긴 값은 이 결과와 같아야 한다(verify)
    app_moved = {}
    for _, f, d in tj:
        if "expect" in d:
            app_moved.setdefault(d["expect"][0], set()).update(d["expect"][1])
        if "expectDetail" in d:
            path, new = d["expectDetail"]
            app_moved.setdefault(path[0], set()).update(
                "상세 " + ".".join(path[1:] + [k]) for k in new)
    skipped, beyond = [], []
    cur = dict(inp, fixes=fixes, details=details)
    for drop, keep in aliases.items():
        reason = f"Android 앱 병합(같은 장소): {by[drop]['ko']} → {by[keep]['ko']}"
        before = copy.deepcopy(cur["details"].get(keep) or {})
        out = merge_tool.plan(cur, keep, drop, reason, f"android {commit} text-fixes.json",
                              date, check=False)
        base = len(cur["fixes"])
        kept = []
        for f in out["fixes"][base:]:
            if f["id"] == keep and f["field"] != "status":
                for k, v in f["set"].items():
                    if (keep, k) in MERGE_SKIP:
                        skipped.append((drop, keep, k, v, MERGE_SKIP[(keep, k)]))
                    elif k not in app_moved.get(keep, ()):
                        beyond.append((drop, keep, k, v))
                keys = [k for k in f["set"] if (keep, k) not in MERGE_SKIP]
                if not keys:
                    continue
                f = dict(f, was={k: f["was"][k] for k in keys}, set={k: f["set"][k] for k in keys})
            if f["decidedBy"] == "merge":
                f["decidedBy"] = "merge/android"
            kept.append(f)
        for n, f in enumerate(kept, 1):
            f["fixId"] = cur["fixes"][-1]["fixId"] + n if cur["fixes"] else n
        out["fixes"] = out["fixes"][:base] + kept
        got = copy.deepcopy(out["details"][keep])
        for k in got:                                   # 규칙이 채운 상세 값(키·언어 단위)
            if isinstance(got[k], dict):
                subs = [(f"{k}.{kk}", got[k][kk], (before.get(k) or {}).get(kk)) for kk in got[k]]
            else:
                subs = [(k, got[k], before.get(k))]
            for what, v, was in subs:
                if v == was:
                    continue
                label = "상세 " + what
                if (keep, label) in MERGE_SKIP:
                    skipped.append((drop, keep, label, v, MERGE_SKIP[(keep, label)]))
                elif label not in app_moved.get(keep, ()):
                    beyond.append((drop, keep, label, v))
        for (kp, label), _ in MERGE_SKIP.items():      # 뺄 값은 keep 의 원래 값으로 되돌린다
            if kp != keep or not label.startswith("상세 "):
                continue
            top, _, sub = label[3:].partition(".")
            src = before.get(top) if not sub else (before.get(top) or {}).get(sub)
            has = top in before if not sub else sub in (before.get(top) or {})
            tgt = got if not sub else got.get(top)
            key = top if not sub else sub
            if tgt is None:
                continue
            if has:
                tgt[key] = src
            else:
                tgt.pop(key, None)
        out["details"][keep] = got
        cur = merge_tool.applied(cur, out)
    for _, f, d in tj:
        if "alias" in d:
            drop, keep = d["alias"]
            extra = [f"{what} '{v}'({why[len(_NOT_KEEP):] if why.startswith(_NOT_KEEP) else why})"
                     for dr, _, what, v, why in skipped if dr == drop]
            if extra:
                d["note"] += (" · keep 에 맞지 않아 옮기지 않은 drop 값(앱도 옮기지 않음): "
                              + "; ".join(extra))
            more = [f"{what} '{v}'" for dr, _, what, v in beyond if dr == drop]
            if more:
                d["note"] += " · 앱은 옮기지 않았지만 place-merge 규칙대로 옮긴 값: " + "; ".join(more)

    # 5) 도시 등록부(과천 좌표) · 허용목록
    cities = copy.deepcopy(inp["cities"])
    for i, f, d in tj:
        if "city" in d:
            name, was, new = d["city"]
            c = cities["cities"].setdefault(name, {})
            if any(not _same(c.get(k), was[k]) for k in was):
                d.update(decision="rejected", note="도시 좌표 was 가 등록부와 다르다")
                continue
            c.update(new)
    pick_allow = [dict(a) for a in inp["allow"]["pickcity"]]
    have = {a["id"] for a in pick_allow}
    for i, f, d in tj:
        if "apply" in d and d["apply"][1] == "pickCity" and d["decision"] == "accepted":
            pid = d["apply"][0]
            if pid not in have:
                pick_allow.append({"id": pid, "reason": PICKCITY_ALLOW_REASON})
                have.add(pid)
    region_allow = [dict(a) for a in inp["allow"]["region-shapes"]]
    for pid, reason in used_region_allow.items():
        region_allow.append({"id": pid, "reason": reason})

    # 같은 좌표 묶음: 흡수 뒤 새로 생긴 묶음은 DUP_ALLOW 에 있을 때만 허용목록에 넣는다
    rows2 = place_build.build(dict(cur, allow=dict(cur["allow"], pickcity=pick_allow,
                                                    **{"region-shapes": region_allow})))
    dups = [dict(a) for a in cur["allow"]["coord-duplicates"]]
    cells = {}
    for r in rows2:
        if r["status"] == "active":
            cells.setdefault((round(r["lat"], 5), round(r["lng"], 5)), []).append(r["id"])
    groups = {frozenset(v) for v in cells.values() if len(v) > 1}
    old = {}
    for a in dups:
        old.setdefault(a["group"], set()).add(a["id"])
    old_sets = {frozenset(v): g for g, v in old.items()}
    new_groups = sorted((g for g in groups if g not in old_sets), key=sorted)
    dups = [a for a in dups if frozenset(old[a["group"]]) in groups]   # 흡수로 흩어진 묶음은 뺀다
    unresolved = [g for g in new_groups if g not in DUP_ALLOW]
    n = max((int(g[1:]) for g in old), default=0)
    for g in new_groups:
        if g in DUP_ALLOW:
            n += 1
            for pid in sorted(g):
                dups.append({"group": f"g{n:02d}", "id": pid, "reason": DUP_ALLOW[g]})

    # bed0775 pending 좌표 고침: 같은 장소에 Android 좌표를 받았으면 superseded
    accepted_coord = {f["match"]["id"]: (f, d) for _, f, d in cj
                      if f["file"] in PLANNER and d["decision"] == "accepted"}
    for fx in cur["fixes"]:
        if (fx["source"] == "data bed0775" and fx["status"] == "pending"
                and fx["field"] == "coord" and fx["id"] in accepted_coord):
            fx["status"] = "superseded"
            fx["evidence"] = (fx["evidence"] + f" · Android 좌표(fix "
                              f"{accepted_coord[fx['id']][1]['fixId']})를 받아 superseded")

    # 6) 잘못 붙은 공식 중일 이름 비우기(사용자 결정 2026-12-03). 장소마다 고침 하나(field=name,
    #    nameZh·nameJa → null, accepted). 앱 이름 행(translations)이 처음 나온 순서대로 fixId 를 단다
    by2 = {r["id"]: r for r in rows2}
    clear = OrderedDict()
    for _, f, d in tj:
        if d["decision"] == "translations":
            clear.setdefault(d["target"], []).append(d)
    for pid, ds in clear.items():
        r = by2[pid]
        parent, _ = OFFICIAL_NAME_CLEAR[pid]
        langs = [l for l in ("zh", "ja") if any(d["lang"] == l for d in ds)]
        was = {NAME_KEY[l]: r[NAME_KEY[l]] for l in langs}
        if r["status"] != "active" or not all(was.values()):
            raise ValueError(f"{pid}: 비울 공식 중일 이름이 없다(OFFICIAL_NAME_CLEAR 를 다시 본다): {was}")
        n = cur["fixes"][-1]["fixId"] + 1
        cur["fixes"].append({
            "fixId": n, "id": pid, "field": "name", "was": was, "set": {k: None for k in was},
            "source": f"user {OFFICIAL_NAME_CLEAR_DATE} · review/android-text-fixes.csv "
                      + " ".join(f"#{d['row']}" for d in ds),
            "evidence": f"공식 {'·'.join(LANG_KO[l] for l in langs)} 이름({' · '.join(was.values())})이 이 "
                        f"장소가 아니라 상위 시설({parent}) 이름이라 비운다(사용자 결정). 앱이 지은 이름은 웹 "
                        f"번역 층 translations/place-names.{'·'.join(langs)}.json 에 둔다 · {kakao_search(r['ko'])}",
            "precision": "", "status": "accepted", "decidedBy": "user",
            "decidedAt": OFFICIAL_NAME_CLEAR_DATE, "review": ""})
        for d in ds:
            d["fixId"] = str(n)
            d["note"] = d["note"].replace("fixId 의 고침으로", f"fix {n} 으로")

    # 7) 좌표 근거(details src). 지금 좌표가 이 흡수의 Android 좌표 고침인 active 장소는 src 의 좌표 근거 조각을
    #    그 고침의 출처·정밀도 문구(COORD_BASIS)로 바꾼다(영어는 있던 곳만). Android 글자 고침이 src 를 고친
    #    곳(5)은 그 글이 새 좌표의 근거라 둔다
    coord_fix = {d["fixId"]: d for _, f, d in cj if f["file"] in PLANNER and d["decision"] == "accepted"}
    src_fixed = {d["detail"][0][0] for _, f, d in tj
                 if "detail" in d and list(d["detail"][0][1:]) == ["src"]}
    basis = []
    for r in rows2:
        if r["status"] != "active" or r["coordSource"] not in coord_fix or r["id"] in src_fixed:
            continue
        d = coord_fix[r["coordSource"]]
        old = cur["details"].get(r["id"]) or {}
        new = coord_basis_src(old.get("src"), d.get("overturePoint"), d["precision"])
        if new != old.get("src"):
            cur["details"][r["id"]] = {**old, "src": new}
            basis.append(r["id"])

    # 수기 표(places/manual) 중 흡수 전에는 위치로 기존 장소에 붙던 행이, Android 가 그 장소를
    # 옮겨 '신규' 로 보이면 placeId 핀을 단다(다시 돌려도 새 id 가 생기지 않게. 4단계 보물 표와 같은 방법)
    manual = pin_manual(inp, rows, rows2, cities)

    out = {"master": cur["master"], "aliases": cur["aliases"], "fixes": cur["fixes"],
           "details": cur["details"], "lists": cur["lists"], "cities": cities, "manual": manual,
           "coordDuplicates": dups, "pickcity": pick_allow, "regionShapes": region_allow,
           "coord": cj, "text": tj, "newDupGroups": new_groups, "unresolvedDups": unresolved,
           "aliasesAdded": list(aliases.items()), "skipped": skipped, "beyondApp": beyond,
           "coordBasis": basis, "srcByText": sorted(src_fixed), "official": sorted(official), "commit": commit}
    return out


def pin_manual(inp, before, after, cities, manual_dir=None):
    """{표 이름: 새 행 목록} — 흡수 전 기존 장소로 판정되던 행이 흡수 뒤 신규·확인 필요가 되면 핀."""
    manual_dir = manual_dir or pm.MANUAL
    out = {}
    for name in sorted(os.listdir(manual_dir)):
        if not name.endswith(".csv"):
            continue
        table = pm.read_csv_rows(os.path.join(manual_dir, name))
        old = add_tool.judge(table, before, inp["cities"])
        new = add_tool.judge(table, after, cities)
        rows = [dict(r) for r in table]
        changed = False
        for k, ((_, v0, pid0, _), (_, v1, _, _)) in enumerate(zip(old, new)):
            if v0.startswith("기존") and v1 in ("신규", "확인 필요") and not rows[k].get("placeId"):
                if "placeId" not in rows[k]:
                    raise ValueError(f"places/manual/{name} 에 placeId 열이 없다")
                rows[k]["placeId"] = pid0
                changed = True
        if changed:
            out[name] = rows
    return out


def applied(inp, out):
    allow = dict(inp["allow"], **{"coord-duplicates": out["coordDuplicates"],
                                  "pickcity": out["pickcity"],
                                  "region-shapes": out["regionShapes"]})
    return dict(inp, master=out["master"], aliases=out["aliases"], fixes=out["fixes"],
                details=out["details"], lists=out["lists"], theme=out["lists"]["theme"],
                cities=out["cities"], allow=allow)


def verify(out, rows):
    """앱이 옮긴 값·상세·placeCounts 가 정본 결과와 같은지. 다른 것 목록."""
    by = {r["id"]: r for r in rows}
    det = out["details"]
    diffs = []
    for _, f, d in out["text"]:
        if "expect" in d:
            pid, want = d["expect"]
            got = {k: by[pid][k] for k in want}
            if any(not _same(got[k], want[k]) for k in want):
                diffs.append((d["row"], pid, want, got))
        if "expectDetail" in d:
            path, want = d["expectDetail"]
            got = det.get(path[0], {})
            if len(path) > 1:
                got = got.get(path[1]) or {}
            got = {k: got.get(k) for k in want}
            if got != want:
                diffs.append((d["row"], "/".join(path), want, got))
        if "expectEn" in d:
            pid, want = d["expectEn"]
            if by[pid]["en"] != want or by[pid]["nameEnSource"] != "app":
                diffs.append((d["row"], pid, want, by[pid]["en"]))
        if "expectCounts" in d:
            counts = Counter(r["pickCity"] for r in rows if r["status"] == "active")
            bad = {k: (v, counts.get(k)) for k, v in d["expectCounts"].items()
                   if counts.get(k) != v}
            if bad:
                diffs.append((d["row"], "placeCounts", "앱 값", bad))
    return diffs


# ── 표 쓰기 ──────────────────────────────────────────────────────────────
def coord_table(cj):
    out = []
    for i, f, d in cj:
        place = f["file"] in PLANNER or f["file"] == COURSE
        row = {k: d.get(k, "") for k in ("row", "file", "target", "name", "decision", "fixId",
                                         "review", "precision", "check", "note")}
        if place and f["file"] in PLANNER:
            row.update(wasLat=pm.json_number(f["was"]["lat"]), wasLng=pm.json_number(f["was"]["lng"]),
                       setLat=pm.json_number(f["set"]["lat"]), setLng=pm.json_number(f["set"]["lng"]))
            if "canon" in d:
                row.update(canonLat=pm.json_number(d["canon"]["lat"]),
                           canonLng=pm.json_number(d["canon"]["lng"]),
                           distanceM=str(round(d["dist"])))
            if "webFix" in d:
                row.update(webFix=str(d["webFix"]["fixId"]), webFixSource=d["webFix"]["source"])
        out.append(row)
    return out


def text_table(tj):
    return [{k: d.get(k, "") for k in ANDROID_TEXT_COLUMNS} for _, f, d in tj]


def bed_table(inp, rows):
    """bed0775-13.csv 에 Android 좌표를 받은 곳의 값·거리(data 값에서)를 더하고 상태를 맞춘다."""
    by = {r["id"]: r for r in rows}
    source = {f["fixId"]: f["source"] for f in inp["fixes"]}
    path = os.path.join(pm.REVIEW, "bed0775-13.csv")
    out = []
    for b in pm.read_csv_rows(path):
        r = by[b["id"]]
        fx = next((f for f in inp["fixes"] if f["id"] == b["id"] and f["source"] == "data bed0775"),
                  None)
        b = dict(b)
        if fx is not None:
            b["status"] = fx["status"]
        if r["coordSource"] and source.get(r["coordSource"], "").startswith("android "):
            b["androidLat"] = pm.json_number(r["lat"])
            b["androidLng"] = pm.json_number(r["lng"])
            b["androidDistanceM"] = str(round(pm.meters(float(b["dataLat"]), float(b["dataLng"]),
                                                        r["lat"], r["lng"])))
            if fx is not None and fx["status"] == "superseded" and not b.get("verdict"):
                b["verdict"] = "superseded: Android 좌표를 받음(사용자 결정: Android 값 우선)"
        out.append(b)
    return out


def write(out, inp):
    pm.write_master(out["master"])
    pm.write_csv(pm.ALIASES, pm.ALIAS_COLUMNS, out["aliases"])
    pm.write_fixes(out["fixes"])
    pm.write_details(out["details"], [r["id"] for r in out["master"]])
    for name, rows in out["lists"].items():
        if rows != inp["lists"][name]:
            pm.rewrite_csv(os.path.join(pm.LISTS, f"{name}.csv"), rows)
    for key, name in (("coordDuplicates", "coord-duplicates"), ("pickcity", "pickcity"),
                      ("regionShapes", "region-shapes")):
        if out[key] != inp["allow"][name]:
            pm.rewrite_csv(os.path.join(pm.ALLOW, f"{name}.csv"), out[key])
    pm.atomic_write(pm.CITIES, pm.js_json(out["cities"]).encode("utf-8"))
    for name, rows in out["manual"].items():
        pm.rewrite_csv(os.path.join(pm.MANUAL, name), rows)
    pm.write_csv(os.path.join(pm.REVIEW, "android-fixes.csv"), ANDROID_FIX_COLUMNS,
                 coord_table(out["coord"]))
    pm.write_csv(os.path.join(pm.REVIEW, "android-text-fixes.csv"), ANDROID_TEXT_COLUMNS,
                 text_table(out["text"]))


def counts(out):
    c = Counter((d["file"] in PLANNER and "planner" or d["file"] == COURSE and "course"
                 or "not-place", d["decision"]) for _, f, d in out["coord"])
    t = Counter((d["class"], d["decision"]) for _, f, d in out["text"])
    return c, t


def iso_date(s):
    """--date 값. YYYY-MM-DD 날짜가 아니면 argparse 오류."""
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s) and datetime.date.fromisoformat(s):
            return s
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f"YYYY-MM-DD 날짜가 아니다: {s!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m pipeline.place_tools.android")
    ap.add_argument("--android", required=True, help="yuramit-android 클론")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--date", type=iso_date, default=None,
                    help="새 행의 decidedAt(YYYY-MM-DD). 없으면 오늘(KST). 같은 입력·ref·date 면 같은 결과")
    ap.add_argument("--apply", action="store_true", help="places/ 에 쓴다(없으면 판정만 출력)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    date = a.date or today()
    inp = place_build.load_inputs()
    commit, coord, text = read_android(a.android, a.ref)
    try:
        out = plan(inp, coord, text, commit, date)
        by = {r["id"]: r for r in place_build.build(inp)}
        web_copy = read_web_copy(a.android, a.ref, {f["file"] for f in coord + text})
        public_names(out, by, web_copy)
    except (ValueError, place_build.BuildError) as e:
        sys.exit(f"흡수하지 못했습니다: {e}")
    names = {r["ko"] for r in by.values()} | {r["en"] for r in by.values() if r["en"]}
    new = overture_only_text(out, web_copy, names)
    bad = overture_text_cells(out, new)
    if bad:   # 칸 위치만 적는다(글은 옮기지 않는다)
        sys.exit("판정표 식별 칸에 Overture 를 근거로 쓴 고침만이 새로 넣은 글이 있어 쓰지 않습니다(CLAUDE.md 1번):\n  "
                 + "\n  ".join(f"{s} #{r} {c}" for s, r, c in bad))
    bad = overture_text_values(out, inp, new)
    if bad:   # 자리만 적는다
        sys.exit("장소 값에 Overture 를 근거로 쓴 고침만이 새로 넣은 글이 있어 쓰지 않습니다(공식 출처로 다시 확인해 "
                 "OFFICIAL_TEXT·OFFICIAL_DETAILS 에 넣는다):\n  " + "\n  ".join(f"{p} {w}" for p, w in bad))
    unused = ({("text", *k) for k in OFFICIAL_TEXT} | {("detail", *k) for k in OFFICIAL_DETAILS}) - set(out["official"])
    if unused:
        sys.exit("공식 출처 재확인 표에 이 흡수가 쓰지 않은 항목이 있습니다:\n  " +
                 "\n  ".join(" ".join(k) for k in sorted(unused)))
    c, t = counts(out)
    print(f"Android {commit}: 좌표 고침 {len(coord)}행 · 글자 고침 {len(text)}행 · decidedAt {date}")
    for k, v in sorted(c.items()):
        print(f"  좌표 {k[0]:<9} {k[1]:<11} {v}")
    for k, v in sorted(t.items()):
        print(f"  글자 {k[0]:<6} {k[1]:<12} {v}")
    print(f"  review=needed {sum(1 for _, f, d in out['coord'] if d['review'] == 'needed')} · "
          f"병합 {len(out['aliasesAdded'])}쌍 · 새 같은 좌표 묶음 {len(out['newDupGroups'])}")
    print(f"  좌표 근거(src) 바꿈 {len(out['coordBasis'])}곳 · 글자 고침이 src 를 고쳐 둔 곳 "
          f"{len(out['srcByText'])}곳")
    if out["unresolvedDups"]:
        sys.exit("사람이 보지 않은 같은 좌표 묶음이 생긴다(DUP_ALLOW 에 넣거나 고침을 거절):\n  " +
                 "\n  ".join(" · ".join(sorted(g)) for g in out["unresolvedDups"]))
    new_inp = applied(inp, out)
    problem = place_build.validate(new_inp)
    if problem:
        sys.exit(f"흡수 결과가 빌드·불변식을 통과하지 못해 쓰지 않습니다.\n{problem}")
    rows = place_build.build(new_inp)
    diffs = verify(out, rows)
    for row, what, want, got in diffs:
        print(f"  ⚠️ 글자 고침 #{row} {what}: 앱 {want} · 정본 {got}")
    if not a.apply:
        print("--apply 없이 판정만 했다. places/ 는 그대로")
        return
    write(out, inp)
    pm.write_csv(os.path.join(pm.REVIEW, "bed0775-13.csv"), BED_COLUMNS, bed_table(new_inp, rows))
    print("썼다. `make places` 로 산출물을 다시 만든다.")


if __name__ == "__main__":
    main()
