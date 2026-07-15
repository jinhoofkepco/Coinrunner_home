# GameForge v0.1 시연 회고와 실물 인계

> 자동 검증 기준일: 2026-07-15 (KST)
>
> 현재 `assets/approved/hero`는 로그인된 Chrome/ChatGPT에서 생성한 실제 AI 스프라이트를
> adaptive cut/pack, 정적·동적 검수, 독립 리뷰까지 통과시킨 **v0.1 승인 자산**이다.
> 이전 deterministic 합성 placeholder는 같은 경로를 검증한 fixture였으며 이번 승격으로 교체됐다.

## v0.1 현재 경계

- 자동 검증 완료: 합성 시트와 실제 AI 시트의 explicit input `cut -> pack`, atlas/GIF/HTML 검증,
  실제 자산 승격, 로컬 브라우저 러너 소비, 오류 경로, 입력 3종, feel 블럭 5종, 60초 soak.
- 실제 입력 수용 완료: 로그인된 Chrome에서 개선 프롬프트로 원본 PNG를 다운로드하고, 불균등
  4×4 가터를 자동 검출해 16프레임으로 정규화한 뒤 기본 승인 자산으로 승격했다.
- 남은 사람 gate는 미적 취향에 따른 재생성 여부뿐이다. 기술적 파이프라인과 게임 소비에는 더 이상
  사람 개입이 필요하지 않으며, 자동 검출 실패 시 외부 편집기 절차는 `docs/PIPELINE.md`에 남겼다.
- Chrome의 `all --input`은 Android WebView/ADB 없이 사용할 수 있는 표준 입력 경로다. Android 앱의 저장→`forge pull`은 동등한 선택 경로다.

## Chrome 실제 AI 원본 확보

2026-07-15 로그인된 Chrome에서 다음 원본을 직접 다운로드해 보관했다.

| 항목 | 값 |
|---|---|
| 파일 | `forge/work/incoming/sprite_chrome_20260715_073156.png` |
| 크기 | `1254×1254`, RGB |
| 파일 크기 | `1,221,130 bytes` |
| SHA-256 | `7C63EC839DC9B2A9E693135AD0B726FD408EE340824C0B5ECADBAF260C35B09D` |

배경 제거 후 foreground threshold를 기준으로 관측한 실제 빈 가터 구간은 X축 `236–394`,
`556–691`, `856–996`, Y축 `274–371`, `571–671`, `873–938`이다. 셀 폭과 가터가
균등하지 않으므로 단순 4등분 대신 alpha projection 기반 경계를 사용해야 한다는 실물 근거다.

## Chrome 실제 AI 자산 수용 결과

명시 입력으로 다음 명령을 실행했다.

```powershell
python forge/forge.py all --input "forge/work/incoming/sprite_chrome_20260715_073156.png" --name hero --size 128
python forge/forge.py promote hero
```

자동 분할 진단은 `mode=adaptive`, X 경계 `[0,315,624,926,1254]`, Y 경계
`[0,323,621,906,1254]`, 셀 폭 `[315,309,302,328]`, 셀 높이 `[323,298,285,348]`, 공통
scale `0.4082934609250399`였다. 16개 프레임은 모두 `128×128` RGBA이고 foreground bbox의
bottom은 모두 128로 정렬됐다. idle/run/jump alpha bbox는 각각 50×79 안팎, 55–66×74–82,
56–63×66–76 범위였으며 잘린 머리·모자·발이나 이웃 셀 혼입은 없었다.

배경 제거의 corner seed reachability를 정확히 보존하는 combined bitmask BFS를 적용한 fresh
`cut_sheet` 실측은 28.172초였고, 최종 전체 CLI 재실행은 시스템 부하를 포함해 35.356초였다.
이전 안전 구현의 46.155초보다 줄었으며 경계와 scale은 byte-for-byte 동일했다.

