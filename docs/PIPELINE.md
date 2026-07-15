# GameForge 파이프라인 v0.1

> AI 생성 리소스와 게임 코드를 **규격(아틀라스 JSON)** 으로 분리하고, **게임 필 블럭**을 축적해
> 회차가 거듭될수록 출시 주기가 짧아지는 1인 게임 개발 시스템.
>
> 작성일: 2026-07-14 · 상태: **시연품(v0.1) 설계 확정** · 위치: `Codex/GameForge/`

---

## 0. 배경과 원칙

**목표.** 1인 개발로 2D 안드로이드 게임을 반복 출시한다. 첫 게임은 1주일, 이후 회차마다 짧아져야 한다.
그러려면 게임 하나를 만들 때마다 버려지는 것이 아니라 **쌓이는 것**이 있어야 한다.

**축적하는 자산 3종.**

| 자산 | 실체 | 이번 v0.1 |
|---|---|---|
| ① 에셋 파이프라인 | 프롬프트 → AI 생성 → 후처리 → 아틀라스 규격까지의 자동화 | **간이 전 구간 구축** |
| ② 게임 필 블럭 | coyote time, 가변 점프 등 "재미의 장치"를 파라미터화한 코드 모듈 | **5종 실증** |
| ③ 장르 블럭·기법 카드 | 장르별 구현 묶음, 고전 게임 분석 카드 | 형식만 정의 (§5) |

**원칙.**

1. **규격 분리** — 생성 수단(Chrome 직접 다운로드/Android WebView/API/수동)과 게임 코드는
   폴더·`--input` 계약과 아틀라스 JSON으로만 만난다.
   생성 수단이 바뀌어도 게임 코드는 한 줄도 안 바뀐다.
2. **단계 독립** — AI 생성에는 실패율이 있다. 모든 단계는 단독 재실행 가능해야 한다
   ("③만 다시, ⑤만 다시").
3. **검수 후 승격** — 전량 자동이 아니라 *자동 생성 + 30초 사람 검수 + 승인분만 자산화*.
4. **블럭 = 코드 + 이유** — 필 블럭 하나는 "파라미터화된 코드"와 "왜 재밌는지 1문단" 한 쌍.
5. **간이 우선** — v0.1은 가장 얇은 엔드투엔드. 쓰면서 느낀 불편을 기록했다가 다음 사이클에 흡수한다.
6. **웹뷰 자동화는 선택 경로** — Android에서 사용할 때에는 webviewtest 기준으로 웹뷰 1개를
   재사용(파괴/재생성 금지)하고 최신 turn만 읽는다. PC 검증에는 로그인된 Chrome에서 PNG를
   직접 다운로드하여 `all --input`으로 넘기는 동등한 표준 경로를 쓸 수 있다.

---

## 1. 전체 그림

```
       생성원(둘 중 하나)                           PC(윈도우)
┌──────────────────────────┐   ┌──────────────────────────────────────────────┐
│ [0] 프롬프트 템플릿       │   │                                              │
│      ↓                   │   │ [2] 입력 수집                                 │
│ [1a] 로그인된 Chrome      │──▶│  Chrome PNG: all --input                     │
│      PNG 직접 다운로드    │   │  Android PNG: forge pull                     │
│ [1b] Android WebView      │──▶│      ↓ work/incoming/                        │
│      Download 폴더 저장   │   │ [3] forge cut    … 투명화→가터탐지→정렬      │
└──────────────────────────┘   │      ↓ work/frames/                          │
                               │ [4] forge pack   … 시트+atlas.json+프리뷰    │
                               │      ↓ work/atlas/                           │
                               │ [5] 사람 검수 30초 → forge promote           │
                               │      ↓ assets/approved/<이름>/               │
                               │ [6] 웹 러너가 atlas.json 로드 → 플레이        │
                               └──────────────────────────────────────────────┘
```

