# Harness Lab

**로컬 LLM 세 대가 함께 쓴 코드에서, 한 번의 수정 기회가 통과율을 얼마나 높일까?**

LangGraph가 계획, 구현, 테스트 설계, 리뷰, 재평가를 조율한다. 첫 답과 수정 답은 같은 테스트로 채점한다. 브라우저에서 단계별 소요 시간과 두 답의 차이를 확인하고, 결과를 CSV·JSONL·ZIP으로 내려받을 수 있다.

**과제 통과율이 50%에서 60%로 올랐다.** 같은 조건으로 3회 실행한 결과, 매번 5개 과제에 수정을 요청해 1개를 추가로 통과했다. 검증 모델이 첫 답안에 승인 의견을 내고도 고정 테스트에서 실패한 과제는 4개였다.

[실측 보고서 PDF](harness/web/evidence/evaluation.pdf) · [평가 방법과 실패 분석](docs/evaluation.md) · [실행 기록 JSON](harness/web/evidence/report.json) · [지표 CSV](harness/web/evidence/metrics.csv) · [추적 로그 JSONL](harness/web/evidence/traces.jsonl) · [코드와 결과 ZIP](harness/web/evidence/bundle.zip)

| 첫 실측에서 비교한 항목 | 최초 답안 | 한 번의 수정 기회 포함 |
| --- | ---: | ---: |
| 모든 고정 테스트를 통과한 과제 | 5 / 10 | 6 / 10 |
| 통과한 고정 테스트 | 37 / 61 | 45 / 61 |
| 과제당 시간 중앙값 | 3.473초 | 4.052초 |
| 요약 제외 입력·출력 토큰 | 11,840 | 14,215 |

![세 역할, 수정 전후 지표, 중앙값 과제에서 겹쳐 실행된 코드 작성과 테스트 설계](docs/dashboard.png)

## 먼저 실행해 보기