| 최종 산출물 | 크기/계약 | SHA-256 |
|---|---|---|
| `hero.png` | `1024×384`, RGBA, 176,906 bytes | `76185E8C94F561810038DBFA7DB23890233DBEBD519FF73485650D8160664D50` |
| `atlas.json` | 16 frames, 4/8/4 animation, 4,044 bytes | `4056D77353A74EF34DA90F25C0F1F00419525762E02F25C520A8BDDCC6786F60` |
| `preview_idle.gif` | `128×128`, 4 frames | `B6B02C98983DBB8140D6AE1E299EBEC47D3363A0E25A920F66BCD0D585C3DE53` |
| `preview_run.gif` | `128×128`, 8 frames | `F7984154D224EAA69D72AC2B040771E1DD200895CED99A9FC2DC97E252DBB8EA` |
| `preview_jump.gif` | `128×128`, 4 frames | `9CF8D74E762FAF16BC9A12A026FAA131941F5FE930ED7886BDE7E0AFA03A1B95` |

`assets/approved/hero/{hero.png,atlas.json}`는 work 산출물과 byte-for-byte 일치한다.
preview를 30초 이상 관찰하고 새로고침한 뒤에도 모든 이미지의 natural size가 정상이며 GIF가
실제로 변하는 것을 확인했다. 기본 URL `/game/`은 override 없이 승인 atlas를 로드했고 800×450
canvas에서 실제 캐릭터의 달리기·점프, 거리 증가, feel 토글 5개, 숨겨진 error overlay를 확인했다.

## 선행 Synthetic E2E 검증 결과

저장소 루트 `C:\Users\SAMSUNG\Documents\Codex\GameForge`에서 다음 순서로 실행했다.

```powershell
python forge/forge.py demo
python forge/forge.py all --input "C:\Users\SAMSUNG\Documents\Codex\GameForge\forge\work\incoming\sprite_demo.png" --name hero --size 128
python forge/forge.py promote hero
```

`demo`가 만든 입력은 `1024x1024`, RGB, 15,941 bytes였고 SHA-256은 `6BDCE0745185C2053D08E1B61C31300F3AEED468BB8A8956522C785DB21CC783`였다. 그 정확한 파일을 `--input`에 지정해 pull을 우회했다. `all`은 16프레임 cut과 pack을 exit 0으로 완료했다. 아래 값은 실제 AI 자산 승격 전 fixture 기록이며 현재 approved 해시가 아니다.

| 산출물 | 검증 결과 |
|---|---|
| `atlas.json` | PIPELINE v0.1의 `meta/frames/animations` exact key, 고유 프레임 16개, 4/8/4 참조 정상 |
| `hero.png` | `1024x384`, RGBA, 7,278 bytes, SHA-256 `D42FE7A0E78605A6DD547198C9EA2026ED39D87AC24DFAF03A930FF5E72063C6` |
| `preview_idle.gif` | `128x128`, 4 frames |
| `preview_run.gif` | `128x128`, 8 frames |
| `preview_jump.gif` | `128x128`, 4 frames |
| `preview.html` | `hero.png`과 GIF 3개를 모두 참조 |

atlas의 세부 계약은 `frameSize=128x128`, pivot `(0.5, 1.0)`, `idle=4@6fps loop`, `run=8@10fps loop`, `jump=4@8fps non-loop`다. `promote hero` 후 approved 디렉터리에는 `atlas.json`과 `hero.png` 두 파일만 남았고, work 산출물과 byte-for-byte 일치했다. 이 승격은 synthetic fixture 배치이지 실물 검수 승인이 아니다.

## 러너 자동 소비 검증

오류·입력·feel·soak 경로는 deterministic synthetic approved hero로 먼저 검증했고, 마지막에는 같은
atlas 계약의 실제 AI approved hero를 기본 `/game/` URL에서 다시 검증했다.