| # | 단계 | 실행 주체 | 입력 | 출력 | v0.1 간이 | 최종형 |
|---|---|---|---|---|---|---|
| 0 | 프롬프트 | 사람(템플릿) | 캐릭터 묘사 | 프롬프트 텍스트 | 앱에 미리 채움 | LLM이 자동 확장 |
| 1 | 생성 | Chrome 또는 웹뷰 미니앱 | 프롬프트 | 시트 PNG(흰 배경) | 직접 다운로드/버튼 1개 | 동작 큐·자동 재시도 |
| 2 | 수집 | `--input` 또는 `forge pull` | PC PNG/기기 Download | `work/incoming/*.png` | 명시 입력/최신 파일 필터 | 앱→PC 자동 푸시 |
| 3 | 후처리 | `forge cut` | incoming PNG | `work/frames/*.png` | 적응형 가터 분할 | rembg 등 교체 슬롯 |
| 4 | 패킹 | `forge pack` | frames | 시트+atlas.json+GIF | preview.html 검수 | 웹 대시보드 |
| 5 | 승격 | `forge promote` | 검수 승인 | `assets/approved/` | 수동 커맨드 | 대시보드 원클릭 |
| 6 | 소비 | 웹 러너 | atlas.json | 플레이 화면 | 원버튼 러너 | libGDX/Kotlin 게임 |

**시연 시나리오(성공 기준).** Chrome 직접 다운로드 또는 폰의 버튼 1번 → PC에서 `forge all`
→ 브라우저에서 GPT가 그린 캐릭터가 달리고 점프하면 성공.

---

## 2. 단계별 상세

### 2.0 프롬프트 규격 — 생성 계약

프롬프트의 그리드/행 구성은 `forge cut` 인자와 **반드시 일치**해야 한다. 이것이 생성↔후처리 간 계약이다.

v0.1 표준 구성: **4열 × 4행, 총 16프레임** = `idle:4`(1행) + `run:8`(2~3행) +
`jump:4`(4행). 생성기는 격자선·셀 테두리·가이드선을 그리지 않고, 프레임 사이를 넓고 완전히
빈 순수 흰색 가터로 남겨야 한다. 선은 배경 제거 뒤에도 foreground가 되어 가터 검출을 막으므로
정렬 가이드로 사용할 수 없다.

카메라와 캐릭터 크기·비율·픽셀 밀도는 고정하고 골반(root)을 셀 안의 같은 상대 좌표에 둔다.
점프 행은 캐릭터 전체를 위아래로 이동시키지 않고 포즈만 바꾼다. 실제 높이 이동은 게임 물리가
담당한다. 그림자·바닥선·플랫폼·파티클·텍스트·번호·색상 마커는 생성하지 않는다. colored pivot
marker는 자동 분할용 기본 계약이 아니라 향후 opt-in 보정 도구다.

템플릿 전문은 부록 A. 변수는 `{캐릭터 묘사}` 하나만 둔다(간이).
최종형에서는 "파란 모자 꼬마 탐험가, 동작: run,jump,idle" 수준의 요청을 LLM이
캐릭터 시트 + 동작별 안무 지시문으로 확장한다(falsprite의 prompt-rewrite 단계).

### 2.1 생성 — Chrome 직접 다운로드 또는 Android WebView

두 경로는 우열 없이 같은 프롬프트와 PNG 입력 계약을 사용한다.

**PC/Chrome 표준 경로.** 로그인된 Chrome에서 부록 A 프롬프트로 이미지를 생성해 원본 PNG를
직접 다운로드한다. 다운로드 파일을 `forge/work/incoming/`에 보관한 뒤 다음처럼 명시한다.

```powershell
python forge/forge.py all --input "forge/work/incoming/<다운로드한 파일>.png" --name hero --size 128
```

`--input`은 ADB/WebView 연결을 요구하지 않는다. 브라우저가 미리보기 축소본과 원본 다운로드를
둘 다 제공하면 원본 PNG를 선택하고, 처리 전 크기와 SHA-256을 기록한다.

