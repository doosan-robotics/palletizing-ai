<p align="center">
  <img src="result/readme-banner.png" alt="Palletizing AI Banner" width="100%">
</p>

# palletizing-ai

> NVIDIA Cosmos Reason2와 MuJoCo 물리 시뮬레이션 기반 AI 팔레타이징 최적화 시스템

**10가지 산업용 적재 패턴**을 물리 시뮬레이션(흔들림/기울임 테스트)으로 평가한 뒤, 3라운드 VLM 토너먼트를 통해 Cosmos Reason2가 점점 더 어려운 테스트를 설계하며 최적 패턴을 선택하고 그 이유를 설명합니다.

🇺🇸 [English](README.md)

---

## Doosan Robotics 소개

[두산로보틱스](https://www.doosanrobotics.com)는 **45개국 이상**에서 활동하는 글로벌 협동로봇 선도 기업입니다. **CES 2026 Best of Innovation (AI 부문)** 수상, NVIDIA 전략적 파트너로서 기존 **cuMotion 협업**을 Cosmos Reason2 기반 AI 팔레타이징으로 확장합니다.

---

## 문제

글로벌 팔레타이징 시장 규모는 **1,500억 달러**를 넘지만, **창고 부상의 23%**가 낙하 팔레트로 발생합니다. 고정 적재 규칙은 다양한 박스 크기나 무게중심 편향에 대응할 수 없으며, 물리 검증 없이는 현장에서 실패를 발견하게 됩니다.

---

## 접근 방식 — "Think. Verify. Act."

| 단계 | 설명 |
|------|------|
| **Think** | Cosmos Reason2가 10개 후보 패턴의 물리 특성을 분석 |
| **Verify** | MuJoCo가 흔들림/기울임 스트레스 테스트를 반복 토너먼트로 시뮬레이션 |
| **Act** | 검증된 최적 패턴이 완전한 추적성과 함께 실행 준비 완료 |

---

## 시스템 아키텍처

```
GENERATE  →  TOURNAMENT (3 rounds)  →  EXPLAIN
                 ↕ each round: SIMULATE + Reasoning VLM TUNE
```

| 단계 | 설명 |
|------|------|
| **생성** | 10개 적재 패턴의 좌표를 결정론적으로 생성 (10ms 미만) |
| **토너먼트** | 3라운드 탈락제: R1 (10→5), R2 (5→2), R3 (2→1). 매 라운드마다 MuJoCo 흔들림 + 기울임 테스트 수행. R2부터 Cosmos Reason2가 점수 변별력을 분석하고 다음 라운드 물리 파라미터를 제안 |
| **설명** | Cosmos Reason2가 우승 패턴에 대해 수송 조건 분석을 포함한 엔지니어링 근거를 생성 |

### 스코어링

토너먼트의 모든 탈락 결정은 physics-only 점수로 이루어집니다:

| 구성 요소 | 가중치 |
|-----------|--------|
| **안정성** | 50% |
| **공간** | 50% |

Reasoning VLM은 패턴 점수를 매기지 않으며, 라운드 간 물리 파라미터 튜닝(TUNE)과 최종 추천 설명(EXPLAIN)만 담당합니다.

---

## Cosmos Reason2 통합

- **4단계 자동 감지**: HuggingFace → Custom API → GPU (vLLM) → Ollama fallback
- **API 키 불필요** (Ollama 백엔드) — 완전 로컬 실행
- **VLM Coach TUNE**: Cosmos가 패턴을 심판하는 것이 아니라 매 라운드 더 어려운 테스트를 설계
- **iso_view 렌더**: VLM 시각 추론에 최적화된 교차 색상 등각 렌더링

---

## 10가지 적재 패턴

Column Stack · Full Interlock · Partial Interlock · Brick · Pinwheel · Hybrid Pinwheel · Split Row · Split Block · Row · Spiral

**12종 팔레트 프리셋** (EUR, GMA, Asia, AU, NA 규격) → [팔레트 규격 레퍼런스](docs/pallets.md)

---

## 결과

| 지표 | 값 |
|------|-----|
| **우승** | Full Interlock (94.2 confidence) |
| **공간 활용률** | 87% (Row 대비 71%) |
| **평가 패턴** | 10개 결정론적 패턴 |
| **토너먼트 라운드** | 3라운드 적응형 |
| **테스트 스위트** | 561+ 테스트, 제로 목 |
| **패턴 생성** | 10ms 미만 |

### MuJoCo 흔들림 시뮬레이션

<p align="center">
  <img src="pics/gifs/column_stack_shake.gif" alt="Column Stack — 흔들림 테스트" width="45%">
  &nbsp;&nbsp;
  <img src="pics/gifs/pinwheel_shake.gif" alt="Pinwheel — 흔들림 테스트" width="45%">
</p>
<p align="center">
  <em>왼쪽: Column Stack &nbsp;|&nbsp; 오른쪽: Pinwheel — MuJoCo 팔레트 흔들림 시뮬레이션</em>
</p>

---

## 데모 영상

[![Demo Video](pics/demo_thumbnail.png)](https://youtu.be/DwwdXYmegcA)

> 🎬 [YouTube에서 보기](https://youtu.be/DwwdXYmegcA) — 2분 30초 풀 파이프라인 데모

---

## 빠른 시작

```bash
# 1. uv 설치
curl -LsSf https://astral.sh/uv/install.sh | sh && source ~/.bashrc

# 2. 클론 & 설치
git clone https://github.com/doosan-robotics/palletizing-ai.git
cd palletizing-ai
uv python install 3.12      # 시스템 Python이 3.12 미만인 경우
uv sync                     # 기본 의존성
uv sync --extra local       # + HuggingFace/PyTorch (로컬 AI 추론용)

# 3. HuggingFace 로그인 (Cosmos Reason2는 Gated 모델)
#    토큰 발급: https://huggingface.co/settings/tokens
#    모델 접근 신청: https://huggingface.co/nvidia/Cosmos-Reason2-8B
uv run huggingface-cli login --token YOUR_HF_TOKEN

# 4. 환경 설정
cp .env.example .env
# .env 편집 → COSMOS_BACKEND=huggingface, HF_TOKEN=your_token 설정

# 5. 실행
uv run python scripts/run_app.py
```

> 대시보드는 AI 없이도 작동합니다 (시뮬레이션 전용 모드). AI 기능은 첫 사용 시 모델을 다운로드합니다 (~16GB).

| 탭 | 기능 |
|----|------|
| **3D View** | 박스/팔레트 설정, 패턴 미리보기, 시뮬레이션 및 AI 파이프라인 실행 |
| **AI Analysis** | 파이프라인 진행 상황, Reasoning VLM 렌더 갤러리, 토너먼트 결과, 추천 설명 |
| **Comparison** | 10개 패턴 점수 비교 분석 |

**주요 기능:** **Render** (3D 미리보기) · **Run Simulation** (흔들림/기울임 테스트) · **Run All + AI** (전체 파이프라인: Generate → Tournament → Explain)

---

## 개발

```bash
uv run pytest tests/ -v                 # 전체 테스트
uv run pytest tests/ -v -m "not slow"  # 빠른 테스트만 (MuJoCo 제외)
uv run ruff check src/ tests/ scripts/
uv run ruff format src/ tests/ scripts/
```

---

## 문제 해결

| 문제 | 해결 방법 |
|------|----------|
| `uv: command not found` | `curl -LsSf https://astral.sh/uv/install.sh \| sh && source ~/.bashrc` |
| `requires-python >=3.12` | `uv python install 3.12` (Ubuntu 22.04 기본값은 3.10) |
| `401 Unauthorized` (모델 로딩) | `uv run huggingface-cli login` + [모델 페이지](https://huggingface.co/nvidia/Cosmos-Reason2-8B)에서 접근 신청 |
| `ModuleNotFoundError: torch` | `uv sync --extra local` |
| `CUDA out of memory` | Cosmos-Reason2-2B 사용 또는 `COSMOS_BASE_URL`로 원격 vLLM 서버 연결 |
| 3D 장면이 검정 | Chrome/Firefox에서 하드웨어 가속 활성화 확인 |
| macOS (Apple Silicon) | `.env`에 `PYTORCH_ENABLE_MPS_FALLBACK=1` 설정; AI는 Ollama 또는 원격 vLLM 서버 필요 |

---

## 팀

**Team Doosan Umanoide** — Doosan Robotics

*NVIDIA Cosmos Cookoff 2026*

---

## 라이선스

Apache 2.0