Python 3.11~3.13과 [uv](https://docs.astral.sh/uv/)가 필요하다.

```sh
git clone https://github.com/yuann2ai/harness-lab.git
cd harness-lab
uv sync --frozen
uv run --frozen python -m harness web
```

1. [공개 실측 보고서](http://127.0.0.1:8911/?view=report)를 연다. **중앙 지연 시간**에서 코드 비교와 테스트를 살펴보고, **결과 해설**에서 수정 후에도 실패한 과제를 연다. GPU와 API 키 없이 볼 수 있다.
2. **새 평가 → 예시 실행 → 평가 시작**으로 흐름을 재현한다. 예시는 미리 작성한 응답을 사용하며 실측과 별도로 표시된다.
3. [세 대의 PC를 연결](docs/cluster.md)하면 **새 평가 → 모델 실측**이 활성화된다. 연결이 끊기면 완료한 과제까지 보존하고 중단 원인을 표시한다.

## 세 에이전트의 역할

| 역할 | 모델 (Ollama) | 하는 일 |
| --- | --- | --- |
| 팀장 | [Qwen3.5 9B](https://ollama.com/library/qwen3.5:9b) | 계획, LangGraph 실행, 최종 요약 |
| 개발 | [Qwen2.5-Coder 7B](https://ollama.com/library/qwen2.5-coder:7b) | 코드 작성, 실패 시 한 번 수정, 로컬 UI |
| 검증 | [Qwen3.5 4B](https://ollama.com/library/qwen3.5:4b) | 독립적인 경계 사례 설계, 첫 답 코드 리뷰 |

```mermaid
flowchart LR
  A[계획] --> B[코드 작성]
  A --> C[테스트 설계]
  B --> D[리뷰]
  C --> D
  D --> E{고정 테스트}
  E -->|통과| H[결과 기록]
  E -->|실패| F[코드 수정 1회]
  F --> G[동일 테스트로 재평가]
  G --> H
  H --> I[전체 요약]
```

각 PC는 자신의 모델 한 개를 로컬 Ollama에서 실행한다. 모델 간에 VRAM을 합치지 않는다. [클러스터 구성과 실행 절차](docs/cluster.md)를 참고한다.

## 측정 방법

- **고정 세트**는 GPU 선택, 중앙값, 중복 제거, 요청 수 제한, 연속 장애, P95, 과금, 재시도, 배치, 최대 부하의 10개 함수와 61개 사례로 구성한다.
- **A**는 최초 답이다. **B**는 A가 실패한 과제에만 첫 실패 사례를 전달해 한 번 수정한 결과다. 오류 종류에 따라 매개변수 이름, 입력값 또는 리뷰 의견을 덧붙인다. 이미 통과한 답은 그대로 둔다.
- 과제별 고정 테스트를 모두 맞히면 통과한다. 과제 통과율 변화는 B와 A의 퍼센트포인트 차이다. 모델이 제안한 사례와 리뷰는 참고 자료이며 점수에 영향을 주지 않는다.
- 첫 계획부터 해당 판정까지 경과 시간을 잰다. 두 작업이 병렬로 겹친 시간은 한 번만 계산한다. 토큰은 단계별 입력과 출력을 합산한다. 최종 요약 비용은 실행 전체에만 더한다.
- 추가 피드백을 허용한 효과를 확인하는 실험이다. 서로 다른 모델 또는 추론 엔진의 속도 순위를 측정하지 않는다. 공개된 작은 과제 세트라 실제 서비스의 일반화 성능을 대표하지 않는다.

검증 모델이 불완전한 JSON을 보내면 해당 검증 의견을 사용할 수 없다고 표시하고 사용한 토큰을 기록한다. 고정 테스트의 정답은 바뀌지 않는다. 모델에서 코드를 받지 못했거나 연결이 끊겼을 때 예시 답안으로 대체하지 않는다.

**연결** 메뉴에서 평가 직전 각 모델의 적재 상태, 첫 호출 로딩 시간과 생성 속도를 확인할 수 있다. 생성 속도는 출력 토큰 수를 생성 시간으로 나눈 값이다. 로딩과 입력 처리 시간을 제외한다. 모델·하드웨어·역할이 다르므로 이 수치로 추론 엔진 간 우열을 판단할 수 없다.

모델 3개가 미리 적재된 상태에서 전체 평가의 중앙값은 42.193초였다. [유휴 후 한 번 더 측정한 실행](docs/repeats/after-idle.json)에서는 다시 불러오는 시간을 포함해 54.744초가 걸렸다. 두 조건은 따로 집계했다.

## 코드 실행과 결과 보존

모델은 함수의 반환식 하나를 제안한다. [평가기](harness/interpreter.py)는 제한된 Python AST만 해석한다. 파일·네트워크·모듈 로딩을 위한 명령은 지원하지 않는다. Python 하위 프로세스의 고립 옵션과 시간 제한을 적용한다. 일반적인 비신뢰 코드의 실행 환경으로 사용하면 안 된다.

웹 서비스는 `127.0.0.1:8911`에서만 수신한다. 실행 기록은 `.runs/`에 저장한다. 모델 응답과 생성 코드를 포함하므로 외부 공유 전 내용을 확인해야 한다.

| 다운로드 | 내용 |
| --- | --- |
| `report.json` | 모델 식별자, 프롬프트 버전, 설정, 과제별 응답과 판정, 지표 |
| `metrics.csv` | 과제별 최초·최종 통과, 수정 여부, 시간, 토큰 |
| `traces.jsonl` | 실행 및 단계 ID, 부모 단계 ID, 시간, 토큰, 모델, 상태 |
| `bundle.zip` | 위 파일, 최초·수정 코드 텍스트, 고정·추가 사례 |

### 저장된 결과 재검증

아래 명령은 저장소에 포함된 첫 실행을 재채점하고, 다음으로 모델을 미리 적재한 세 번의 실측을 모두 대조한다. 마지막 명령은 유휴 후 실행을 별도로 검증한다. 같은 실행 ID가 반복되거나 모델 식별자, 적재 상태, 과제, 프롬프트 버전, 추론 설정이 달라지면 묶어서 비교하지 않는다.

```sh
uv run --frozen python -m harness.verify
uv run --frozen python -m harness.study
uv run --frozen python -m harness.verify docs/repeats/after-idle.json
```

개인 실행을 확인할 때는 `python -m harness.verify path/to/report.json`처럼 다운로드한 JSON의 경로를 지정한다. 여러 실행은 `python -m harness.study run-a.json run-b.json`으로 대조한다. 위와 같이 `uv run --frozen`을 앞에 붙여 실행할 수 있다.

모델을 호출하지 않고 현재 과제 명세에 따라 저장된 반환식을 다시 채점한다. 단계별 의존 관계, 시간과 토큰 합계, 수정 횟수, 통과율도 점검한다. 같은 디렉터리의 `metrics.csv`와 `traces.jsonl`이 있으면 JSON과 대조한다. 실행 환경 자체의 진위를 인증하는 기능은 아니다.

## 개발 검증

```sh
uv run --frozen pytest -q
uv run --frozen ruff check harness tests
uv run --frozen ruff format --check harness tests
```

구현에는 [LangGraph의 병렬 분기와 평가 루프](https://docs.langchain.com/oss/python/langgraph/workflows-agents), [Ollama 구조화 출력](https://docs.ollama.com/capabilities/structured-outputs)과 [모델 목록 API](https://docs.ollama.com/api/tags)를 사용한다.
