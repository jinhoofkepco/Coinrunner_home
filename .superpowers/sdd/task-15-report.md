# Task 15 Report — 생성 프롬프트와 좌표 계약 문서

## 결과

- `MainActivity.DEFAULT_PROMPT`를 machine-sliceable 4열 × 4행 계약으로 갱신했다.
  - 빈 순수 흰색 가터, 격자선/가이드선 금지
  - 고정 카메라와 공통 캐릭터 크기·비율·픽셀 밀도
  - 셀 내부 골반(root) 좌표 고정
  - jump는 포즈만 변경하고 실제 높이 이동은 게임 물리가 담당
  - 그림자/바닥선/플랫폼/파티클/텍스트/번호/색상 마커 금지
- `docs/PIPELINE.md`에 Chrome 직접 다운로드와 Android WebView를 동등한 입력 경로로 기록했다.
- adaptive cut 순서와 fail-closed 조건, 공통 isotropic scale, bottom-center 렌더 root의 의미,
  물리 `player.y`와 향후 body pickup sensor의 분리를 문서화했다.
- 자동 검출 실패 시 재생성 → 원본 복제 → 16 frame bbox/root 검토 → 보정 기록 → cut 재실행
  순서의 수동 fallback을 기록했다.
- `docs/NOTES-v0.1.md`에 Chrome 원본 확보 사실과 Task 16 수용 대기 상태를 분리해 기록했다.
- 기존 WebView 보안/미션/다운로드 로직은 변경하지 않았다.

## TDD 증거

RED:

```powershell
python app\scaffold_contract_test.py ScaffoldContractTest.test_default_prompt_requests_machine_sliceable_fixed_root_sheet
```

패치 전 `4열 × 4행, 총 16프레임` 부재로 assertion failure를 확인했다.

GREEN:

```text
Ran 1 test in 0.001s
OK
```

## Chrome 원본 정적 확인

- 파일: `forge/work/incoming/sprite_chrome_20260715_073156.png`
- 크기: `1254×1254`, RGB
- 파일 크기: `1,221,130 bytes`
- SHA-256: `7C63EC839DC9B2A9E693135AD0B726FD408EE340824C0B5ECADBAF260C35B09D`
- 관측 빈 가터: X `236–394`, `556–691`, `856–996`; Y `274–371`, `571–671`, `873–938`

이는 원본 확보와 정적 관측의 증거다. 이 Task에서는 해당 원본의 실제 cut, promote, browser
acceptance 성공을 주장하지 않는다.

## 최종 검증

```powershell
python app\scaffold_contract_test.py
```

결과: 21 tests, 0 failures, exit code 0.

```powershell
app\gradlew.bat -p app :app:assembleDebug --offline
```

결과: `BUILD SUCCESSFUL in 8s`, 32 actionable tasks (4 executed, 28 up-to-date), exit code 0.

## 변경 범위

- `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java` — `DEFAULT_PROMPT`만 변경
- `docs/PIPELINE.md`
- `docs/NOTES-v0.1.md`
- `.superpowers/sdd/task-15-report.md`

`forge/forge.py`, `forge/test_forge.py`, `app/scaffold_contract_test.py`, `game/*`는 이 Task에서 수정하지 않았다.