- 정상 경로: `/game/`의 800x450 canvas에 hero와 지면이 렌더되고 error overlay는 숨겨졌다.
- 오류 경로: 없는 atlas는 `HTTP 404` overlay로 종료했고, cross-origin/unsafe atlas override는 fetch 전에 거부됐다.
- 입력: Space, Tab, canvas pointer로 시작·점프했고 Tab 포커스 이동은 없었다. 추락 후 거리 0, 최고 72, idle로 리셋되는 경로도 확인했다.
- feel 블럭: variable jump, coyote time, jump buffer, squash/stretch, parallax 다섯 토글이 모두 표시됐다. parallax off에서 단색 하늘, on에서 속도 `0.2/0.5/1.0` 3레이어 복귀를 확인했다.
- soak: Space/Tab 입력을 반복한 누적 60초 실제 Browser 실행에서 다섯 토글은 true, overlay는 hidden, 3-layer 렌더와 입력은 reset 후에도 계속 정상이었다.

## 발견한 제약과 v0.2 백로그

1. **실제 AI 시트 변동 대응**: 이번 구현은 corner-connected background 제거, alpha projection
   가터 탐지, 불균등 4×4 crop, dominant component/경계 접촉 검증, 공통 isotropic scale,
   bottom-center 배치와 모호한 입력의 안전 중단까지 포함한다. 남은 v0.2 후보는 자동 검출이
   실패한 예외용 optional colored root marker와 수동 bbox/root editor다. 둘 다 기본 프롬프트에는
   넣지 않는다.
2. **배경 제거 보조**: tolerance 후보를 미리보기로 비교하고, 복잡한 배경을 위한 optional rembg 경로를 두되 Pillow 기본 경로는 유지한다.
3. **업로드·전송 회복력**: Android 생성 타임아웃 후 사용자가 명시적으로 재시도할 수 있게 하고, ADB 대신 검증된 원격 PC 전송을 선택지로 추가한다.
4. **검수·승격 UI**: preview에 프레임 순서, 알파 경고, pivot 기준선, 버전 비교를 보이고 승격/롤백을 버튼으로 기록한다.
5. **fixture와 실물 자산 표시 분리**: `assets/approved` 규격은 유지하되 synthetic fixture에 machine-readable provenance를 붙여 실물 검수 승인으로 오인하지 않게 한다.
6. **배포 런타임 이식**: 현재 atlas 계약과 60fps 프레임 단위 feel 파라미터를 그대로 libGDX/Kotlin에 이식한다.

## 실제 AI 자산 수용 체크리스트

- [x] 로그인된 Chrome에서 개선 프롬프트로 원본 PNG를 다운로드하고 크기와 SHA-256을 기록했다.
- [x] `python forge/forge.py all --input "forge/work/incoming/sprite_chrome_20260715_073156.png" --name hero --size 128`을 실행해 adaptive cut과 pack 결과를 확인했다.
- [x] `forge/work/atlas/hero/preview.html`을 30초 이상 보며 투명 배경, 크기, bottom-center 위치, idle/run/jump 순서와 순환을 검수했다.
- [x] 육안·구조 검수 합격 후 `python forge/forge.py promote hero`를 실행해 synthetic fixture를 실제 AI 자산으로 교체했다.
- [x] `python -m http.server 8000` 서버의 `http://127.0.0.1:8000/game/` 기본 경로에서 실제 AI 캐릭터 달리기·점프, 거리 증가, feel 토글 5개, 오류 overlay 부재를 확인했다.
- [x] Python 124 tests, Android 계약 21 tests, `py_compile`, Android offline debug build와 독립 코드 리뷰를 통과했다.
- [ ] Android 경로도 사용할 경우에만 `adb devices -l`로 기기 1대를 확인하고, 최종 debug APK의 단일 WebView 로그인·생성·Download 저장·`forge pull`을 별도 검증한다.
- [x] 이번 Chrome 표준 경로에는 수용 실패가 없었다. 향후 실패 시 앱 상태 문구, 생성 turn, 저장 파일명, `forge` stderr, preview 스크린샷을 함께 기록해 v0.2 백로그의 해당 항목에 연결한다.
