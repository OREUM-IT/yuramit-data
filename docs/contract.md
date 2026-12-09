# 산출물 계약

`data/derived/` 의 JSON은 **백엔드와의 계약**이다. 파이프라인 내부는 자유롭게
고쳐도 되지만, 여기 적힌 필드 이름과 의미가 바뀌면 백엔드가 깨진다.

스키마를 바꿀 때는 이 문서를 먼저 고치고 백엔드 담당과 합의한 뒤 코드를 고친다.

## places.json — 장소 정본 (v2)

`make places`(pipeline/place_build.py)가 장소 정본 입력(`places/`)에서 만든다. **v2 는 id 원장의
모든 행을 담는다**: 지금 장소(active 4,827)와 같은 곳으로 합친 id(merged 118), 뺀 장소(removed 42),
합계 4,987행. 합치거나 뺀 행은 마지막으로 배포된 자기 값을 그대로 보관한다.
`count` 는 **active 수**다. 백엔드는 DB에 적재하지 않고 `GET /v1/places` 응답을 `/api/v1/places` 로
중계한다 — **`/v1/places` 는 active 만 돌려준다.**

v1(PoC HTML 추출본 3,109곳)의 필드 32개는 이름과 뜻을 그대로 둔다. 값은 웹 화면에 쓰이던 값
(이름·좌표·체류·운영시간·배지·지정구역·설명·출처)을 시작값으로 썼고, 웹에 없는 계약 전용 필드
(`block`·`order`·`listNo`·`regionEn`·`catApp`·`youtubeId`)만 v1 값을 이어받았다. 빈 선택
문자열은 `null` 이다(v1 의 `youtubeId` 는 `""` 와 `null` 이 섞여 있었다).

