# FCC/KC 인증 근거 조회 도구

같은 FCC ID에 신청서가 두 개 있으면 공식 승인도 두 건일까요? 이 예제에서는 **인증번호 1개, 신청서 2개, 공식 승인 건수 미확인**으로 구분합니다. 미국 FCC와 한국 KC의 자료를 독립된 로컬 SQLite 파일로 만들고, 조회 시점에 검색하거나 집계할 수 있습니다.

## 1. 합성 데이터로 시작하기

저장소 루트에서 Python 3.12로 실행합니다. 예제에는 네트워크 접근이나 별도 패키지가 필요 없습니다.

```sh
python demo.py
python -m cert_pipeline build v1 --fcc examples/fcc.csv --kc examples/kc.csv --non-final KC:2026-11-24
python -m cert_pipeline build v2 --base v1 --fcc examples/fcc-correction.csv
python -m cert_pipeline summary FCC 2026-11-01 2026-11-30 --by month lab
python benchmark.py
```

두 번째 갱신 후 시험기관은 Demo Lab West에서 Demo Lab South로 바뀌고 KC 2건과 FCC의 두 신청서는 유지됩니다. 같은 버전 이름을 다시 쓰지 마세요. 다음 갱신은 새 이름과 현재 버전인 `--base v2`를 지정합니다. 통계는 질문할 때 계산하며 큰 대시보드를 생성하지 않습니다.

## 2. MCP 연동

새 가상환경에서 아래 명령을 실행하면 가상 데이터로 연결을 시험하고 앞에서 만든 파일을 읽는 로컬 서버를 시작할 수 있습니다.

```sh
python -m pip install -r tests/requirements.txt
python -m unittest discover -s tests -v
python -m extension_server.launch --port 19741
```

로컬 Streamable HTTP 지원 클라이언트에서 `http://127.0.0.1:19741/mcp`에 연결합니다. 버전 확인, 인증번호 조회, 기간 검색만 가능하며 집계와 갱신은 별도 명령입니다. 외부 접속용 서버나 기존 ChatGPT 플러그인 전체가 아닙니다. 갱신 후 로컬 서버를 다시 시작해야 새 버전을 읽습니다.

## 3. 주의사항

- [입력 규칙과 복구 절차](PIPELINE.md): FCC 36열, KC 9열 형식을 인식합니다. FCC 신청자와 시험기관 담당자 이름·전화·이메일 6개 열은 저장하지 않습니다. 모든 개인정보가 제거된다는 뜻은 아닙니다.
- FCC 공식 링크의 신청 키를 구분합니다. 누락된 열은 이전 값을 유지하며, 명시적으로 비운 열은 빈값으로 변경합니다. 원본에 없는 행을 삭제하지 않습니다.
- 기존 파일을 보존하고 새 DB 사본에서 변경된 키만 계산합니다. 전체 DB 복사·해시·무결성 검사 비용은 남습니다.
- 공식 사이트 수집은 선택 기능입니다. 이번 검증은 모의 응답과 가상 엑셀로 수행했으며 실제 사이트 수집 성공이나 공식 전수 일치가 보장되지 않습니다.
- [운영 사례](IMPACT.md)는 별도 서비스의 실적이고 공개 버전의 이용자 수나 성능 수치가 아닙니다.
- [GPL-3.0-only](LICENSE). 실데이터, 비공개 서비스, 영업 분석 및 보고서 기능은 포함하지 않습니다.
