### Task 10: 웹뷰 미니앱 2 — 자동화 이식 (주입→전송→폴링→저장)

**Files:**
- Modify: `app/app/src/main/java/com/gameforge/spriteapp/MainActivity.java`

**Interfaces:**
- Consumes: Task 9의 뼈대 (`statusView/promptInput/generateButton/webView/status()`).
- Produces: [생성] 버튼 → 기기 `Download/sprite_YYYYMMDD_HHmmss.png`. **forge pull(Task 5)의 `sprite_*.png` 글롭과 파일명 계약.** JS 브리지 이름 `GameForgeBridge`.
- 흐름: baseline(기존 이미지 src 기록) → 프롬프트 주입 → 전송 → 3초 간격 폴링(최신 turn에 새 대형 이미지 & stop 버튼 사라짐) → blob/data는 브리지 base64 저장, https는 DownloadManager(쿠키 포함) → 완료. 타임아웃 5분. 자동 재시도 없음(간이).

- [ ] **Step 1: import 확장 + 필드/상수 추가**

import 블록을 다음으로 교체:
```java
import android.app.Activity;
import android.app.DownloadManager;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.util.Base64;
import android.util.Log;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
```

클래스 필드에 추가 (`WebView webView;` 아래):
```java
    static final String TAG = "GameForgeSprite";
    static final long POLL_MS = 3000;
    static final long TIMEOUT_MS = 5 * 60 * 1000;   // 생성 대기 타임아웃 5분 (PIPELINE.md §2.1)
    final Handler handler = new Handler(Looper.getMainLooper());
    boolean missionRunning = false;
    long deadline = 0;
```

`onCreate`에서 버튼 연결 — `root.addView(generateButton);` 아래에:
```java
        generateButton.setOnClickListener(v -> startGeneration());
```
`configureWebView()`의 `webView.setWebViewClient(...)` 위에:
```java
        webView.addJavascriptInterface(new GameForgeBridge(), "GameForgeBridge");
```

- [ ] **Step 2: 미션 흐름 메서드 추가 (클래스 끝, `status()` 아래)**

```java
    // ---------- 미션 흐름: baseline → 주입 → 전송 → 폴링 → 저장 ----------

    private void startGeneration() {
        if (missionRunning) { status("이미 진행 중입니다"); return; }
        String prompt = promptInput.getText().toString().trim();
        if (prompt.isEmpty()) { status("프롬프트가 비어 있습니다"); return; }
        missionRunning = true;
        deadline = SystemClock.uptimeMillis() + TIMEOUT_MS;
        webView.evaluateJavascript(buildBaselineJs(), baseline -> {
            status("기준 기록: " + baseline);
            webView.evaluateJavascript(buildPromptInjectionJs(prompt), result -> {
                if (result != null && result.contains("prompt-injected")) {
                    handler.postDelayed(this::sendPrompt, 600);
                } else {
                    fail("프롬프트 주입 실패: " + result);
                }
            });
        });
    }

    private void sendPrompt() {
        webView.evaluateJavascript(buildSendJs(), result -> {
            status("전송: " + result + " — 생성 대기");
            handler.postDelayed(this::pollForImage, POLL_MS);
        });
    }

    private void pollForImage() {
        if (!missionRunning) return;
        if (SystemClock.uptimeMillis() > deadline) { fail("타임아웃(5분)"); return; }
        webView.evaluateJavascript(buildImagePollJs(), value -> {
            boolean found = false, busy = false;
            try {
                JSONObject o = new JSONObject(unwrapJsString(value));
                found = o.optBoolean("found");
                busy = o.optBoolean("busy");
            } catch (Exception e) {
                Log.w(TAG, "poll parse: " + value, e);
            }
            if (found) { grabImage(); return; }
            status(busy ? "생성 중…" : "대기 중…");
            handler.postDelayed(this::pollForImage, POLL_MS);
        });
    }

    private void grabImage() {
        String name = "sprite_" + new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US)
                .format(new Date()) + ".png";
        webView.evaluateJavascript(buildImageGrabJs(name), result ->
                status("이미지 저장 요청: " + result));
    }

    private void fail(String message) {
        missionRunning = false;
        status("실패: " + message);
    }

    private void succeed(String where) {
        missionRunning = false;
        status("완료: " + where + " — PC에서 forge pull 하세요");
        Toast.makeText(this, "저장 완료", Toast.LENGTH_SHORT).show();
    }
```

