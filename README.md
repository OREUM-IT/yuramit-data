# yuramit-data

유람잇(옛 이름 Tour Navigator)의 데이터 파이프라인. 한국관광 데이터랩과 TourAPI를 받아
백엔드가 쓸 JSON을 만든다.

2026 한국관광 데이터랩 활용 경진대회 출품작.

## 저장소 이동 안내 (2026-12-02)

`TourLabOrganization/data-server` 에서 `OREUM-IT/yuramit-data` 로 옮기고 이름을 바꿨다.

- 옛 주소: https://github.com/TourLabOrganization/data-server
- 새 주소: https://github.com/OREUM-IT/yuramit-data

GitHub 가 옛 주소를 넘겨 주지만, 이미 받은 클론은 원격 주소를 바꿔 둔다.

```bash
git remote set-url origin https://github.com/OREUM-IT/yuramit-data.git
```

- 파이프라인(`make all`)은 PoC 앱 옆 폴더 `../Tour-Navigator-App` 을 읽지 않는다. 장소는
  `places/` 정본, 코스는 `places/courses.jsonl` 이 원천이다. 그 폴더(`APP_REPO`)는 legacy
  `make legacy-extract` 와 `recommend/` 만 찾는다
- `yuramit-frontend` 의 `scripts/pull-places.mjs` 는 이 레포를 `--data` → `YURAMIT_DATA_DIR` →
  `../yuramit-data` 순으로 찾는다(git 클론이어야 한다). 옛 폴더 이름 `../data-server` 는 찾지 않는다
- CD 이미지는 레포 이름을 따라 `ghcr.io/oreum-it/yuramit-data` 로 바뀐다. EC2 의 배포
  폴더(`~/data-server`)와 컨테이너 이름(`data-server`)은 그대로다

## 이 레포가 하는 일

```
한국관광 데이터랩 CSV  (사람이 내려받아 data/datalab_raw/ 에 둔다)
TourAPI              (공공데이터포털)
장소 정본 places/     (원장 4,987행 · 고침 · 명단. 사람이 고친다)
        │
        ▼  pipeline/ — 가끔 손으로 돌리는 배치 작업 (`make places` 가 장소를 한 번에 만든다)
data/derived/*.json  ← 백엔드와의 계약. 계산 결과는 커밋한다 (커밋 범위: CLAUDE.md 1번)
data/derived/web/*   ← 웹이 그대로 복사하는 장소 파일(웹 파일과 같은 바이트)
data/derived/analytics/* ← analytics 가 복사하는 장소 표
        │
        ▼
backend (Spring Boot) → frontend · Android · analytics
```

이 레포는 두 부분이다.

- **`pipeline/`** — 가끔 손으로 돌리는 배치. CSV·TourAPI 를 읽어 JSON 을 만든다
- **`api/`** — 그 JSON 을 백엔드에 넘기는 FastAPI 서버. 무거운 계산은 하지 않는다

무거운 것(ETL·재분류·군집 학습)은 전부 배치로 끝나 있고, API 에서 도는 것은
요청마다 바뀌는 점수 정렬뿐이다.

## 빠른 시작

의존성이 없다. Python 3.9 이상이면 그대로 돈다.

```bash
cp .env.example .env     # TourAPI 키(make tourapi 에만 필요)를 넣는다
make all
```

`make all` 은 데이터랩 원본(`data/datalab_raw/`)이 있어야 끝까지 돈다. 원본은
커밋하지 않아서 새로 클론한 곳에는 없고, 그때는 첫 단계(popularity)가 산출물을
건드리지 않고 종료 코드 1로 멈춘다. 커밋된 `popRank` 173곳을 빈 값으로 덮어쓰지
않기 위해서다. 원본이 일부 지역만 있어서 순위가 줄어드는 지역이 생길 때도 같은
이유로 멈춘다(줄이는 것이 맞으면 `--allow-shrink`, `docs/pipeline.md`).

개별 실행:

```bash
python -m pipeline.popularity # 데이터랩 인기관광지 → 장소 배지 순위 (원본 필요)
python -m pipeline.place_build  # 장소 정본(places/) → places.json v2 · web · analytics (make places)
python -m pipeline.courses    # 코스 원천(places/courses.jsonl) → courses.json (make courses)
python -m pipeline.datalab    # 데이터랩 CSV → 지역×테마 강도(TFI)
python -m pipeline.staytime   # 체류시간으로 일정 길이 검증
python -m pipeline.verify     # 데이터랩 ↔ 앱 매칭 검증
python -m pipeline.tourapi    # TourAPI 공식 분류로 재분류 (키 필요, make all 에는 없음)
```

