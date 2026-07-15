# Task 10 bounded source map

## 범위와 우선순위

- 대조 문서: `task-10-design-notes.md`, `task-10-brief.md`.
- 검증 원본: `2026-06-15/webview-test-webview-3-webview-google/app/src/main/java/com/example/webviewtestbed/MainActivity.java`.
- 구현 대상: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java` 한 파일.
- 우선순위는 `PIPELINE.md` / `preflight-corrections.md` > 설계 노트 > 기존 브리프 > 원본 구현 순이다. 원본은 검증된 DOM/다운로드 패턴의 출처이지 GameForge 보안·저장 계약 그 자체가 아니다.

## 원본 메서드/라인 지도

| GameForge 목적 | 원본 범위 | 재사용할 핵심 | 반드시 바꿀 점 |
|---|---:|---|---|
| WebView 연결 | `configureWebView` 431–443 | bridge → `WebViewClient` → `WebChromeClient` → `setDownloadListener` 연결 순서 | 원본의 dual WebView 분기를 제거하고 Task 9의 WebView **1개**에 `GameForgeBridge` / `SpriteDownloadListener`를 한 번만 설정 |
| 프롬프트 주입 | `buildPromptInjectionJs` 2594–2610 | visible editor 탐색, native `value` setter, `beforeinput`/`input`/`change`, contenteditable fallback, 주입 후 텍스트 확인 | GameForge prompt만 주입. JS 결과를 JSON/정확한 status로 parse하고 `prompt-injected` 외은 미션 즉시 종료 |
| 전송 | `buildSendJs` 2706–2720 | visible·enabled send button 우선 탐색, `clicked-send-button` / `no-enabled-send` 결과 | 원본의 `mode`/Enter 실험 분기 제거. Java에서 **정확히** `clicked-send-button`일 때만 poll 시작; null/파싱/전송 실패는 `finishFailure` |
| turn cache / snapshot | `captureSnapshot` 2987–2989, `buildSnapshotJs` 2991–3011, `parseSnapshot` 3014–3022 | `window.__androidWtbTurns` cache, `isConnected` 재확인, 마지막 child부터 역순으로 latest assistant turn 탐색, `unwrapJsString` + JSON parse | baseline 이후 latest assistant turn **하나**만 폴링. busy/stop은 latest turn의 visible control 우선, 그 다음 visible composer만; 숨은 과거 stop은 무시. parse 오류를 계속 대기로 숨기지 않음 |
| 원본 다운로드 control 우선 탐색 | `buildDownloadProbeJs` 2941–2973 | visible link/button label, `href`/`download`, blob/data/http `saveUrl`, 버튼 click, 대형 preview fallback | 원본은 페이지 전역을 탐색하므로 그대로 사용 금지. latest assistant turn으로 범위를 제한하고 **원본 link/download control → listener 대기 → 새 link 재조사 → latest preview fallback** 순서로 단순화 |
| 안전 파일명 패턴 | `safeFileName` 3428–3438 | 경로/제어 문자 제거 개념 | JS/HTTP/MIME이 준 이름은 사용하지 않음. Java가 미션 시작 시 생성한 유일한 `sprite_yyyyMMdd_HHmmss.png`만 최종 이름으로 사용 |
| blob 인출 | `saveBlobUrl` 3458–3469; `buildDownloadProbeJs` 내 `FileReader.readAsDataURL` 2954 | top frame `fetch` → `Blob` → `FileReader.readAsDataURL` → bridge callback | bridge 이름을 `GameForgeBridge`로 변경. mission id/nonce/phase 검증, fetch/reader 실패 callback 필수. JS 파일명/MIME은 신뢰하지 않음 |
| HTTP 요청 | `downloadHttpUrl` 3494–3509 | `DownloadManager.Request`, User-Agent, `CookieManager.getCookie(url)` 헤더 | 공개 Downloads에 원본 바이트를 바로 쓰지 않고 앱 전용 staging으로 enqueue. enqueue 직후 성공 금지; completion broadcast → status/query → decode → PNG publish 후에만 성공 |
| 원본 base64 write | `writeBase64ToDownloads` 3525–3564 | data URL payload 분리, Base64 decode, MediaStore pending row 쓰기 형태 | **그대로 이식 금지.** 원본은 MIME 확장자를 덧붙이고 원본 bytes를 저장하여 `.png.webp`/비-PNG 가능. bounded decode → Bitmap → PNG 재인코딩 → signature/bounds 재검증 → `IS_PENDING=0`으로 교체 |
| navigation | `TestWebViewClient.shouldOverrideUrlLoading` 3816–3830 | main-frame navigation 가로채기 hook | 원본은 모든 http(s)를 허용하고 기타 scheme을 외부 앱으로 보냄. GameForge는 HTTPS + 신뢰 host `chatgpt.com` 하위, `auth.openai.com` 하위, 정확한 `auth0.openai.com`만 main frame에 허용; 나머지는 외부 실행 없이 차단. `onPageStarted`/page error/render process gone에서도 같은 계약 |
| DownloadListener | `TestDownloadListener` 4025–4040 | `onDownloadStart(url, userAgent, contentDisposition, mimeType, contentLength)`에서 blob/data/http 분기 | `SpriteDownloadListener` 하나로 단순화. 활성 미션에서만 `claimSource` 후 `routeSource`; 미션 밖 임의 다운로드는 저장하지 않음 |
| bridge thread handoff | 원본 bridge callback 4053–4079 | `@JavascriptInterface` 입력을 `runOnUiThread`/Handler로 복귀 | Java가 만든 nonce + 현재 mission id/phase가 맞을 때만 수락. stale callback은 무시; 정상 종단 오류는 반드시 `finishFailure` |
| base64 bridge | `saveBase64File` 4105–4127 | bridge 성공/실패 callback을 UI thread에 전달하는 형태 | 원본 `suggestedName`/`mimeType` 신뢰 과 public write를 제거. worker의 공통 `transcodeAndPublishPng` 결과로만 `finishSuccess` |

## GameForge 목표 흐름

```text
startGeneration
  → trusted top-level URL + prompt 검사
  → Mission{id, nonce, deadline, exactFinalName, phase} 생성
  → buildBaselineJs
  → buildPromptInjectionJs
  → buildSendJs (clicked-send-button만 성공)
  → 3초 poll: latest assistant turn + baseline 밖 새 대형 image + visible busy 종료
  → latest turn의 원본 link/button 우선, preview는 최후 fallback
  → claimSource(최초 1개)
     ├─ blob/data → nonce bridge → bounded bytes
     └─ http(s) → cookie/UA staging DownloadManager → completion receiver → bounded bytes
  → Bitmap decode/bounds 검증 → PNG 재인코딩 → MediaStore pending
  → PNG signature/bounds 재검증 → publish
  → finishSuccess