```json
{
  "schemaVersion": 2,
  "count": 4827,
  "places": [
    {
      "id": "gj2",
      "block": "gyeongju",
      "order": 1,
      "listNo": 2,
      "nameKo": "쪽샘 44호 신라공주묘",
      "nameEn": "Jjoksaem Tomb No. 44",
      "region": "경주",
      "regionEn": "Gyeongju",
      "catApp": "herit",
      "catFinal": "herit",
      "catFinalKo": "문화유산·전통체험",
      "catSource": "app",
      "lat": 35.8397,
      "lng": 129.2163,
      "stayMin": 40,
      "hours": "09:00–18:00",
      "youtubeId": "4m9eLr-NofA",
      "sourceKo": "쪽샘길 60 지오코딩 확인",
      "sourceEn": "Geocoded from Jjoksaem-gil 60",
      "descKo": "발굴 현장을 그대로 덮어 공개한다.",
      "descEn": "The excavation itself is roofed over and open to visitors.",
      "imageUrl": null,
      "imageCredit": null,
      "kakaoUrl": "https://place.map.kakao.com/...",
      "popRank": null,
      "k100": false,
      "unesco": false,
      "barrierFree": false,
      "zone": null,
      "cityTour": false,
      "related": false,
      "inactive": false,
      "status": "active",
      "aliasOf": null,
      "removedReason": null,
      "removedAt": null,
      "displayNo": 2,
      "macro": "daegyeong",
      "pickCity": "경주",
      "open": 540,
      "close": 1080,
      "auto": true,
      "yt": true,
      "signgu": "47130",
      "nameZh": "Jjoksaem 44号新罗公主墓",
      "nameJa": "チョクセム44号 新羅公主墓",
      "nameEnSource": "official",
      "contentId": null,
      "coordSource": null,
      "coordPrecision": null,
      "badgeSource": null,
      "firstSeen": "2026-09-27",
      "origin": {"kind": "poc", "file": "Tour Planner.dc.html", "row": null, "commit": "f44eb97"}
    }
  ]
}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | string | 앱이 쓰는 장소 ID. **기본키로 쓸 것** |
| `block` | string | 앱 DATA의 소속 블록 (`gyeongju`·`jeju`·`nation` 등) |
| `order` | int | **고정 정렬 키.** 0부터. 언어와 무관하게 언제나 같은 순서 |
| `listNo` | int \| null | PoC 앱 목록 번호(계약 값). 목록외·추가 장소는 `null`. 웹 화면 번호는 `displayNo` |
| `nameKo` / `nameEn` | string | 장소명 |
| `region` / `regionEn` | string \| null | 시군 단위 지역명(웹 `locKo`). active 159종 |
| `catApp` | string | 앱 HTML의 **원본** 값. 손으로 넣은 값이라 신뢰도가 낮다 |
| `catFinal` | string | **백엔드는 이 값을 쓴다.** 교정이 있으면 교정본 |
| `catFinalKo` | string | `catFinal` 의 한글명. 앱 화면 표기와 맞춘 이름 |
| `catSource` | string | `app`(원본 유지) · `tourapi`(교정됨) · `manual`(수기 추가 장소) · `fix`(고침) |
| `lat` / `lng` | number | WGS84 좌표 |
| `stayMin` | int \| null | 권장 체류시간(분) |
| `hours` | string \| null | 운영시간. 자유 형식 문자열이라 파싱하지 말 것 |
| `youtubeId` | string \| null | 연결된 영상 ID. 없으면 영상 없는 장소 |
| `sourceKo` / `sourceEn` | string \| null | 좌표 근거. 웹·앱 장소 시트의 「좌표 기준」 줄이다(`places/details.jsonl` 의 `src`). ` · ` 로 이은 조각으로, 앞은 장소가 들어온 명단(예: `국가유산 보물 소재지(보물 1건)`), 끝은 좌표를 얻은 방법(`주소 기준 좌표` · `위키백과 좌표` · `대략 위치` 등)이다. 좌표를 고칠 때 이 글도 같이 고치는 것이 규칙이지만(`docs/pipeline.md`) 지난 웹 고침은 늘 그러지 않았다: 지금 좌표가 웹 고침인 active 265곳 중 81곳은 웹이 좌표만 고치고 이 글은 고치기 전 그대로 두어, 끝 조각(`… 구글 지오코딩` · `대략 위치` · `… 주소 기반 좌표` 등)이 지금 좌표가 아니라 고치기 전 좌표를 얻은 방법일 수 있다. 8단계 Android 좌표가 지금 좌표인 active 1,202곳은 `sourceKo` 끝 조각이 그 고침의 출처·정밀도 문구다: Overture 장소 점 그대로면 `Overture 장소 좌표`(대략 위치면 `Overture 장소 기준 대략 위치`), 그 밖은 `앱 점검 좌표`(대략 위치면 `앱 점검 기준 대략 위치`). `sourceEn` 은 영어가 있던 214곳만 같은 방법으로 끝 조각을 `Overture Maps place coordinates` · `Approximate location from an Overture Maps place` · `App-checked coordinates` · `App-checked approximate location` 으로 바꾸고, 영어가 없던 988곳은 null 그대로다. Android 좌표를 받은 나머지 5곳(na4·ywx7·ywx9·gjx20·jdx72)은 Android 글자 고침이 근거를 적은 곳이고, 그 글은 공식 출처로 다시 확인했다 — 사실이 모두 확인된 na4·ywx9 는 그대로, ywx7·gjx20·jdx72 는 확인한 사실만으로 이 레포가 다시 썼다(`docs/pipeline.md` '공식 출처 재확인'). 한국어 화면은 `sourceKo`(없으면 `sourceEn`) 원문을 보인다. 외국어 화면(웹 `sourceText`, 앱의 같은 함수)은 `sourceEn ?? sourceKo` 를 ` · ` 조각으로 나눠, 4개 언어 번역표(웹 `src/features/translations/data/sources.json`, 앱은 그 사본)에 있는 조각은 그 언어로 옮기고, 한글이 없는 조각은 그대로 두고, `Google geocoding: 중구 …` 처럼 한글 없는 머리말 뒤에 한국어 주소가 붙은 조각은 머리말만(번역표에 있으면 옮겨서) 남기고, 나머지 한국어 조각은 뺀다(같은 조각은 한 번만 보이고, 남는 것이 없으면 그 줄을 숨긴다). 위 한국어 문구 4개와 영어 문구 4개는 9단계 웹이 그 번역표에 en·zh·ja·es 로 넣었다. 이 문구가 표에 없는 예전 웹·앱에서는 영어가 없는 988곳의 외국어 화면에서 그 한국어 문구가 빠지고, 영어가 있는 214곳은 영어 문구가 옮겨지지 않은 채 나온다 |
| `descKo` / `descEn` | string \| null | 장소 상세 설명. 한국어는 전부, 영어는 일부만 |
| `imageUrl` / `imageCredit` | string \| null | 대표 사진과 출처. 183곳만 있다 |
| `kakaoUrl` | string \| null | 카카오맵 장소 페이지. active 1,931곳 |
| `popRank` | int \| null | **데이터랩 인기관광지 순위(1~100). 배지용.** active 173곳만 값이 있다. 합친 id 의 순위는 남긴 장소에 최솟값으로 붙는다 |
| `k100` / `unesco` / `barrierFree` | bool | 배지 — active 기준 한국관광 100선 153곳 · 유네스코 95곳 · 열린관광지 203곳 |
| `zone` | string \| null | 관광특구·관광단지·지정관광지 문구(웹 `vz`). active 203곳 |
| `cityTour` | bool | 시티투어 경유지로 들어온 장소. active 428곳 |
| `related` | bool | 한국관광공사 연관 관광지에서 들어온 장소. active 1,504곳 |
| `inactive` | bool | 앱이 목록에서 내려둔 장소(`off`). 추천 순서에서 뒤로 민다 |

v2 에서 더한 필드(backend `PlaceResponse` 는 아직 32개만 읽어 새 필드는 버린다 — 5단계):

| 필드 | 타입 | 설명 |
|---|---|---|
| `status` | string | `active` · `merged` · `removed`. **목록·일정에는 active 만 쓴다** |
| `aliasOf` | string \| null | merged 행이 가리키는 남긴 장소(active). 연쇄는 펴서 저장한다 |
| `removedReason` / `removedAt` | string \| null | removed 행의 묘비(사유·날짜) |
| `displayNo` | int \| null | 웹 목록 번호(`n`). 계약 필드 `listNo` 와 29곳이 다르다 |
| `macro` / `pickCity` | string | 권역 key·도시 고르기 도시(웹 값). pickCity 는 `region` 과 같다(허용목록 제외) |
| `open` / `close` | int \| null | 운영 시작·끝(분). 웹이 `hours` 에서 파싱한 값 |
| `auto` | bool | 자동 코스 후보. 규칙으로 다시 만들 수 없는 저장값이다 |
| `yt` | bool | 영상 장소 표식 |
| `signgu` | string | 5자리 시군구 코드 또는 `""` |
| `nameZh` / `nameJa` | string \| null | 공식 중·일 이름(앱 번역 이름은 웹 번역 파일에만 있다). 상위 시설 이름이 잘못 붙어 있던 7곳 13개는 고침으로 비웠다(null, 사용자 결정 2026-12-03) |
| `nameEnSource` | string | `official`(시작값 영어 이름이 원천 영어 이름) · `app`(원천에 없어 앱이 만든 번역). 고침이 `nameEn` 을 바꿔도 이 값은 그대로다 — 8단계 Android 글자 고침이 official 영어 이름을 바꾼 17곳(ctt111·ctt234·ctt281·ctt283·rs2·rs3·rs11·rs46·rs99·rs138·rs186·rs215·rs432·rs503·rs508·rs525·rs548)은 `official` 이지만 지금 `nameEn` 은 앱(Android) 고침이 바꾼 이름이고, 그래서 analytics English 열에 나간다. 그중 근거 글이 Overture 장소를 쓴 고침의 10곳(rs2·rs11·rs46·rs99·rs138·rs186·rs215·rs432·rs503·rs548)의 이름은 공식 출처로 다시 확인했다: 공식 영어 이름(하이원 콘도 2곳은 같은 공식 페이지의 브랜드를 붙인 것)이거나, 공식 영어 이름이 없어 운영사 공식 한국어 이름을 이 레포가 옮긴 것이다(2026-12-09, `docs/pipeline.md` '공식 출처 재확인'). 사용자 결정(2026-12-03): 이 17곳의 앱 이름을 웹과 같게 analytics English 에도 쓰고, 출처 표기는 `official` 그대로 둔다. 그중 공식 중일 이름을 비운 7곳(rs525·rs186·rs46·rs138·rs508·rs215·rs548)은 원래 공식 영어 이름도 그 장소가 아니라 상위 시설의 이름이었으므로, 앱 이름이 그 잘못된 영어 이름을 대신한다 |
| `contentId` | string \| null | TourAPI contentid(아직 비어 있다) |
| `coordSource` / `coordPrecision` | int \| null / string \| null | 지금 좌표를 만든 고침(`places/fixes.csv` fixId)과 정밀도(`exact` · `approx` = 고친 점이 반경 몇백 m 안의 대략 위치. 고침에 적지 않았으면 null) |
| `badgeSource` | int \| null | 배지를 바꾼 고침 fixId |
| `firstSeen` | string | 원장에 처음 들어간 날(웹 이력, 한국 시각) |
| `origin` | object | `{kind: poc\|manual\|web-history, file, row, commit}` 장소가 들어온 곳 |

### place-aliases.json · places.manifest.json

- `place-aliases.json`: `{drop: keep}` (118쌍 = 웹 90 + Android 앱 병합 28, drop 순). 웹 투영 `web/planner/place-aliases.json` 과 같은 바이트
- `places.manifest.json`: `inputsSha`(입력 파일 sha256 을 경로 순으로 합쳐 다시 sha256 — 빌드의
  정체성), `inputs`, `files{path: {sha256, rows}}`, `seed`(시작값 커밋), `counts`,
  `externalSources`, `generatedAt`. 소비자는 받은 태그·커밋과 이 값으로 `DATA_VERSION.json` 을 쓴다
  - `externalSources.overture`: `{releases: {릴리스: 고침 수}, pointCoords: {릴리스: 고침 수}, theme, url}`.
    `releases` 는 Overture 를 근거로 쓴 적용 고침 수, `pointCoords` 는 그중 고친 좌표가 Overture 장소 점
    좌표 그대로인 고침 수다(`fixes.csv` source 끝이 `point`). `externalSources.android`: `{repo, commits}`

### web/* · analytics/* — 소비자 형식 투영

| 파일 | 웹·analytics 자리 | 비고 |
|---|---|---|
| `web/planner/{places,added-places,place-details,signgu,place-aliases,place-ledger,place-tombstones}.json` | `src/features/planner/data/` | 통째로 같은 바이트 |
| `web/planner/regions.core.json` | `regions.json` 의 `regions`·`cities`·`placeCounts` | 웹이 hubs·origins 와 합친다(prettier 꼴). `cities` 의 `lat`·`lng` 는 `data/mapping/cities.json` 의 도시 중심(그 도시 장소들의 평균점, 평균점이 바다이거나 다른 시군이면 시청·군청. 예산은 사용자가 정한 예외로 군청 쪽이다 — `docs/pipeline.md` '장소가 아닌 위치 레코드') |
| `web/translations/place-names.en.json` | 같은 이름 | `nameEnSource=app` 인 곳의 영어 이름 |
| `web/names/{zh,ja}.places.json` | `names/data/{zh,ja}.json` 의 `places` | 공식 이름만 |
| `web/course/places.fields.json` | `course/data/places.json` 의 같은 id | 좌표·배지(lat·lng·k100·un·bf)만. 테마 층 소유 4행 제외 |
| `analytics/tour-places.csv` | `analysis/tour-places.csv` | 17열, BOM·CRLF. 카테고리=catFinal, 中文·日本語=공식 이름만, English=`nameEnSource=official` 인 장소의 en 또는 사람이 고친 이름(fixes.csv name 의 en. 앱이 만든 고침은 세지 않는다), 둘 다 아니면 한국어 이름. 그래서 `nameEnSource=app` 장소의 앱 이름은 빠지지만, official 장소의 en 을 Android 글자 고침이 바꾼 17곳(`nameEnSource` 행)은 그 고침이 바꾼 영어 이름(10곳은 공식 출처로 다시 확인한 이름)이 웹과 같게 나간다(사용자 결정 2026-12-03). 공식 중일 이름을 비운 7곳(rs525·rs186·rs46·rs138·rs508·rs215·rs548)은 그래서 상위 시설의 영어 이름 대신 그 장소의 이름이 나간다 |
| `analytics/{place_signgu.json, place_aliases.csv, place_tombstones.csv}` | `analysis/` | |

### 주의

- **`catApp` 을 그대로 쓰지 말 것. `catFinal` 을 쓴다.** `catApp` 은 앱 HTML에
  손으로 넣은 값이라 지역별로 기준이 다르다(제주·부산의 해변이 `sea` 가 아니라
  `heal` 로 들어가 있었다). `catFinal` 은 TourAPI 공식 분류로 교정한 값이다
- **앱 HTML은 고치지 않는다.** 교정은 이 파이프라인 안에서만 덧씌운다. 그래서
  무엇을 왜 바꿨는지 `categories.json` 과 `reports/reclassify.md` 로 되짚을 수
  있고, 앱 레포와 충돌하지 않는다
- 교정 규모: 재분류를 돌린 시점의 1,171곳 중 918곳 TourAPI 매칭 · 287곳이 변경 대상 · 그중
  **173곳만 반영**했다. 나머지는 신뢰도가 낮거나 계통 오류(숙박시설
  오매칭·먹자골목)가 있어 보류했다 — `reports/reclassify.md` 참고
- **active 4,827곳의 `catSource` 는 `app` 2,850곳 · `manual` 1,807곳 · `tourapi` 170곳이다**
  (교정 173곳 중 3곳은 합치거나 뺀 장소). 재분류 뒤에 들어온 장소는 아직 TourAPI 로 조회하지
  않았다. 일일 호출 한도가 1,000회라 하루에 다 못 돌린다. 적어 둔 분류를 그대로 쓴다
- **`order` 로 정렬한다.** 이름순으로 다시 정렬하면 한국어와 영어에서 순서가
  갈린다(`Intl.Collator` 가 언어별로 다르게 비교한다). 화면 순서를 언어와
  무관하게 맞추려면 `order` 오름차순을 쓰고, 목록 번호를 보여줘야 하면
  `listNo` 를 쓴다
- **`popRank` 로 정렬하지 말 것.** 데이터랩을 받아 둔 6개 지역에만 있어서
  active 4,827곳 중 173곳(3.6%)만 값이 있다. 정렬 키로 쓰면 나머지 94%가 "순위 없음"
  한 덩어리로 뒤에 밀려, 사실상 "데이터랩에 있나 없나"로 목록이 갈린다.
  **화면에는 `데이터랩 인기 3위` 같은 배지로 붙인다.** 지역 CSV 를 더 받으면
  한 지역당 18~44곳씩 는다
- **전체 응답이 약 6.1MB 다**(6,114,506바이트, 압축 없이, active 4,827곳 — `TestClient` 로 잰 값. `tests/test_places_api.py` 가 지금 응답과 같은지 본다). `GET /v1/places` 는 `region` 으로 거르거나
  `offset`·`limit` 으로 나눠 받는다. `count` 는 거른 뒤의 전체 수이고
  `places` 는 그중 잘라 보낸 조각이다
- **`stayMin` 은 추정값이다.** 고유값이 21개뿐이고 99.9%가 10분 배수라,
  근거 있는 측정치가 아니다. 일정 길이 계산에 쓰되 정확도를 주장하지 말 것
- `region` 이 `null` 인 장소가 있을 수 있다. `nation` 블록에서 `locKo` 가
  빠진 경우다. 적재 전에 확인한다

## GET /v1/attribution — 외부 데이터 출처 표기

`/v1/places` 의 좌표 일부는 Overture Maps places 테마의 좌표다(README '외부 데이터 출처 표기', 레포 루트
`NOTICE`). 이 데이터를 화면에 보여 주거나 다시 배포하는 쪽(백엔드·웹·앱)은 여기의 표기를 함께 보여 준다.
산출물이 아니라 기동 때 이미지의 `NOTICE`·`LICENSES/` 와 `places.manifest.json` 을 읽어 만든 응답이다.

```json
{
 "sources": [
  {"id": "overture", "name": "Overture Maps Foundation",
   "attribution": "© Overture Maps Foundation", "url": "https://overturemaps.org",
   "theme": "places", "releases": ["2026-09-23.1"],
   "licenses": [
    {"spdx": "CDLA-Permissive-2.0", "name": "Community Data License Agreement - Permissive, Version 2.0",
     "url": "https://cdla.dev/permissive-2-0/", "appliesTo": "Overture Maps places theme",
     "text": "/v1/attribution/licenses/CDLA-Permissive-2.0"},
    {"spdx": "Apache-2.0", "name": "Apache License, Version 2.0",
     "url": "https://www.apache.org/licenses/LICENSE-2.0",
     "appliesTo": "places theme records sourced from Foursquare (since 2025-09)",
     "text": "/v1/attribution/licenses/Apache-2.0"}],
   "covers": {"data": "/v1/places", "fields": ["lat", "lng"], "description": "…",
              "fixes": 1192, "pointCoords": 693, "checkedOnly": 499}}
 ],
 "notice": "yuramit-data\nThird-party data notice\n…"
}
```

| 필드 | 설명 |
|---|---|
| `sources[].attribution` | 화면에 그대로 보여 줄 표기 한 줄 |
| `sources[].licenses[]` | SPDX id·이름·URL·적용 대상. 어느 좌표가 Foursquare 레코드에서 왔는지 기록하지 않았으므로 둘 다 적는다(NOTICE). `text` 는 전문 경로이고, 서버에 전문이 없으면 `null` |
| `sources[].covers` | 해당하는 데이터: `/v1/places` 의 `lat`·`lng` 중 지금 좌표(`coordSource`)가 Overture 를 근거로 쓴 좌표 고침(`places/fixes.csv`)인 active 장소. `fixes` 는 그 고침 수(= 장소 수, 지금 1,192곳), `pointCoords` 는 고친 좌표가 Overture 장소 점 좌표 그대로인 수(693), `checkedOnly` 는 Overture 장소와 대조만 한 수(499). 수는 `places.manifest.json` 의 `externalSources.overture`(빌드가 fixes.csv 에서 센 값)이고, `tests/test_places_api.py` 가 fixes.csv 와 places.json `coordSource` 로 다시 세어 맞는지 본다. 이름·주소·카테고리는 옮기지 않았다. 도시 중심 3곳(`data/mapping/cities.json` 예산·신안·안산, Overture 와 대조만 함)은 이 API 가 주지 않는 좌표라(웹 투영 `regions.core.json` 에만 있다) 세지 않고 `notice` 에만 적힌다 |
| `notice` | 레포 루트 `NOTICE` 전문(영어 본문 + 한국어 요약) |

`GET /v1/attribution/licenses/{spdx}` 는 `LICENSES/<spdx>.txt` 원문을 `text/plain` 으로 준다(없는 id 는 404).
CDLA-Permissive-2.0 은 데이터를 공유할 때 라이선스 전문을 함께 제공하라고 요구한다(2.1항).

### 주의

- Overture 를 근거로 쓴 적용 고침이 없으면 `sources` 는 `[]` 다. 새 Overture 릴리스를 쓰면 `releases` 와 수가
  manifest 를 따라 바뀐다(NOTICE·README 도 함께 고친다)
- 이미지(Dockerfile)가 `NOTICE` 와 `LICENSES/` 를 싣는다. 개발 환경에서 파일이 없으면 기동은 되고 `notice`·
  `text` 가 `null`, 전문은 503 이다. `/health` 의 `loaded.notice`·`loaded.licenses` 로 확인하고, 배포 전
  `cd.yml` '이미지 기동 검증' 이 이미지에서 두 글이 실렸는지 본다

## datalab.json — 지역×테마 강도 (TFI)

```json
{
 "themes": ["herit", "heal", "activity", "food"],
 "themeLabels": {"herit": "역사·문화유산", "heal": "자연·힐링",
                 "activity": "체험·활동", "food": "미식"},
 "regions": ["거제", "경주", "부산", "서울", "제주"],
 "tfi": {
  "경주": {"herit": 1.0, "heal": 0.0, "activity": 0.71, "food": 0.47}
 },
 "detail": {
  "경주": {
   "spotShare": {"herit": 46.55, "heal": 17.24},
   "spotCount": 58,
   "golfExcluded": 12,
   "consumptionShare": {"food": 32.6, "shopping": 20.2},
   "appCategoryShare": {"herit": 65.9, "activity": 18.2, "sea": 6.8},
   "age_consumption": {}, "flows": {"in": [], "out": []},
   "source_files": []
  }
 }
}
```

| 필드 | 설명 |
|---|---|
| `themes` | 테마 축 4종. **앱 카테고리와 같은 이름**을 쓴다 |
| `tfi` | 지역×테마 강도, **0~1 정규화**. 추천 가중치로 쓴다 |
| `detail[].spotShare` | 인기관광지 분류 구성비(%) — **장소 개수 기준** |
| `detail[].spotCount` | 위 비중의 분모가 된 관광지 수 |
| `detail[].golfExcluded` | 모수에서 뺀 골프장 수 (아래 주의 참고) |
| `detail[].campingShare` | 인기관광지 중 캠핑장 비율(%) (아래 주의 참고) |
| `detail[].consumptionShare` | 관광소비 업종 비중(%) — **소비액 기준** |
| `detail[].appCategoryShare` | 앱 장소의 카테고리 분포(%). 재분류 반영 |
| `detail[].flows` | 유입·유출 연관지역. 동선 그래프 간선 후보 |

### 주의

- **`tfi` 값은 받은 지역들 사이의 상대값이다.** 전국 기준이 아니다. 지역이
  1곳뿐이면 비교 기준이 없어 `null` 이 들어간다. `null` 을 0으로 치환하지
  말 것 — "약하다"가 아니라 "모른다"는 뜻이다
- 지역을 추가하면 **기존 지역의 tfi 값도 바뀐다.** 평균이 기준이기 때문이다.
  백엔드는 이 파일을 통째로 다시 읽어야 하며, 지역별 부분 갱신을 하면 안 된다
- **`themes` 에 `sea` 가 없다.** 데이터랩 인기관광지는 분류를 중분류까지만
  주기 때문에, NA02(자연경관 하천‧해양)에서 해변만 뗄 수 없다. 바다 비중이
  필요하면 `appCategoryShare` 를 쓴다 — 그쪽은 TourAPI 소분류를 받아와서
  `sea` 가 따로 있다
- **`spotShare` 와 `consumptionShare` 는 단위가 다르다.** 각각 장소 개수와
  소비액 기준이다. 한 표에 나란히 놓고 비교하지 말 것. (TFI는 테마별로 따로
  정규화하므로 이 차이의 영향을 받지 않는다)
- **캠핑장은 숙박으로 분류돼 테마 모수에 없다.** TourAPI 분류상 캠핑은
  숙박(AC05)이다. 보통은 문제가 안 되는데 **영월은 인기관광지의 37%가
  캠핑장**이라, 빼고 나면 그 지역의 가장 큰 관광 성격이 사라진다. 그렇다고
  자연(heal)으로 보내면 캠핑장이 모수의 절반을 먹어 영월이 제주보다 자연
  강세로 뒤집히고 실제 성격(단종 유배지·박물관)인 역사가 0.86→0.43으로
  내려간다. 그래서 **축은 그대로 두고 `campingShare` 로 따로 남겼다.**
  캠핑 수요를 다루려면 이 값을 별도 신호로 쓴다
- **골프장은 모수에서 뺐다.** 데이터랩 '육상레저스포츠'의 절반 이상이
  골프장인 지역이 있는데(경주 28곳 중 12곳), 앱은 골프장을 다루지 않는다.
  빼지 않으면 "경주는 체험·활동 강세"라는 잘못된 결론이 나온다. 이름으로
  거르므로 완벽하지 않다 — `golfExcluded` 수치로 영향을 확인할 수 있다

## staytime.json — 지역 체류시간

데이터랩 '전국' 다운로드의 시군구 체류시간을 앱 지역 단위로 묶은 것.

```json
{
 "latestYear": "2025",
 "source": "전국 다운로드 (2025년, 시군구 229개)",
 "nationalAverage": {"기초": {"2023": 1304.0, "2025": 1209.0}, "광역": {}},
 "lodgingRatio": {"경주시": ["2025", 16.3]},
 "regions": [
  {"region": "경주", "tier": "기초", "subUnits": 1,
   "stayMinutes": 1222.0, "lodgingDays": 2.44, "index": 1.011,
   "appPlaces": 45, "appStayMinSum": 3200, "appStayMinMean": 71.1,
   "visitsToSeeAll": 2.62}
 ]
}
```

| 필드 | 설명 |
|---|---|
| `stayMinutes` | 그 지역 **1회 방문 총 체류시간(분)**. 이동·식사·숙박 포함 |
| `lodgingDays` | 평균 숙박일수 |
| `index` | 전국 평균 대비 배수. **추천 일정 길이를 지역마다 다르게 잡는 값** |
| `subUnits` | 합친 시군구 수 (서울 25, 부산 16 등). 1이면 단일 |
| `appPlaces` / `appStayMinSum` / `appStayMinMean` | 그 지역 앱 장소의 수·시간합·평균 |
| `visitsToSeeAll` | 앱 장소를 다 보려면 몇 번 방문해야 하는가 |

### 주의

- **`stayMinutes` 와 `places.json` 의 `stayMin` 은 단위가 다르다.** 전자는
  지역 1회 방문 총량(1,000~4,300분), 후자는 장소당 관람시간(40~90분)이다.
  나누거나 빼지 말 것
- **`index` 만 쓰는 것을 권한다.** 일정 길이에 곱하면 지역 특성이 반영된다
- `visitsToSeeAll` 이 1을 크게 넘는 지역(서울 3.9 · 제주 3.8 · 부산 2.6)은
  앱이 1회 방문에 담을 수 없는 분량을 들고 있다는 뜻이다. 추천은 그보다
  적게 골라야 한다
- `nationalAverage` 는 시군구 **단순평균**이다. 데이터랩 공표값(가중평균)과
  다르며, 이유는 `reports/staytime.md` 에 적혀 있다

## categories.json — TourAPI 재분류 원장

`places.json` 의 `catFinal` 을 만든 근거다. **백엔드가 직접 읽을 필요는 없고**,
무엇을 왜 바꿨는지 되짚을 때 본다.

| 필드 | 설명 |
|---|---|
| `catApp` / `catOfficial` | 앱 원본 / TourAPI 판정 |
| `lclsSystm1/2/3` | TourAPI 대·중·소분류 코드 |
| `similarity` / `distanceKm` | 이름 유사도, 앱 좌표와의 거리 |
| `confidence` | `high` / `medium` / `low` |
| `apply` / `applyNote` | 앱에 반영했는지, 안 했다면 이유 |
| `note` | 미매칭 사유 |

사람이 읽을 요약은 `reports/reclassify.md` 에 있다.

## courses.json — 영상 IP 코스와 순서

앱의 핵심 화면("영상 속 장소를 순서대로 따라 걷기")이 쓰는 데이터. 코스 원천
`places/courses.jsonl`(PoC 코스별 `.dc.html` 5개에서 뽑아 둔 값, 72행)에서 `make courses` 로 만든다 —
장소 정본(`places.json`)에는 **순서가 없다.** `file` 은 그 값이 나온 PoC 코스 파일 이름이다.

```json
{
 "count": 5,
 "courses": [
  {
   "courseId": "jeju-k-drama-route",
   "title": "제주 K-Drama",
   "regions": ["제주"],
   "count": 11,
   "stayMinSum": 970,
   "places": [
    {"seq": 1, "coursePlaceId": "jd1", "placeId": "jd1",
     "nameKo": "성산일출봉", "region": "제주",
     "catFinal": "heal", "stayMin": 110,
     "youtubeId": "ps1", "videoTitle": "폭싹 속았수다 (2025)",
     "sceneKo": "애순이네 동네"}
   ]
  }
 ]
}
```

| 필드 | 설명 |
|---|---|
| `courseId` | 코스 식별자. `/v1/courses?courseId=` 와 `/v1/places?course=` 에 쓴다 |
| `regions` | 그 코스가 지나는 지역. 여러 곳일 수 있다(RESCENE 은 7곳) |
| `stayMinSum` | 코스 전체 체류시간 합(분). 이동시간은 포함하지 않는다 |
| `places[].seq` | **코스 안에서의 순번.** 이 순서대로 걷는다 |
| `places[].placeId` | 장소 정본(`places.json`)의 active `id`. 코스 파일 id 가 곧 정본 id 다(72곳 모두 `coursePlaceId == placeId`). 합친 id 는 남긴 장소로 잇는다 |
| `places[].catFinal` | 마스터의 교정 카테고리를 그대로 쓴다 |
| `places[].videoTitle` · `sceneKo` | 영상 제목과 장면. **코스 원천에만 있다**(없으면 `null`) |

### 주의

- **한 장소가 여러 코스에 나올 수 있다.** `places.json` 쪽에는 `courses` 배열로
  붙는다 (`[{courseId, title, seq}, …]`)
- 순서대로 보여 주는 화면은 `/v1/courses` 를 쓴다. `/v1/places` 는 지역·카테고리
  기준이라 코스 순서가 없다
- `stayMinSum` 은 **체류시간만** 더한 값이다. 이동시간을 더한 실제 일정은
  `POST /v1/itinerary` 가 계산한다

## POST /v1/recommend — 데이터랩이 추천에 들어가는 지점

```
점수 = fit + interest + region
       │     │          └ 그 지역의 테마 강도 TFI   ← 한국관광 데이터랩
       │     └ 관심 카테고리 보너스                  (사용자 입력)
       └ 군집 선호 × 코스 구성                      (국민여행조사·외래관광객조사)
