# SPDX-FileCopyrightText: 2026 dytc880915-commits
# SPDX-License-Identifier: GPL-3.0-only

"""Column order of the historical exports. Field presence is distinct from a blank."""
FCC = (
    "FCC ID",
    "FCC ID URL",
    "Application Form ID",
    "Application Form Date",
    "제조사 이름",
    "제조사 담당자 이름",
    "제조사 담당자 연락처",
    "제조사 담당자 이메일주소",
    "제조사 홈페이지",
    "제조사 국가",
    "제조사 인증코드",
    "인증 형식",
    "시험기관 이름",
    "시험기관 담당자 이름",
    "시험기관 담당자 연락처",
    "시험기관 담당자 이메일주소",
    "시험기관 홈페이지",
    "시험기관 국가URL",
    "인증기관 이름",
    "Application",
    "Equipment Class",
    "제조사 우편번호",
    "제조사 주",
    "제조사 도시",
    "제조사 주소",
    "이력",
    "현재",
    "시험기관 국가",
    "홈피도메인",
    "도메인국가",
    "국가번호 국가",
    "최종 시험기관 국가",
    "제조사최종주소",
    "제조사최종도시",
    "제조사최종주",
    "시험기관 이름매핑",
)
KC = (
    "상호",
    "기자재명칭",
    "모델명",
    "제조국가",
    "인증/등록 연월일",
    "인증/등록 상태",
    "인증/등록 번호",
    "제조자",
    "파생모델명",
)
COLUMNS = {"FCC": FCC, "KC": KC}
# Contacts are deliberately not carried into this edition.
OMIT = frozenset(FCC[5:8] + FCC[13:16])