**Android WebView 선택 경로.** `GameForge/app/`은 webviewtestbed
(`2026-06-15/webview-test-webview-3-webview-google`)의 검증 부품만 이식한 최소 앱이다.

**지키는 규칙(webviewtest 기준).**
- 웹뷰는 **단 1개**, 한 번 만들면 파괴/재생성하지 않는다. 새 채팅 초기화도 하지 않고 한 대화에 이어 보낸다.
- DOM이 계속 늘어나므로 `window.__androidWtbTurns` 컨테이너 캐시 + 마지막 자식 역순 탐색으로 **최신 turn만** 읽는다.

**이식하는 부품.** `buildPromptInjectionJs`(프롬프트 주입) · `buildSendJs`(전송) ·
turn 스냅샷 JS · `DownloadListener`(이미지 저장).
**이번에 제외.** 사진 첨부 흐름(armed URIs → `onShowFileChooser`) — 텍스트→이미지 생성이라 불필요.

**흐름.**
1. 앱 실행 → chatgpt.com 로드 → 로그인(최초 1회 수동)
2. 미리 채워진 프롬프트 확인/수정 (텍스트필드)
3. **[생성] 버튼** → 프롬프트 주입 → 전송
4. 이미지 생성 대기 — 최신 turn에 `<img>` 출현 감지, 타임아웃 5분
5. 이미지를 기기 `Download/` 에 `sprite_YYYYMMDD_HHmmss.png` 로 저장
6. 완료 토스트. 실패 시 로그만 남긴다(자동 재시도 없음 — 간이)

### 2.2 수집 — `forge pull`

```
python forge/forge.py pull
```
- `adb devices` 로 연결 확인 → 미연결이면 안내 후 종료
- 기기 `Download/sprite_*.png` 중 **마지막 pull 이후 파일만** `work/incoming/` 으로 복사
- 실패 모드: 기기 미연결 / 새 파일 없음 → 명확한 메시지

### 2.3 후처리 — `forge cut`

```
python forge/forge.py cut --grid 4x4 --anims idle:4,run:8,jump:4 [--size 64] [--tolerance 24]
```
1. **corner-connected background 제거** — 네 모서리와 연결된 배경만 색 톨러런스로 투명화한다.
   캐릭터 내부의 흰색은 배경과 연결되지 않았다면 보존한다. rembg·isnet-anime은 기본 의존성이
   아니라 교체 슬롯으로 남긴다.
2. **alpha projection gutter 탐지** — 행·열별 alpha foreground 점유량을 투영해 세로 3개,
   가로 3개의 넓은 빈 가터를 찾는다. 출력 크기가 4로 나누어지지 않아도 실제 가터 중심을 경계로
   쓸 수 있다.
3. **불균등 4×4 crop** — 투명 배경의 일반 AI 입력은 감지한 경계로 실제 셀 16개를 행 우선
   분할하고 `idle_0…jump_3`에 매핑한다. 완전 불투명하고 크기가 정확히 나뉘는 기존 fixture/API
   입력에만 호환용 `legacy-exact` 비례 분기를 허용한다.
4. **셀 검증** — 각 셀에 충분한 dominant component가 있는지, crop 경계가 foreground에 닿거나
   자르지 않는지 검사한다. 가터가 모호하거나 셀이 비거나 경계 접촉이 있으면 자동 중단한다.
5. **공통 isotropic scale** — 16개 실루엣에 하나의 등방 스케일을 적용해 프레임마다 캐릭터 크기가
   제각각 보이는 것을 막는다. 픽셀아트 리샘플링은 nearest-neighbor를 사용한다.
6. **bottom-center 배치** — 트림된 모든 프레임을 고정 캔버스(`--size` 지정 시 해당 정사각형)에
   바닥-중앙 정렬한다.

