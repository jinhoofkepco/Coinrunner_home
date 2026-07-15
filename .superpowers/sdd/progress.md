# GameForge v0.1 SDD 진행 원장

- 계획: docs/plans/2026-07-14-gameforge-v01.md (Task 0~11), docs/superpowers/plans/2026-07-15-adaptive-sprite-pipeline.md (Task 12~17)
- 환경 특이사항: **Codex/.git이 빈 폴더 → git 저장소 아님. 커밋 없음(사용자 정책과 일치).**
  리뷰는 파일 직접 읽기, BASE/HEAD/diff 없음. 구현자 보고서에 파일 목록 필수.
- 브리프/보고서: .superpowers/sdd/task-N-brief.md / task-N-report.md
- 모델 배정: 구현 T0–T4 haiku(완전한 코드 전사), T5–T10 sonnet, 리뷰 sonnet, 최종 리뷰 opus
- 인간 개입 지점: 기술적 E2E는 Chrome 표준 경로로 완료. Android WebView 경로는 선택 검증이며,
  이후 사람 판단은 미적 취향에 따른 재생성 또는 자동 검출 실패 시 PIPELINE 수동 fallback뿐이다.

## 진행 기록
Task 0: complete (파일 3개: .gitignore, forge/forge.py, forge/test_forge.py — 리뷰 clean)
Task 1: complete (forge.py 파서3+demo, test 4/4 — 리뷰 clean; Minor: make_demo_sheet cols/rows≠16 엣지, 최종리뷰 트리아지)
Task 2: complete (배경 제거+사전 감사 하드닝, test 20/20, py_compile 성공 — 스펙 compliant / 품질 approved; Minor: parse_fps 오류 문구가 --anims로 표시, Task 4에서 수정)
Task 3: complete (슬라이스·알파 트림·바닥 중앙 정렬, test 35/35, py_compile 성공 — 리뷰 Important/Minor 보완 후 스펙 compliant / 품질 approved)
Task 4: complete (cut CLI+manifest+staging 교체, test 60/60, py_compile 성공 — 입력 오류/rename rollback/direct 불변식 보완 후 스펙 compliant / 품질 approved)
Task 5: complete (pull/cut/pack/promote/all, test 103/103, py_compile+ADB 없는 explicit smoke 성공 — 스펙 compliant / 품질 approved; Minor: multi-file pull에서 첫 성공 후 둘째 실패 직접 회귀 테스트는 최종리뷰 트리아지)
Task 6: complete (strict atlas loader/validator+Animator+idle/error overlay, node check 및 실제 Browser 정상/404/외부 URL 거부/복귀 검증 — 스펙 compliant / 품질 approved; Minor: 임시 refresh-rate loop는 Task 7 accumulator로 교체)
Task 7: complete (runner physics/platforms/state/score, Space·Tab·pointer, fixed 60fps accumulator; mock acceptance+실제 Browser jump/reset/best 검증 — 스펙 compliant / 품질 approved; Minor: 1분 soak는 Task 8 최종 acceptance에 통합)
Task 8: complete (feel 5 modules, exact 6-update coyote/buffer, 8-update squash, 3-layer parallax, two-way toggles; module/mock probes+실제 Browser off/on+누적 60초 soak — 리뷰 Critical/Important/Minor 없음 / approved)
Task 9: complete (platform-only single-WebView Android scaffold, API35/Java17, secure navigation/insets; contract 6/6, offline BUILD SUCCESSFUL, APK v2 signature+aapt 검증 — 리뷰 Critical/Important 없음 / approved)
Task 10: complete (single-WebView Mission automation, latest-turn DOM, original/download/preview acquisition, bounded real-PNG publish, DownloadManager completion, terminal cleanup; review 6건 보완 후 contract 18/18, offline clean BUILD SUCCESSFUL, APK v2/aapt — Critical/Important/Minor 0 / approved; 실기기 ChatGPT 생성은 최종 사람 gate)
Task 11: complete (fresh deterministic demo → explicit all → atlas/PNG/GIF/preview 검증 → synthetic promote; Browser 소비 증거 통합, NOTES의 v0.2/실물 인계 분리; 최종 pytest 122 passed + 15 subtests, py_compile 성공 — 실제 폰/ChatGPT/AI 자산 검수는 최종 사람 gate)
Task 12: complete (비분할·불균등 가터, 행 우선 순서, 빈/접촉 셀, 이웃 오염 회귀를 production 변경 전 RED로 고정)
Task 13: complete (alpha projection 기반 불균등 경계, dominant component/경계 접촉 검증, 명확한 오류로 fail-closed; 실제 1254 입력 자동 분할)
Task 14: complete (16 frame 공통 isotropic scale, alpha trim + bottom-center 정규화, 모호한 가터 중단과 diagnostics 계약)
Task 15: complete (Chrome/Android 공통 생성 프롬프트, grid line 금지·빈 가터·고정 pose hint·physics jump 계약, 수동 fallback 문서)
Task 16: complete (Chrome 실제 PNG 다운로드 → adaptive all → 30초 preview → work 게임 검증 → promote → 기본 `/game/` 달리기·점프; approved/work hash 일치)
Task 17: complete (fail-open 반례 TDD 보완, combined bitmask 성능 개선, 독립 무작위 1,000건 차등검사 승인; pytest 124, app contract 21, py_compile, offline build, real all/promote/browser fresh 통과)