## 산출물

`data/derived/` 에 들어가며, 이게 백엔드와의 계약이다. 스키마는
`docs/contract.md` 를 본다.

| 파일 | 내용 | 쓰는 곳 |
|---|---|---|
| `places.json` | 장소 정본 v2: 원장 4,987행(active 4,827 · merged 118 · removed 42) | 백엔드 `/api/v1/places` 중계 (active 만, DB 적재 안 함) |
| `place-aliases.json` · `places.manifest.json` | 합친 id → 남긴 id 118쌍 · 입력·산출 해시와 수 | API · 소비자 `DATA_VERSION.json` |
| `web/*` · `analytics/*` | 웹·analytics 형식 장소 파일 | 웹 `pull-places`(6단계) · analytics `pull_places`(7단계) |
| `datalab.json` | 지역×테마 강도 지수(TFI) 6개 지역 | 추천 가중치 |
| `categories.json` | TourAPI 공식 분류 재분류 결과 | 카테고리 교정 |
| `popularity.json` | 데이터랩 인기관광지 순위 173곳 | 장소 배지 (정렬 키 아님) |
| `staytime.json` | 지역별 체류시간·전국 대비 지수 | 일정 길이 조절 |
| `courses.json` | 영상 IP 코스 5개와 장소 순서 | 코스 화면 |

일정 시각 계산(`POST /v1/itinerary`)은 산출물이 아니라 요청마다 도는 계산이다 — `api/schedule.py`.
외부 데이터 출처 표기(`GET /v1/attribution`)는 이미지에 함께 구운 `NOTICE`·`LICENSES/` 를 읽어 준다.
| `recommend/data/derived/calc2.json` | 사용자 유형×테마 추천 순위 | 추천 API |

검증 리포트는 `reports/` 에 마크다운으로 쌓인다.

## 원본 데이터

데이터랩 CSV는 **커밋하지 않는다.** 제공처 이용조건상 재배포할 수 없고,
이 레포는 공개 저장소다. `data/datalab_raw/.gitignore` 가 전부 제외한다.

즉 원본은 각자 로컬에만 있다. 받은 zip은 따로 백업해 둘 것. 어떤 탭을 받아야
하는지는 `data/datalab_raw/README.md` 에 적혀 있다.

## 지금 들어 있는 것

| | 상태 |
|---|---|
| 장소 정본 | 원장 4,987행 = active 4,827 + merged 118 + removed 42 (시작값 4,855 + 90 + 42 는 웹 전체 이력 `places/seed.json`, 8단계에서 Android 앱 병합 28쌍) |
| 데이터랩 TFI | 경주·거제·서울·제주·부산·영월 6개 지역 |
| 앱 ↔ 데이터랩 검증 | 매칭률 47%, 순위상관 평균 +0.37 |
| 체류시간 검증 | 123개 지역 |
| TourAPI 재분류 | 1,171곳 조회 · 173곳 교정 반영 (앱이 3,118곳으로 늘기 전 기준) |

## 아직 없는 것

- data bed0775(주소와 어긋난 좌표 13곳 정정) 좌표의 사람 판정. 배포된 data API(`develop`)는 bed0775 좌표를
  쓰지만, 장소 정본은 웹 좌표를 그대로 두고 bed0775 값을 `places/fixes.csv` 의 `pending` 고침(fixId 378~390)으로
  남겼다(사용자 결정 2026-12-03: 웹 값 유지, 사람이 판정). **그래서 장소 정본(4단계)을 `develop` 에 머지하면
  data API(`/v1/places`)가 이 장소들에 bed0775 값 대신 웹 값을 돌려주고, 사람이 판정할 때까지 그대로다**(예:
  아부오름 jdx19 는 3.6km, 용인 대장금파크 nax1199 는 13.35km 옮겨진다). 판정표는 `places/review/bed0775-13.csv`
  다 — pending 10행의 `verdict` 가 비어 있다(4단계만 머지한 상태에서는 12행. nax26·nax27 은 8단계에서
  Android 좌표를 받아 superseded). 판정하면 그 고침의 상태를 `accepted`(bed0775 값 받기) 또는
  `rejected`(웹 값 유지)로 바꾸고 `make places` 를 돌린다. 나머지 1행(nax405)은 웹 값과 같아 `history` 다
