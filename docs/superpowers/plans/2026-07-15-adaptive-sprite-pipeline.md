# GameForge 적응형 AI 스프라이트 파이프라인 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. 각 태스크는 테스트 우선으로 진행하고, 구현 뒤 별도 리뷰와 전체 회귀 검증을 수행한다.

**Goal:** ChatGPT가 생성한 크기 불균등 4×4 시트를 사람이 손으로 자르지 않아도 안전하게 검출·정규화하고, 실제 캐릭터가 GameForge 러너에서 재생되는 엔드투엔드 경로를 완성한다.

**Architecture:** 기존 `pull → cut → pack → promote` 계약은 유지한다. `cut` 내부를 `배경 제거 → 투명 가터 투영 탐지 → 불균등 셀 분할 → 셀별 연결요소/경계 검증 → 전체 프레임 공통 배율 → bottom-center 렌더 루트 정규화`로 확장한다. 프롬프트는 격자선 대신 넓은 빈 가터와 고정 카메라·고정 골반(root)을 요구하며, 점프의 월드 이동은 게임 물리가 전담한다. 자동 검출이 모호하면 잘못 자르지 않고 명확히 실패하고, 재생성 및 수동 보정 절차를 문서화한다.

**Tech Stack:** Python 3.14, Pillow 12, pytest, Java Android WebView 프롬프트 상수, 바닐라 JavaScript Canvas 2D, Chrome/ChatGPT 실자산 검증.

## Global Constraints

- 저장소에 `.git`이 없으므로 worktree/commit을 만들지 않는다. 실제 파일을 직접 수정하고 태스크별 보고서와 독립 리뷰로 변경 범위를 기록한다.
- 파이프라인 런타임 의존성은 Pillow만 유지한다.
- 4×4 / `idle:4,run:8,jump:4` 행 우선 계약과 기존 atlas JSON 스키마는 유지한다.
- AI가 그린 격자선은 전경이 되어 배경 제거와 연결요소 분석을 방해하므로 요청하지 않는다.
- 단순 비례 분할선이 전경을 통과하면 자동으로 진행하지 않는다. 실제 빈 가터를 찾거나 안전하게 실패한다.
- 16개 프레임에는 하나의 isotropic scale만 적용한다. 셀 크기마다 독립적으로 128×128에 맞추지 않는다.
- v0.1의 `(0.5, 1.0)` pivot은 alpha-trim된 silhouette bbox의 frame bottom-center 렌더 기준이다. 발을 인식한 좌표나 해부학적 골반/충돌 판정점으로 오해하지 않도록 명시하고, 코인·피격 센서는 이미지 bbox가 아닌 플레이어 논리 좌표에 정의한다.
- 사용자의 중간 승인을 기다리지 않고 끝까지 진행한다. 사람 판단이 필요한 경우에만 자동 경로가 끝난 뒤 재생성/수동 보정 절차로 남긴다.

---

### Task 12: 적응형 분할 계약과 회귀 픽스처

**Files:**
- Modify: `forge/test_forge.py`
- Create: `.superpowers/sdd/task-12-brief.md`
- Create: `.superpowers/sdd/task-12-report.md`

**Interfaces:**
- `find_grid_boundaries(img, count, axis)` 또는 동등한 내부 API가 알파 투영에서 내부 가터 중심을 반환한다.
- `slice_grid(img, cols, rows)`는 검출된 X/Y 경계로 행 우선 RGBA 셀을 반환한다.
- 비분할 크기라도 명확한 가터가 있으면 성공하고, 경계가 전경을 통과하거나 프레임이 누락되면 `ValueError`로 실패한다.

- [x] **Step 1: 실제 실패를 축소한 테스트 작성**

`1254×1254`와 동일한 성질을 갖는 비분할 합성 시트를 만든다. 4×4 셀의 실제 가터 중심이 산술 1/4 위치와 다르고, 마지막 행 전경 일부가 산술 경계를 넘도록 구성한다.

- [x] **Step 2: RED 확인**

