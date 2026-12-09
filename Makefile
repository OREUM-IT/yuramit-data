# 파이프라인 진입점. `make all` 하나로 전체가 돈다.
#
# .env 가 있으면 읽어서 TOURAPI_KEY(와 legacy-extract 가 쓰는 APP_REPO)를 넘긴다.
ifneq (,$(wildcard .env))
include .env
export
endif

PY ?= python3

.PHONY: all places place-check place-audit place-ledger place-seed place-add place-merge \
        place-fix place-android data-version legacy-extract popularity datalab staytime verify \
        tourapi clean

# tourapi 는 API 키와 호출 한도가 필요해서 all 에 넣지 않는다. 따로 돌린다.
# popularity 는 places 보다 먼저 돈다 — places 가 그 결과를 popRank 로 붙인다.
# popularity 는 장소 이름 매칭에 places.json(정본 빌드 산출물)을 읽으므로, 없으면 먼저 만든다.
# PoC HTML 추출(legacy-extract)은 all 에 없다. 장소는 places/ 정본에서 만든다.
all: popularity places courses datalab staytime verify

data/derived/places.json:
	$(PY) -m pipeline.place_build

places:   ## 장소 정본(places/) → places.json v2 · 웹 · analytics 투영 (한 명령)
	$(PY) -m pipeline.place_build

place-check: ## 커밋된 산출물이 places/ 입력과 같은지만 본다(CI 와 같다)
	$(PY) -m pipeline.place_build --check

place-audit: ## 불변식·병합 후보 점검. WEB=<웹 클론> REF=<커밋> 이면 웹 파일과 바이트 대조
	$(PY) -m pipeline.place_tools.audit $(if $(WEB),--web $(WEB) --ref $(or $(REF),HEAD)) \
	  $(if $(ANALYTICS),--analytics $(ANALYTICS))

# 웹 장소 표(scripts/data)는 시작값 커밋 868ae22 에 있다. 웹이 그 표를 지운 뒤(11단계)에는 HEAD 로 대조하면
# 합친 까닭이 비어 틀린 차이가 나므로 기본 REF 를 시작값 커밋으로 둔다. 868ae22 는 동결된 옛 웹 저장소
# yuramit-frontend 의 커밋이라 WEB 은 그 커밋이 든 클론이어야 한다(공개 yuramit-frontend, 또는 웹 이관 PR
# yuramit-web #31 이 머지 커밋 d6f5662 로 develop 에 들어간 뒤의 yuramit-web. 비공개). 없으면 도구가 웹을 읽기 전에 멈춘다
place-ledger: ## 웹 전체 이력으로 원장 대조. WEB=<868ae22 가 든 전체 이력 클론> [REF=<커밋>, 기본 시작값 868ae22]
	$(PY) -m pipeline.place_tools.ledger --web $(WEB) --ref $(or $(REF),868ae228dbd00810be0908ccbe50b2943b77fd96)

# 시작값 다시 뜨기는 places/ 를 웹 시작값으로 덮는다. FORCE=1 이 없으면 멈추고, 있어도 places/ 가 시작값 뒤에
# 고쳐졌으면(seed.json inputsSha ≠ 지금, 8단계 흡수 뒤 지금이 그렇다) seed.py 가 멈춘다
place-seed: ## (한 번 끝남) 시작값 다시 뜨기. WEB=<전체 이력 클론> REF=<sha> FORCE=1 [POC=<PoC 클론>]
	@test -n "$(FORCE)" || { echo "place-seed 는 places/ 를 덮어씁니다. 정말이면 FORCE=1 을 주세요(시작값 뒤 고침이 있으면 그래도 멈춘다)."; exit 1; }
	$(PY) -m pipeline.place_tools.seed --web $(WEB) --ref $(REF) $(if $(POC),--poc $(POC)) --force

place-add: ## 수기 장소 표 더하기. CSV=<표> (APPLY=1 이면 쓴다)
	$(PY) -m pipeline.place_tools.add $(CSV) $(if $(APPLY),--apply)

place-merge: ## 같은 장소 합치기. KEEP=<id> DROP=<id> REASON="…"
	$(PY) -m pipeline.place_tools.merge --keep $(KEEP) --drop $(DROP) --reason "$(REASON)"

place-fix: ## 고침 한 줄. ID= FIELD= SET='{json}' SOURCE= EVIDENCE= (STATUS=accepted 기본 pending)
	$(PY) -m pipeline.place_tools.fix --id $(ID) --field $(FIELD) --set '$(SET)' \
	  --source "$(SOURCE)" --evidence "$(EVIDENCE)" --status $(or $(STATUS),pending)

# 8단계 흡수는 2026-12-03 에 끝났다(fixes.csv 에 Android 고침이 있으면 도구가 멈춘다). 재현용으로만 둔다
place-android: ## (끝남, 재현용) Android 앱 고침 판정·흡수(8단계, 한 번). ANDROID=<클론> [REF=<커밋>] [DATE=YYYY-MM-DD] (APPLY=1 이면 쓴다)
	$(PY) -m pipeline.place_tools.android --android $(ANDROID) --ref $(or $(REF),HEAD) $(if $(DATE),--date $(DATE)) $(if $(APPLY),--apply)

data-version: ## 소비자 DATA_VERSION.json 출력. CONSUMER=web|analytics TAG=places-vYYYY.MM.DD
	$(PY) -m pipeline.place_tools.data_version --consumer $(CONSUMER) --tag $(TAG)

legacy-extract: ## (legacy) PoC HTML → data/cache/poc-places.json. 정본에는 쓰지 않는다
	$(PY) -m pipeline.places

popularity: data/derived/places.json ## 데이터랩 인기관광지 순위 → 장소 배지 (정렬 키 아님)
	$(PY) -m pipeline.popularity

courses:  ## 코스 원천(places/courses.jsonl) → 순서가 있는 장소 목록(PoC 레포 없이 돈다)
	$(PY) -m pipeline.courses

datalab:  ## 데이터랩 CSV → 지역×테마 강도(TFI)
	$(PY) -m pipeline.datalab

staytime: ## 데이터랩 체류시간으로 일정 길이 검증
	$(PY) -m pipeline.staytime

verify:   ## 데이터랩 ↔ 앱 매칭 검증
	$(PY) -m pipeline.verify

tourapi:  ## TourAPI 공식 분류로 장소 재분류 (TOURAPI_KEY 필요)
	$(PY) -m pipeline.tourapi

clean:    ## 다시 만들 수 있는 산출물만 지운다
	# categories.json 과 data/cache/ 는 지우지 않는다. TourAPI 호출 1,500여 회가
	# 들어간 결과라 일일 한도 때문에 당일 재생성이 안 될 수 있다.
	# 장소 정본 산출물(places.json · place-aliases.json · manifest · web/* · analytics/*)도
	# 지우지 않는다. 한 벌로 맞물려 있어 하나만 지우면 서로 어긋나고, popularity 가
	# places.json 을 읽는다. 다시 만들려면 `make places`(입력이 같으면 같은 바이트)를 돌린다.
	rm -f data/derived/datalab.json data/derived/staytime.json
	rm -rf __pycache__ pipeline/__pycache__

clean-cache: ## TourAPI 캐시까지 지운다 (재조회에 호출 한도가 든다)
	rm -rf data/cache/*

serve:    ## API 서버를 로컬에서 띄운다 (개발용)
	$(PY) -m uvicorn api.main:app --reload --port 8000
