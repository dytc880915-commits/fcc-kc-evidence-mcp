# FCC/KC 인증 근거 조회 도구

[v1.0.0 다운로드](https://github.com/dytc880915-commits/fcc-kc-evidence-mcp/releases/tag/v1.0.0) · [검증 결과와 한계](CHANGELOG.md) · [보안 및 데이터 취급](SECURITY.md)

같은 FCC ID에 신청서가 두 개 있으면 공식 승인도 두 건일까요? 이 예제에서는 **인증번호 1개, 신청서 2개, 공식 승인 건수 미확인**으로 구분합니다. 미국 FCC와 한국 KC의 자료를 독립된 로컬 SQLite 파일로 만들고, 조회 시점에 검색하거나 집계할 수 있습니다.

## 1. 합성 데이터로 시작하기

소스 압축 파일을 풀고 그 폴더에서 Python 3.11 또는 3.12로 실행합니다. 첫 줄만 실행해도 임시 DB를 만들어 변경 전후를 비교할 수 있습니다. 나머지는 로컬에 두 버전을 보관하는 방법과 성능 예제입니다. 인터넷이나 별도 패키지가 필요 없습니다.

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

설치형은 소스 폴더에서 `python -m pip install ".[mcp,imports]"`를 사용합니다. 설치하면 `fcc-kc`와 `fcc-kc-mcp`를 다른 폴더에서도 실행할 수 있습니다. 기본 저장 위치는 현재 작업 폴더의 `runtime/extension-data`입니다. 다른 위치를 선택했다면 두 명령에 같은 `--root` 경로를 지정하세요. 공유 PC나 외부망에 노출하면 안 됩니다.

예제 질문과 기대 결과:

| 질문 | 확인 기준 |
| --- | --- |
| 현재 자료는 무슨 버전이고 잠정 날짜가 있나요? | v2, KC 2026-11-24 표시 |
| 2TEST-A는 공식 승인 두 건인가요? | 현재 ID 1개, 신청서 2개, 공식 승인 건수 미확인 |
| 11월 예시전자 KC 자료를 한 건씩 보여주세요. | 2건, 첫 페이지 이후 같은 조건으로 다음 커서 사용 |

## 3. 주의사항

- [입력 규칙과 복구 절차](PIPELINE.md): FCC 36열, KC 9열 형식을 인식합니다. FCC 신청자와 시험기관 담당자 이름·전화·이메일 6개 열은 저장하지 않습니다. 모든 개인정보가 제거된다는 뜻은 아닙니다.
- FCC 공식 링크의 신청 키를 구분합니다. 누락된 열은 이전 값을 유지하며, 명시적으로 비운 열은 빈값으로 변경합니다. 원본에 없는 행을 삭제하지 않습니다.
- 기존 파일을 보존하고 새 DB 사본에서 변경된 키만 계산합니다. 전체 DB 복사·해시·무결성 검사 비용은 남습니다.
- KC 공식 엑셀 182행을 가져왔습니다. FCC 실시간 검색은 HTTP 403으로 거절되어 보존한 검색 결과와 신청서 338건으로 검증했습니다. 접속 실패는 0건이 아닙니다. 공개본에는 합성 예제만 담았고, 실시간 수집이나 공식 전수 일치를 보장하지 않습니다.
- [운영 사례](IMPACT.md)는 별도 서비스의 실적이고 공개 버전의 이용자 수나 성능 수치가 아닙니다.
- [GPL-3.0-only](LICENSE). 실데이터, 비공개 서비스, 영업 분석 및 보고서 기능은 포함하지 않습니다.
