# 사내 승인 에이전트로 작업하기

[English](../../en/common/process/internal_agent_guide.md) · **한국어**

승인 에이전트는 로컬 Neo4j·Qdrant에서 찾은 근거를 읽고 답변·기획·보고서를 작성합니다.
이 안내는 **VS Code 등에서 연 현재 Claude Code·Codex 대화가 저장소를 읽고 필요한 명령과 작업팩 지시를 수행하는 방법**을 기본으로 합니다.
설치·구축·검색은 에이전트가 명령 도구로 실행하고, 판단·작성·검토는 현재 대화에서 수행합니다.
스크립트가 구조화된 판단을 요구하면 준비된 입력을 읽고 응답 파일을 작성해 같은 검증 경로로 이어갑니다.
작업 전체나 단계별 판단을 별도 프로세스에 자동 위임할 때만 승인 CLI를 선택합니다.
CLI(Command Line Interface)는 명령줄에서 프로그램을 실행하는 방식입니다.
이 문서의 승인 CLI는 회사에서 허용한 에이전트 프로그램을 뜻합니다.
검색에 사용하는 임베딩은 등록된 로컬 모델이 담당하며 기본은 고정 `BAAI/bge-m3`입니다.
업무에 맞는 모델 비교와 전환은 [임베딩 안내](internal_embedding_guide.md)를 따르세요.