- 웹 고침과 1km 넘게 다른 Android 좌표 55곳의 사람 확인. 정본은 Android 값을 이미 쓰고(사용자 결정)
  `fixes.csv` 에 `review=needed` 로 표시했다. 판정표는 `places/review/coord-over-1km.csv` 이고 `verdict` 가
  비어 있다(`docs/pipeline.md` '장소 정본 다루기')
- 앱이 새로 넣은 1,938곳과 수기 추가 1,824곳의 TourAPI 재분류 (일일 호출 한도 1,000회라
  하루로는 안 된다). 이 장소들은 `catSource` 가 `app`·`manual` 이고 적어 둔 분류를 그대로 쓴다
- 좌표가 바뀐 장소의 `signgu` 재계산. 8단계에서 Android 좌표 1,207곳을 받았지만 `signgu`(카카오
  coord2RegionCode 값)는 도시를 바꾼 2곳만 고쳤다. 나머지는 키가 있는 곳에서 다시 계산해야 한다
- 장소가 아닌 위치 레코드(관문·출발지·전철역·관광안내소·숙소 표본·배편)의 Android 고침 652건을 웹이
  받는 것. 웹이 소유하는 레코드라(사용자 결정 2026-12-03) 12단계 웹 PR 이 웹 파일에 넣는다. 판정은
  `places/review/android-locations.csv`(`web-12`)에 있고, 도시 중심 3곳은 이 레포가 받았다(`cities-accepted`,
  `docs/pipeline.md` '장소가 아닌 위치 레코드')

## 테스트

```bash
python -m unittest            # 표준 라이브러리만 쓴다. 설치할 것이 없다
```

PR 을 열면 `.github/workflows/ci.yml` 이 이 테스트, 장소 산출물 확인(`place_build --check`),
API 기동 검증(`python -m tests.smoke_api`)을 돌린다.
배포(`cd.yml`)는 `develop` 에 머지된 뒤에만 돈다.

## 외부 데이터 출처 표기

| 출처 | 이 레포에서 쓰는 곳 | 표기·조건 |
|---|---|---|
| 한국관광 데이터랩 | `data/derived/` 의 순위·TFI·체류시간 | 원본 CSV 재배포 불가. 계산 결과만 커밋한다 |
| TourAPI (공공데이터포털) | `categories.json` 재분류 | 응답 캐시는 커밋하지 않는다 |
| 웹(yuramit-frontend) 공개 데이터 | `places/` 시작값(장소 값·수기 표·공식 명단·고침 근거) | 공개 저장소의 공개 값만 옮겼다(`places/seed.json`) |
| Overture Maps Foundation | 장소 좌표 값과 그 근거 요약(`places/fixes.csv` 의 `set`·`source`·`evidence`, 같은 좌표를 옮겨 적은 판정표 `places/review/android-fixes.csv` 의 `setLat`·`setLng`·`coord-over-1km.csv` 의 `androidLat`·`androidLng`·`kakaoAndroid`·`bed0775-13.csv` 의 `androidLat`·`androidLng`, 그 좌표를 담은 `data/derived/` 산출물). 8단계에서 흡수한 Android 좌표 고침 중 Overture places 테마(릴리스 2026-09-23.1)를 쓴 고침 1,192행 — 그중 693행은 고친 좌표가 Overture 장소 점 좌표 그대로다. 12단계의 도시 중심 3곳(`data/mapping/cities.json` 예산·신안·안산의 `lat`·`lng`, 판정표 `places/review/android-locations.csv` 의 `setLat`·`setLng`, 산출물 `web/planner/regions.core.json`)은 Overture 와 대조만 했다. 그리고 8단계 글자 판정표 `places/review/android-text-fixes.csv` 의 번역표 `addresses.en.json` 36행 `target`·`keys`(관광안내소 주소 글. 일부는 Overture 에서 왔을 수 있다) | 아래 참고. CDLA-Permissive-2.0 · Apache-2.0 — `NOTICE`, `LICENSES/` |

**Overture Maps.** © Overture Maps Foundation, https://overturemaps.org — places 테마
2026-09-23.1. 8단계에서 흡수한 Android 좌표 고침 1,207행 중 1,192행이 Overture 를 근거로 썼다.