```

앞의 두 항은 **우리가 만든 것**(코스 구성)과 **사용자가 고른 것**이라 외부 근거가
없다. `region` 만이 카드소비·통신 방문 실측이다.

```
region = 0.1 × (가중 TFI − 0.5)          범위 ±0.05
가중 TFI = Σ(코스 구성 비중 × 지역 TFI) / Σ(비중)
```

**`region` 을 주지 않으면 데이터랩이 점수에 들어가지 않는다.** 응답의
`regionApplied` 와 `sources` 로 확인한다.

```json
{
 "regionApplied": true,
 "sources": ["국민여행조사", "외래관광객조사", "한국관광 데이터랩 (지역×테마 강도 TFI)"],
 "themes": [
  {"theme": "왕과 사는 남자", "fit": 0.3133, "interest": 0.3556,
   "region": 0.0091, "score": 0.678, "regionCoverage": 1.0,
   "share": {"역사·문화": 0.4, "…": 0},
   "shareByCode": {"herit": 0.4, "heal": 0.3111, "activity": 0.2333,
                   "food": 0.0556, "sea": 0.0}}
 ]
}
```

### 주의

- **`GET /v1/personas` 에는 데이터랩이 들어가지 않는다.** 그쪽은 `calc2.py` 가
  배치로 미리 계산해 둔 결과를 그대로 돌려주는데, 그 계산은 데이터랩을 읽지 않는다.
  데이터랩을 반영하려면 `POST /v1/recommend` 에 `region` 을 실어야 한다
- `regionCoverage` 는 코스 구성 중 TFI 로 덮인 비율이다. **`해양·자연` 은 데이터랩에
  대응 축이 없어**(인기관광지 분류가 중분류까지만이라 NA02 에서 바다를 못 뗌)
  분모에서 빠진다. 해양 비중이 큰 코스는 이 값이 낮다
- TFI 가 없는 지역을 주면 **400** 이다. 조용히 0으로 넘어가지 않는다
- **카테고리 한글 표기가 `places.json` 과 다르다.** `share` 의 키는 팀원 추천
  코드가 쓰는 이름(`역사·문화`)이고, `places.json` 의 `catFinalKo` 는 앱 화면
  표기(`문화유산·전통체험`)다. 두 응답을 이어 붙일 때는 한글이 아니라
  **`shareByCode` 의 코드(`herit`·`heal`·`activity`·`food`·`sea`)로 맞춘다** —
  이 코드가 `places.json` 의 `catFinal` 과 같은 값이다

## POST /v1/itinerary — 일자별 도착·출발 시각

장소 순서 + 여행 조건 → `"09:00–10:50"` 형태의 일정. 프론트의 일정 화면이 쓴다.

```
요청  {"courseId": "jeju-k-drama-route", "days": 2, "mode": "transit"}
      {"placeIds": ["gj1","gj2",…], "days": 1}        ← 준 순서가 곧 동선
      {"courseId": "rescene-route", "days": 3, "optimizeOrder": true}
