# 파이프라인

## 구조

```
places/                     장소 정본 입력(사람이 고친다) — 아래 '장소 정본' 절
pipeline/
├── common.py       경로·한글 정규화·지역명 변환·CSV 읽기·load_places()   ← 공용
├── place_model.py  places/ 파일 형식, 웹과 같은 바이트를 내는 JSON 직렬화
├── place_build.py  places/ → places.json v2 · web/* · analytics/*  (make places)
├── place_checks.py 장소 정본 불변식(빌드와 테스트가 같이 쓴다)
├── project.py      웹·analytics 형식 투영기 (여기에만 둔다)
├── place_tools/    ledger · seed · add · merge · fix · audit · android
├── places.py       (legacy) PoC .dc.html → data/cache/poc-places.json
├── courses.py      코스 원천 places/courses.jsonl → courses.json (장소는 id 로 정본에 잇는다)
├── taxonomy.py     앱·TourAPI·데이터랩 분류를 한 축으로 잇는 매핑   ← 공용
├── tourapi.py      TourAPI 공식 분류 조회 → categories.json · reports/reclassify.md
├── popularity.py   데이터랩 인기관광지 순위 → popularity.json
├── datalab.py      데이터랩 CSV   → datalab.json
├── staytime.py     데이터랩 체류시간 → staytime.json · reports/staytime.md
└── verify.py       두 쪽을 맞대어 검증 (산출물 없음, 콘솔 출력)
```

## 실행

```bash
make all                      # 전체
python -m pipeline.datalab    # 개별. 패키지로 돌려야 common.py 를 찾는다
```

`python pipeline/datalab.py` 처럼 직접 경로로 돌리면 상대 import가 깨진다.

## 각 단계가 하는 일

### place_build.py — 장소 정본 빌드 (`make places`)

PoC HTML 과 데이터랩 원본을 읽지 않는다. `places/` 와 id 를 키로 쓰는 층
(`categories.json`·`popularity.json`), `data/mapping/{cities,region-shapes}.json` 만 읽어
한 번에 만든다.

| 산출 | 내용 |
|---|---|
| `places.json` | v2. 원장의 모든 행(active·merged·removed)과 `status`. `count` 는 active 수 |
| `place-aliases.json` | 합친 id → 남긴 id |
| `places.manifest.json` | 입력·산출 sha256, `inputsSha`(빌드의 정체성), 상태별 수 |
| `web/*` | 웹 파일과 **바이트까지 같은** 투영. 웹이 그대로 복사한다 |
| `analytics/*` | analytics `tour-places.csv`(17열) 등 |

- 좌표 = 처음 좌표(`lat0`·`lng0`) + `fixes.csv` 의 seeded·accepted 고침(fixId 순).
  **적용 직전 값이 `was` 와 다르면 실패한다**
- 공식 중·일 이름(`nameZh`·`nameJa`)도 같다: `details.jsonl` 의 `zh`·`ja` 가 시작값이고 `fixes.csv`
  `field=name` 고침의 `nameZh`·`nameJa` 가 그 위에 얹힌다(`null` 이면 공식 이름이 없다). 산출 상세(웹
  `place-details.json`)·`places.json`·`web/names/{zh,ja}`·analytics 中文·日本語 는 고친 값을 쓰고,
  `details.jsonl` 은 시작값 그대로 둔다(`place_build.effective_details`). `place-merge` 도 drop 의 고친
  값을 옮긴다(비운 이름은 옮기지 않는다)
- 불변식(`place_checks.py`, 설계의 불변식 절)을 모두 통과해야 쓴다. 임시 파일에 쓴 뒤 바꿔 끼운다
- active 가 `MIN_EXPECTED`(4,800) 미만이면 실패한다(입력이 깨진 것으로 본다)
- 같은 입력이면 같은 바이트다. manifest 의 `generatedAt` 은 입력이 바뀔 때만 새로 적는다
- `python -m pipeline.place_build --check` 는 쓰지 않고 커밋된 산출물과 같은지만 본다(CI)
- 작업 트리에 커밋 안 된 입력이 있으면 로컬에서는 경고만, CI(`CI` 환경변수)에서는 멈춘다

내부 리더(`staytime`·`common.region_prefixes`·`courses`·API)는 `common.load_places()` 로
**active 만** 읽는다. `popularity`·`verify` 의 이름 매칭은 active 와 merged 를 쓰고(옛 이름으로
적힌 데이터랩 행도 잡는다), 그 순위는 빌드가 별칭을 풀어 남긴 장소에 최솟값으로 붙인다.

### 장소 정본 다루기 (`places/`)