- **좌표를 그대로 쓴 693행**: 고친 좌표가 Overture 장소 점 좌표 그 자체다(Android 자동 확인
  '제안점 0m 안에 Overture …' 680행, 근거 글에 적힌 Overture 점 좌표와 같은 값 13행).
  `source` 끝이 `overture 2026-09-23.1 point`, `evidence` 는 "좌표는 Overture Maps Foundation 장소 점
  (places 2026-09-23.1) 그대로" 와 URL 이다. 이 좌표는 공개 레포의 `places/fixes.csv`(`set`, `evidence` 의
  카카오맵 링크), 판정표 `places/review/android-fixes.csv`(`setLat`·`setLng`)·`coord-over-1km.csv`
  (`androidLat`·`androidLng`·`kakaoAndroid`)·`bed0775-13.csv`(`androidLat`·`androidLng`), 그리고
  `data/derived/`(places.json·웹·analytics 투영)로 다시 배포된다
- **대조만 한 499행**: 고친 좌표가 Overture 점 좌표와 같지 않다. 주소·행정동 경계·지도·웹 검색 같은
  근거로 정한 좌표를 Overture 장소와 견줘 확인했다(자동 확인 '제안점 N m 안' 35행처럼 Overture 점에서
  몇십 m 안인 것도 있다). `source` 끝이 `overture 2026-09-23.1`, `evidence` 는 "Overture Maps
  Foundation 장소 데이터와 대조" 와 URL 이다
- **도시 중심 3곳(12단계)**: `data/mapping/cities.json` 의 예산·신안·안산 좌표는 Android 좌표 고침 값이고,
  셋 다 Overture 장소와 대조만 했다(Overture 점 좌표가 아니다). 판정표 `places/review/android-locations.csv`
  (`setLat`·`setLng`)와 산출물 `web/planner/regions.core.json` 에도 들어 있다. 같은 판정표의 웹 몫 행(`web-12`)
  에는 값을 적지 않는다 — 그 값은 웹이 받아 웹 NOTICE 에 출처를 적는다. 번역표 `addresses.en.json` 36행은
  `target`·`keys` 도 비운다: 그 키는 아래 관광안내소 주소 글이라, 8단계 판정표에 이미 있는 것을 새 표에 또 옮기지 않는다
- **관광안내소 주소 글(8단계 판정표)**: 8단계 글자 판정표 `places/review/android-text-fixes.csv` 의 번역표
  `addresses.en.json` 36행은 `target`·`keys` 에 Android 고침이 웹 영어 주소표의 새 키로 넣은 관광안내소 한국어
  주소를 적었다(8단계, 2026-12-03). 36행 모두 그 번역표 고침이나 같은 주소를 `planner/tic.json` 에 넣은 고침이
  Overture 장소를 근거로 썼고, 주소를 Overture 장소에서 그대로 옮겼는지 공식 주소를 Overture 와 대조만 했는지
  기록하지 않았다. 그래서 그 주소 글 일부는 Overture 에서 왔을 수 있다 — 그렇다면 CLAUDE.md 1번(Overture 주소
  원문을 옮기지 않는다)의 예외다. 8단계 재현(`docs/pipeline.md`)이 그 판정표를 바이트까지 같게 만들므로 칸을
  비우지 않고 `NOTICE` 범위에 넣었다(관광안내소 주소 글 일부가 Overture 에서 왔다고 웹 NOTICE 에 적기로 한
  사용자 결정 2026-12-03 과 같은 방식).
  36개 중 33개는 이 레포의 다른 곳에 없고, 3개는 웹 공개 데이터에서 받은 장소 주소와 같은 글이다. 장소 정본·
  `data/derived/` 산출물에는 흡수하지 않았고 data API 도 주지 않는다. 공식 주소를 대조만 한 것으로 확인되면
  (사용자 결정) `NOTICE` 에서 뺀다
- 장소명·주소·카테고리 같은 Overture 원문은 옮기지 않는다(CLAUDE.md 1번). 옮긴 것은 위 좌표 값이고, 예외는
  위 8단계 판정표의 관광안내소 주소 글(Overture 에서 왔을 수 있다)뿐이다
- 산출물 `places.manifest.json` 의 `externalSources.overture` 에 릴리스별 고침 수(`releases`)와 점 좌표를
  그대로 쓴 수(`pointCoords`)를 적는다