**안전 원칙.** 자동 검출에 확신이 없으면 오류와 진단값을 남기고 멈춘다. 1254×1254 같은 실제 AI
입력을 억지로 4의 배수로 자르거나 단순 비례 분할해 조용히 통과시키지 않는다.

성공하면 CLI는 실제 분할 방식·경계·공통 스케일을 다음처럼 출력하고, 같은 값을
`forge/work/frames/manifest.json`의 `cut` 필드에 저장한다.

```text
[cut] 분할: adaptive x=[0, 315, 624, 926, 1254] y=[0, 323, 621, 906, 1254] scale=0.408293
```

모호한 가터로 중단할 때는 manifest를 만들 수 없으므로 오류 메시지의
`후보=[start-end,...]` 범위를 먼저 확인한다.

### 2.4 패킹 — `forge pack`

```
python forge/forge.py pack --name hero --fps idle:6,run:10,jump:8
```
- 프레임들을 시트 PNG로 재조립 + **atlas.json**(§3 규격) 생성
- 검수물: 애니메이션별 **프리뷰 GIF** + 한 파일짜리 `preview.html`(시트/프레임/재생 확인)

### 2.5 검수와 승격 — `forge promote`

프리뷰를 30초 확인하고 통과분만:
```
python forge/forge.py promote hero        # work/atlas/hero → assets/approved/hero/
```
불량이면 해당 단계만 재실행한다. 자동 cut이 실패했을 때의 순서는 다음과 같다.

1. 먼저 빈 가터·고정 root 계약을 지킨 프롬프트로 재생성한다.
2. 그래도 실패하면 원본을 복제해 보존하고 Aseprite/GIMP 같은 외부 편집기에서 복제본을 연다.
3. 원본과 같은 전체 크기의 투명 4×4 canvas를 만들고, 16개 포즈를 각각 한 셀에 다시 배치한다.
   포즈와 장비가 셀 밖으로 나가지 않게 하며 셀 사이에는 완전히 빈 투명 가터를 남긴다. 편집기의
   guide는 정렬에만 쓰고 내보내는 PNG에 선으로 렌더하지 않는다. 이 수동 단계가 고칠 수 있는 것은
   잘린 포즈·가터·프레임 순서뿐이다.
4. 보정본을 `forge/work/incoming/sprite_manual_<timestamp>.png`로 내보낸 뒤 명시 입력으로 다시 실행한다.

   ```powershell
   python forge/forge.py all --input "forge/work/incoming/sprite_manual_YYYYMMDD_HHmmss.png" --name hero --size 128
   ```

5. v0.1 cut은 alpha trim 뒤 silhouette bbox를 bottom-center로 다시 배치하므로, 편집기에서 넣은
   투명 여백이나 임의 pelvis/root 위치는 보존되지 않는다. root 불일치는 프롬프트로 재생성해야 한다.
   bounds/root override, optional marker와 내장 manual editor는 v0.2 범위다.
6. 자동 검출이 실패한 원본을 억지 분할하여 promote하지 않는다.

`forge all` 은 pull→cut→pack 을 연속 실행한다(promote 직전까지 — 검수는 사람 몫).

### 2.6 소비 — 웹 러너

`game/index.html` 을 브라우저로 열면 `assets/approved/hero/atlas.json` 을 읽어 구동. 상세는 §4.

---

## 3. 아틀라스 JSON 규격 v0.1 — 시스템의 심장

```json
{
  "meta": {
    "image": "hero.png",
    "size": { "w": 256, "h": 256 },
    "frameSize": { "w": 64, "h": 64 },
    "generator": "forge v0.1"
  },
  "frames": [
    { "id": "idle_0", "rect": { "x": 0, "y": 0, "w": 64, "h": 64 }, "pivot": { "x": 0.5, "y": 1.0 } }
  ],
  "animations": {
    "idle": { "frames": ["idle_0", "idle_1", "idle_2", "idle_3"], "fps": 6,  "loop": true  },
    "run":  { "frames": ["run_0", "run_1", "run_2", "run_3", "run_4", "run_5", "run_6", "run_7"], "fps": 10, "loop": true  },
    "jump": { "frames": ["jump_0", "jump_1", "jump_2", "jump_3"], "fps": 8,  "loop": false }
  }
}
```

