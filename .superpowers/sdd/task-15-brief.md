# Task 15 Brief — 생성 프롬프트와 좌표 계약 문서

## Objective

Chrome에서 실제로 성공한 개선 프롬프트를 Android 기본 프롬프트와 문서의 source of truth로 반영한다. WebView 연결은 이번 PC 검증의 필수 경로가 아니며, 로그인된 Chrome에서 다운로드한 PNG를 `all --input`으로 처리하는 경로를 동등한 표준 입력으로 문서화한다.

## RED evidence

Root가 먼저 다음 계약 테스트를 추가했고 현재 실패를 확인했다.

```powershell
python app\scaffold_contract_test.py ScaffoldContractTest.test_default_prompt_requests_machine_sliceable_fixed_root_sheet
```

현재 실패: `4열 × 4행, 총 16프레임` 등 새 프롬프트 계약 부재.

## Files

- Modify: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`
- Modify: `docs/PIPELINE.md`
- Modify: `docs/NOTES-v0.1.md`
- Do not modify: `forge/forge.py`, `forge/test_forge.py`, `app/scaffold_contract_test.py`, `game/*`
- Create/Update: `.superpowers/sdd/task-15-report.md`

## Prompt contract

`DEFAULT_PROMPT`에 아래 문구/의미를 모두 포함한다.

- `4열 × 4행, 총 16프레임`
- `격자선, 셀 테두리, 가이드선은 절대 그리지 말 것`
- `넓고 완전히 비어 있는 순수 흰색(#FFFFFF) 가터`
- 고정 카메라와 모든 프레임의 동일한 캐릭터 크기·비율·픽셀 밀도
- `골반(root)을 셀 안의 같은 상대 좌표에 유지`
- 그림자, 바닥선, 플랫폼, 파티클, 텍스트, 번호, 색상 마커 금지
- 1행 idle 4, 2~3행 run 8, 4행 jump 4
- 점프의 실제 위아래 이동은 게임 물리가 담당하며, 골반 위치를 고정한 채 포즈만 변경
- 한 장의 정사각형 PNG 스프라이트 시트

기본 프롬프트에는 colored pivot marker를 요구하지 않는다. 격자선을 그리면 선이 foreground가 되어 분리기를 망가뜨리므로 명시적으로 금지한다.

## PIPELINE contract

다음을 구체적으로 갱신한다.

1. 생성 수단은 Chrome 직접 다운로드와 Android WebView 둘 다 가능하며 폴더/`--input` 계약에서 만난다.
2. 적응형 cut 순서: corner-connected background 제거 → alpha projection gutter 탐지 → 불균등 4×4 crop → 셀 dominant component/경계 접촉 검증 → 공통 isotropic scale → bottom-center 배치.
3. 가터가 모호하거나 셀이 비거나 경계가 foreground를 자르면 자동 중단한다. 단순 비례 분할로 조용히 진행하지 않는다.
4. `(0.5,1.0)` pivot은 frame의 bottom-center 렌더 root이지 해부학적 발/골반/충돌 센서가 아니다.
5. `player.y`는 물리 feet 좌표이고 jump physics가 이동시킨다. 애니메이션 실루엣 bbox는 collision/pickup 판정에 쓰지 않는다. 향후 body pickup sensor는 플레이어 논리 좌표와 고정 offset/크기로 정의한다.
6. 수동 fallback은 먼저 재생성(빈 가터/고정 root 프롬프트), 그래도 실패하면 원본 복제 → 16 frame bbox/root 검토 → 보정값 기록 → cut 재실행 순서로 문서화한다. 자동 검출이 실패한 원본을 무리하게 promote하지 않는다.

## NOTES updates

- Chrome 생성 원본 `forge/work/incoming/sprite_chrome_20260715_073156.png`를 확보했음을 기록한다.
- 크기 1254×1254, SHA-256 `7C63EC839DC9B2A9E693135AD0B726FD408EE340824C0B5ECADBAF260C35B09D`.
- 실제 빈 가터 관측(전경 threshold 기준): X `236–394`, `556–691`, `856–996`; Y `274–371`, `571–671`, `873–938`.
- 기존 v0.2의 “실제 AI 시트 변동 대응”은 이번 구현에서 완료된 범위와 남은 optional colored root marker/manual editor로 분리한다.
- 기존 synthetic-only 문장을 실제 검증 진행 상태에 맞춰 고친다. 단, 실제 pipeline/promote/browser 수용 결과는 Task 16 완료 전 성공으로 단정하지 않는다.

## Verification

```powershell
python app\scaffold_contract_test.py
app\gradlew.bat -p app :app:assembleDebug --offline
```

Expected: 계약 테스트 전체 통과, `BUILD SUCCESSFUL`.

## Constraints

- 파일 수정은 `apply_patch`만 사용한다.
- 기존 WebView 보안/미션 구현을 변경하지 않는다.
- 아직 실행하지 않은 real cut/promote/browser 검증을 완료됐다고 쓰지 않는다.
- 한국어 문서 인코딩 UTF-8을 유지한다.
