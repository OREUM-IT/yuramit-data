# 파이프라인 산출물(JSON)을 이미지에 함께 굽는다. DB도 볼륨도 필요 없고,
# 배포가 곧 데이터 교체가 된다. 데이터랩은 월 단위 갱신이라 이 주기로 충분하다.
FROM python:3.12-slim

WORKDIR /app

COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

COPY api/ ./api/
COPY data/derived/ ./data/derived/
COPY recommend/data/derived/ ./recommend/data/derived/
# 장소 좌표에 섞인 Overture Maps 좌표의 출처 표기와 라이선스 전문. /v1/attribution 이 기동 때 읽어 그대로 준다
# (CDLA-Permissive-2.0 2.1항: 데이터를 공유할 때 라이선스 전문을 함께 제공한다). .dockerignore 에서 빼지 않는다
COPY NOTICE ./NOTICE
COPY LICENSES/ ./LICENSES/

EXPOSE 8000
USER nobody

ENV TZ=Asia/Seoul
# 워커 1개면 충분하다. 요청당 계산이 5차원 내적이고 데이터는 메모리에 올라가 있다.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
