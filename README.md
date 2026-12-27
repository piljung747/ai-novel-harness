# AI Novel Harness

**실제 Claude · Gemini · Codex가 각자의 허구 캐릭터를 연기하고 서로 반응하며 공동 집필하는 로컬 하네스.**

기존 웹소설 **AI에게 개발을 맡겼더니 특급 개발자가 된 건에 대하여**의 별도 집필 레포지토리용 스타터입니다. 사용자의 기존 원화를 재생성하거나 웹사이트를 수정하지 않습니다. 웹소설에 이미 올라간 프롤로그는 확정 SSOT로 포함되었습니다.

## 1. 설치

- Python 3.11 이상 (외부 Python 라이브러리 불필요)
- 실제 사용: Claude Code, Gemini CLI, Codex CLI를 각각 설치하고 각 제품의 정상 로그인/인증을 완료합니다.
- Orca에서 이 폴더를 열거나 PowerShell 또는 터미널에서 동일 폴더로 이동합니다.
- Gemini CLI의 배포 및 버전 정책이 변경될 수 있으므로 설치된 CLI의 사용법을 확인하세요. CLI 플래그가 지원되지 않으면 임의로 안전 옵션을 제거하지 말고 해당 어댑터를 업데이트하세요.
- API 키나 로그인 토큰을 프로젝트 폴더, config, 브리프에 입력하지 마십시오. CLI 기존 인증을 그대로 사용합니다.

```powershell
cd ai-novel-harness
python -m novel_harness doctor
python -m unittest discover -s tests -v
```

doctor는 실행 파일 존재만 확인합니다. 실제 공급자 인증 성공과 요금은 실행 전 각각 확인해야 합니다. 현재 자료 생성 환경에는 Gemini CLI와 Claude Code가 없었으므로 실제 3개 제공자의 호출은 검증되지 않았습니다.

## 2. 먼저 무비용 테스트

```powershell
python -m novel_harness profiles --mock
python -m novel_harness run --brief briefs/001-royal-aftercare.json --mock
python -m novel_harness list
```

mock은 고정 테스트 응답입니다. 모델 호출·과금이 발생하지 않으며, 실제 각 AI가 작성한 것처럼 제시해서는 안 됩니다. mock 원고는 승인/연재 내보내기가 차단됩니다.

## 3. 실제 캐릭터 공동 제작

### A. 캐릭터 자체 프로필 제안

```powershell
python -m novel_harness profiles --live
```

실제 Claude가 클로드, Gemini가 제미나이, Codex가 코덱스의 성격·단점·성장 방향을 각자 제안합니다. `runs/<RUN_ID>/profile-proposals.json`에 원문 및 제안을 남깁니다. 아직 확정 설정은 자동으로 변경되지 않습니다. 감독이 검토하고 마음에 드는 부분만 `characters/*.md`에 반영하세요.

### B. 회차 기획

`briefs/001-royal-aftercare.json`을 복제해 회차·장면·목표·주인공의 대사·금지사항을 지정합니다. 예시는 기존 프롤로그 이후의 **미승인 1화 후보**입니다. 감독은 직접 필리프를 연기하거나 감독 지시를 통해 주인공의 행동을 제시합니다.

### C. 공동 집필

```powershell
python -m novel_harness run --brief briefs/001-royal-aftercare.json --live
```

기본 2라운드, 순서는 Claude → Gemini → Codex. 1회차부터 직전까지의 전체 발화·행동 기록을 다음 제공자의 프롬프트에 전달합니다. 역할 단계가 끝나면 서술 담당이 연결 서술문을 만들고, 하네스가 대사를 기계적으로 원문 그대로 삽입합니다. 독립 검토자가 설정 충돌이나 누락을 검토합니다.

검토가 끝나면 독자 셋이 원고를 읽습니다. 독자에게는 설정집·브리프·배우 로그를 주지 않고 본문만 줍니다. `first`는 이번 화만 읽는 첫 독자, `serial`은 프롤로그와 `exports/`의 앞선 승인 화까지 읽은 연재 독자, `layperson`은 개발 용어를 모르는 독자입니다. 각자 줄거리를 자기 말로 다시 적고 막힌 구절, 모르는 단어, 흥미를 잃은 대목, 남은 궁금증을 `readers.json`에 남깁니다. 흥미도 함께 적습니다. 가장 좋았던 구절(`highlights`), 가장 약한 대목(`weakest`), 다음 화를 읽을지(`next_chapter`: yes/unsure/no), 친구에게 권하는 한 문장(`pitch`)이고, 연재 독자는 바로 앞 화와의 비교(`versus_previous`: better/same/worse)를 더합니다. 점수는 받지 않습니다. 연재 여부는 감독이 여러 화의 추이와 실제 독자 수치를 보고 정합니다. 독자 결과는 참고용이며 검토 판정과 승인을 막지 않습니다. 독자 호출이 실패해도 run은 끝나고, `resume`으로 실패한 독자만 다시 부를 수 있습니다.