| 지금 확인할 내용 | 읽을 곳 |
|---|---|
| 목적과 데이터 범위부터 정하기 | [에이전트 시작 안내](internal_agent_workflow.md) |
| 에이전트 지침·스킬이 있는 위치 | 아래 준비 절 |
| 현재 대화에서 작업하고 결과를 확인 | 아래 실행 경로 절 |
| 선택한 자동 위임의 회사 계정 연결 | 아래 승인 CLI 연결 절 |
| 질문·기획·보고서의 입력과 최종 결과 확인 | [사용자 매뉴얼 4~8절](internal_user_manual.md#4-첫-질문-파일과-작업팩-만들기) |

## 준비

먼저 사용할 에이전트의 회사 계정·인증·도구 권한을 준비합니다. 작업에 필요한 도구는
파일 읽기, 명령 실행, 원문 검색입니다. 지침에 적힌 도구 이름은 해당 에이전트에서 실제로
제공하는 도구에 대응시킵니다.

에이전트의 도구 사용 승인과 Ubuntu의 관리자·Docker 접근 권한은 서로 다릅니다.
OS 준비·그룹 반영·daemon 기동은 [설치 안내 2.2절](internal_install_guide.md#22-docker를-연결한다)의
사용자·에이전트 역할과 Desktop/Engine 분기를 따릅니다.

각 명령·도구 호출에는 [에이전트 시작 안내의 자원 확인 절](internal_agent_workflow.md#resource-safe-execution)을
먼저 적용합니다. DB·로컬 모델 실행과 적재는 현재 서비스와 호스트·컨테이너의 메모리 사용량을
확인하고 작은 배치부터 진행합니다.

배포본에는 공통 실행 지침과 두 스킬이 다음 위치에 있습니다.
스킬은 반복 작업의 절차와 확인 기준을 담은 문서입니다.

| 에이전트 | 시작 지침 | 프로젝트 스킬 |
|---|---|---|
| Claude Code | `CLAUDE.md` | `.claude/skills/spectra-answer/`·`.claude/skills/flywheel-cycle/` |
| Codex | `AGENTS.md` | `.agents/skills/spectra-answer/`·`.agents/skills/flywheel-cycle/` |

OpenCode 등 다른 에이전트에서도 공통 `AGENTS.md`와 기능별 스킬을 읽고 파일·명령·검색 도구로
작업할 수 있습니다. 실제 스킬 로드와 도구 권한, 작업 중단 후 재개를 해당 환경에서 확인합니다.
선택형 자동 위임의 내장 CLI 실행기는 Claude Code와 Codex를 지원하며, 다른 CLI는 아래
사용자 정의 runner로 연결합니다.

자신의 에이전트에 해당하는 경로를 사용합니다. 공통 규칙은 `AGENTS.md`에 있고,
Claude Code는 `CLAUDE.md`의 `@AGENTS.md`로 가져오며 Codex는 직접 읽습니다.
스킬은 양쪽 경로에 같은 파일 내용으로 생성해 배포 파일 목록인 manifest에 기록합니다.
원본 준비 저장소의 스킬 원본은 `.claude/skills/`입니다. 선별본에서 공통 스킬을 수정할 때는
양쪽 경로를 함께 맞춥니다. 경로별 읽기 방식은
[Codex 지침](https://learn.chatgpt.com/docs/agent-configuration/agents-md)·
[Codex 스킬](https://learn.chatgpt.com/docs/build-skills)·
[Claude Code 지침](https://code.claude.com/docs/en/memory)·
[Claude Code 스킬](https://code.claude.com/docs/en/skills)을 따릅니다.

자격증명은 해당 PC의 승인된 로컬 설정에 보관합니다. 프롬프트·질문·검색 기록에는
근거와 실행 식별자를 남깁니다.

## 현재 대화에서 수행하거나 승인 CLI로 실행하기

작업팩은 입력·수행 지시·참조 문서를 모은 폴더입니다. 사용자 매뉴얼에서 작업팩을 준비한 뒤
먼저 현재 Claude Code·Codex 대화에 생성된 `task.md`를 읽고 수행하도록 요청합니다.
별도 실행이 필요한 경우 두 번째 경로를 선택합니다.

| 실행 경로 | 수행 방법 |
|---|---|
| 현재 Claude Code·Codex 대화 | 생성된 `task.md`와 연결된 기능 규칙을 읽고 현재 대화의 파일·명령·검색 도구로 수행 |
| 별도 승인 CLI | 기존 `task.md`를 runner에 전달하거나 새 작업을 `prepare_agent_task.py --run`으로 준비하며 수행 |

두 경로 모두 같은 기능 규칙에 따라 근거를 찾고 결과를 검증합니다.
실제 전달 명령과 새 작업·기존 작업팩의 실행 구분은
[사용자 매뉴얼 5절](internal_user_manual.md#5-승인-에이전트에서-실행)을 따릅니다.

준비한 작업팩의 상태는 다음 명령으로 조회합니다. `TASK_PACK`에는 `task.json`이 있는
실제 폴더 경로를 지정합니다. 조회는 파일을 변경하거나 에이전트를 호출하지 않습니다.

```bash
TASK_PACK='작업팩의 실제 폴더 경로'
"$PY" -B scripts/common/bootstrap/prepare_agent_task.py --status "$TASK_PACK"
```

`preparation: prepared`는 입력과 지시문을 준비했다는 뜻입니다. `--run`으로 실행한 경우
`execution`에 CLI의 실행 중·반환·실패·중단 상태와 종료 코드가 별도로 기록됩니다.
현재 대화에서 직접 수행하거나 기존 지시문을 CLI에 전달한 실행은 이 상태가 자동 갱신되지
않으므로 해당 실행 기록을 함께 확인하세요. `inputs_unchanged`는 복사한 입력과 참조 규칙의
SHA 대조 결과입니다. 최종 결과의 수용 여부는 기능별 산출물 검사와 독립 내용 검토로 판단합니다.

현재 대화의 판단 결과도 도구가 읽는 JSON 형식으로 전달할 수 있습니다.
JSON은 정해진 항목으로 입력과 응답을 표현하는 형식이며, 별도 모델 연결을 뜻하지 않습니다.

```mermaid
flowchart TD
  A["현재 대화의 에이전트"] --> B["로컬 수집·검색·판단 입력 준비"]
  B --> C{"판단·작성 방식"}
  C -->|기본| D["현재 대화에서 읽고<br/>결과 파일 작성"]
  C -->|선택한 자동 위임| E["별도 승인 CLI"]
  D --> F["입력·응답 검증과 렌더링"]
  E --> F
  F --> G["감사·독립 검토·최종 결과 확인"]
```

*현재 대화가 작업을 주도하며, 두 판단 경로 모두 같은 기능별 검증을 거칩니다.*

| 판단이 필요한 작업 | 현재 대화에서 이어가는 방법 |
|---|---|
| 답변·기능 기획 | 작업팩과 스킬에 따라 검색·작성·감사를 수행합니다. |
| 보고서 | 생성기가 준비한 `request.json`·`prompt.txt`를 읽고 `response.json`을 작성한 뒤 같은 명령을 재실행합니다. [매뉴얼 8절](internal_user_manual.md#8-보고서-시작)을 따릅니다. |
| 답변 유지보수·조건 진단 | 단계별 `task.json`의 응답 양식으로 결과를 작성하고 `--resume --response`로 수용·검증합니다. [매뉴얼 6.1절](internal_user_manual.md#evidence-workflows)을 따릅니다. |
| 전체 TR의 영향·관계 검토 | 아래의 작성 결과와 독립 검토 결과를 각각 제출합니다. |

<a id="tr-evidence-packet"></a>

전체 TR의 근거가 준비되면 `prepare_tr_mappings.py`에 선택한 `--wg`와 `--mode pack`을 지정합니다.
현재 대화에서 `author-task.md`에 따라 `claims.json`을 작성한 뒤, 같은 WG의 `--mode build`로
작성 결과를 검증하고 해시가 고정된 `review-task.md`를 갱신합니다. 별도 runner를 선택하지 않았다면
`독립 검토 결과 대기`에서 멈춥니다. 작성 맥락을 공유하지 않는 별도 세션에서 독립 검토해 같은
근거팩 폴더에 `review.json`을 저장한 뒤 같은 범위로 구축을 재개합니다. 원문 인용·전수 범위·
WorkItem 키·작성/검토 해시와 행별 수용을 모두 검사합니다. 작성·검토의 자동 호출을 선택할 때
승인 JSON 연결을 사용합니다.
대기 중인 판단은 해당 결과 파일을 작성해 재개합니다. 입력·코드·원문을 바꾸면 새 검토를 시작하고,
수용한 응답은 보존합니다. 추가 데이터나 WG 변경은 에이전트 시작 안내를 따릅니다.

## 승인 CLI 연결

이 절은 **별도 자동 위임을 선택한 경우**에 적용합니다. [설치 안내 4.3절](internal_install_guide.md#43-승인-cli를-준비한다)에 따라 CLI를
설치하고 회사 계정으로 인증합니다. 아래 명령은 설치·사용 안내에서 **현재 실행용 코드 폴더와
설치 가상환경의 절대 경로 `$PY`를 준비한 뒤** 실행합니다.
소량 검증 결과 폴더로 이동한 경우에도 같은 절대 `$PY`를 유지합니다.

```bash
SPECTRA_AGENT_RUNNER_CONFIG="$PWD/scripts/common/bootstrap/config/approved_agent_claude_json.json" \
  "$PY" -B scripts/common/bootstrap/doctor.py --agent-only --probe-agent
```

**결과 확인:** `--probe-agent`는 실제 CLI의 준비 응답을 확인하며, 업무 도구 권한은 해당 작업에서 점검합니다.
출력의 연결 결과와 종료 코드를 확인하고, 실패하면 [연결 복구 안내](internal_install_guide.md#agent-connection-recovery)를 따릅니다.
이 안내의 실행 예제는 회사에서 인증한
Claude Code CLI와 아래 Claude 설정을 사용합니다.

| 설정 | 사용 위치 |
|---|---|
| `approved_agent_claude_json.json` | TR 자동 작성·검토의 `SPECTRA_AGENT_RUNNER_CONFIG`, 보고서의 명시적 `SPECTRA_REPORT_AGENT_MODE=cli`, 유지보수·조건 진단의 `--runner-config`에 사용하는 JSON 응답 연결 |
| `approved_agent_claude_task.json` | 작업팩의 `--runner-config`: 답변·기획·보고서 작업 전체를 별도 CLI에 맡기는 실행 |

위 표에서 호출 목적에 맞는 설정을 고릅니다. `prepare_agent_task.py --run`은 새 작업팩을
만들면서 실행하며, 내장 runner에는 **task 설정**을 사용합니다. JSON 설정이나 중복된
모드를 지정하면 작업팩을 만들기 전에 오류로 멈춥니다. CLI가 실패해 작업팩만 남았다면,
매뉴얼에 따라 기존 `task.md`를 전달해 실행을 이어갑니다.

업무 구축에서 전체 TR 판정을 Codex에 자동으로 맡기려면 `--agent codex`를 사용합니다.
JSON 응답을 받는 도구에는
`approved_agent_codex_json.json`을, 작업 전체를 위임하는 작업팩의 `--runner-config`에는
`approved_agent_codex_task.json`을 지정합니다. 현재 대화에서는 `AGENTS.md`와 `.agents/skills/`를
따릅니다. Codex 연결 도구(adapter)는 회사 CLI·프로젝트 설정과 작업 루트를 사용하고 최종 응답을
`--output-last-message`로 받습니다. 비대화식 실행은
[Codex 문서](https://learn.chatgpt.com/docs/non-interactive-mode)를 따릅니다.

## 조직별 CLI 설정

MCP는 에이전트가 외부 도구에 연결하는 방식이며, hooks는 특정 동작 전후에 실행되는
자동 절차입니다. 제공된 Claude 연결 도구는 비대화식 실행에서 MCP 서버 목록을 비우고 hooks를 끄며,
task 모드에 필요한 파일·명령·웹 도구와 독립 검토용 Agent 도구를 요청합니다.
현재 Claude Code 대화에서 CLI를 호출할 때는 자식 프로세스의 세션 식별 환경을 분리합니다.
조직의 필수 MCP·hooks·도구 정책이 있다면 이를 유지하는 승인 CLI 설정을
사용하고 연결과 기능을 확인합니다.

표준입력으로 지시를 받는 회사 CLI는 다음 형식의 로컬 runner 설정을 사용할 수 있습니다.
실행 파일·인자는 사내 승인 CLI 문서를 따르고 인증은 해당 CLI의 계정 설정으로 준비합니다.

```json
{"argv": ["approved-agent-cli", "APPROVED_STDIN_ARGUMENT"]}
```

작업팩의 `--runner-config`에 이 파일을 지정합니다. 실행 도구(runner)는 `argv`에 적힌
프로그램과 인자를 shell 해석 없이 실행합니다. 저장소 루트에서 `task.md`를 표준입력으로
전달하며 CLI 종료 코드를 그대로 반환합니다.

생성기 내부의 JSON 호출에 연결할 때는 해당 생성기가 요구하는 응답 형식과 항목도
함께 충족해야 합니다.

## 판본 유지보수·조건 진단의 단계 검토

[사용자 매뉴얼 §6.1](internal_user_manual.md#evidence-workflows)의 공통 실행기는 유지보수나
조건 진단의 다음 판단 입력을 준비합니다. 현재 대화가 이를 읽고 작성한 응답을 단계별로 검증하며,
검증된 결과로 다음 단계와 후보 생성을 이어갑니다. 별도 자동 위임은 최초 실행에 `--runner-config`로
위 표의 **JSON 설정**을 지정합니다. task 설정은 작업 전체를 위임할 때 사용합니다.
답변을 보지 않는 기준 작성이나 독립적인 새 작성은 해당 단계 입력만 받은 새 문맥의 에이전트에
맡깁니다. 새 문맥 준비와 대기 조건은 [매뉴얼 6.1절](internal_user_manual.md#evidence-workflows)을 따릅니다.

원문 패킷은 이번 판단에 사용할 원문 본문과 문서·판본·위치 등의 식별정보를 묶은 입력입니다.
실행 전에는 패킷에 담을 문서·판본·위치와 질문 범위를 정합니다. 조건 진단은 추가로 제공할
원문의 Unicode 문자 수 상한도 입력으로 받습니다. CLI 자동 위임에는 호출 상한(`--max-calls`)과
호출별 시간 제한(`--timeout`)을 지정할 수 있습니다. 판단에 사용하는 질문·원문·답변 문맥은
조직이 승인한 모델·계정과 전송 범위 안에서 다룹니다.

각 단계의 입력·응답·실행 식별자·해시는 workflow 폴더의 `calls/`와 `receipt.json`에
보존됩니다. 입력 검증은 `--validate-only`로 먼저 수행할 수 있습니다. 같은 개정의 응답 대기는
같은 폴더에서 `--resume --response`로 이어가며, 입력·원문·코드를 바꾼 새 개정은 새 폴더와
새 케이스를 사용합니다. 검증한 단계 수와 별도 CLI의 실제 호출 수를 구분해 기록합니다.

검토가 끝난 후보는 원래 답변·기획의 감사와 독립 검토를 거쳐 `--evidence-workflow`로 최종 해시 기록 단계에
연결합니다. 최종 해시 기록은 검토한 실행 기록과 최종 본문을 해시로 연결하는 절차입니다.
입력 JSON과 호출 기록에는 조회한 원문과 업무 결과가 들어가므로 개인 보호 백업에
보관하고, 소스 변경을 공유할 때는 기존 [Git 선별 검사](internal_components.md)를 적용합니다.

## 사용 후 확인

현재 대화에서 첫 기능을 수행하고 실제 검색·산출물·검사와 독립 검토를 확인합니다.
자동 위임을 선택했다면 별도 CLI의 연결 결과도 함께 확인합니다. 기능별 매뉴얼의 완료 조건과
[배포 점검 안내](internal_deployment_readiness.md)를 대조해 다음 작업으로 이어갑니다.
