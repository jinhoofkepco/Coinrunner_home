# Task 17 Report — 독립 최종 리뷰와 fresh 검증

## 최종 판정

Critical/Important 0으로 승인했다. 최종 리뷰에서 발견한 fail-open 배경 제거·가터 선택·component
검증·진단 누락 반례는 Task 17 remediation에서 TDD로 보완했다. seed별 독립 BFS의 46–53초
성능 회귀도 immutable source + combined 4-bit reachability + 단일 queue로 줄였다.

독립 코드 리뷰는 새 bitmask 구현을 기준 독립 BFS와 무작위 RGBA 1,000건으로 차등 검사해 모두
byte-for-byte 일치함을 확인했다. 실제 Chrome 원본도 16 frames, warnings 0, 동일 bounds/scale였다.
남은 28개 경고는 테스트의 Pillow `getdata()` deprecation으로 비차단이다.

## Fresh 검증

```text
python -m pytest forge/test_forge.py -q
124 passed, 28 warnings in 5.70s

python -m py_compile forge/forge.py
exit 0

python app\scaffold_contract_test.py
Ran 21 tests ... OK

app\gradlew.bat -p app :app:assembleDebug --offline
BUILD SUCCESSFUL in 6s

python forge/forge.py all --input forge/work/incoming/sprite_chrome_20260715_073156.png --name hero --size 128
exit 0; adaptive bounds/scale 출력; cut/pack 완료

python forge/forge.py promote hero
exit 0; approved/work SHA-256 일치
```

## 문서 최종 대조

- `all`은 cut/pack까지만 수행하고 promote는 검수 뒤 별도 명령임을 계획과 NOTES에 반영했다.
- 실제 경로는 `forge/work/frames/*.png`, `hero.png`, `atlas.json`으로 정정했다.
- 실행 불가능한 `cut --name` 계획 명령에서 `--name`을 제거했다.
- visual pivot은 발 인식점이 아니라 alpha-trimmed silhouette의 frame bottom-center임을 명시했다.
- 실제 AI 입력의 adaptive 분할과 fully-opaque divisible fixture용 `legacy-exact` 예외를 구분했다.
- coin/body sensor는 animation alpha bbox가 아니라 player 논리 좌표의 고정 offset으로 정의한다.
- 수동 편집의 투명 root offset은 v0.1 cut이 보존하지 않으므로 root 불일치는 재생성 대상으로 남겼다.