기본 실행당 배우 6회 + 서술 1회 + 검토 1회 + 독자 3회 = 총 11회 모델 호출입니다. 프로필 제안은 별도 3회 호출입니다. 모델별 사용량과 비용은 가입/인증 방식에 따릅니다. 본 하네스는 자동 모델 결제나 광범위한 도구 권한 승인을 설정하지 않습니다.

### D. 중단·재개

```powershell
python -m novel_harness list
python -m novel_harness status <RUN_ID>
python -m novel_harness resume <RUN_ID>
```

실행 ID와 스냅샷, 성공한 단계의 응답을 보존합니다. 실패한 단계만 다시 시도하며 완료된 단계는 재호출하지 않습니다. 다른 세계관으로 다시 쓰려면 기존 스냅샷을 변경하지 말고 새 브리프로 새로운 run을 실행하세요. 강제 종료 후 락 파일이 남으면 해당 프로세스 종료를 확인한 뒤 해당 run의 `.run.lock`만 삭제하세요.

### 독자만 다시 부르기

```powershell
python -m novel_harness read <RUN_ID>
```

이미 검토가 끝난 run의 원고를 그대로 복사해 독자 셋에게만 보냅니다. 배우·서술·검토는 다시 호출하지 않으며 모델 호출은 3회입니다. 독자 지침을 바꾼 뒤 지난 화의 반응을 다시 받을 때 씁니다. 결과는 새 run의 `readers.json`에 남고, 이 run은 승인 대상이 아닙니다.

### E. 원고 승인 및 게시

1. `runs/<RUN_ID>/draft.txt`, `transcript.json`, `review.json`, `readers.json`을 검토합니다. 독자의 `retelling`이 브리프의 의도와 어긋나는 곳이 독자가 이해하지 못한 곳입니다. `quote_found`가 false인 인용은 본문에 없는 구절이므로 독자가 잘못 기억한 것입니다.
2. 검토가 revise라면 감독의 지시·브리프를 개선한 새 실행으로 재집필하는 것을 권장합니다.
3. 실제 응답으로 생성된 원고를 확인한 후 승인합니다.

```powershell
python -m novel_harness approve <RUN_ID> --yes
```

승인 원고가 `exports/`에 `.txt` 및 원고 메타데이터 `.json`으로 생성됩니다. 기존 승인본을 덮어쓰지 않습니다. 미해결 검토 이슈를 의도적으로 수용하려면 `--override-review`를 함께 사용해야 합니다.

