# 검증 기록

- Python 3.12.16 환경에서 소스 컴파일 성공.
- unittest 13개 통과 (독자 입력 분리, 독자 참고용 처리, 독자 응답 형식, 응답 형식, 제공자 역할, 순차 대화 공유, 중단 재개, 캐릭터 프로필 확정 분리, 비밀 설정 제외, 실행 스냅샷 검증, 서술 순서, 리뷰 형식, mock 공개 차단).
- CLI `profiles --mock`: 3단계 완료, profiles_ready.
- CLI `run --mock`: 11단계 완료, review_ready.
- CLI `approve`에 mock 실행 ID 제공: 예상대로 승인 거부.
- doctor: Codex 실행 파일 확인, Claude Code와 Gemini CLI 미설치. 실제 제공자 공동 호출 및 인증, Windows/Orca 환경은 미검증.
- 실제 출판은 현재 사이트의 작가 스튜디오에서 승인한 TXT를 수동으로 가져오는 방식. 자동 게시 및 실시간 원격 연동 미구현.