```

```json
{
 "dayWindows": [720, 600],
 "placed": 7, "dropped": 4,
 "totals": {"stayMin": 550, "moveMin": 466, "waitMin": 0, "totalMin": 1016},
 "schedule": [
  {"day": 1, "order": 1, "placeId": "jd1", "nameKo": "성산일출봉",
   "arrive": "09:00", "leave": "10:50",
   "moveMin": 0, "waitMin": 0, "stayMin": 110, "closesBefore": false}
 ]
}
```

| 필드 | 설명 |
|---|---|
| `dayWindows` | 날짜별 활동 가능 분. 중간일 720(09:00–21:00), 첫날·마지막날은 짧아진다 |
| `placed` / `dropped` | 일정에 담긴 수 / 창이 모자라 잘린 수 |
| `moveMin` · `waitMin` | 앞 장소에서의 이동, 개장까지 기다린 시간 |
| `closesBefore` | 폐장 후까지 머무는 일정인가. **막지는 않고 알리기만 한다** |
| `reordered` | `optimizeOrder` 가 실제로 순서를 바꿨는가. 원래가 더 짧으면 `false` |
| `resolvedIds` | `placeIds` 로 준 합친 옛 id → 남긴 id (예: `{"nax701": "kdx26"}`). 없으면 `{}` |
| `duplicateIds` | 별칭을 풀어 보니 앞의 장소와 같아 뺀 `placeIds` 값(준 순서). 같은 장소는 처음 나온 자리에 한 번만 들른다(웹 저장 계획과 같은 규칙). 없으면 `[]` |

**원장에 있는 id 는 404 를 받지 않는다.** 합친 id(merged)는 남긴 장소로 풀어 200, 뺀 장소
(removed)가 하나라도 있으면 **410** 과 `detail.removed[]`(`id`·`nameKo`·`reason`·`removedAt`)를
준다. 원장에 없는 id 만 404 다. 백엔드는 4xx 를 하나로 바꾸므로 410 을 그대로 넘기는 일은 5단계다.

### 계산 근거

`api/schedule.py` — 앱 레포의 `체류시간 산정/stay_schedule.js` 를 옮긴 것이고,
원본과 같은 값이 나오는 것을 14개 항목 대조로 확인했다.

| | 근거 |
|---|---|
| 자가용 | 한국도로공사 고속도로 표정속도 92km/h · 2시간마다 휴게소 15분 |
| KTX·SRT | 200km/h + 승하차 18분 + 발권·대기 35분 |
| 고속버스 | 110km/h + 발권·대기 35분 |
| 대중교통(시내) | 3km 이내 11분/km · 그 밖은 대기 15분 + 3.6분/km |
| 거리 보정 | 직선거리 × 1.35 (자가용 1.30) |
| **장소별 체류시간** | **근거 없음 — 편집 추정치** (`reports/staytime.md`) |

### 주의

- **체류시간이 0인 장소(숙소 등)는 일정에서 빠진다.** 앱과 같은 규칙이다
- 창을 넘기는 경유지는 다음 날로 넘어가고, 마지막 날에도 못 들어가면 잘린다.
  `dropped` 가 0보다 크면 일수를 늘리거나 장소를 줄여야 한다
- 실측 이동시간(구글 길찾기)이 있으면 그쪽이 우선이다. 이 API 는 **추정식만**
  구현한다 — 앱 PoC 와 같은 값이다

### optimizeOrder — 코스 순서는 동선이 아니다

코스의 `seq` 는 **영상 장면 순서**다(`sceneKo`: "애순이네 동네" → "엄마를 기다리던
바다"). 편집자가 이야기 순으로 매긴 것이라 지리적 동선이 아니다. 대본대로 걸으면
RESCENE 은 6,255km, 가까운 순으로 이으면 786km 다.

`optimizeOrder: true` 를 주면 **일정 계산에서만** 이동시간이 짧은 순서로 다시
잇는다. 화면에 보여 주는 코스 순서(`/v1/courses` 의 `seq`)는 그대로다 —
바꾸면 이야기가 깨진다.

| 코스 | 기본 | `optimizeOrder` |
|---|---|---|
| 왕과 사는 남자 | 5곳 · 144분 | 5곳 · 144분 (그대로) |
| 케이팝 데몬 헌터스 | 11곳 · 368분 | 11곳 · **214분** |
| 제주 K-Drama | 9곳 · 506분 | **11곳** · **315분** |
| 부산 영화 기행 | 12곳 · 477분 | 12곳 · **250분** |
| RESCENE | 6곳 · 656분 | **14곳** · **404분** |

(3일 일정 · 대중교통 기준. 왼쪽이 배치된 장소 수, 오른쪽이 총 이동시간)

가까운 곳부터 잇고(탐욕) 교차 구간을 펴는(2-opt) 방식이다. **최적해를 주장하지
않으며, 원래 순서가 더 짧으면 원래 순서를 쓴다** — 장소가 적으면 탐욕법이 손해를
볼 수 있다(왕과 사는 남자 5곳: 144분 → 149분이라 되돌렸다).
- 자동 코스 생성(`autoCourse`)은 아직 옮기지 않았다. 이 API 는 **순서가 정해진**
  장소를 받아 시각을 매긴다
