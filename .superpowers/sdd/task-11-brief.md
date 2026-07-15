### Task 11: 엔드투엔드 통합 시연 + 불편 기록

**Files:**
- Create: `docs/NOTES-v0.1.md`

**Interfaces:**
- Consumes: 전체. **시연 시나리오 = PIPELINE.md §1 성공 기준.**

- [ ] **Step 1: 실물 시트로 전체 파이프라인**

사용자가 폰에서 [생성] 완료 후:
Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge && python forge/forge.py all --name hero --size 128`
Expected: `[pull] 수집: sprite_….png` → `[cut] 완료: 16프레임` → `[pack] 완료`.
경고(프레임 비어 있음/배경 제거 의심)가 나오면 `--tolerance` 조정(예: 32) 후 cut부터 재실행.

- [ ] **Step 2: 검수 + 승격**

`forge/work/atlas/hero/preview.html` 열어 30초 검수 (프레임 떨림·잔여 배경·프레임 순서).
통과 시: `python forge/forge.py promote hero`

- [ ] **Step 3: 플레이 확인**

`http://localhost:8000/game/` 새로고침 → **GPT가 그린 캐릭터**가 달리고 점프하면 시연 성공 (PIPELINE.md §1 성공 기준 달성).

- [ ] **Step 4: 불편 기록**

`docs/NOTES-v0.1.md`에 이번 사이클에서 느낀 불편을 기록 (v0.2 백로그 재료 — PIPELINE.md §7):
```markdown
# v0.1 시연 회고 노트

## 파이프라인 불편 (v0.2 백로그 후보)
- (예: GPT가 그리드 셀 크기를 안 지킴 → 프롬프트 보강 or 슬라이스 자동 감지 필요)
- (예: 배경 제거 톨러런스 수동 조정이 번거로움)

## 생성 품질 관찰
- (프레임 일관성, 발 위치, 픽셀아트 정확도)

## 다음 사이클에서 시도할 것
-
```

---

## 셀프 리뷰 체크 (계획 작성 후 수행됨)

- **스펙 커버리지**: PIPELINE.md §2.0(프롬프트 템플릿→Task 10 DEFAULT_PROMPT), §2.1(웹뷰 규칙→Task 9·10), §2.2(pull→Task 5), §2.3(cut→Task 2·3·4), §2.4(pack→Task 5), §2.5(promote→Task 5), §2.6(러너→Task 6·7·8), §3(아틀라스 스키마→Task 5 build_atlas + Task 6 로더), §4(필 5종→Task 8), §6.5(에러 처리→각 태스크), §6.6(cut 유닛테스트→Task 2·3·4) — 전부 매핑됨. §5 기법 카드는 v0.1 범위 밖(형식만 정의, 스펙 §5 명시).
- **이름 일관성**: `sprite_*.png`(앱 저장=pull 글롭), `manifest.json` 스키마(Task 4 생성=Task 5 소비), `atlas.json` 스키마(Task 5 생성=Task 6 소비=테스트 검증), 브리지명 `GameForgeBridge`(JS=Java), `hero`(pack 기본=game 경로).
- **플레이스홀더 없음**: 모든 코드 블록 완결, TBD/TODO 없음.