- 장소 시트의 「좌표 기준」(places.json `sourceKo`)은 점 좌표를 그대로 쓴 곳에서 `Overture 장소 좌표`
  (대략 위치면 `Overture 장소 기준 대략 위치`)로 출처를 밝힌다(691곳. 나머지 2곳은 Android 글자 고침이 쓴
  근거 글). 대조만 한 고침과 Overture 를 쓰지 않은 Android 고침은 `앱 점검 좌표`(대략 위치면
  `앱 점검 기준 대략 위치`)다. `sourceEn` 은 영어가 있던 곳만 `Overture Maps place coordinates` 같은 영어
  문구로 바꾸고, 외국어 화면은 이 문구들을 웹 번역표(`sources.json`)로 옮긴다(`docs/contract.md` `sourceKo`)

**라이선스.** Overture places 테마는 CDLA-Permissive-2.0(https://cdla.dev/permissive-2-0/)이고,
Foursquare 에서 온 레코드(2025-09 부터 places 테마에 들어 있다)는 Apache-2.0
(https://www.apache.org/licenses/LICENSE-2.0)이다. places 테마에는 OpenStreetMap 데이터가 없어 ODbL 은
해당하지 않는다. 우리가 쓴 좌표 중 어느 것이 Foursquare 레코드에서 왔는지 기록하지 않았으므로 두
라이선스를 모두 적는다(사용자 결정 2026-12-03).

- 표기는 레포 루트 `NOTICE` 에 있다: 저작권 표기, 테마·릴리스, 가져온 것(좌표 값, 그리고 Overture 에서
  왔을 수 있는 관광안내소 주소 글. 이름·카테고리 없음), 그 값이 들어 있는 파일(`places/fixes.csv`,
  `data/mapping/cities.json` 의 도시 3곳, 위 좌표 판정표 네 개, 8단계 글자 판정표 `android-text-fixes.csv` 의
  주소 36행 `target`·`keys`, `data/derived/` 산출물), 바꾼 것(2026-12-03 에 좌표를 `places/fixes.csv` 와
  `data/derived/` 산출물에 흡수, 12단계에 도시 중심 3곳을 `cities.json` 에), 라이선스 이름과 URL
- 라이선스 전문은 `LICENSES/CDLA-Permissive-2.0.txt`(SPDX license-list-data 원문)와
  `LICENSES/Apache-2.0.txt`(apache.org 원문)에 그대로 둔다. CDLA-Permissive-2.0 은 데이터를 공유할 때
  이 라이선스 문구를 함께 제공하라고 요구한다(2.1항)
- 같은 좌표를 다시 배포하는 소비자(웹 `yuramit-frontend` 등)도 같은 사실을 담은 `NOTICE` 를 두고 이
  레포의 `NOTICE`·`LICENSES/` 를 가리키거나 두 전문을 함께 둔다
- data API 는 같은 표기를 `GET /v1/attribution` 으로 준다: 표기 한 줄 `© Overture Maps Foundation`, 두
  라이선스의 SPDX id·URL, 해당하는 데이터(`/v1/places` 좌표 중 지금 좌표가 Overture 를 근거로 쓴 고침인
  active 장소 — 고침 1,192행 = 점 좌표 그대로 693 + 대조만 한 499), `NOTICE` 전문. 도시 좌표와 위 관광안내소
  주소 글은 data API 가 주지 않으므로 이 수에 넣지 않는다(`NOTICE` 에는 적는다). 라이선스 전문은
  `GET /v1/attribution/licenses/{spdx}` 다. 이미지(Dockerfile)가 `NOTICE`·`LICENSES/` 를 싣는다
  (`docs/contract.md` 'GET /v1/attribution')
- 새 Overture 릴리스나 다른 테마를 근거로 쓰면 `NOTICE` 의 릴리스·수와 이 절을 함께 고친다

## 문서

| 알고 싶은 것 | 문서 |
|---|---|
| 파이프라인이 무엇을 어떻게 계산하나 | `docs/pipeline.md` |
| 장소 추가·합치기·고침, 장소 정본 빌드 | `docs/pipeline.md` '장소 정본 다루기' |
| 산출 JSON 스키마 (백엔드가 읽을 것) | `docs/contract.md` |
| 데이터랩의 어떤 탭을 왜 썼나 | `docs/datalab.md` |
| 배포·EC2 구성 | `docs/deploy.md` |
| 브랜치·커밋 규칙 | `CLAUDE.md` |
