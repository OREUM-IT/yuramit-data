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

- 파이프라인이 찾는 옆 폴더 `../Tour-Navigator-App` 은 이름이 그대로다.
  `yuramit-frontend` 스크립트는 이 레포를 `../yuramit-data` 에서 찾고, 없으면 옛 폴더
  이름 `../data-server` 를 쓴다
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
cp .env.example .env     # APP_REPO 경로만 맞추면 된다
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
| `places.json` | 장소 정본 v2: 원장 4,987행(active 4,855 · merged 90 · removed 42) | 백엔드 `/api/v1/places` 중계 (active 만, DB 적재 안 함) |
| `place-aliases.json` · `places.manifest.json` | 합친 id → 남긴 id 90쌍 · 입력·산출 해시와 수 | API · 소비자 `DATA_VERSION.json` |
| `web/*` · `analytics/*` | 웹·analytics 형식 장소 파일 | 웹 `pull-places`(6단계) · analytics `pull_places`(7단계) |
| `datalab.json` | 지역×테마 강도 지수(TFI) 6개 지역 | 추천 가중치 |
| `categories.json` | TourAPI 공식 분류 재분류 결과 | 카테고리 교정 |
| `popularity.json` | 데이터랩 인기관광지 순위 173곳 | 장소 배지 (정렬 키 아님) |
| `staytime.json` | 지역별 체류시간·전국 대비 지수 | 일정 길이 조절 |
| `courses.json` | 영상 IP 코스 5개와 장소 순서 | 코스 화면 |

일정 시각 계산(`POST /v1/itinerary`)은 산출물이 아니라 요청마다 도는 계산이다 — `api/schedule.py`.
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
| 장소 정본 | 원장 4,987행 = active 4,855 + merged 90 + removed 42 (웹 전체 이력, `places/seed.json`) |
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
  다 — pending 12행(8단계에서 nax26·nax27 이 Android 좌표를 받아 superseded 가 되면 10행)의 `verdict` 가 비어
  있다. 판정하면 그 고침의 상태를 `accepted`(bed0775 값 받기) 또는 `rejected`(웹 값 유지)로 바꾸고
  `make places` 를 돌린다. 나머지 1행(nax405)은 웹 값과 같아 `history` 다
- 앱이 새로 넣은 1,938곳과 수기 추가 1,824곳의 TourAPI 재분류 (일일 호출 한도 1,000회라
  하루로는 안 된다). 이 장소들은 `catSource` 가 `app`·`manual` 이고 적어 둔 분류를 그대로 쓴다
- Android 앱의 좌표·문구 고침 흡수(8단계). 지금 `places/fixes.csv` 에는 웹 고침만 있다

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
| Overture Maps Foundation | 장소 좌표 고침의 근거 요약(`places/fixes.csv` 의 `evidence`). **4단계 시작값에는 Overture 근거가 없다** — Android 고침을 흡수하는 8단계에서 처음 생긴다 | 아래 참고 |

**Overture Maps.** 좌표 고침 근거(`evidence`)가 Overture 장소 데이터와 대조한 결과를
가리키면 "Overture Maps Foundation 장소 데이터와 대조" 처럼 출처를 밝히고 URL
(https://overturemaps.org)을 단다. Overture 장소명·주소 원문은 옮기지 않고 요약만
적는다(CLAUDE.md 1번). Overture 데이터는 테마마다 라이선스가 다르다(CDLA-Permissive-2.0,
ODbL 등). **어느 라이선스와 표기 문구가 적용되는지는 아직 확인하지 않았다** —
`places/` 에 Overture 근거를 처음 넣기 전에 확인하고 이 절을 고친다(후속 과제: Overture
라이선스 확인). Overture 를 근거로 쓴 고침 행은 `source` 에 `overture <release>`(예: 2026-09-23.1)를,
`evidence` 에 요약과 URL 을 적고, `places.manifest.json` 의 `externalSources` 에 릴리스를 더한다.

## 문서

| 알고 싶은 것 | 문서 |
|---|---|
| 파이프라인이 무엇을 어떻게 계산하나 | `docs/pipeline.md` |
| 장소 추가·합치기·고침, 장소 정본 빌드 | `docs/pipeline.md` '장소 정본 다루기' |
| 산출 JSON 스키마 (백엔드가 읽을 것) | `docs/contract.md` |
| 데이터랩의 어떤 탭을 왜 썼나 | `docs/datalab.md` |
| 배포·EC2 구성 | `docs/deploy.md` |
| 브랜치·커밋 규칙 | `CLAUDE.md` |
