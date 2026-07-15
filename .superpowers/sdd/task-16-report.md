# Task 16 Report — Chrome 실제 AI 자산 E2E 수용

## 결과

로그인된 사용자 Chrome/ChatGPT에서 개선 프롬프트로 실제 4×4 스프라이트 시트를 생성하고,
원본 PNG를 직접 내려받아 Android WebView/ADB 없이 명시 입력 파이프라인을 끝까지 통과시켰다.
자동 cut/pack과 30초 이상 preview, work atlas override 게임 검증 뒤에만 promote했으며, 승격 후
기본 게임 URL에서 달리기·점프를 다시 확인했다.

## 원본

- 파일: `forge/work/incoming/sprite_chrome_20260715_073156.png`
- 규격: `1254×1254`, RGB, 1,221,130 bytes
- SHA-256: `7C63EC839DC9B2A9E693135AD0B726FD408EE340824C0B5ECADBAF260C35B09D`
- 생성 계약: 선/마커 없는 4×4, 넓은 흰 가터, 고정 카메라·scale·pelvis pose hint,
  `idle:4,run:8,jump:4`, jump는 포즈만 표현하고 월드 Y 이동은 물리가 담당

## 파이프라인

```powershell
python forge/forge.py all --input forge/work/incoming/sprite_chrome_20260715_073156.png --name hero --size 128
python forge/forge.py promote hero
```

- mode: `adaptive`
- X bounds: `[0,315,624,926,1254]`
- Y bounds: `[0,323,621,906,1254]`
- cell widths: `[315,309,302,328]`
- cell heights: `[323,298,285,348]`
- common scale: `0.4082934609250399`
- output: 16개의 `128×128` RGBA frame, warnings 0
- 성능: combined bitmask `cut_sheet` 28.172초; 최종 full CLI 35.356초

`hero.png`은 `1024×384` RGBA, 176,906 bytes이며 SHA-256은
`76185E8C94F561810038DBFA7DB23890233DBEBD519FF73485650D8160664D50`이다.
`atlas.json`은 4,044 bytes, SHA-256
`4056D77353A74EF34DA90F25C0F1F00419525762E02F25C520A8BDDCC6786F60`이다.
promote 뒤 두 approved 파일은 work 파일과 byte-for-byte 일치했다.

## 자체 검수

- 16 frame alpha bbox의 bottom이 모두 128이며 잘린 머리·모자·발과 이웃 포즈 혼입이 없다.
- GIF는 idle 4, run 8, jump 4 frame이며 preview의 네 이미지 natural size가 모두 정상이다.
- preview를 30초 이상 관찰했고 두 시점의 GIF 화면 hash가 달라 실제 재생을 확인했다.
- `/game/?atlas=...` work override와 promote 후 기본 `/game/`을 모두 검증했다.
- 기본 URL에서 800×450 canvas, 실제 캐릭터 달리기·점프와 거리 증가, feel checkbox 5개 true,
  error overlay `display:none`을 확인했다.

Android WebView 경로는 이 수용에 필요하지 않아 실행하지 않았다. 선택 경로로 계속 보존한다.