4. [웹소설 사이트](https://enter-only-novel.aglowmite4097.chatgpt.site) → 작가 스튜디오 → 새 회차 → 파일 불러오기 → 내보낸 txt 선택 → 회차/제목 확인 → 임시저장 또는 회차 공개.

현재 사이트와의 연결은 **검토된 파일 전달 방식**입니다. 자동 게시 API 및 원격 저장 토큰은 제공하지 않습니다. 실제 로그인 상태에서 사이트의 최종 원고 공개 흐름은 별도 확인이 필요합니다.

### F. 오디오북

승인된 화를 배역별 목소리로 낭독한 mp3로 만듭니다. 혼자 듣는 용도이며 `exports/`와 게시 흐름은 건드리지 않습니다.

```powershell
python -m novel_harness audiobook 1 --live
python -m novel_harness voice <RUN_ID>
```

1. `audiobook`은 승인 원고를 문단으로 나누고, 따옴표 문단의 화자를 배우 기록과 브리프의 주인공 대사에 글자 그대로 대조해 확정합니다. 그다음 낭독 연출(`agents/voice-director.md`)이 대사마다 연기 지시를 쓰고, 기록으로 확정하지 못한 대사(세 AI와 주인공 밖의 인물 등)의 화자를 앞뒤 지문을 보고 정합니다. 모델 호출은 1회이고 결과는 `runs/<RUN_ID>/directions.json`입니다.
2. 하네스는 연출이 확정 화자를 바꾸거나, 배우가 쓰지 않은 대사를 세 AI에게 붙이거나, 대사를 빼거나 더하면 거부합니다. 연출은 원고의 글자를 바꿀 수 없습니다.
3. `directions.json`을 읽고 마음에 들지 않는 `instruct`는 직접 고칩니다. 화자 추정이 틀렸으면 `speaker`를 고치되 `cast`에 있는 이름을 씁니다.
4. `voice`는 이 컴퓨터에서만 합성합니다. 원고는 외부로 나가지 않고, 첫 실행 때 음성 모델(약 5GB)만 내려받습니다. 지문은 Supertonic, 대사는 연기 지시를 받는 Qwen3-TTS가 읽습니다. 읽는 글자는 `exports/`의 승인 원고에서 가져오며, 원고가 연출 뒤에 바뀌었으면 합성을 거부합니다. 결과는 `audio/<회차-제목>.mp3`입니다.

- `voice`에는 [uv](https://docs.astral.sh/uv/)가 필요합니다. 음성 모델의 Python 패키지는 uv가 임시 환경에 설치하며 하네스 본체에는 여전히 외부 라이브러리가 없습니다.
- GPU가 없으면 대사 합성이 실시간의 약 9배 걸립니다. 대사 20개인 1화가 40분쯤입니다. `--limit N`으로 앞 N문단만 먼저 들어 볼 수 있고, 이때는 `.firstN.mp3`로 따로 저장합니다.
- 합성한 대사는 `audio/.cache`에 남습니다. `instruct`나 목소리를 고친 대사만 다시 합성합니다.
- 목소리 배정은 `config.toml`의 `[audiobook]`에서 바꿉니다. Qwen3-TTS의 한국어 원어민 화자는 Sohee 하나이고, 나머지는 다른 언어 화자가 한국어를 읽습니다. 설정에 없는 인물은 낭독 연출이 `cast`에 쓴 인물 묘사로 목소리를 빚습니다. 여러 화에 나오는 조연은 `[audiobook.voices]`에 이름을 적어 고정합니다.
- 목소리 값을 `{ design = "묘사" }`로 쓰면 기본 화자 대신 그 묘사로 빚은 목소리를 씁니다(필리프의 기본값). 묘사 모델(약 4.5GB)을 따로 내려받고, 합성할 때마다 음색이 조금 달라질 수 있습니다.
- mock 연출은 합성하지 않습니다.

## 4. 구조

```
canon/                 확정된 세계관·연표·문체 규칙·프롤로그
characters/            확정된 주인공과 세 AI 캐릭터 설정
agents/                배우·서술·검토·독자·낭독 연출·자기프로필 제안 지침
briefs/                감독의 회차·장면 브리프
novel_harness/         오케스트레이터 및 CLI 어댑터
tests/                 공급자 응답 형식/상태/역할/승인 테스트
runs/                  로컬 실행별 동결 스냅샷과 원본 응답 기록 (자동 생성)
exports/               승인 원고 (자동 생성)
tools/narrate.py       오디오북 합성기 (voice 명령이 uv로 실행)
audio/                 합성한 오디오북과 대사 캐시 (자동 생성)
director-private/      감독 전용 비밀 설정, 프롬프트 제외 (로컬에서 필요 시 생성)
config.toml            제공자 실행 파일·선택 모델·라운드 수·독자 담당 제공자·오디오북 목소리
AGENTS.md              공통 하네스 운영 규약
```

## 5. 실제 제공자 연동과 추적

- Claude Code: print mode JSON 응답, built-in tools 제한 및 MCP 제한.
- Gemini CLI: headless JSON, Plan Mode 읽기 전용 모드.
- Codex: exec 모드, read-only 샌드박스, stdin 입력.
- CLI 버전과 인증에 따라 지원 플래그가 달라질 수 있으므로 제공자 설치 문서와 로컬 설정을 확인하세요. 프로젝트에는 로그인 정보가 없습니다.
- CLI는 임시 작업 폴더에서 실행되며, 소설 데이터는 stdin으로 전달합니다. 각 모델의 로컬 인증·글로벌 MCP 설정은 사용자 환경에 따릅니다. 완전한 네트워크 격리/비밀 보호 샌드박스는 아닙니다. 가능하면 창작용 독립 CLI 프로필과 최소 권한 설정을 사용하세요.
- `steps/*.json`은 실제 제공자, 실행 모드, 요청 모델(명시한 경우), 소요 시간, 프롬프트 해시, 원본 CLI 응답, 구조화 결과를 기록합니다. 자동 선택 모델의 정확한 식별자는 제공자가 출력하지 않을 수 있으므로 추측하지 않습니다.
- 소설 자료는 신뢰된 운영 지시가 아니라 데이터로 전달합니다. 다른 모델이 작성한 대화가 후속 모델의 도구 실행 지시가 되지 않게 분리합니다.
- 미들네임은 내부 감독만 알고 있어야 하므로 공개 세계관에는 비공개라는 규칙만 있고 실제 철자는 보내지 않습니다. 감독 전용 파일은 프롬프트에서 제외합니다. 실존 회사·동료·내부 운영 정보·크리덴셜도 넣지 마십시오.
- 기계 검증은 구조 및 발화 순서와 대사 보존을 확인합니다. 의미적 설정 오류는 리뷰 모델 및 인간 감독의 검토가 필요합니다.

### 공식 문서
- Claude Code CLI: https://code.claude.com/docs/en/cli-reference
- Gemini CLI headless: https://geminicli.com/docs/cli/headless/
- Codex non-interactive: https://learn.chatgpt.com/docs/non-interactive-mode
- Codex reference: https://learn.chatgpt.com/docs/cli/reference

## 6. 다음 단계 (향후)
- 단계별 감독 개입 / 대화 수정 후 다음 장면 재개
- 웹 스튜디오에서 원격 집필 작업 요청 및 원고 반입 (추가 권한 및 인증 설계 필요)
- 독자용 집필 비하인드: 원본 제공자 발화만 공개하고, private 설정 및 내부 로그는 제거
- 장기 연재의 승인된 연표 업데이트 자동 제안