| 하려는 일 | 명령 |
|---|---|
| 수기 장소 표 더하기 | `make place-add CSV=<표> [APPLY=1]` → `make places` |
| 같은 장소 합치기 | `make place-merge KEEP=<id> DROP=<id> REASON="…"` → `make places` |
| 좌표·이름 등 고치기 | `make place-fix ID= FIELD= SET='{json}' SOURCE= EVIDENCE= [STATUS=accepted]` (공식 중일 이름 비우기: `FIELD=name SET='{"nameZh":null}'`) |
| 점검·웹 대조 | `make place-audit [WEB=<웹 클론> REF=<커밋>] [ANALYTICS=<analysis 폴더>]` |
| Android 앱 고침 흡수(8단계, 한 번 — 2026-12-03 에 끝났다. 재현용으로만 둔다) | `make place-android ANDROID=<yuramit-android 클론> [REF=<커밋>] [DATE=YYYY-MM-DD] [APPLY=1]` → `make places` (`fixes.csv` 에 Android 고침이 있으면 멈춘다. 재현 절차는 아래 'Android 앱 고침 흡수') |
| 원장 대조 | `make place-ledger WEB=<웹 전체 이력 클론> [REF=<커밋>]` (기본 REF 는 시작값 커밋 868ae22. 합친 까닭을 웹 `scripts/data/same-places.csv` 에서 읽는데, 웹이 11단계에서 그 표를 지우면 그 뒤 커밋으로는 까닭이 비어 틀린 차이가 난다. 868ae22 는 동결된 옛 웹 저장소 `yuramit-frontend` 의 커밋이라 `WEB` 은 그 커밋이 든 클론이어야 한다: 공개 `yuramit-frontend` 클론이나, 웹 이관 PR `yuramit-web` #31 이 머지 커밋 d6f5662 로 develop 에 들어간 뒤의 `yuramit-web`(비공개) 클론. 없으면 도구가 웹을 읽기 전에 멈춘다) |
| 시작값 다시 뜨기(4단계, 끝났다) | `make place-seed WEB=<전체 이력 클론> REF=<sha> FORCE=1 [POC=<PoC 클론>]` (사람이 고친 것이 덮인다. `FORCE=1` 이 없으면 멈추고, 있어도 `places/` 가 시작값 뒤에 고쳐졌으면 — `seed.json` 의 `inputsSha` 가 지금과 다르면, 8단계 흡수 뒤 지금이 그렇다 — 웹을 읽기 전에 멈춘다. 정말 처음부터 다시 뜨려면 `places/master.csv` 를 먼저 지운다. 수기 표의 `placeId` 핀만 (도시, 이름)으로 옮겨 붙이고, 옮길 행이 없으면 멈춘다) |

- **id 는 저장된 값이다.** 다시 계산하지 않고, 기존 id 문자열을 바꾸지 않는다. 원장은 줄지 않는다
- 뺀 장소는 묘비 행(`status=removed`, 사유·날짜)으로 남긴다. 되살리기는
  `place-fix FIELD=status SET='{"status":"active"}'` 로만 한다
- active 가 아닌 장소에는 **새** accepted 고침을 넣을 수 없다. 합치기·빼기 전에 받은 고침은
  그대로 두는데, 그 순서를 `fixes.csv` 의 상태 기록 행(`field=status`, `status=history`)의
  fixId 로 가른다. `place-merge` 는 이 행을 스스로 남긴다. accepted 고침이 있는 장소를 뺄 때는
  master.csv 를 고친 뒤 `place-fix ID=<id> FIELD=status SET='{"status":"removed"}' STATUS=history`
  로 기록 행을 남긴다
- 합친 id 가 코스 장소면 `courses.json` 에는 `make courses`(코스 원천 `places/courses.jsonl`)로 다시
  잇기 전까지 옛 id 가 남는다. 별칭으로 남긴 장소에 닿으므로 테스트·API 는 그대로 통과한다
- `place-add`·`place-merge`·`place-fix` 는 쓰기 전에 바뀐 입력으로 빌드·불변식을 돌리고,
  통과하지 못하면 아무것도 쓰지 않는다. `place-merge` 는 같은 좌표 허용목록에서 drop 을 빼고,
  `lists/*.csv` 를 원래 줄바꿈·BOM 그대로 다시 쓴다
- `pending` 고침은 산출물에 영향이 없다. 사람이 판정해 상태를 `accepted` 로 바꾸면 빌드가 적용하고,
  `rejected` 면 기록으로만 남는다. data bed0775(배포된 data API 의 좌표 13곳 정정)가 그 예다: 정본은 웹
  좌표를 그대로 두고 bed0775 값을 pending 으로 남겼으며(사용자 결정 2026-12-03), 판정은
  `places/review/bed0775-13.csv` 의 `verdict` 열에 적는다. 그래서 장소 정본(4단계)을 `develop` 에 머지하면
  data API 가 그 장소들에 웹 값을 돌려준다(README '아직 없는 것'). `tests/test_places_bed0775.py` 가 판정표를
  `fixes.csv`·산출물과 대조한다
- `place-add` 판정 순서: placeId 핀 → 계산한 id → 별칭 → 묘비 → 같은 이름(1km 안, 밖이면
  '확인 필요'로 멈춤) → 위치(250m, 1km+이름 겹침) → 신규(원장과 겹치면 `|n` 을 붙여 다시 계산)
- `ledger`·`seed` 는 웹 **전체 이력**이 있어야 한다. 얕은 클론이면 멈춘다
- 테스트가 원장을 지키는 방법(`tests/test_places_build.py`):
  - 시작 원장 4,987행의 id·순서·order 해시를 `places/seed.json` `ledger` 와 비교한다. git 이력 없이 돈다
  - 기준 커밋(`PLACES_BASE`, 없으면 `origin/develop` 갈림점)의 id 가 모두 원장에 있고 있던 행의
    order 가 그대로인지 본다. PR CI 는 머지 커밋의 첫 부모를 받아 `PLACES_BASE` 로 넘기고,
    CI 에서 기준을 못 구하면 테스트가 실패한다
  - 웹 파일과의 바이트 대조([시작값 동치])는 입력이 시작값 그대로(`seed.json` `inputsSha`)일 때만
    한다. 정상 작업으로 입력이 바뀐 뒤에는 웹 CI 의 pull·diff 가 같은 성질을 본다
- 고침 근거(`evidence`)는 한 줄 요약과 URL 만 적는다(CLAUDE.md 1번)
- 좌표를 고칠 때는 `details.jsonl` 의 `src`(좌표 근거 = places.json `sourceKo`·`sourceEn`, 웹 시트의
  「좌표 기준」 줄)도 끝 조각을 새 좌표를 얻은 방법으로 고친다(앞의 명단 조각은 둔다). 빌드와 `place-fix` 는
  `src` 를 바꾸지 않으므로 고치는 사람이 `details.jsonl` 을 같이 고친다(방법은 아래 `coord-over-1km.csv`
  항목). Android 흡수는 `place-android` 가 같이 썼다(아래 표 '좌표 근거'). 지난 웹 고침(seeded)은 늘 그러지는
  않았다: 지금 좌표가 웹 고침인 active 265곳 중 183곳은 웹이 좌표를 고치며 끝 조각을 `위키백과 좌표`(111) ·
  `공개 자료 좌표`(37) · `관광공사 좌표`(35)로 바꿔 썼지만, 80곳은 끝 조각이 아직 웹 시작값 꼴
  (`… 구글 지오코딩` 31 · `대략 위치` 29 · `… 주소 기반 좌표` 13 · `… 주소 기준 좌표` 7)이고 2곳은
  `카카오 좌표` · `한국관광 100선 기준 좌표` 다. 웹 이력으로 보면 이 82곳 중 nax405(웹이 좌표를 고치며
  `주소 기준 좌표` 를 덧붙였다)를 뺀 81곳은 웹이 좌표만 고치고 `src` 는 고치기 전 그대로 두었다 — 그 81곳의
  「좌표 기준」 은 지금 좌표가 아니라 고치기 전 좌표를 얻은 방법일 수 있다. 이 레포는 웹 값을 그대로 두었다
- `fixes.csv` 의 `review` 열은 사람 표본 확인 표시다: 빈칸, `needed`(아직 안 봄 — 값은 이미 적용한다),
  `done`(봤다). 빌드는 보지 않는다. 카카오맵으로 확인한 뒤 `done` 으로 바꾸고, 틀렸으면 그 장소에
  `place-fix` 로 새 고침을 더한다(행을 지우지 않는다)
- `review=needed` 55행(웹 고침과 Android 고침이 1km 넘게 다른 곳)의 판정표는 `places/review/coord-over-1km.csv`
  다. 행마다 웹 값·Android 값(지금 정본 값)·거리·두 고침의 fixId·카카오맵 링크 두 개가 있고 `verdict` 열이
  비어 있다. 사람이 보고 `verdict` 에 판정(예: `android`·`web`·다른 값)을 적은 뒤 그 고침의 `review` 를
  `done` 으로 바꾸고, Android 값이 틀렸으면 `place-fix` 로 새 고침을 더한다.
  `tests/test_places_review.py` 가 판정표를 `fixes.csv`·산출물과 대조한다.
  좌표를 다시 고치면 `src` 도 같이 고친다 — 그 장소의 `src` 끝 조각은 Android 고침의 출처·정밀도 문구
  (`COORD_BASIS`: `Overture 장소 좌표` · `앱 점검 좌표` 등)라 새 좌표와 맞지 않는다. `places/details.jsonl` 의
  그 id 행에서 `src.ko` 의 끝 조각만 새 좌표를 얻은 방법으로 바꾸고(카카오맵에서 찍었으면 `카카오 좌표`, 웹
  값으로 되돌렸으면 흡수 전 `src` 의 끝 조각 — `git log -p -- places/details.jsonl` 에 있다), `src.en` 이
  있으면 그 끝 조각도 같은 뜻의 영어로 바꾸며(예: `Kakao coordinates`. 없으면 넣지 않는다), 앞의 명단 조각은
  둔 채 `make places` 로 다시 만든다. 외국어 화면이 옮길 수 있게 웹 번역표 `sources.json` 에 있는 한국어
  문구를 쓴다(새 문구면 웹이 그 표에 4개 언어로 넣는다). 빠뜨리면 `tests/test_places_android.py` 가 지금
  좌표가 그 문구에 맞는 Android 고침이 아닌데 `COORD_BASIS` 문구가 남은 장소로 잡는다

#### Android 앱 고침 흡수 (`place_tools/android.py`, 8단계)

`yuramit-android` 의 `assets/data_app/{coord-fixes,text-fixes}.json` 을 `git show <REF>:` 로 읽어
(커밋 고정) 판정하고 흡수한다. 판정표 `places/review/android-fixes.csv`(좌표 1,753행)와
`android-text-fixes.csv`(글자 440행)에 행마다 판정·fixId·메모를 남긴다. 한 번만 돈다 — fixes.csv 에
Android 고침이 있으면 멈춘다(그 뒤 고침은 `place-fix` pending 행).

| 대상 | 판정 |
|---|---|
| 플래너 장소 좌표 1,207행 | was 가 정본 값과 같으면 accepted. 웹이 이미 고친 곳(seeded 웹 고침 위, 85곳)도 Android 값(사용자 결정). 그중 두 값이 1km 넘게 떨어진 55곳은 `review=needed`(판정표 `places/review/coord-over-1km.csv`, `verdict` 빈칸) |
| was 가 다른 1행(김유신장군묘) | 정본 값이 웹 고침 하나로 Android 의 was 에서 바뀐 것이라 was 를 지금 값으로 다시 잡아 accepted(354m) |
| 불변식을 어기는 고침 | rejected(한국 좌표 범위 밖, 다른 권역 면 안). 하동 송림공원 1곳은 권역 면 경계 오차라 `allow/region-shapes.csv` 에 넣었다 |
| 테마 사본 `course/places.json` 79행 | 78행은 같은 id 플래너 고침의 사본이라 superseded, kdx10 1행은 테마 층 소유 행이라 rejected(9단계 웹 테마 파일에 직접) |
| 장소가 아닌 위치 레코드 467행 | deferred(12단계. 판정은 `places/review/android-locations.csv` — 아래 '장소가 아닌 위치 레코드') |
| 좌표 정밀도 | 고친 점이 대략 위치인 76행만 `precision=approx`(검증 태그 '좌표 찾기: 대략 N m 안' 69행, 고친 점을 반경 N m 로 둔다는 문장 7행). 근거 글의 다른 '대략' 은 대개 고치기 전 좌표를 설명하는 말이라 보지 않는다 |
| Overture 를 쓴 좌표 1,192행 | 고친 좌표가 Overture 장소 점 그대로인 693행은 `source` 끝이 `overture 2026-09-23.1 point`, 대조만 한 499행은 `overture 2026-09-23.1`(README '외부 데이터 출처 표기') |
| Overture 를 쓴 글자 고침 | 근거 글이 Overture 장소를 쓴 글자 고침이 정본에 넣는 글 값 — fixes.csv 18행(영어 이름 11 · 도시 칸 7: `region` 2 · `signgu` 1 · `pickCity` 4)과 details.jsonl 상세 글 8개(ctm6d0240cd·ctm8beb23f0·ywx7 의 `desc`, na4·ywx7·ywx9·gjx20·jdx72 의 `src`, 각각 ko·en. 그 고침이나 같은 글을 테마 extras 에 넣은 고침이 Overture 를 근거로 썼다) — 은 공식 출처로 다시 확인한 값·근거(도구 표 `OFFICIAL_TEXT`·`OFFICIAL_DETAILS`)를 쓴다. 공식 출처로 확인한 Android 값은 그대로 두고, 공식 값이 다르거나 확인하지 못한 값은 바꾼다(아래 '공식 출처 재확인'). 그래서 Overture 에서 이 레포로 온 것은 좌표 값뿐이다 |
| 좌표 근거(`details.jsonl` 의 `src`, 웹 시트 「좌표 기준」) | Android 좌표가 지금 좌표인 active 1,207곳 중 1,202곳은 `src` 끝의 좌표 근거 조각(웹 시작값의 `주소 기준 좌표` · `… 구글 지오코딩` · `대략 위치` 등)을 그 고침의 출처·정밀도 문구(`COORD_BASIS`)로 바꾸고 앞의 명단 조각은 둔다 — 웹이 좌표를 고치며 `위키백과 좌표` 등으로 바꿔 쓴 것과 같은 방법이다. Overture 점 그대로 686곳 `Overture 장소 좌표`와 approx 5곳 `Overture 장소 기준 대략 위치`, 그 밖 441곳 `앱 점검 좌표`와 approx 70곳 `앱 점검 기준 대략 위치`. 영어(`sourceEn`)는 웹 시작값에 영어가 있던 214곳만 같은 방법으로 끝 조각을 영어 문구(`Overture Maps place coordinates` 등)로 바꾸고, 영어가 없던 988곳은 비워 둔다. 웹·앱의 외국어 화면(웹 `sourceText`, 앱의 같은 함수)은 `sourceEn ?? sourceKo` 를 ` · ` 조각으로 나눠, 4개 언어 번역표(웹 `src/features/translations/data/sources.json`, 앱은 그 사본)에 있는 조각은 그 언어로 옮기고, 한글이 없는 조각은 그대로 두고, `Google geocoding: 중구 …` 처럼 한글 없는 머리말 뒤에 한국어 주소가 붙은 조각은 머리말만(번역표에 있으면 옮겨서) 남기고, 나머지 한국어 조각은 뺀다. 그래서 영어를 새로 적으면 중·일·스페인어 화면에서 번역되던 한국어 명단 조각(`한국관광공사 연관 관광지` 등)이 빠진다. 새 한국어 문구 4개와 영어 문구 4개는 9단계 웹이 그 표에 en·zh·ja·es 로 넣었다(앱은 웹에서 받은 사본). 이 문구가 표에 없는 예전 웹·앱이 이 데이터를 받으면, 외국어 화면에서 영어가 없는 988곳은 그 한국어 문구가 빠지고 영어가 있는 214곳은 영어 문구가 옮겨지지 않은 채 나온다. Android 글자 고침이 `src` 를 직접 고친 5곳(na4 · ywx7 · ywx9 · gjx20 · jdx72)은 그 고침이 새 좌표의 근거를 적은 것이라 `COORD_BASIS` 로 바꾸지 않는다. 그 글은 공식 출처로 다시 확인해 사실이 모두 확인된 na4·ywx9 는 그대로 두고, ywx7·gjx20·jdx72 는 확인한 사실만으로 이 레포가 다시 썼다(아래 '공식 출처 재확인') |
| 글자 고침 정본 몫 113건 | 영어 이름·도시·고르는 도시는 fixes.csv, 상세(설명·출처 글 9건)는 details.jsonl, 과천 좌표는 `cities.json`, placeCounts·place-names.en 은 투영이 만든다. 앱이 고른 영어 이름 18곳 중 원래 공식 영어 이름을 바꾼 17곳(ctt111·ctt234·ctt281·ctt283·rs2·rs3·rs11·rs46·rs99·rs138·rs186·rs215·rs432·rs503·rs508·rs525·rs548)은 nameEnSource 가 official 그대로라(판정표 메모) 그 앱 이름이 analytics English 열에 나간다. 사용자 결정(2026-12-03)대로 웹과 같게 쓰고 출처 표기는 official 로 둔다. 그중 근거 글이 Overture 장소를 쓴 고침의 10곳(rs2·rs11·rs46·rs99·rs138·rs186·rs215·rs432·rs503·rs548)은 지금 이름을 공식 출처로 다시 확인했다(아래 '공식 출처 재확인'. rs186·rs215 는 바뀌었다). 공식 중일 이름을 비운 7곳(rs525·rs186·rs46·rs138·rs508·rs215·rs548)은 원래 공식 영어 이름도 상위 시설의 이름이라 앱 이름이 그것을 대신한다. 나머지 1곳(rs245, 이름은 공식 출처로 다시 확인했다)은 nameEnSource=app 이라 English 에 나가지 않는다 |
| 앱이 지은 중·일 이름 26건 | names/zh·ja.json 13건과 그 사본 place-details zh·ja 13건. 공식 이름이 아니라(사용자 결정: 정본 중일 이름은 공식 이름만) 정본 공식 이름에 넣지 않는다. 이 고침이 가리킨 7곳(rs525 는 zh 만, rs186·rs46·rs138·rs508·rs215·rs548 은 zh·ja)의 공식 중일 이름 13개는 그 장소가 아니라 상위 시설(전시장·리조트 단지·해변 등)의 이름이었다. 사용자 결정(2026-12-03)대로 도구 표 `OFFICIAL_NAME_CLEAR` 에 따라 장소마다 고침 하나(fixId 1657~1663, `field=name`, `nameZh`·`nameJa` → `null`, accepted, decidedBy `user`)로 비우고, 앱 이름은 웹 번역 층(`translations/place-names.{zh,ja}.json`, 9단계 웹)에 둔다. 판정 `translations`(웹 번역 층에 흡수): 10단계가 Android text-fixes 에서 이 26행을 지운다. 표에 없는 앱 이름이 나오면 `held`(보류, Android 에 남긴다) |
| 앱 병합 28쌍 | 앱과 같은 keep 방향으로 place-merge 규칙대로(값 옮기기·상세 빈 칸 채우기). 규칙이 옮기지만 keep 에 맞지 않는 drop 값 4개(외얏날의 hrs·desc.en, 연구소의 공식 중일 이름)만 `MERGE_SKIP` 으로 빼고, 앱이 옮기지 않았지만 규칙대로 채운 같은 장소의 공식 중일 이름 3개(nax1090 zh·ja, nax1196 ja)와 함께 판정표 메모에 남긴다 |
| 웹 전용 층 112건 · 장소 아닌 레코드 189건 | deferred-9(9단계 웹 PR 이 웹 파일에 직접 반영) · deferred-12(12단계, `android-locations.csv`) |

근거는 분류명(검증 태그를 짧게 바꾼 것)·이동 거리·카카오맵 링크만 적고, Overture 를 쓴 좌표 고침은
`source` 에 `overture 2026-09-23.1[ point]`, `evidence` 에 https://overturemaps.org 를 단다(README '외부 데이터
출처 표기'). 근거 글이 Overture 장소를 쓴 글자 고침은 `source` 끝에 `user 2026-12-09` 를 달고 `evidence` 에 공식 출처 요약과
URL 을 쓴다(아래 '공식 출처 재확인'). Android 근거 원문(why)은 옮기지 않는다. 흡수 뒤 위치로 기존 장소에 붙던
수기 표 행이 '신규' 로 바뀌면 그 행에 `placeId` 핀을 단다(3행).

새 행의 `decidedAt` 은 `--date`(없으면 오늘, KST)다. 공식 중일 이름 비우기 고침만 사용자가 정한 날
(`OFFICIAL_NAME_CLEAR_DATE`, 2026-12-03)이다. 공식 출처로 다시 확인한 글자 고침 18행도 `--date` 이고, 다시 확인한
날은 `source` 끝 `user 2026-12-09`(`OFFICIAL_RECHECK_DATE`)가 말한다. 결과는 입력·`--ref`·`--date` 로만 정해진다.
커밋된 흡수는 아래처럼 다시 만들 수 있다(바이트까지 같다. manifest `generatedAt` 은 입력이 같으면 앞 값을 그대로 둔다).
12단계가 흡수 뒤에 `data/mapping/cities.json` 의 도시 3곳과 `note` 를 바꿨으므로, 지금 HEAD 와 견주면 그
차이만 나온다. 12단계는 도구도 고쳐 글자 판정표의 번역표 `addresses.en.json` 36행 `target`·`name`·`keys` 를 비워
쓰게 하고 이 재현으로 그 판정표를 다시 만들었다(아래 '장소가 아닌 위치 레코드'). 공식 출처 재확인(2026-12-09)도
도구 표(`OFFICIAL_TEXT`·`OFFICIAL_DETAILS`)로 넣어 이 재현으로 `fixes.csv`·`details.jsonl` 과 산출물을 다시 만들었다
(아래 '공식 출처 재확인') — 재현은 지금 도구를 쓰므로 `places/` 는 HEAD 와 같다:

```bash
git checkout 262ad91 -- places data/mapping/cities.json   # 흡수 전 입력으로(도구는 지금 것)
python -m pipeline.place_tools.android --android <yuramit-android 클론> --ref 1a77e1f \
    --date 2026-12-03 --apply
make places
git diff --stat HEAD -- places data   # 12단계 차이만: cities.json(note · 예산·신안·안산 좌표),
                                      # web/planner/regions.core.json(세 도시 좌표), places.manifest.json(해시).
                                      # places/(fixes.csv·details.jsonl·review 포함)는 차이 없음
git reset -q && git checkout -- places data   # 되돌리기
```

#### 공식 출처 재확인 (2026-12-09, `OFFICIAL_TEXT`·`OFFICIAL_DETAILS`)

8단계가 받은 글자 고침 중 근거 글이 Overture 장소를 쓴 고침의 글 값(영어 이름 11 · 도시 칸 7 · 상세 글 8)은 Android
가 Overture 장소에서 옮겼는지 대조만 했는지 기록하지 않아 Overture 이름·주소일 수 있었다. 사용자 결정(2026-12-09)대로
Overture 와 상관없는 공식 출처 — 운영사 누리집, 한국관광공사(VISITKOREA·대한민국 구석구석), 중앙·지방정부 누리집 — 로
다시 확인하고 그 출처를 근거로 적었다(근거로 쓰지 않은 곳: Overture·OpenStreetMap·지도(네이버·카카오·구글)·숙박
예약·블로그·위키백과와 Android 근거 글(why)). 그래서 `NOTICE` 의 'Overture 에서 옮긴 것은 좌표 값뿐' 이 맞다.

- 공식 값이 있으면 그 값이다(대소문자만 다르면 지금 꼴을 둔다). 지금 값과 다르면 공식 값으로 바꿨다(영어 이름 1곳,
  rs215)
- 영어 이름은 전국 목록에서 그 장소를 가려야 한다. 공식 페이지가 브랜드 없이 시설 이름만 쓰면(하이원리조트 영문
  누리집의 콘도 페이지) 그 같은 페이지에 적힌 글로만 브랜드와 시설 이름을 잇고 `evidence` 에 그렇게 적었다
  (rs46·rs138). 다른 곳의 낱말은 쓰지 않는다
- 공식 영어 이름이 없으면 운영사 공식 한국어 이름을 웹 번역 원칙(`yuramit-web` `docs/i18n.md`: 국어의 로마자
  표기법 + 한국관광공사 영문 표기 관례, 브랜드·호텔은 그 브랜드의 영문 표기)대로 이 레포가 옮기고 그 한국어
  페이지를 근거로 적었다. 운영사 공식 한국어 이름이 정본 한국어 이름과 다른 rs186 은 영어 이름이 바뀌었다
- 상세 글은 사실이 모두 공식 출처로 확인되면 그 글을 그대로 두고(ctm6d0240cd `desc`, na4·ywx9 `src`), 확인하지 못한
  사실이 있으면 확인한 사실만 이 레포가 새로 쓴 글로 바꿨다(나머지 5개, 도구 표의 `set`). 확인하지 못한 도로명
  주소(gjx20)·길 안내(jdx72)·'공원 안'(ywx7·gjx20)·'예술의전당 안'(ctm8beb23f0)은 빼고 읍면·동네까지 둔다. `src` 끝의
  좌표 근거 문구는 있던 문구다(`공개 자료 좌표`. jdx72 는 길 안내를 뺀 `대략 위치 (반경 300m)`)
- fixes.csv 18행은 `source` 끝에 `user 2026-12-09`, `evidence` 는 공식 출처 요약과 URL 이다(`decidedAt`·`decidedBy`
  는 흡수 때 그대로). 상세 글에는 근거 칸이 없어 아래 표에 URL 을 적는다(도구 표 `OFFICIAL_DETAILS` 의 `sources` 와 같다)
- 흡수 도구가 이 표를 쓴다(위 재현). Overture 를 근거로 쓴 글자 고침이 표 없이 정본 값을 넣으려 하면 흡수하지 않고
  (`plan`), 새 고침 행 `set`·바뀐 상세 글에 Overture 고침만이 넣은 글이 남거나 표의 항목이 쓰이지 않으면 쓰지 않는다
  (`overture_text_values`, `main`). 다시 확인한 행과 상세 글만 그 검사에서 빠진다 — 그 값은 공식 출처로 확인한 값이거나
  이 레포가 공식 출처로 쓴 값이라, Android 값과 같은 영어 이름 9개와 상세 글 3개도 근거가 공식 출처다
- 8단계 판정표 `android-text-fixes.csv` 의 그 행(row 90·91·93~96·98·100·101·134·135·166·171·315~318 과 상세 글 행)은
  8단계 판정(Android 고침의 칸을 받음, fixId)의 기록이라 그대로 두고, 흡수 도구도 그 행을 전처럼 쓴다(위 재현이 판정표를
  바이트까지 같게 다시 만든다). 판정표에는 값·근거 칸이 없고, 메모의 '앱이 고른 영어 이름' 은 8단계 때 값을 말한다 —
  지금 값과 근거는 그 fixId 의 fixes.csv 행이다. 12단계 판정표 `android-locations.csv` 에는 이 행들이 없다. 웹 테마
  extras 의 같은 글(판정 `deferred-9`)은 웹 몫이다
- 확인 방법: 이 레포 작업 환경이 공식 누리집을 직접 받지 못해, 검색 색인이 보여 준 그 페이지의 제목·요약으로 확인했다
  (찾기와 독립 확인 두 번). 장소 이름은 두 번 모두 같은 값을 보았고, 주소·상세 사실은 검색 요약으로 뒷받침되지만 페이지
  원문을 받아 보지는 못했다. 하이원 콘도 페이지에 브랜드 High1 Resort 가 적힌 것도 검색 색인(요금 안내 문장)으로 보았다.
  페이지를 받을 수 있게 되면 다시 확인한다
- 이력: 바꾼 글 12개(영어 이름 2: 1601·1608 의 Android 값, 상세 글 10: 다시 쓴 5개의 Android ko·en 글)는 8단계
  흡수부터 이 재확인 전까지의 커밋(develop 에서는 `ffc3c9e` 까지와 12단계의 재확인 전 커밋)에 남아 있다:
  `places/fixes.csv`(2)·`places/details.jsonl`(10), 산출물 `data/derived/places.json`(12)·
  `web/planner/place-details.json`(10)·`web/planner/places.json`(2)·`analytics/tour-places.csv`(7). 그 산출물은
  웹·analytics 가 복사하고 data API 가 주었다. 그래서 `NOTICE`('History', 한국어 요약 '이력')와 README 가 8단계
  판정표 72칸과 함께 이 12개를 적고 그 이전 커밋에 표기를 적용한다. 지금 추적 파일에는 없다(아래 시험)
- 범위 밖으로 남긴 것: rs186 의 한국어 이름(정본 `바람의언덕 호텔&리조트`, 운영사·관광공사는 `바람의언덕 리조트`, 거제시
  관광 누리집의 옛 기록은 정본과 같다), ctm6d0240cd 의 이름(2024-12-25 에 `울산시립어린이테마파크` 로 바뀌었다 — 울산시
  보도자료), rs99 의 `src` 주소(정본은 소노로 1, 운영사 안내 대부분은 종합휴양지로 200), rs548(`소노벨제주 신관`)은 rs30
  (`소노벨 제주`)과 같은 주소이고 운영사가 `신관` 을 쓰지 않는다(합칠지는 사람이 정한다)

| fixId | 장소 | 칸 | 지금 값 | 확인 | 근거(fixes.csv `evidence`) |
|---|---|---|---|---|---|
| 1598 | rs432 | `en` | Hound Hotel Mokpo Peace Plaza | 공식 영어 이름 없음 — 운영사 공식 한국어 이름을 옮김 | 운영사 누리집, 목포시 숙박업소 안내 |
| 1599 | rs503 | `en` | Hotel Yaja Mokpo Peace Plaza | 공식 영어 이름 없음 — 호텔 공식 한국어 이름을 옮김 | 호텔 누리집 |
| 1601 | rs186 | `en` | Windy Hill Resort | 공식 영어 이름 없음 — 운영사 공식 한국어 이름 `바람의언덕 리조트` 를 옮김(바뀜) | 운영사 누리집, 관광공사 한국어 |
| 1602 | rs46 | `en` | High1 Resort Hill Condominium | 공식 시설 이름 Hill Condominium + 같은 페이지의 브랜드 High1 Resort | 운영사 영문 누리집 |
| 1603 | rs138 | `en` | High1 Resort Valley Condominium | 공식 시설 이름 Valley Condominium + 같은 페이지의 브랜드 High1 Resort | 운영사 영문 누리집 |
| 1604 | rs2 | `en` | Sono Calm Del Pino | 공식 값(대소문자만 다르다) | 운영사 영문 누리집 |
| 1606 | rs11 | `en` | Sono Felice Village Del Pino | 공식 영어 이름 없음 — 운영사 공식 한국어 이름을 옮김 | 운영사 누리집 |
| 1608 | rs215 | `en` | Take Hotel & Resort Inje Speedium | 공식 값(바뀜) | 운영사 영문 누리집 |
| 1609 | rs99 | `en` | Sono Belle Cheonan | 공식 값(대소문자만 다르다) | 운영사 누리집, 관광공사 영문 |
| 1615 | rs245 | `en` | Ananti Chord | 공식 값 | 관광공사 영문, 운영사 영문 |
| 1616 | rs548 | `en` | Sono Belle Jeju New Building | 신관의 공식 이름 없음 — 운영사 리조트 이름에 정본 이름의 `신관` 을 옮겨 붙임 | 운영사 누리집 |
| 1612 | ctm6d0240cd | `region` | 울산 | 공식 주소가 울산광역시 동구 | 운영사 울산시설공단 |
| 1613 | ctm6d0240cd | `signgu` | 31170 | 공식 주소의 동구 = 같은 동구 nax307 의 코드(법정동코드 표 원문은 받지 못했다) | 운영사 울산시설공단 |
| 1614 | nax321 | `region` | 남양주 | 공식 주소가 남양주시 조안면 | 남양주시 문화관광 |
| 1617 | nax704 | `pickCity` | 과천 | 공식 주소가 과천시 | 운영사 서울대공원 |
| 1618 | nax705 | `pickCity` | 과천 | 공식 주소가 과천시 | 운영사 서울랜드 |
| 1619 | ctmcf709ca2 | `pickCity` | 과천 | 공식 주소가 과천시 | 국립과천과학관 |
| 1620 | ctmdeefdf21 | `pickCity` | 과천 | 공식 주소가 과천시 | 국립현대미술관 |

| 상세 글 | 글 | 확인한 사실 | 근거 URL |
|---|---|---|---|
| ctm6d0240cd `desc` | 그대로 | 울산 동구, 대왕암공원 안(운영사 오시는 길 주소), 인공 놀이기구 대신 자연을 소재로 한 어린이 놀이 시설(운영사 시설 소개) | https://www.uic.or.kr/UimcPageLink.do?link=open_content%2Fthemepark%2Finfo%2Finfo01&bbsId=info01 · https://www.uic.or.kr/UimcPageLink.do?link=open_content/inuri/info/info04&bbsId=info04 |
| ctm8beb23f0 `desc` | 다시 씀 | 동남구 성남면의 천안시 공립 미술관(관광공사), 천안예술의전당미술관으로 공립미술관 등록 뒤 2019년 지금 이름(운영 재단 연혁). '예술의전당 안' 은 확인하지 못해 뺐다 | https://www.cfac.or.kr/intro/OperativeGoals.php · https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid=9a24ba2d-ffe6-4561-b943-51e3ad27c239 |
| ywx7 `desc` | 다시 씀 | 곤충 3,000여 점 전시, 2002년 개관(관광공사), 매표는 동강생태정보센터(박물관 누리집). '동강생태공원 안' 은 확인하지 못해 뺐다 | https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid=0b633010-4b4b-4519-9fde-af4d6d05246e · http://www.insectarium.co.kr/ |
| na4 `src` | 그대로 | 워터월드 주소 사북읍 하이원길 175(운영사 주요 건물 주소표), 워터월드 매표소(운영사 전체지도) | https://www.high1.com/waterworld/contents.do?key=1839 · https://www.high1.com/waterworld/contents.do?key=695 |
| ywx7 `src` | 다시 씀 | 영월읍 동강로 716(강원특별자치도 등록박물관 목록). '동강생태공원 안' 은 확인하지 못해 뺐다 | https://state.gwd.go.kr/portal/partinfo/culturePhysical/culture/museum |
| ywx9 `src` | 그대로 | 영월읍 동강로 716(등록박물관 목록), 동강생태공원 안(관광공사 공원 소개) | https://state.gwd.go.kr/portal/partinfo/culturePhysical/culture/museum · https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid=3934f063-71c0-4dfa-829e-ba0a349e9e9b |
| gjx20 `src` | 다시 씀 | 라궁은 경주의 한옥호텔(관광공사 여행기사). 도로명 주소와 '공원 안' 은 확인하지 못해 뺐다 | https://korean.visitkorea.or.kr/detail/rem_detail.do?cotid=9d562813-5d76-4635-9191-546ef9bbabf7 |
| jdx72 `src` | 다시 씀 | 제주시 한림읍 금악리(관광공사). 길 안내 근거는 공식 출처에 없어 뺐다 | https://korean.visitkorea.or.kr/detail/ms_detail.do?cotid=dace357c-7543-4dac-ad0d-c4603477242c |

- `tests/test_places_official_text.py` 가 본다: 18행의 `source`·`evidence`(공식 출처 URL, 근거로 쓰지 않는 곳 없음,
  옮긴 이름과 브랜드를 이은 이름은 그렇다고 적음)·`set` 이 도구 표와 지금 장소 값과 같음, 다시 확인한 영어 이름이 다른
  active 장소와 겹치지 않음, 상세 글 8개가 places.json 과 같고 다시 쓴 5개는 도구 표의 글이며 근거 URL 이 이 표에 있음,
  바꾼 글 12개(영어 이름 2 · 상세 글 10)가 어느 추적 파일에도 없음(시험은 글 대신 SHA-256 만 담는다), `NOTICE`
  (영어·한국어)·README 가 그 12개의 이력을 적음(`ffc3c9e` 가 든 클론이면 그 커밋에서 12개가 모두 그 이력이 적은 자리
  — `places/fixes.csv`·`places/details.jsonl`·`data/derived/` — 에만 있음도 본다. CI 의 얕은 체크아웃에는 그 커밋이 없어
  건너뛴다), 도구가 표 없이 Overture 글자 고침을 쓰지 않고 장소 값의 Overture 고침 글을 잡음, manifest 가 글자
  고침을 Overture 로 세지 않음.
  `YURAMIT_ANDROID_DIR` 을 주면 1a77e1f 에서 Overture 를 근거로 쓴 고침이 새로 넣은 글 중 지금 추적 파일에 남은 것이
  공식 출처로 확인한 글 15개(영어 이름 9 · 그대로 둔 상세 글 3개의 ko·en)뿐이고 장소 값으로는 그 자리에만 있는지도 본다

#### 장소가 아닌 위치 레코드 (12단계, `places/review/android-locations.csv`)

8단계가 미룬 Android 1a77e1f 고침 656건(좌표 판정표 `deferred` 467행 + 글자 판정표 `deferred-12` 189행)을
사용자 결정(2026-12-03)대로 판정해 `places/review/android-locations.csv` 에 한 행씩 적었다. 사람이 고치는 표라
도구가 쓰지 않는다. 8단계 판정표는 흡수 도구가 쓰는 표라 손으로 고치지 않는다 — 12단계는 도구를 고쳐(번역표 주소
36행의 `target`·`name`·`keys` 를 비운다, 아래) 위 재현으로 다시 만들었고, 그 밖의 행은 바뀌지 않았다.

| 판정 | 행 | 내용 |
|---|---|---|
| `cities-accepted` | 3 | 도시 중심 예산·신안·안산(좌표 판정표 127·467·1422행). Android 값을 `data/mapping/cities.json` 에 넣었다. `make places` 가 `web/planner/regions.core.json` 으로 투영하고 웹이 `pull-places` 로 받는다 |
| `web-12` | 652 | 관문·출발지(웹 `planner/regions.json` hubs·origins 와 그 사본 `course/hubs.json`)·전철역(`wide.json`)·관광안내소(`tic.json`, 번역표 `addresses.en.json`·`names.en.json`)·숙소 표본(`stays.json`)·배편(`ferry.json`). 웹이 소유하는 레코드라 `yuramit-web` 의 12단계 PR 이 웹 파일에 넣는다 |
| `history` | 1 | 글자 판정표 191행(`names.en.json` 키 하나). 웹 값이 이미 같아 10단계에서 Android 가 지웠다 |

- 열: `sheet`·`row`(8단계 판정표와 그 행 = 1a77e1f 의 고침 번호), `file`·`target`·`name`(8단계 판정표
  그대로)·`keys`(고치는 칸. 글자 행은 8단계 판정표 그대로. 번역표 `addresses.en.json` 36행은 두 표 모두
  `target`·`name`·`keys` 가 빈칸이다 — 아래), `wasLat`·`wasLng`·`setLat`·`setLng`(고치기 전·뒤 값),
  `distanceM`(좌표를 옮기는 고침의 이동 거리 m. 새로 넣는 좌표와 글자 고침은 빈칸), `overture`(좌표 고침이 Overture 장소 점 그대로면 `point`,
  대조만 했으면 `compared`, 쓰지 않았으면 빈칸), `decision`, `verdict`(사람이 확인하면 적는다. 빈칸 = 아직 안 봄)
- 값만 적고 Android 근거 글(why)은 옮기지 않는다(CLAUDE.md 1번). 값은 이 레포가 소유하는 도시 3행만
  적는다. 웹 몫 행의 값은 `yuramit-web` 의 12단계 PR 이 웹 파일에 넣고 웹 NOTICE 에 출처를 적는다 — 그래서 이 레포의
  Overture 범위에 새로 드는 것은 도시 3곳의 대조 좌표뿐이다(`NOTICE`)
- 번역표 `addresses.en.json` 36행(관광안내소의 새 주소에 영어 주소를 다는 고침)은 이 표와 8단계 글자 판정표
  `android-text-fixes.csv` 모두 `target`·`name`·`keys` 를 비우고 `sheet`·`row`(= 1a77e1f 의 고침 번호)로만 찾는다.
  그 키는 Android 고침이 새로 넣은 안내소 주소 글이고(36개 중 33개는 웹 공개 데이터와 이 레포의 다른 곳에 없다),
  36행 모두 그 번역표 고침이나 같은 주소를 `planner/tic.json` 에 넣은 고침이 Overture 를 근거로 썼다. 주소를
  Overture 에서 옮겼는지 대조만 했는지 기록하지 않아 일부는 Overture 주소 원문일 수 있다. 그래서 CLAUDE.md
  1번(Overture 주소 원문을 옮기지 않는다)대로 두 표에 적지 않는다. 흡수 도구가 그 칸을 비워 쓰고(`ADDRESS_KEY_TABLE`), 쓰기
  전에 판정표 식별 칸(`target`·`name`·`keys`·`note`)에 Overture 를 근거로 쓴 고침만이 새로 넣은 글이 있는지 보고
  (`overture_only_text`·`overture_text_cells`) 있으면 쓰지 않는다. 판정표의 다른 칸에는 그런 글이 없다. 8단계가
  장소 값(fixes.csv·details.jsonl)에 넣은 그런 글은 공식 출처로 다시 확인했다(위 '공식 출처 재확인'). 12단계 전에는
  8단계 판정표의 그 72칸에 그 글이 있었다(이 표는 처음부터 그 칸을 비웠다) — 그 글이 남은 이전 커밋에는
  `NOTICE` 를 적용한다(`NOTICE` 'History'. 같은 문단이 공식 출처 재확인으로 바꾼 글 12개의 이력도 적는다). 그 글은 웹이 받아 웹 NOTICE 에 출처를 적는다(사용자 결정 2026-12-03)
- 웹 몫 좌표 중 웹 값과 1km 넘게 다른 것은 248행이고, 그중 관광안내소가 50km 넘게 옮기는 것은 14행이다
  (`distanceM`). 사람 표본 확인 대상이다
- 8단계 판정표 메모의 `places/locations.csv` 는 만들지 않았다. 장소가 아닌 위치 레코드는 웹이 계속 소유한다
- `tests/test_places_locations.py` 가 본다: 미룬 행이 한 번씩(8단계 판정표와 같은 파일·대상·이름·키, 주소 키 행은
  두 표 모두 빈칸), 판정 수 3·652·1, 도시 3행의 `set` = `cities.json` = `regions.core.json`, 아래 도시 중심 표의
  기준·예외, 웹 몫 행에 값이 없음, NOTICE 의 도시 문구와 `/v1/attribution` 의 수
- `tests/test_places_address_text.py` 가 본다: 지운 주소 글의 칸이 두 표 모두 빈칸이고, 그 글이 어느 판정표에도,
  웹 공개 데이터에서 받은 같은 주소 3개의 장소 파일·산출물 말고는 어느 추적 파일에도 없음(시험은 글 대신 SHA-256
  만 담는다), 도구가 그 행을 커밋된 행과 같게 빈칸으로 쓰고 식별 칸 검사가 그런 글을 잡음, NOTICE·README 가 '좌표
  값만' 과 이력(이 72칸, 그리고 공식 출처 재확인으로 바꾼 글 12개가 develop `ffc3c9e` 까지의 정본·산출물에 있었음)을
  적음. `YURAMIT_ANDROID_DIR=<1a77e1f 가 든 yuramit-android 클론>` 을 주면 위 재현을 임시
  폴더에서 돌려 판정표가 바이트까지 같은지도 본다(CI 에는 Android 레포가 없어 건너뛴다)

**도시 중심(`cities.json` 의 `cities.<도시>.lat·lng`).** 기준은 그 도시 장소들의 평균점이다. 평균점이 바다이거나
다른 시군이면 시청·군청으로 둔다(사용자 결정 2026-12-03, `cities.json` `note`). 저장된 값이라 빌드가 다시 계산하지
않는다 — 장소가 늘거나 옮겨도 그대로이고, 기준에 맞게 바꿀 때는 `cities.json` 을 고치고 `make places` 를 돌린다.
Android 고침을 받은 네 도시는 아래와 같다. 평균점은 2026-12-03 의 active 장소(`pickCity`, 없으면 `region`)로 셌다.

| 도시 | 값 | 기준과의 관계 |
|---|---|---|
| 과천(8단계) | 장소 평균점(Android 글자 고침이 처음 넣은 좌표) | 기준대로 |
| 신안(12단계) | 군청 쪽 34.833376, 126.351364 | 기준대로: 장소 17곳의 평균점(34.8412, 125.9891)이 섬 사이 바다다 |
| 안산(12단계) | 시청 쪽 37.321898, 126.832283 | 기준대로: 장소 19곳의 평균점(37.2775, 126.6916)이 시화호 쪽이고, 가장 가까운 장소 셋에 시흥·화성 장소가 든다 |
| 예산(12단계) | 군청 쪽 36.680811, 126.844681 | **예외**: 장소 22곳의 평균점(36.6694, 126.7330)은 예산군 안 육지다(가장 가까운 장소 셋이 모두 예산 장소, 12단계 전 값 36.6678, 126.7331 에서 약 180m). 기준대로면 평균점을 두지만, 사용자가 Android 고침의 군청 쪽 값(평균점에서 약 10km)을 받기로 따로 정했다(2026-12-03). 기준을 다시 적용해도 예산은 평균점으로 되돌리지 않는다. 바꾸려면 사용자 결정이 다시 있어야 한다 |

도시 좌표는 웹 권역 지도의 도시 핀·지도 맞춤·도시 숙소 거리에 쓰인다. data API 는 도시 좌표를 주지 않으므로
`/v1/attribution` 의 수(manifest `externalSources.overture`)는 장소 고침만 센다.

### places.py — (legacy) PoC HTML에서 장소 꺼내기

`make legacy-extract`. 정본을 만들지 않는다. PoC HTML 을 다시 읽어 볼 때만 쓰고 결과는
`data/cache/poc-places.json`(커밋 안 함)에 쓴다. 시작값 도구(`seed`)가 처음 좌표를 PoC
f44eb97 과 대조할 때 `extract()` 를 부른다.

앱은 장소 3,109곳을 정적 HTML 한 파일 안에 JS 객체 리터럴로 들고
있다. JSON이 아니라서 파서를 쓸 수 없고, 앱을 실행하지 않고 읽어야 하므로
정규식으로 파싱한다.

깨지기 쉬운 방식이라, 추출 결과가 PoC 기준 `MIN_EXPECTED`(3,000) 미만이면 **실패시킨다.**
앱 포맷이 바뀌었을 때 조용히 일부만 빠지는 것이 가장 위험하기 때문이다.

블록 탐색은 반드시 `const DATA` 뒤에서만 한다. `seoul:` `jeju:` 같은 키가
`ORIGINS`·`REGION_HUB` 같은 다른 상수에도 있어서, 앞에서 걸리면 엉뚱한 블록을
읽는다.

### courses.py — 영상 IP 코스와 순서 (`make courses`)

코스 5개(72곳)의 순서는 코스 원천 `places/courses.jsonl` 에 있다. 한 줄이 코스 장소 하나다:
`courseId`·`title`·`file` 과 코스 파일 값(`seq`·`block`·`coursePlaceId`·`nameKo`·`nameEn`·`catApp`·
`lat`·`lng`·`stayMin`·`hours`·`youtubeId`·`videoTitle`·`sceneKo`). `courses.py` 가 이 값을 장소 정본
active 행에 id 로 잇고(합친 id 는 별칭으로) `regions`·`count`·`stayMinSum`·`placeId`·`region`·`catFinal`·
`catFinalKo` 를 붙여 `courses.json` 을 쓴다.

- 예전에는 PoC 앱(`Tour-Navigator-App`)의 코스별 `.dc.html` 5개를 `APP_REPO` 에서 읽었다. 그 폴더가
  없으면 빈 코스(`{"count":0,"courses":[]}`)로 `courses.json` 을 덮어쓰고 멈췄다. 2026-12-03 에 커밋된
  `courses.json` 에서 위 값만 그대로 옮겨 원천으로 두었고, 파이프라인은 더 PoC 레포를 읽지 않는다
  (`make legacy-extract` 만 예외)
- 같은 원천과 같은 정본이면 `courses.json` 이 바이트까지 같다. `tests/test_courses.py` 가 커밋된 파일과
  대조한다. 장소를 합치거나 코스 원천을 고쳤으면 `make courses` 를 돌리고 함께 커밋한다
- 원천이 없거나 비었으면 `courses.json` 을 건드리지 않고 멈춘다. 코스마다 장소가 3곳 미만이어도 멈춘다
- CSV 가 아니라 JSONL 인 까닭: 빈 문자열과 null 이 섞여 있다(`youtubeId` `""` 1곳, `videoTitle`·`sceneKo`
  null 23곳). 장소 정본 빌드의 입력(`place_build.INPUTS`·`lists/`·`allow/`)이 아니라 `inputsSha` 와 소비자
  `DATA_VERSION` 에 영향이 없다

### popularity.py — 인기관광지 순위(배지용)

데이터랩 '인기관광지_전체.csv' 의 순위를 장소 정본(active·merged)에 붙여 `popularity.json` 을
만든다. `make all` 에서 places 보다 먼저 돌고, places 가 이 결과를 `popRank` 로 붙인다
(합친 id 의 순위는 남긴 장소에 최솟값으로).

**원본이 없으면 아무 파일도 쓰지 않고 종료 코드 1로 멈춘다.** 원본은 커밋하지
않아서 새로 클론한 곳에는 늘 없다. 예전에는 이때 빈 순위로 `popularity.json` 을
덮어썼고, 뒤이어 도는 places 가 `popRank` 173곳을 지웠다. 원본은 있는데 맞는
장소가 하나도 없을 때도 같은 이유로 멈춘다. 그래서 원본이 없는 곳에서는
`make all` 이 여기서 멈춘다 — 정상이다.

**원본이 일부 지역만 있어도 멈춘다.** 쓰기 전에 커밋된 `popularity.json` 과 지역별로
순위 붙은 장소 수를 비교해, 줄어드는 지역이 하나라도 있으면 쓰지 않고 그 지역을
'전 → 후' 로 알려 준다. 경주 원본만 받아 두고 돌리면 173곳이 28곳으로 줄고 나머지
5개 지역 배지가 사라지기 때문이다. 같은 지역 안에서 장소가 바뀌기만 하고 수가
같으면 막지 않는다. 새로 받은 순위에서 정말 빠진 곳이 있어 줄이는 것이 맞으면
`python -m pipeline.popularity --allow-shrink` 로 쓴 뒤 나머지 단계를 돌린다.

### datalab.py — 지역×테마 강도(TFI)

두 종류의 데이터랩 탭을 쓴다.

| 탭 | 뽑는 것 | 테마 |
|---|---|---|
| 관광소비_내국인 | 업종대분류 비율(%) | 미식·쇼핑 |
| 인기관광지_전체 | 분류 구성비 | 역사·문화유산·자연·힐링 |

정규화는 로그 입지계수(LQ) 방식이다. 받은 지역들의 평균을 기준으로 각 지역이
얼마나 그 테마에 치우쳐 있는지를 재고, 0~1로 편다.

**지역이 2곳 미만이면 계산하지 않고 `null` 을 넣는다.** 비교 기준이 없는데
숫자를 만들면 거짓이 된다.

### verify.py — 앱과 데이터랩이 맞물리는지

지표 3개를 찍는다.

1. **앱 대상 매칭률** — 데이터랩 인기관광지 중 앱에도 있는 비율
2. **순위상관** — 앱 추천 순서 ↔ 데이터랩 인기 순위 (스피어만)
3. **TOP5 포함** — 데이터랩 상위 5곳 중 앱 추천 상위 5곳에 든 수

모수를 3단으로 나눈다. 데이터랩 '인기관광지'는 통신·카드 기반 **방문지**라
공항·호텔·백화점이 섞여 있어서, 전체를 분모로 쓰면 앱이 애초에 다루지 않는
대상까지 "놓친 것"으로 잡힌다.

```
데이터랩 TOP100
├─ 숙박·교통     제외 (NOT_TOURISM)
├─ 쇼핑시설      제외 (OUT_OF_SCOPE) — 앱에 쇼핑 카테고리가 없다
└─ 앱 대상       ← 이게 분모
```

전통시장은 앱이 `food` 로 다루므로 제외하지 않는다.

순위상관은 **양쪽에 다 있는 장소로만** 잰다. 한때 미매칭 장소에 더미 순위를
채워 넣었는데, 그 더미가 상관계수를 지배해서 실제와 반대 부호가 나왔다.
표본이 `MIN_PAIRS`(5) 미만이면 수치를 내지 않고 "측정 불가"로 찍는다.

## 새 지역 추가하기

1. 데이터랩에서 CSV를 받아 `data/datalab_raw/<다운로드폴더>/` 에 통째로 둔다.
   폴더명(`20260925200050_제주특별자치도_...`)에서 지역을 읽으므로 이름을 바꾸지 않는다
2. 지역명이 앱 표기와 다르면 `data/mapping/regions.csv` 에 한 줄 추가한다
3. `make all`
4. `verify` 의 매칭률이 떨어졌으면 이름 표기 차이일 가능성이 높다.
   `common.py` 의 `REGION_PREFIX`·`NAME_TAIL` 을 본다

지역을 추가하면 **기존 지역의 TFI 값도 바뀐다.** 평균이 기준이기 때문이며,
정상 동작이다 (`docs/contract.md`).

## 테스트

```bash
python -m unittest            # tests/ 전체. 표준 라이브러리만 쓴다
```

PR 을 열면 `.github/workflows/ci.yml` 이 같은 테스트, `place_build --check`(커밋된 산출물이
입력과 같은지), API 기동 검증(`tests/smoke_api.py`, `cd.yml` 도 같은 스크립트)을 돌린다.
장소 정본 불변식마다 테스트가 있다(`tests/test_places_*.py`). API 테스트는 fastapi 가 없으면
건너뛴다. 테스트는 레포의 `data/` 를 고치지 않는다 —
파이프라인을 실제로 돌려 보는 테스트는 임시 폴더에 옮겨서 돌린다.

## 새 스크립트를 추가할 때

- 경로·정규화는 `common.py` 에서 가져온다. 새로 만들지 않는다
- 산출물은 `data/derived/` 에 쓰고 `docs/contract.md` 에 스키마를 적는다
- 원본이 없으면 산출물을 비운 채 쓰지 말고, 쓰기 전에 0이 아닌 종료 코드로 멈춘다.
  커밋된 산출물이 원본을 대신하기 때문이다(`popularity.py` 참고)
- 외부 API를 부르면 응답을 `data/cache/` 에 캐싱해서 중간에 끊겨도
  이어받게 한다. 캐시는 커밋하지 않는다
- 키가 없으면 그 단계만 건너뛰고 나머지는 돌게 한다