**규칙.**
- 프레임 id는 `<anim>_<n>` (0부터).
- `pivot`은 프레임 내 정규화 좌표, **기본 (0.5, 1.0) = frame bottom-center**다. cut의 배치와
  렌더 기준을 잇는 root일 뿐, 해부학적 발·골반 위치나 collision/pickup sensor가 아니다.
- `animations.*.fps`/`loop` 는 소비자가 그대로 따른다. 조작감 파라미터가 데이터로 온다는 뜻.
- **예약(v0.1 미사용).** `frames[].hitboxes`, `animations.*.events` — 러너는 단순 AABB로 충분(YAGNI).

**소비자.** v0.1: 웹 러너(JS 로더 ~40줄). 로드맵: libGDX/Kotlin 로더 — 같은 JSON을 읽는다.

---

## 4. 게임 필 블럭 사전

형식: **이름 / 왜 재밌나 1문단 / 파라미터(프레임 단위) / 구현 위치**.
파라미터를 프레임 단위로 두는 이유: 고전 게임의 필은 60fps 프레임 수로 튜닝되어 있고,
숫자 그대로 Kotlin(libGDX)으로 이식 가능해야 하기 때문.

v0.1 러너에 들어가는 5종 — `game/feel/` 아래 **js 파일 1개 = 블럭 1개**:

| 블럭 | 왜 재밌나 | 파라미터(기본값) |
|---|---|---|
| `variable-jump` | 누르는 시간이 점프 높이가 되면 버튼이 아날로그 입력처럼 느껴진다. 짧게 톡=경쾌, 길게 꾹=시원함 | 상승 중 홀드 중력 ×1.0, 릴리즈 중력 ×3.0 |
| `coyote-time` | 발판 끝에서 "분명 눌렀는데" 하는 억울함을 없앤다. 플레이어는 자신이 늦은 걸 모른다 | `coyoteFrames: 6` |
| `jump-buffer` | 착지 직전 입력을 기억해 착지 순간 실행. 연속 점프가 리듬을 탄다 | `bufferFrames: 6` |
| `squash-stretch` | 도약 시 세로로 늘고 착지 시 가로로 눌린다. 프레임 추가 없이 코드만으로 생동감 | 도약 (0.8, 1.2) / 착지 (1.25, 0.75) / 복원 8프레임 |
| `parallax` | 배경 레이어가 다른 속도로 흐르면 평면이 공간이 된다 | 3레이어 속도 ×0.2 / ×0.5 / ×1.0 |

**디버그 패널.** 러너 화면에서 블럭별 on/off 토글 → 켜고 끄면 차이가 몸으로 느껴지는
"필 비교 샘플러"를 겸한다.

**향후 블럭(후보 목록).** hitstop(타격 시 3~6프레임 정지) · camera look-ahead/ratchet ·
corner correction · screen shake · 유사 3D 도로(이니셜D 방향, javascript-racer 계열).

---

## 5. 기법 카드 — 형식 정의 (v0.1에서는 형식만)

고전 게임 분석의 산출물. 코드 스니펫이 아니라 카드 1장:

```
이름:       (예: Hitstop)
출처:       (예: KOF, Street Fighter II)
재미 기여:  (1문단 — 어떤 감각을 만들고 왜 통하는가)
파라미터:   (프레임/픽셀 단위 수치)
내 구현:    (GameForge 내 블럭 링크, 없으면 "미구현")
```