- [ ] **Step 3: JS 빌더 추가 (이식 코드 — 클래스 끝에)**

```java
    // ---------- JS 빌더: webviewtestbed 이식 ----------

    /** 미션 시작 시점의 이미지 src 집합을 페이지 전역에 기록 (신규 이미지 판별 기준) */
    private String buildBaselineJs() {
        return "(function(){"
                + "window.__gfBaseline=new Set([...document.images]"
                + ".map(i=>i.currentSrc||i.src||'').filter(Boolean));"
                + "return 'baseline:'+window.__gfBaseline.size;"
                + "})();";
    }

    /** webviewtestbed buildPromptInjectionJs 그대로 이식 */
    private String buildPromptInjectionJs(String prompt) {
        String escaped = jsTemplate(prompt);
        return "(function(){"
                + "const text=`" + escaped + "`;"
                + "function visible(el){if(!el){return false;}const r=el.getBoundingClientRect();const s=getComputedStyle(el);return r.width>0&&r.height>0&&r.bottom>0&&r.right>0&&r.top<window.innerHeight&&r.left<window.innerWidth&&s.visibility!=='hidden'&&s.display!=='none';}"
                + "function pickEditor(){const selectors=['#prompt-textarea','[data-testid=\"composer-text-input\"]','textarea','[contenteditable=\"true\"]','[role=\"textbox\"]'];for(const q of selectors){const list=[...document.querySelectorAll(q)].filter(visible);if(list.length){return list[list.length-1];}}return null;}"
                + "function fire(el,type){try{el.dispatchEvent(new InputEvent(type,{bubbles:true,cancelable:true,inputType:'insertText',data:text}));}catch(e){el.dispatchEvent(new Event(type,{bubbles:true,cancelable:true}));}}"
                + "const el=pickEditor();"
                + "if(!el){return JSON.stringify({status:'no-editor'});}"
                + "el.focus();"
                + "if('value' in el){let proto=Object.getPrototypeOf(el);let desc=null;while(proto&&!desc){desc=Object.getOwnPropertyDescriptor(proto,'value');proto=Object.getPrototypeOf(proto);}if(desc&&desc.set){desc.set.call(el,text);}else{el.value=text;}fire(el,'beforeinput');fire(el,'input');el.dispatchEvent(new Event('change',{bubbles:true}));}"
                + "else{const sel=window.getSelection();const range=document.createRange();el.innerHTML='';range.selectNodeContents(el);range.collapse(true);sel.removeAllRanges();sel.addRange(range);fire(el,'beforeinput');let inserted=false;try{inserted=document.execCommand&&document.execCommand('insertText',false,text);}catch(e){}if(!inserted){el.textContent=text;}fire(el,'input');el.dispatchEvent(new KeyboardEvent('keyup',{key:' ',bubbles:true}));}"
                + "const now=('value' in el)?el.value:(el.innerText||el.textContent||'');"
                + "const ok=now.length>0&&(now.indexOf(text.slice(0,Math.min(30,text.length)))>=0||text.indexOf(now.slice(0,Math.min(30,now.length)))>=0);"
                + "return JSON.stringify({status:ok?'prompt-injected':'prompt-empty',tag:el.tagName,role:el.getAttribute('role')||'',textLen:text.length,editorTextLen:now.length});"
                + "})();";
    }

    /** webviewtestbed buildSendJs('button') 이식 */
    private String buildSendJs() {
        return "(function(){"
                + "function visible(el){const r=el.getBoundingClientRect();const s=getComputedStyle(el);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none';}"
                + "const buttons=[...document.querySelectorAll('button')].filter(visible);"
                + "let btn=buttons.find(b=>!b.disabled&&(b.getAttribute('data-testid')==='send-button'||/send|보내기|전송/i.test(b.innerText||b.ariaLabel||b.title||b.getAttribute('aria-label')||'')));"
                + "if(!btn){btn=buttons.filter(b=>!b.disabled).map(b=>({b,r:b.getBoundingClientRect()}))"
                + ".filter(x=>x.r.bottom>window.innerHeight*0.55&&x.r.right>window.innerWidth*0.55).sort((a,b)=>b.r.right-a.r.right)[0]?.b;}"
                + "if(btn){btn.click();return 'clicked-send-button';}"
                + "return 'no-enabled-send';"
                + "})();";
    }

    /** 최신 turn만 읽기: webviewtestbed __androidWtbTurns 캐시 + lastAssistantNode 역순 탐색 이식.
     *  busy 판정(stop 버튼)과 baseline 밖의 새 대형 이미지 탐지를 결합. */
    private String buildImagePollJs() {
        return "(function(){"
                + "const assistantSelector='[data-message-author-role=\"assistant\"], article';"
                + "function lastAssistantNode(){"
                + " let cont=window.__androidWtbTurns;"
                + " if(!cont||!cont.isConnected){const any=document.querySelector(assistantSelector);cont=any?(any.closest('main')||any.parentElement):null;window.__androidWtbTurns=cont;}"
                + " function lastMatch(root){if(!root){return null;}if(root.matches&&root.matches(assistantSelector)){return root;}const list=root.querySelectorAll?root.querySelectorAll(assistantSelector):[];return list.length?list[list.length-1]:null;}"
                + " for(let el=cont&&cont.lastElementChild;el;el=el.previousElementSibling){const hit=lastMatch(el);if(hit){return hit;}}"
                + " const all=document.querySelectorAll(assistantSelector);return all.length?all[all.length-1]:null;"
                + "}"
                + "const baseline=window.__gfBaseline||new Set();"
                + "const busy=[...document.querySelectorAll('button')].some(b=>/stop|중지|정지/i.test(b.innerText||b.ariaLabel||b.title||b.getAttribute('aria-label')||''));"
                + "const node=lastAssistantNode();"
                + "const imgs=node?[...node.querySelectorAll('img')]:[];"
                + "const hits=imgs.map(img=>({src:img.currentSrc||img.src||'',area:img.naturalWidth*img.naturalHeight,w:img.naturalWidth}))"
                + ".filter(x=>x.src&&!baseline.has(x.src)&&x.area>9000&&x.w>=256&&!/avatar|icon|logo/i.test(x.src))"
                + ".sort((a,b)=>b.area-a.area);"
                + "if(hits.length&&!busy){window.__gfFoundSrc=hits[0].src;"
                + " return JSON.stringify({found:true,busy:false});}"
                + "return JSON.stringify({found:false,busy:busy,imgCount:imgs.length});"
                + "})();";
    }

    /** webviewtestbed buildDownloadProbeJs의 saveUrl 패턴 이식:
     *  blob/data → 브리지 base64, https → DownloadManager(쿠키 포함) */
    private String buildImageGrabJs(String fileName) {
        String safeName = jsString(fileName);
        return "(function(){"
                + "const src=window.__gfFoundSrc;"
                + "if(!src){return 'no-src';}"
                + "const name='" + safeName + "';"
                + "if(src.startsWith('blob:')){fetch(src).then(r=>r.blob()).then(b=>{const reader=new FileReader();reader.onloadend=()=>GameForgeBridge.saveBase64File(reader.result,name,b.type||'image/png');reader.readAsDataURL(b);}).catch(e=>GameForgeBridge.onEvent('grab-error',String(e)));return 'blob-save-started';}"
                + "if(src.startsWith('data:')){GameForgeBridge.saveBase64File(src,name,'image/png');return 'data-save-started';}"
                + "if(/^https?:/i.test(src)){GameForgeBridge.requestHttpDownload(src,name,'image/png');return 'http-download-requested';}"
                + "return 'unsupported:'+src.slice(0,32);"
                + "})();";
    }
```

