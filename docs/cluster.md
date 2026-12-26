# 세 대의 PC에서 실측하기

한 사설 Tailscale 네트워크에 팀장, 개발, 검증 PC가 있어야 한다. 예시 명칭 `lead-box`, `dev-box`, `review-box`는 각 PC의 실제 Tailscale 기기명으로 바꾼다. 저장소에는 실제 장비명이나 주소를 넣지 않는다. 각 PC에 동일한 Git 커밋을 체크아웃한다.

## 1. 로컬 모델

각 PC에 [Ollama](https://docs.ollama.com/windows)를 준비한다. 아래는 PowerShell 예시다. PC별 별도 셸로 실행한다. 기존 서비스가 쓰는 포트는 바꾸지 않는다.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11481'
$env:OLLAMA_NUM_PARALLEL = '1'
$env:OLLAMA_CONTEXT_LENGTH = '4096'
$env:OLLAMA_NO_CLOUD = '1'
ollama serve
```

다른 셸에서도 `$env:OLLAMA_HOST = '127.0.0.1:11481'`을 설정하고 해당 역할의 모델만 받는다.

| PC | 명령 |
| --- | --- |
| 팀장 | `ollama pull qwen3.5:9b` |
| 개발 | `ollama pull qwen2.5-coder:7b` |
| 검증 | `ollama pull qwen3.5:4b` |

버전은 `ollama list`, GPU 적재는 첫 호출 이후 `ollama ps`로 확인한다. 포트를 다르게 정하면 같은 PC의 하네스 프로세스에도 `HARNESS_OLLAMA_PORT`를 전달한다. 서버는 로컬 전용으로 둔다. 개발과 팀장 PC는 저장소 루트에서 `uv sync --frozen --no-dev`를 실행한다. 검증 PC는 Python 표준 라이브러리만 필요하다.

## 2. 팀장 PC

```powershell
uv run --frozen --no-dev python -m harness hub --coder dev-box --reviewer review-box
```

다른 셸에서 아래 명령을 실행한다. 이미 사용 중인 포트와 충돌하지 않는지 `tailscale serve status`로 먼저 확인한다.

```powershell
tailscale serve --tcp=18911 --proxy-protocol=1 tcp://127.0.0.1:18912
```

[Serve TCP 전달](https://tailscale.com/docs/reference/tailscale-cli/serve)로 팀장 PC의 루프백 소켓에 연결한다. 실행한 터미널을 유지한다. 기존 설정을 초기화하거나 Funnel을 켤 필요가 없다. 조직의 Tailscale 접근 제어에서는 두 워커의 팀장 포트 접근만 허용하는 편이 좋다.

팀장은 시작 시 `tailscale status --json`에서 지정한 기기 두 대의 주소를 찾는다. Tailscale이 앞에 붙인 PROXY v1 원격 주소로 역할을 지정한다. 평문 TCP를 인터넷이나 LAN에 노출하지 않는다. 로컬 프로세스와 Tailscale 서비스가 신뢰 경계다. 신뢰하지 않는 사용자가 함께 쓰는 PC에는 추가 인증이 필요하다.

## 3. 검증과 개발 PC

검증 PC에서 실행한다.

```powershell
python -m harness reviewer --hub lead-box
```

개발 PC에서 실행한다.

```powershell
uv run --frozen --no-dev python -m harness web --hub lead-box
```

[브라우저](http://127.0.0.1:8911)에서 **연결 3/3**을 확인한다. **새 평가 → 모델 실측**에서 한 과제를 먼저 실행한 뒤 열 과제를 실행한다. 로그는 개발 PC에만 저장한다. `--labels 팀장별칭 개발별칭 검증별칭`을 붙이면 로컬 화면에만 별칭을 표시할 수 있다.

## 4. 동작과 복구

- 두 워커가 팀장에게 먼저 연결한다. 워커 쪽에는 별도 인바운드 포트가 필요 없다. 팀장과 개발 PC 당 한 평가만 실행한다.
- 연결되지 않으면 세 PC의 로그인과 기기명, 해당 PC의 `/api/tags`와 모델 태그, 팀장 측 전달 포트와 PROXY 버전을 확인한다.
- 연결이 끊기면 워커가 다시 연결한다. 실행이 중단된 경우 완료한 과제의 기록을 확인한 뒤 새 실행을 시작한다. 미완료 과제는 통과율에 넣지 않는다.
- 응답이 느리면 `ollama ps`로 CPU 분산 여부를 확인한다. 모델 다운로드 크기, 실제 GPU 점유량, 전체 응답 시간은 서로 다른 수치다.
- 워커와 팀장 프로그램은 네트워크 주소를 사용해 임의 HTTP 요청을 전달하지 않는다. 사전에 등록된 과제와 역할별 작업만 허용한다.