분석 대상 우선순위: Celeste `Player.cs`(공개 소스) → Sonic Physics Guide →
SuperTux/Mari0 → javascript-racer. 카드는 `docs/cards/` 에 쌓는다.
(주의: 마리오 등 닌텐도 IP는 학습용 — 뜯어보는 대상과 출시하는 대상을 분리한다.)

---

## 6. 시연품 v0.1

### 6.1 범위

| 포함 | 제외(로드맵으로) |
|---|---|
| 웹뷰 미니앱: 프롬프트 전송→이미지 다운로드 | 사진 첨부, 동작 큐, 자동 재시도 |
| `forge` pull/cut/pack/promote/all | rembg, 웹 대시보드, 앱→PC 자동 푸시 |
| 아틀라스 규격 v0.1 + JS 로더 | hitbox, 이벤트 프레임 |
| 원버튼 러너 + 필 블럭 5종 + 토글 패널 | 사운드, 타이틀/엔딩, 점수 저장 |
| 프리뷰 GIF/HTML 검수 | libGDX/Kotlin 이식 |

### 6.2 폴더 구조

```
GameForge/
├── docs/
│   ├── PIPELINE.md          ← 이 문서
│   └── cards/               ← 기법 카드 (추후)
├── app/                     ← 안드로이드 웹뷰 미니앱 (webviewtestbed 이식)
├── forge/
│   ├── forge.py             ← pull / cut / pack / promote / all 서브커맨드 (단일 파일)
│   └── work/                ← incoming/ frames/ atlas/ — 중간 산출물 (gitignore)
├── assets/
│   └── approved/hero/       ← 승격된 최종 에셋 (hero.png + atlas.json)
└── game/
    ├── index.html
    ├── main.js              ← 루프·물리·상태머신·아틀라스 로더
    └── feel/                ← variableJump.js coyote.js jumpBuffer.js squashStretch.js parallax.js
```

### 6.3 실행법

```
# 공통 환경: Python 3 + Pillow
# Chrome 경로: 로그인된 Chrome에서 원본 PNG 다운로드
0a. python forge/forge.py all --input "forge/work/incoming/<원본>.png" --name hero --size 128
# Android 선택 경로: adb(PATH), USB 디버깅 폰, app/ 빌드·설치 후 [생성] 버튼
0b. python forge/forge.py all --name hero --size 128   # pull → cut → pack
# 폰 없이 합성 시험: `python forge/forge.py demo`
2. forge/work/atlas/hero/preview.html 열어 30초 검수
3. python forge/forge.py promote hero
4. GameForge/ 루트에서 python -m http.server 8000
   → 브라우저 http://localhost:8000/game/ → 스페이스/탭으로 플레이
   (file:// 로 직접 열면 브라우저가 atlas.json fetch를 차단하므로 로컬 서버 필수)
```

### 6.4 게임 사양

- 캔버스 800×450, **60fps 고정 타임스텝**(accumulator 방식 — 필 파라미터가 프레임 단위이므로 필수)
- 자동 전진, 스페이스/탭 = 점프(원버튼), 발판에 구멍, 추락 시 리셋 + 거리 점수
- 캐릭터 애니메이션 상태 머신: 지상 `run` ↔ 공중 `jump` (`idle` 은 시작 대기 화면)
- 배경은 코드 생성 도형의 parallax 3레이어 (에셋 파이프라인 범위 밖)
- `player.y`는 물리적 feet 좌표이며 jump physics가 이 값을 이동시킨다. 애니메이션의 실루엣
  bbox는 collision이나 coin/pickup 판정에 사용하지 않는다. 향후 body pickup sensor는 player의
  논리 좌표를 기준으로 한 고정 offset과 크기로 정의하여 포즈 그림의 높이 변화와 분리한다.

### 6.5 에러 처리 요약