Run: `python -m pytest forge/test_forge.py -q -k "adaptive or gutter or nondivisible"`

Expected: 기존 `정확히 나눌 수 없음` 오류 또는 새 API 부재로 실패.

- [x] **Step 3: 안전 계약 테스트 추가**

다음을 각각 검증한다.

- 내부 가터가 넓은 비분할 시트를 16개로 행 우선 분할한다.
- 단순 비례 경계가 캐릭터를 통과해도 실제 가터를 선택한다.
- 전경이 가로/세로 전체를 이어 가터가 모호하면 실패한다.
- 빈 셀, 지배적 연결요소 없음, 셀 경계 접촉을 경고가 아닌 오류로 거부한다.
- 1×1 및 기존 정확 분할 합성 시트의 동작은 유지한다.

- [x] **Step 4: 태스크 범위 보고**

테스트 이름, RED 출력, 수정 대상 API를 `.superpowers/sdd/task-12-report.md`에 기록한다.

---

### Task 13: 가터 투영·연결요소 검증 구현

**Files:**
- Modify: `forge/forge.py`
- Modify: `forge/test_forge.py`
- Create: `.superpowers/sdd/task-13-brief.md`
- Create: `.superpowers/sdd/task-13-report.md`

**Interfaces:**
- 내부 경계는 명목 경계 부근의 `alpha >= 8` 투영에서 충분히 긴 최저 점유 연속 구간을 찾는다.
- X/Y 경계를 `[0, ..., width/height]`로 구성해 모든 원본 픽셀을 정확히 한 셀에 포함한다.
- 각 셀은 경계에서 여백을 가져야 하며, 유효한 지배적 연결요소와 최소 알파 면적을 가져야 한다.

- [x] **Step 1: 배경 제거 중복 순회 테스트**

서로 1~2 RGB 차이인 네 모서리가 같은 허용오차 배경일 때 내부 흰색 섬을 보존하면서 네 번 전체 flood-fill하지 않는 동작을 단위 테스트 가능한 helper로 고정한다.

- [x] **Step 2: 최소 구현**

`forge/forge.py`에 투영, 연속 저점유 구간 선택, 경계 구성, 셀 검증 helper를 추가하고 `slice_grid()`를 적응형으로 교체한다. 작은 1~2px 잡음은 투영 임계치에서 무시하되 넓은 전경 교차는 허용하지 않는다.

- [x] **Step 3: 연결요소 검증**

Pillow 이미지만 사용해 8-연결 또는 4-연결 성분을 세고, dominant component가 없는 빈 셀과 이웃 셀로 연결된 시트를 실패시킨다. 떨어진 작은 액세서리는 dominant component와 같은 셀 안에 있으면 보존한다.

- [x] **Step 4: GREEN 확인**

Run: `python -m pytest forge/test_forge.py -q -k "background or adaptive or gutter or slice or component"`

Expected: 관련 테스트 모두 통과.

- [x] **Step 5: 실제 1254 시트 분할 확인**

Run: `python forge/forge.py cut --input forge/work/incoming/sprite_20260715_063838.png --size 128`

Expected: 16개 프레임 생성, 머리/모자가 이웃 셀에 섞이지 않음, 원자적 staging 유지.

---

### Task 14: 전 프레임 공통 스케일과 렌더 루트 정규화

**Files:**
- Modify: `forge/forge.py`
- Modify: `forge/test_forge.py`
- Create: `.superpowers/sdd/task-14-brief.md`
- Create: `.superpowers/sdd/task-14-report.md`

**Interfaces:**
- `cut_sheet()`는 셀 전체를 개별 resize하지 않는다.
- 모든 셀의 trimmed content에 동일한 scale factor를 적용한다.
- 기본 scale은 명목 셀 크기와 target 크기로 정하고, 어느 프레임도 넘치지 않도록 필요할 때 전체 scale을 함께 낮춘다.
- 각 결과는 target 투명 캔버스의 bottom-center에 배치된다.

- [x] **Step 1: RED 테스트 작성**