- [ ] **Step 4: 브리지 + 저장 유틸 추가 (이식 코드 — 클래스 끝에)**

```java
    // ---------- 브리지/저장: webviewtestbed TestBridge·writeBase64ToDownloads 이식 ----------

    private class GameForgeBridge {
        @JavascriptInterface
        public void onEvent(String kind, String payload) {
            runOnUiThread(() -> status(kind + ": " + payload));
        }

        @JavascriptInterface
        public void saveBase64File(String dataUrl, String suggestedName, String mimeType) {
            try {
                Uri uri = writeBase64ToDownloads(dataUrl, suggestedName, mimeType);
                runOnUiThread(() -> succeed("Download/" + suggestedName + " (" + uri + ")"));
            } catch (Exception error) {
                Log.e(TAG, "save failed", error);
                runOnUiThread(() -> fail("저장 실패: " + error.getMessage()));
            }
        }

        @JavascriptInterface
        public void requestHttpDownload(String url, String suggestedName, String mimeType) {
            runOnUiThread(() -> {
                try {
                    DownloadManager.Request request =
                            new DownloadManager.Request(Uri.parse(url));
                    request.setTitle(suggestedName);
                    request.setMimeType(mimeType);
                    String cookie = CookieManager.getInstance().getCookie(url);
                    if (cookie != null) request.addRequestHeader("Cookie", cookie);
                    request.addRequestHeader("User-Agent",
                            webView.getSettings().getUserAgentString());
                    request.setDestinationInExternalPublicDir(
                            Environment.DIRECTORY_DOWNLOADS, suggestedName);
                    request.setNotificationVisibility(
                            DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    DownloadManager dm = (DownloadManager)
                            getSystemService(Context.DOWNLOAD_SERVICE);
                    dm.enqueue(request);
                    succeed("DownloadManager 큐 등록: " + suggestedName);
                } catch (Exception error) {
                    fail("다운로드 요청 실패: " + error.getMessage());
                }
            });
        }
    }

    /** webviewtestbed writeBase64ToDownloads 그대로 이식 (minSdk 29라 RELATIVE_PATH 분기 불필요) */
    private Uri writeBase64ToDownloads(String dataUrl, String suggestedName,
                                       String mimeType) throws Exception {
        int comma = dataUrl.indexOf(',');
        if (comma < 0) throw new IllegalArgumentException("Invalid data URL");
        String header = dataUrl.substring(0, comma);
        String base64Payload = dataUrl.substring(comma + 1);
        String resolvedMime = mimeType == null || mimeType.isEmpty()
                ? header.replace("data:", "").split(";")[0] : mimeType;
        if (resolvedMime.isEmpty()) resolvedMime = "application/octet-stream";
        String extension = MimeTypeMap.getSingleton().getExtensionFromMimeType(resolvedMime);
        String fileName = safeFileName(suggestedName,
                "sprite_" + System.currentTimeMillis());
        if (extension != null && !fileName.endsWith("." + extension))
            fileName += "." + extension;
        byte[] bytes = Base64.decode(base64Payload.getBytes(StandardCharsets.UTF_8),
                Base64.DEFAULT);
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, fileName);
        values.put(MediaStore.MediaColumns.MIME_TYPE, resolvedMime);
        values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
        ContentResolver resolver = getContentResolver();
        Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (uri == null) throw new IllegalStateException("Could not create download row");
        try (OutputStream output = resolver.openOutputStream(uri)) {
            if (output == null) throw new IllegalStateException("Could not open output stream");
            output.write(bytes);
        }
        return uri;
    }

    // ---------- 문자열 유틸: webviewtestbed 그대로 이식 ----------

    private String jsTemplate(String text) {
        return text == null ? "" : text
                .replace("\\", "\\\\").replace("`", "\\`").replace("$", "\\$")
                .replace("\r", "\\r").replace("\n", "\\n");
    }

    private String jsString(String text) {
        return text == null ? "" : text
                .replace("\\", "\\\\").replace("'", "\\'")
                .replace("\r", "\\r").replace("\n", "\\n");
    }

    private String unwrapJsString(String value) throws JSONException {
        if (value == null || "null".equals(value)) return "{}";
        return new JSONArray("[" + value + "]").getString(0);
    }

    private String safeFileName(String name, String fallback) {
        String source = (name == null || name.trim().isEmpty()) ? fallback : name.trim();
        String safe = source.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]+", "_");
        while (safe.contains("..")) safe = safe.replace("..", ".");
        if (safe.isEmpty()) safe = fallback == null || fallback.isEmpty() ? "download" : fallback;
        return safe;
    }
```

- [ ] **Step 5: 빌드 + 설치**

Run: `cd /c/Users/SAMSUNG/Documents/Codex/GameForge/app && ./gradlew assembleDebug && adb install -r app/build/outputs/apk/debug/app-debug.apk`
Expected: `BUILD SUCCESSFUL` + `Success`

- [ ] **Step 6: 기기 수동 검증 (사람 개입 필요)**

사용자가 수행: ① 앱 실행 → chatgpt.com 로그인(최초 1회) ② 프롬프트 확인 후 [생성] ③ 상태가 `기준 기록 → 전송 → 생성 중… → 완료`로 진행 ④ 폰 Download/에 `sprite_*.png` 생성 확인.
실패 시 확인 순서: 주입 실패(로그인 화면인지) → 전송 실패(send 버튼 셀렉터) → 폴링 무한 대기(이미지 미생성 or naturalWidth 미충족) → 저장 실패(status 메시지).

---