| 지점 | 처리 |
|---|---|
| 웹뷰 생성 대기 | 최신 turn 이미지 감지, 타임아웃 5분 → 실패 로그 |
| pull | 기기 미연결/새 파일 없음 → 명확한 메시지 후 종료 |
| cut | 가터 모호/빈 셀/dominant component 부족/경계 foreground 접촉/프레임 수 불일치 → 중단 |
| pack | 프리뷰 GIF = 사람 검수(불량 시 해당 단계만 재실행) |
| 게임 | atlas.json 필수 필드 검증 실패 시 에러 오버레이 |

### 6.6 테스트

cut의 배경 제거, 적응형 가터 탐지, 불균등 crop, component/경계 검증, 공통 스케일,
bottom-center 배치를 합성 이미지와 실제 크기 변동 fixture로 유닛테스트한다. 실제 AI 원본은
`all --input` 후 프리뷰와 시연 시나리오(§1)로 별도 수용한다.

---

## 7. 로드맵

1. **v0.1 시연(지금)** — 이 문서의 범위. 쓰면서 불편 기록.
2. **v0.2 파이프라인 보완** — optional colored root marker/manual editor, 웹뷰 동작 큐·자동 재시도,
   앱→PC 자동 전송, 검수 대시보드(감시 데몬+웹 UI), rembg 슬롯.
3. **1호 게임(1주 출시)** — libGDX/Kotlin. 아틀라스 로더와 feel/ 블럭을 Kotlin으로 이식(파라미터 숫자 그대로), 러너를 다듬어 스토어 출시.
4. **축적 사이클** — 게임마다: 새 필 블럭 추가 → 기법 카드 작성 → 장르 블럭 묶음화 → 출시 주기 측정.

---

## 부록 A. 프롬프트 템플릿 v0.1

```
2D 횡스크롤 게임용 캐릭터 스프라이트 시트를 만들어줘.

캐릭터: {캐릭터 묘사}

정확한 출력 규칙:
- 같은 캐릭터의 4열 × 4행, 총 16프레임
- 격자선, 셀 테두리, 가이드선은 절대 그리지 말 것
- 프레임 사이에는 넓고 완전히 비어 있는 순수 흰색(#FFFFFF) 가터를 둘 것
- 고정 카메라, 모든 프레임에서 동일한 캐릭터 크기·비율·픽셀 밀도
- 골반(root)을 셀 안의 같은 상대 좌표에 유지
- 그림자, 바닥선, 플랫폼, 파티클, 텍스트, 번호, 색상 마커 없음
- 픽셀아트 스타일, 완전한 전신, 오른쪽을 향함
- 1행: idle(제자리 숨쉬기) 4프레임
- 2~3행: run(달리기 사이클) 8프레임
- 4행: jump(웅크림→도약 자세→체공 자세→착지) 4프레임
- 점프의 실제 위아래 이동은 게임 물리가 담당하므로, 캐릭터 전체를 셀 안에서 위아래로 옮기지 말고 골반 위치를 고정한 채 포즈만 바꿀 것
- 각 포즈는 셀 중앙의 충분한 여백 안에 완전히 포함
- 출력은 한 장의 정사각형 PNG 스프라이트 시트
```

## 부록 B. 결정 기록 (2026-07-14 브레인스토밍)

| 질문 | 결정 | 기각한 대안 |
|---|---|---|
| 시연 초점 | 엔드투엔드 미니 루프 | 파이프라인만 / 필 데모만 |
| 게임 플랫폼 | 웹 캔버스 HTML/JS | libGDX 바로 시작(느림) / Godot(자산 분리) |
| 생성원 | **GPT(ChatGPT) + Chrome 직접 다운로드 또는 WebView** | Gemini API / 오픈 CC0 에셋 |
| 웹뷰 범위 | Android 선택 경로, Chrome은 `all --input` | WebView만 필수로 고정 / 기존 앱에 모드 추가 |
| 게임 형태 | 원버튼 무한 러너 | 미니 플랫포머 / 필 샘플러 |
| 파이프라인 구조 | 단계별 CLI + 폴더 릴레이(A안) | 단일 스크립트(B) / 데몬+대시보드(C) |