동일 크기 캐릭터가 서로 다른 폭의 검출 셀에 놓인 시트를 잘라 출력 전경 bbox 크기가 동일함을 검증한다. 한 프레임이 큰 경우 모든 프레임에 같은 축소율이 적용됨도 검증한다.

- [x] **Step 2: 공통 배율 구현**

모든 셀을 먼저 trim하고 한 번 계산한 scale로 `NEAREST` resize한 뒤 `normalize_frame()`에 전달한다. 픽셀아트 비율과 RGBA를 보존한다.

- [x] **Step 3: 품질 경고 유지**

기존 거의 빈 프레임/배경 제거 실패 경고를 공통 배율 이후 결과 기준으로 유지하고, 자동 분할 모드와 경계 좌표를 CLI 출력에서 확인 가능하게 한다.

- [x] **Step 4: GREEN 및 전체 회귀**

Run: `python -m pytest forge/test_forge.py -q`

Expected: 전체 통과.

Run: `python -m py_compile forge/forge.py`

Expected: 출력 없음, exit 0.

---

### Task 15: 생성 프롬프트·좌표 계약·사람 개입 절차

**Files:**
- Modify: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`
- Modify: `docs/PIPELINE.md`
- Modify: `docs/NOTES-v0.1.md`
- Modify: `forge/test_forge.py` 또는 관련 계약 테스트
- Create: `.superpowers/sdd/task-15-brief.md`
- Create: `.superpowers/sdd/task-15-report.md`

**Interfaces:**
- 기본 프롬프트에 넓고 완전히 빈 흰 가터, 격자선/그림자/바닥선 금지, 고정 카메라·스케일, 골반(root) 상대 좌표 고정을 명시한다.
- jump 4장은 월드 높이를 그림 안에서 이동시키지 않고 포즈만 바꾸며, 실제 y 이동은 런타임 물리가 담당한다고 명시한다.
- 문서는 bottom-center pivot, visual root, physics feet, 향후 body pickup/hitbox 센서를 구분한다.

- [x] **Step 1: 프롬프트 계약 테스트를 먼저 실패시킨다**

Run: `python -m pytest forge/test_forge.py -q -k "prompt or contract"`

Expected: 새 키워드/금지 규칙 부재로 실패.

- [x] **Step 2: Android 기본 프롬프트 갱신**

16프레임 행 순서와 캐릭터 설명은 유지하고, 가터·고정 root·jump pose-only 규칙을 추가한다. 색상 pivot marker는 기본으로 요구하지 않는다.

- [x] **Step 3: PIPELINE/NOTES 갱신**

자동 흐름, 실패 조건, 재생성 체크리스트, 수동 보정 fallback을 문서화한다. 수동 fallback은 원본을 복제한 뒤 16개 bbox/root 좌표를 검토하고, 자동화를 막는 이유와 재실행 명령을 남기는 절차로 제한한다.

- [x] **Step 4: 점프와 충돌 판정 설명**

애니메이션 픽셀은 장식이고 `player.y`가 물리 feet 위치임을 명시한다. 코인 센서는 예를 들어 `player.x + offsetX`, `player.y - bodyHeight`에 고정하며 현재 프레임 alpha bbox로 계산하지 않는다.

- [x] **Step 5: 계약 및 Android 빌드 검증**

Run: `python -m pytest forge/test_forge.py -q -k "prompt or contract"`

Run: `app\\gradlew.bat -p app :app:assembleDebug --offline`

Expected: 테스트 통과 및 `BUILD SUCCESSFUL`.

---

### Task 16: Chrome 실자산 생성·다운로드·엔드투엔드 수용 검증

**Files:**
- Generate: `forge/work/incoming/sprite_<timestamp>.png`
- Generate: `forge/work/frames/*.png`
- Generate: `forge/work/atlas/hero/{hero.png,atlas.json,preview.html,preview_*.gif}`
- Promote: `assets/approved/hero/{hero.png,atlas.json}`
- Modify: `docs/NOTES-v0.1.md`
- Create: `.superpowers/sdd/task-16-report.md`

**Interfaces:**
- 사용자가 열어 둔 로그인 Chrome/ChatGPT에서 개선 프롬프트를 전송한다.
- 생성 완료된 원본 PNG를 로컬로 다운로드하고 해당 파일을 명시적으로 `all --input`에 전달한다.
- 자동 cut 결과와 idle/run/jump GIF를 사람이 보듯 접촉시트/프레임 bbox로 자체 검사한다.

- [x] **Step 1: Chrome에서 새 이미지 생성**

개선된 기본 프롬프트를 ChatGPT에 전송하고 생성 완료 DOM을 기다린다. 원본 이미지 자산을 다운로드하며 스크린샷이 아닌 실제 PNG를 사용한다.

- [x] **Step 2: 실자산 파이프라인 실행**

Run: `python forge/forge.py all --input <downloaded-png> --name hero --size 128`

Expected: pull 대기 없이 cut/pack 완료, 16 frames, GIF 4/8/4. `all`은 검수 전 자산을 자동 승격하지 않는다.

- [x] **Step 3: 시각·구조 검사**

다음을 모두 확인한다.

- 프레임마다 캐릭터가 하나이며 이웃 포즈 조각이 없다.
- 머리/모자/발이 잘리지 않는다.
- 캐릭터 크기가 포즈 변화 이상으로 확대·축소되지 않는다.
- idle/run은 feet 기준으로 안정적이고 jump는 골반 위치가 과도하게 흔들리지 않는다.
- atlas JSON 프레임 수, ID, rect, pivot, animation 순서가 스키마와 일치한다.

- [x] **Step 4: 검수 합격 자산 승격**

Run: `python forge/forge.py promote hero`

Expected: `assets/approved/hero/{hero.png,atlas.json}`가 work 산출물과 byte-for-byte 일치한다.

- [x] **Step 5: 브라우저 러너 수용 검증**

로컬 서버에서 `game/index.html`을 열어 실제 hero atlas 로딩, idle/run/jump 전환, 점프 물리, reset, 오류 overlay 부재를 검사한다.

- [x] **Step 6: 결과 기록**

사용한 원본 파일명, 경계 좌표, 공통 scale, 경고, atlas/GIF 검사 결과를 `.superpowers/sdd/task-16-report.md`와 `docs/NOTES-v0.1.md`에 기록한다.

---

### Task 17: 독립 최종 리뷰와 fresh 검증

**Files:**
- Review: `forge/forge.py`
- Review: `forge/test_forge.py`
- Review: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`
- Review: `docs/PIPELINE.md`
- Review: `docs/NOTES-v0.1.md`
- Review: generated `assets/approved/hero/*`
- Modify: `.superpowers/sdd/progress.md`
- Create: `.superpowers/sdd/task-17-report.md`

- [x] **Step 1: 별도 에이전트 사양 리뷰**

계획의 실패 안전성, 공통 scale, root/physics 분리, 실제 Chrome 자산 검증 요구를 파일별로 대조한다.

- [x] **Step 2: 별도 에이전트 코드 품질 리뷰**

경계 오프바이원, 빈/접촉 셀, 성능, 원자적 staging, 기존 CLI 호환성을 검사한다. Critical/Important 문제는 즉시 수정하고 다시 리뷰한다.

- [x] **Step 3: fresh 전체 검증**

Run: `python -m pytest forge/test_forge.py -q`

Run: `python -m py_compile forge/forge.py`

Run: `app\\gradlew.bat -p app :app:assembleDebug --offline`

Run: `python forge/forge.py all --input <verified-real-png> --name hero --size 128`

Run: `python forge/forge.py promote hero`

Expected: 모두 exit 0, 16-frame real AI atlas가 approved에 존재.

- [x] **Step 4: 완료 기록**

실행 명령과 출력, 남은 사람 선택 사항(색상 root marker/수동 anchor editor 등 v0.2), 현재 충돌 좌표 계약을 보고서와 progress에 기록한다.
