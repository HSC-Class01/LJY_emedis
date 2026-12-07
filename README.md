# 한국 응급의료 현황 대시보드

응급의료통계포털(NEDIS)의 연도별 집계 자료와 국립중앙의료원 응급의료 OpenAPI의 기관 정보를 한 저장소에서 관리하고 시각화합니다.

## 분석 범위

- **응급실 이용**: 연도·지역별 내원 환자 수, 연령·성별·내원경로·진료결과 등
- **중증응급질환**: 중증응급질환 지표와 지역별 현황
- **시설·인력·장비**: 응급의료기관 수, 기관 유형, 인력·장비 지표
- **지역 비교**: 시도별 규모와 인구 대비 지표(분모 인구 자료가 있을 때)

## 데이터 출처와 수집 방법

1. **응급의료통계포털** — [e-medis.nemc.or.kr](https://e-medis.nemc.or.kr/)
   - 통계 검색의 NEDIS 통계, 응급의료 조사통계, 시설·인력·장비 및 간행물의 공개 통계표를 내려받습니다.
   - 내려받은 CSV 파일을 `data/raw/nedis/`에 추가합니다. Excel 파일은 CSV(UTF-8)로 저장해 사용합니다.
   - 내려받은 파일을 자동으로 변환하는 로봇 접근용 통계 API는 확인되지 않아, 공개 표를 내려받아 저장소에 넣는 절차로 구성했습니다.
   - 개인정보 단위 자료를 저장하지 말고 공개된 집계값만 사용합니다.
2. **공공데이터포털 / 국립중앙의료원** — [전국 응급의료기관 정보 조회 서비스](https://www.data.go.kr/data/15000563/openapi.do)
   - 현재 collector는 기관 목록과 응급실 실시간 가용병상 조회를 요청합니다.
   - OpenAPI 키가 설정되면 GitHub Actions가 매일 스냅샷을 수집합니다.
   - 실시간 값은 기관 제공·갱신 시점에 따라 달라질 수 있어 수집 시각과 원자료를 함께 보존합니다.

## 통계 파일 표준 형식

CSV 헤더를 아래와 같이 맞추면 자동으로 대시보드용 데이터로 합칩니다.

```csv
year,category,indicator,region,value,unit,source
2024,응급실 이용,응급실 내원환자수,전국,123456,건,NEDIS
```

- `category`: 응급실 이용 / 중증응급질환 / 시설 / 인력 / 장비
- `region`: 전국 또는 시도명
- 한 통계표에 지표가 여럿이면 지표별 행으로 저장합니다.
- 동일 지표·연도·지역 자료를 교체할 때 이전 파일을 중복 보관하지 마세요.
- 가져오기용 헤더 예시는 [data/raw/nedis/template.csv](data/raw/nedis/template.csv)입니다.

## 자동 수집과 게시 설정

저장소는 공개 상태이며 GitHub 연결의 쓰기 권한도 확인되어 별도 저장소 권한 부여는 필요하지 않습니다. 최초 게시 설정과 API Secret은 저장소 관리자 계정에서 등록해야 합니다.

1. [공공데이터포털 응급의료기관 API](https://www.data.go.kr/data/15000563/openapi.do)에서 활용 신청 후 일반 인증키(Decoding)를 발급합니다.
2. 저장소에서 **Settings → Secrets and variables → Actions → New repository secret**을 선택하고 이름을 `DATA_GO_KR_SERVICE_KEY`, 값에 발급받은 키를 입력합니다. 키를 코드, README, 이슈에 적지 마세요.
3. **Settings → Pages → Build and deployment → Source**에서 **GitHub Actions**를 선택해 Pages를 한 번 활성화합니다. 현재 Actions 토큰은 Pages 사이트를 처음 생성할 권한이 없어 관리자 설정이 필요합니다.
4. **Actions → Update emergency medical dashboard → Run workflow**를 실행합니다. 이후 매일 17:00 KST 자동 수집·배포하며, NEDIS CSV 추가 때도 갱신합니다.

수집 결과는 `data/processed/dashboard.json` 및 `data/raw/api/`에 저장됩니다. 배포 후 대시보드 URL은 [https://hsc-class01.github.io/LJY_emedis/](https://hsc-class01.github.io/LJY_emedis/)입니다.

## 한계와 해석 유의점

- NEDIS 집계 통계는 포털의 공개 다운로드 파일을 기반으로 합니다. 공개 통계표의 기준연도·분류가 다르면 한 시계열로 무리하게 연결하지 않습니다.
- 현재 자동 API 수집 범위는 기관 목록과 실시간 가용병상입니다. 중증응급질환, 연도별 이용 통계, 시설·인력·장비의 집계 시계열은 해당 공개 표를 CSV로 추가해야 화면에 표시됩니다.
- 실시간 가용병상·수용정보는 확정된 수용 가능 여부나 의료 조언이 아닙니다. 실제 방문·이송 전에는 기관 또는 119에 확인해야 합니다.
- 지역별 총량은 인구 규모의 영향을 받습니다. 지역 간 비교에는 인구당 비율 등 분모가 확인된 지표를 우선 사용합니다.
- 이 저장소의 수집 스크립트는 공개 집계·기관정보만 처리하며 환자 식별정보를 수집하지 않습니다.