```

## 원본에서 제거할 범위

- dual WebView, 사진 첨부/file chooser, voice/mic, batch/strategy, Enter 전송 실험, 텍스트 다운로드, 외부 app navigation.
- 페이지 전역의 이미지/버튼 탐색, 과거 turn의 stop/button/image, JS가 준 MIME/파일명.
- HTTP enqueue 즉시 `succeed()`, 원본 bytes 직접 공개 Downloads 저장, MIME 확장자 자동 덧붙임.

## 구현 전 필수 교정 체크

1. 모든 JS/Handler/DownloadManager/worker callback은 선행으로 `isCurrent(missionId)`를 검사한다.
2. `finishFailure`/`finishSuccess`는 timeout, poll, staging, pending MediaStore row를 정리하고 `missionRunning=false`, `activeMission=null`, 버튼 활성화를 단일 경로로 수행한다.
3. `no-src`, unsupported scheme, send/poll parse/blob fetch/base64/HTTP/decode/write/verify 실패가 모두 재시도 가능한 유휴 상태로 끝난다.
4. 최종 성공 산출물은 실제 PNG bytes, `image/png`, 정확한 `Download/sprite_YYYYMMDD_HHmmss.png`이다.
5. top-level 신뢰 URL에서만 JS 주입·source 획득을 수행하고 WebView는 Task 9 인스턴스 하나를 끝까지 재사용한다.

이 문서 작성 중 생산 코드, 빌드, APK, 기기 상태는 변경하지 않았다.
