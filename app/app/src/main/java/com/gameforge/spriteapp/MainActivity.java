package com.gameforge.spriteapp;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Insets;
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
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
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

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.SecureRandom;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * GameForge 스프라이트 생성 미니앱.
 *
 * <p>Task 9에서 만든 단일 WebView를 재사용하며, 한 미션의 비동기 작업은 Mission id와
 * nonce로 격리한다. 모든 이미지 입력은 bounded Bitmap decode 후 실제 PNG로 다시 인코딩한다.</p>
 */
public class MainActivity extends Activity {
    private static final String TAG = "GameForgeSprite";
    private static final String CHATGPT_URL = "https://chatgpt.com/";
    private static final String STATE_PROMPT = "state_prompt";
    private static final String STATE_STATUS = "state_status";
    private static final long INVALID_DOWNLOAD_ID = -1L;
    private static final long ORIGINAL_CONTROL_WAIT_MS = 1500L;
    private static final long DOWNLOAD_STATUS_POLL_MS = 1000L;

    static final long POLL_MS = 3000L;
    static final long TIMEOUT_MS = 5 * 60 * 1000L;
    static final int MAX_ENCODED_BYTES = 32 * 1024 * 1024;
    static final int MAX_IMAGE_EDGE = 8192;
    static final long MAX_IMAGE_PIXELS = 16L * 1024 * 1024;
    private static final long BITMAP_BYTES_PER_PIXEL = 4L;
    private static final long MIN_DECODE_HEADROOM_BYTES = 16L * 1024 * 1024;
    private static final byte[] PNG_SIGNATURE = new byte[] {
            (byte) 0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a
    };

    static final String DEFAULT_PROMPT =
            "2D 횡스크롤 게임용 캐릭터 스프라이트 시트를 만들어줘.\n\n"
                    + "캐릭터: 파란 모자를 쓴 꼬마 탐험가\n\n"
                    + "정확한 출력 규칙:\n"
                    + "- 같은 캐릭터의 4열 × 4행, 총 16프레임\n"
                    + "- 격자선, 셀 테두리, 가이드선은 절대 그리지 말 것\n"
                    + "- 프레임 사이에는 넓고 완전히 비어 있는 순수 흰색(#FFFFFF) 가터를 둘 것\n"
                    + "- 고정 카메라, 모든 프레임에서 동일한 캐릭터 크기·비율·픽셀 밀도\n"
                    + "- 골반(root)을 셀 안의 같은 상대 좌표에 유지\n"
                    + "- 그림자, 바닥선, 플랫폼, 파티클, 텍스트, 번호, 색상 마커 없음\n"
                    + "- 픽셀아트 스타일, 완전한 전신, 오른쪽을 향함\n"
                    + "- 1행: idle(제자리 숨쉬기) 4프레임\n"
                    + "- 2~3행: run(달리기 사이클) 8프레임\n"
                    + "- 4행: jump(웅크림→도약 자세→체공 자세→착지) 4프레임\n"
                    + "- 점프의 실제 위아래 이동은 게임 물리가 담당하므로, 캐릭터 전체를 셀 안에서 위아래로 옮기지 말고 골반 위치를 고정한 채 포즈만 바꿀 것\n"
                    + "- 각 포즈는 셀 중앙의 충분한 여백 안에 완전히 포함\n"
                    + "- 출력은 한 장의 정사각형 PNG 스프라이트 시트";

    TextView statusView;
    EditText promptInput;
    Button generateButton;
    WebView webView;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final SecureRandom secureRandom = new SecureRandom();
    private final GameForgeBridge gameForgeBridge = new GameForgeBridge();
    private DownloadManager downloadManager;
    private Mission activeMission;
    private long nextMissionId = 1L;
    private long nextNameEpochMillis;
    private boolean missionRunning = false;
    private boolean receiverRegistered = false;
    private boolean destroyed = false;
    private boolean rendererGone = false;

    private enum Phase {
        BASELINE,
        INJECTING,
        SENDING,
        POLLING,
        ACQUIRING,
        DOWNLOADING,
        TRANSCODING,
        PUBLISHING
    }

    private static final class Mission {
        final long id;
        final String nonce;
        final long deadlineUptime;
        final String finalName;
        Phase phase = Phase.BASELINE;
        boolean sourceClaimed;
        long pendingDownloadId = INVALID_DOWNLOAD_ID;
        Uri pendingPublishUri;
        String pendingStagingName;
        File pendingPngFile;

        Mission(long id, String nonce, long deadlineUptime, String finalName) {
            this.id = id;
            this.nonce = nonce;
            this.deadlineUptime = deadlineUptime;
            this.finalName = finalName;
        }
    }

    private static final class TranscodedPng {
        final File file;
        final int width;
        final int height;

        TranscodedPng(File file, int width, int height) {
            this.file = file;
            this.width = width;
            this.height = height;
        }
    }

    private final BroadcastReceiver downloadReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (!DownloadManager.ACTION_DOWNLOAD_COMPLETE.equals(intent.getAction())) {
                return;
            }
            long downloadId = intent.getLongExtra(
                    DownloadManager.EXTRA_DOWNLOAD_ID,
                    INVALID_DOWNLOAD_ID);
            handleDownloadComplete(downloadId);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = buildUi(savedInstanceState);
        setContentView(root);
        applySystemBarInsets(root);

        downloadManager = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
        configureWebView();
        installNavigationPolicy();
        installDownloadHandling();
        installGenerateAction();
        registerDownloadReceiver();
        cleanupStaleDownloadStaging();
        webView.loadUrl(CHATGPT_URL);
    }

    private LinearLayout buildUi(Bundle savedInstanceState) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.WHITE);

        statusView = new TextView(this);
        statusView.setText(savedInstanceState == null
                ? getString(R.string.status_ready)
                : savedInstanceState.getString(STATE_STATUS, getString(R.string.status_ready)));
        statusView.setTextColor(Color.rgb(32, 35, 42));
        statusView.setPadding(dp(16), dp(12), dp(16), dp(8));
        root.addView(statusView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));

        promptInput = new EditText(this);
        promptInput.setText(savedInstanceState == null
                ? DEFAULT_PROMPT
                : savedInstanceState.getString(STATE_PROMPT, DEFAULT_PROMPT));
        promptInput.setMinLines(3);
        promptInput.setMaxLines(5);
        promptInput.setPadding(dp(16), dp(8), dp(16), dp(8));
        root.addView(promptInput, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));

        generateButton = new Button(this);
        generateButton.setText(R.string.generate);
        root.addView(generateButton, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));

        webView = new WebView(this);
        root.addView(webView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                0,
                1f));
        return root;
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    /** Applies platform WindowInsets so targetSdk 35 edge-to-edge does not cover the UI. */
    @SuppressWarnings("deprecation")
    private void applySystemBarInsets(View root) {
        root.setOnApplyWindowInsetsListener((view, windowInsets) -> {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                Insets bars = windowInsets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            } else {
                view.setPadding(
                        windowInsets.getSystemWindowInsetLeft(),
                        windowInsets.getSystemWindowInsetTop(),
                        windowInsets.getSystemWindowInsetRight(),
                        windowInsets.getSystemWindowInsetBottom());
            }
            return windowInsets;
        });
        root.requestApplyInsets();
    }

    /** Configures only the capabilities required by ChatGPT and installs the single bridge. */
    @SuppressLint("SetJavaScriptEnabled")
    @SuppressWarnings("deprecation")
    private void configureWebView() {
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        settings.setSafeBrowsingEnabled(true);

        CookieManager cookieManager = CookieManager.getInstance();
        cookieManager.setAcceptCookie(true);
        cookieManager.setAcceptThirdPartyCookies(webView, true);
        webView.addJavascriptInterface(gameForgeBridge, "GameForgeBridge");
        webView.setWebChromeClient(new WebChromeClient());
    }

    /** Keeps top-level navigation on the exact trusted HTTPS host set. */
    void installNavigationPolicy() {
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(
                    WebView view,
                    WebResourceRequest request) {
                if (!request.isForMainFrame()) {
                    return false;
                }
                Uri uri = request.getUrl();
                if ("https".equalsIgnoreCase(uri.getScheme())
                        && isTrustedHost(uri.getHost())) {
                    return false;
                }
                handleNavigationFailure("차단된 외부 이동: " + safeDisplayUri(uri));
                return true;
            }

            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                super.onPageStarted(view, url, favicon);
                if (!isTrustedUrl(url)) {
                    view.stopLoading();
                    handleNavigationFailure("신뢰하지 않는 페이지 이동: " + safeDisplayUrl(url));
                }
            }

            @Override
            public void onReceivedError(
                    WebView view,
                    WebResourceRequest request,
                    WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request.isForMainFrame()) {
                    handleNavigationFailure(
                            "페이지 로드 실패: " + String.valueOf(error.getDescription()));
                }
            }

            @Override
            public void onReceivedHttpError(
                    WebView view,
                    WebResourceRequest request,
                    WebResourceResponse errorResponse) {
                super.onReceivedHttpError(view, request, errorResponse);
                if (request.isForMainFrame()) {
                    handleNavigationFailure(
                            "페이지 HTTP 오류: " + errorResponse.getStatusCode());
                }
            }

            @Override
            public boolean onRenderProcessGone(
                    WebView view,
                    RenderProcessGoneDetail detail) {
                handleRenderProcessGone(view, detail.didCrash());
                return true;
            }
        });
    }

    private void handleRenderProcessGone(WebView deadWebView, boolean didCrash) {
        if (rendererGone) {
            return;
        }
        rendererGone = true;
        handler.removeCallbacksAndMessages(null);

        Mission mission = activeMission;
        if (mission != null) {
            cleanupMissionResources(mission, false);
        }
        activeMission = null;
        missionRunning = false;
        generateButton.setEnabled(false);

        String message = "WebView 렌더 프로세스가 종료되었습니다"
                + (didCrash ? " (crash)" : "")
                + " — 앱을 다시 실행해 주세요";
        status(message);
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();

        if (webView == deadWebView) {
            webView = null;
        }
        if (deadWebView != null) {
            try {
                deadWebView.setDownloadListener(null);
                deadWebView.removeJavascriptInterface("GameForgeBridge");
                deadWebView.setWebChromeClient(null);
                deadWebView.setWebViewClient(null);
                if (deadWebView.getParent() instanceof ViewGroup) {
                    ((ViewGroup) deadWebView.getParent()).removeView(deadWebView);
                }
                deadWebView.destroy();
            } catch (RuntimeException error) {
                Log.w(TAG, "dead WebView cleanup failed", error);
            }
        }
        finish();
    }

    private boolean isTrustedHost(String rawHost) {
        if (rawHost == null) {
            return false;
        }
        String host = rawHost.toLowerCase(Locale.ROOT);
        return host.equals("chatgpt.com")
                || host.endsWith(".chatgpt.com")
                || host.equals("auth.openai.com")
                || host.endsWith(".auth.openai.com")
                || host.equals("auth0.openai.com");
    }

    private boolean isTrustedUrl(String rawUrl) {
        if (rawUrl == null || rawUrl.trim().isEmpty()) {
            return false;
        }
        try {
            Uri uri = Uri.parse(rawUrl);
            return "https".equalsIgnoreCase(uri.getScheme())
                    && isTrustedHost(uri.getHost());
        } catch (RuntimeException error) {
            return false;
        }
    }

    private boolean isTrustedTopLevelUrl() {
        return webView != null && isTrustedUrl(webView.getUrl());
    }

    private String safeDisplayUri(Uri uri) {
        String host = uri == null ? null : uri.getHost();
        return host == null ? "알 수 없는 주소" : host;
    }

    private String safeDisplayUrl(String url) {
        try {
            return safeDisplayUri(Uri.parse(url));
        } catch (RuntimeException error) {
            return "알 수 없는 주소";
        }
    }

    private void handleNavigationFailure(String message) {
        Mission mission = activeMission;
        if (mission != null) {
            finishFailure(mission.id, message);
        } else {
            status(message);
        }
    }

    /** Installs the verified listener exactly once on the Task 9 WebView. */
    void installDownloadHandling() {
        webView.setDownloadListener(new SpriteDownloadListener());
    }

    private void installGenerateAction() {
        generateButton.setOnClickListener(ignored -> startGeneration());
    }

    @SuppressWarnings("deprecation")
    private void registerDownloadReceiver() {
        IntentFilter filter = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(downloadReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(downloadReceiver, filter);
        }
        receiverRegistered = true;
    }

    private void startGeneration() {
        if (missionRunning || activeMission != null) {
            status("이미 진행 중입니다");
            return;
        }
        String prompt = promptInput.getText().toString().trim();
        if (prompt.isEmpty()) {
            status("프롬프트가 비어 있습니다");
            return;
        }
        if (!isTrustedTopLevelUrl()) {
            status("실패: ChatGPT/OpenAI 신뢰 페이지에서만 생성할 수 있습니다");
            return;
        }

        final String finalName;
        try {
            finalName = createUniqueFinalName();
        } catch (Exception error) {
            status("실패: 출력 이름 준비 오류: " + errorMessage(error));
            return;
        }

        long id = nextMissionId++;
        Mission mission = new Mission(
                id,
                createNonce(),
                SystemClock.uptimeMillis() + TIMEOUT_MS,
                finalName);
        activeMission = mission;
        missionRunning = true;
        generateButton.setEnabled(false);
        status("기준 이미지 기록 중…");
        scheduleMissionTimeout(id);
        evaluateTrusted(id, buildBaselineJs(), value -> handleBaselineResult(id, prompt, value));
    }

    private String createNonce() {
        byte[] bytes = new byte[24];
        secureRandom.nextBytes(bytes);
        return Base64.encodeToString(
                bytes,
                Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    private boolean isCurrent(long missionId) {
        return !destroyed
                && activeMission != null
                && activeMission.id == missionId
                && missionRunning;
    }

    private boolean ensureMissionActive(long missionId, String stage) {
        if (!isCurrent(missionId)) {
            return false;
        }
        Mission mission = activeMission;
        if (mission == null) {
            return false;
        }
        if (SystemClock.uptimeMillis() >= mission.deadlineUptime) {
            finishFailure(missionId, "타임아웃(5분): " + stage);
            return false;
        }
        if (!isTrustedTopLevelUrl()) {
            finishFailure(missionId, "신뢰 페이지 이탈: " + stage);
            return false;
        }
        return true;
    }

    private void scheduleMissionTimeout(long missionId) {
        Mission mission = activeMission;
        if (mission == null || mission.id != missionId) {
            return;
        }
        handler.postAtTime(
                () -> {
                    if (isCurrent(missionId)) {
                        finishFailure(missionId, "타임아웃(5분)");
                    }
                },
                mission,
                mission.deadlineUptime);
    }

    private void evaluateTrusted(
            long missionId,
            String script,
            android.webkit.ValueCallback<String> callback) {
        if (!ensureMissionActive(missionId, "JavaScript 실행")) {
            return;
        }
        try {
            webView.evaluateJavascript(script, value -> {
                if (!isCurrent(missionId)) {
                    return;
                }
                callback.onReceiveValue(value);
            });
        } catch (RuntimeException error) {
            finishFailure(missionId, "JavaScript 실행 실패: " + errorMessage(error));
        }
    }

    private void handleBaselineResult(long missionId, String prompt, String value) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            JSONObject result = parseJsObject(value);
            if (!"baseline".equals(result.getString("status"))) {
                throw new JSONException("baseline status 불일치");
            }
            Mission mission = activeMission;
            if (mission == null) {
                return;
            }
            mission.phase = Phase.INJECTING;
            status("프롬프트 주입 중…");
            evaluateTrusted(
                    missionId,
                    buildPromptInjectionJs(prompt),
                    next -> handleInjectionResult(missionId, next));
        } catch (Exception error) {
            finishFailure(missionId, "기준 기록 실패: " + errorMessage(error));
        }
    }

    private void handleInjectionResult(long missionId, String value) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            JSONObject result = parseJsObject(value);
            if (!"prompt-injected".equals(result.getString("status"))) {
                finishFailure(
                        missionId,
                        "프롬프트 주입 실패: " + result.optString("status", "unknown"));
                return;
            }
            Mission mission = activeMission;
            if (mission == null) {
                return;
            }
            mission.phase = Phase.SENDING;
            handler.postAtTime(
                    () -> sendPrompt(missionId),
                    mission,
                    SystemClock.uptimeMillis() + 600L);
        } catch (Exception error) {
            finishFailure(missionId, "프롬프트 주입 결과 오류: " + errorMessage(error));
        }
    }

    private void sendPrompt(long missionId) {
        if (!ensureMissionActive(missionId, "전송")) {
            return;
        }
        evaluateTrusted(
                missionId,
                buildSendJs(),
                value -> handleSendResult(missionId, value));
    }

    private void handleSendResult(long missionId, String value) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            String result = unwrapJsString(value);
            if (!"clicked-send-button".equals(result)) {
                finishFailure(missionId, "전송 실패: " + result);
                return;
            }
            Mission mission = activeMission;
            if (mission == null) {
                return;
            }
            mission.phase = Phase.POLLING;
            status("전송 완료 — 이미지 생성 대기");
            schedulePoll(missionId);
        } catch (Exception error) {
            finishFailure(missionId, "전송 결과 오류: " + errorMessage(error));
        }
    }

    private void schedulePoll(long missionId) {
        Mission mission = activeMission;
        if (mission == null || mission.id != missionId) {
            return;
        }
        handler.postAtTime(
                () -> pollForImage(missionId),
                mission,
                SystemClock.uptimeMillis() + POLL_MS);
    }

    private void pollForImage(long missionId) {
        if (!ensureMissionActive(missionId, "이미지 폴링")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.POLLING) {
            return;
        }
        evaluateTrusted(
                missionId,
                buildImagePollJs(),
                value -> handlePollResult(missionId, value));
    }

    private void handlePollResult(long missionId, String value) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            JSONObject result = parseJsObject(value);
            if (!"poll".equals(result.getString("status"))) {
                throw new JSONException("poll status 불일치");
            }
            boolean found = result.getBoolean("found");
            boolean busy = result.getBoolean("busy");
            if (found && !busy) {
                beginAcquire(missionId);
                return;
            }
            status(busy ? "생성 중…" : "새 이미지 대기 중…");
            schedulePoll(missionId);
        } catch (Exception error) {
            finishFailure(missionId, "폴링 결과 오류: " + errorMessage(error));
        }
    }

    private void beginAcquire(long missionId) {
        if (!ensureMissionActive(missionId, "원본 이미지 탐색")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null) {
            return;
        }
        mission.phase = Phase.ACQUIRING;
        status("원본 다운로드 링크 탐색 중…");
        String originalProbe = buildOriginalSourceProbeJs(true);
        if (originalProbe == null) {
            probePreviewFallback(missionId);
            return;
        }
        evaluateTrusted(
                missionId,
                originalProbe,
                value -> handleSourceProbeResult(missionId, value, true));
    }

    private void handleSourceProbeResult(
            long missionId,
            String value,
            boolean buttonAllowed) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            JSONObject result = parseJsObject(value);
            String state = result.getString("status");
            if ("source".equals(state)) {
                if (!claimSource(missionId, "original-link")) {
                    return;
                }
                startSelectedSourceTransfer(missionId);
                return;
            }
            if ("clicked".equals(state) && buttonAllowed) {
                status("원본 다운로드 control 클릭 — 응답 대기");
                scheduleOriginalControlFollowup(missionId);
                return;
            }
            if ("no-original".equals(state)) {
                probePreviewFallback(missionId);
                return;
            }
            finishFailure(missionId, "원본 탐색 실패: " + state);
        } catch (Exception error) {
            finishFailure(missionId, "원본 탐색 결과 오류: " + errorMessage(error));
        }
    }

    private void scheduleOriginalControlFollowup(long missionId) {
        Mission mission = activeMission;
        if (mission == null || mission.id != missionId) {
            return;
        }
        handler.postAtTime(
                () -> {
                    if (!isCurrent(missionId)) {
                        return;
                    }
                    Mission current = activeMission;
                    if (current == null || current.sourceClaimed) {
                        return;
                    }
                    evaluateTrusted(
                            missionId,
                            buildOriginalSourceProbeJs(false),
                            value -> handleSourceProbeResult(missionId, value, false));
                },
                mission,
                SystemClock.uptimeMillis() + ORIGINAL_CONTROL_WAIT_MS);
    }

    private void probePreviewFallback(long missionId) {
        if (!ensureMissionActive(missionId, "preview fallback")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.sourceClaimed) {
            return;
        }
        status("원본 링크 없음 — 최신 preview 확인 중…");
        evaluateTrusted(
                missionId,
                buildPreviewFallbackJs(),
                value -> {
                    if (!isCurrent(missionId)) {
                        return;
                    }
                    try {
                        JSONObject result = parseJsObject(value);
                        String state = result.getString("status");
                        if (!"source".equals(state)) {
                            finishFailure(missionId, "이미지 원본 없음(no-src)");
                            return;
                        }
                        if (claimSource(missionId, "preview-fallback")) {
                            startSelectedSourceTransfer(missionId);
                        }
                    } catch (Exception error) {
                        finishFailure(
                                missionId,
                                "preview 결과 오류: " + errorMessage(error));
                    }
                });
    }

    private boolean claimSource(long missionId, String kind) {
        if (!isCurrent(missionId)) {
            return false;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.ACQUIRING || mission.sourceClaimed) {
            return false;
        }
        mission.sourceClaimed = true;
        status("이미지 소스 선택: " + kind);
        return true;
    }

    private void startSelectedSourceTransfer(long missionId) {
        if (!ensureMissionActive(missionId, "선택 소스 전송")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || !mission.sourceClaimed) {
            finishFailure(missionId, "선택된 소스가 없음");
            return;
        }
        evaluateTrusted(
                missionId,
                buildSelectedSourceTransferJs(mission.nonce),
                value -> handleSelectedSourceResult(missionId, value));
    }

    private void handleSelectedSourceResult(long missionId, String value) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            JSONObject result = parseJsObject(value);
            String state = result.getString("status");
            if (!state.startsWith("started-")) {
                finishFailure(missionId, "소스 전송 시작 실패: " + state);
            }
        } catch (Exception error) {
            finishFailure(missionId, "소스 전송 결과 오류: " + errorMessage(error));
        }
    }

    private void assignAndStartSelectedSource(long missionId, String sourceUrl) {
        String script = "(function(){window.__gfSelectedSource='"
                + jsString(sourceUrl)
                + "';return 'assigned';})();";
        evaluateTrusted(
                missionId,
                script,
                value -> {
                    if (!isCurrent(missionId)) {
                        return;
                    }
                    try {
                        if (!"assigned".equals(unwrapJsString(value))) {
                            finishFailure(missionId, "소스 전달 실패");
                            return;
                        }
                        startSelectedSourceTransfer(missionId);
                    } catch (Exception error) {
                        finishFailure(
                                missionId,
                                "소스 전달 결과 오류: " + errorMessage(error));
                    }
                });
    }

    private void routeSource(
            long missionId,
            String sourceUrl,
            String userAgent,
            String contentDisposition) {
        if (!ensureMissionActive(missionId, "다운로드 소스 라우팅")) {
            return;
        }
        if (sourceUrl == null || sourceUrl.trim().isEmpty()) {
            finishFailure(missionId, "빈 다운로드 URL");
            return;
        }
        try {
            Uri uri = Uri.parse(sourceUrl);
            String scheme = uri.getScheme();
            if (scheme == null) {
                finishFailure(missionId, "다운로드 scheme 없음");
                return;
            }
            if ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)) {
                enqueueHttpDownload(missionId, sourceUrl, userAgent, contentDisposition);
                return;
            }
            if ("blob".equalsIgnoreCase(scheme) || "data".equalsIgnoreCase(scheme)) {
                assignAndStartSelectedSource(missionId, sourceUrl);
                return;
            }
            finishFailure(missionId, "지원하지 않는 다운로드 scheme: " + scheme);
        } catch (RuntimeException error) {
            finishFailure(missionId, "다운로드 URL 오류: " + errorMessage(error));
        }
    }

    private final class SpriteDownloadListener implements DownloadListener {
        @Override
        public void onDownloadStart(
                String url,
                String userAgent,
                String contentDisposition,
                String mimeType,
                long contentLength) {
            handler.post(() -> {
                Mission mission = activeMission;
                if (mission == null
                        || !missionRunning
                        || mission.phase != Phase.ACQUIRING) {
                    status("미션 밖 다운로드 차단");
                    return;
                }
                if (!ensureMissionActive(mission.id, "DownloadListener")) {
                    return;
                }
                if (claimSource(mission.id, "DownloadListener")) {
                    routeSource(
                            mission.id,
                            url,
                            userAgent,
                            contentDisposition);
                }
            });
        }
    }

    private Mission acceptBridge(String nonce) {
        Mission mission = activeMission;
        if (mission == null
                || !missionRunning
                || mission.phase != Phase.ACQUIRING
                || !mission.sourceClaimed
                || !mission.nonce.equals(nonce)) {
            Log.w(TAG, "stale or untrusted bridge callback ignored");
            return null;
        }
        return mission;
    }

    private final class GameForgeBridge {
        @JavascriptInterface
        public void submitData(String nonce, String dataUrl) {
            handler.post(() -> {
                Mission mission = acceptBridge(nonce);
                if (mission != null) {
                    startTranscodeDataUrl(mission.id, dataUrl);
                }
            });
        }

        @JavascriptInterface
        public void submitHttp(String nonce, String url) {
            handler.post(() -> {
                Mission mission = acceptBridge(nonce);
                if (mission != null) {
                    enqueueHttpDownload(
                            mission.id,
                            url,
                            webView.getSettings().getUserAgentString(),
                            "");
                }
            });
        }

        @JavascriptInterface
        public void sourceError(String nonce, String message) {
            handler.post(() -> {
                Mission mission = acceptBridge(nonce);
                if (mission != null) {
                    handleBridgeFailure(mission.id, message);
                }
            });
        }
    }

    private void handleBridgeFailure(long missionId, String message) {
        finishFailure(missionId, "브리지 소스 오류: " + message);
    }

    private void enqueueHttpDownload(
            long missionId,
            String url,
            String userAgent,
            String contentDisposition) {
        if (!ensureMissionActive(missionId, "HTTP 다운로드 시작")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.ACQUIRING) {
            finishFailure(missionId, "HTTP 다운로드 단계 불일치");
            return;
        }
        try {
            Uri uri = Uri.parse(url);
            String scheme = uri.getScheme();
            if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) {
                finishFailure(missionId, "HTTP 다운로드 URL scheme 오류");
                return;
            }
            String stagingName = "gf-mission-" + mission.id + ".part";
            deleteStagingFile(stagingName);

            DownloadManager.Request request = new DownloadManager.Request(uri);
            request.setTitle(mission.finalName);
            request.setDescription("GameForge 이미지 확인 중");
            request.setDestinationInExternalFilesDir(
                    this,
                    Environment.DIRECTORY_DOWNLOADS,
                    stagingName);
            request.setNotificationVisibility(
                    DownloadManager.Request.VISIBILITY_VISIBLE);
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null && !cookie.isEmpty()) {
                request.addRequestHeader("Cookie", cookie);
            }
            String resolvedAgent = userAgent == null || userAgent.isEmpty()
                    ? webView.getSettings().getUserAgentString()
                    : userAgent;
            request.addRequestHeader("User-Agent", resolvedAgent);

            long downloadId = downloadManager.enqueue(request);
            mission.pendingDownloadId = downloadId;
            mission.pendingStagingName = stagingName;
            mission.phase = Phase.DOWNLOADING;
            status("HTTP 이미지 다운로드 중…");
            scheduleDownloadStatusCheck(missionId, downloadId);
        } catch (Exception error) {
            finishFailure(missionId, "HTTP 다운로드 요청 실패: " + errorMessage(error));
        }
    }

    private void scheduleDownloadStatusCheck(long missionId, long downloadId) {
        Mission mission = activeMission;
        if (mission == null
                || mission.id != missionId
                || mission.phase != Phase.DOWNLOADING
                || mission.pendingDownloadId != downloadId) {
            return;
        }
        handler.postAtTime(
                () -> pollDownloadStatus(missionId, downloadId),
                mission,
                SystemClock.uptimeMillis() + DOWNLOAD_STATUS_POLL_MS);
    }

    private void pollDownloadStatus(long missionId, long downloadId) {
        if (!ensureMissionActive(missionId, "HTTP 다운로드 상태 확인")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null
                || mission.phase != Phase.DOWNLOADING
                || mission.pendingDownloadId != downloadId) {
            return;
        }

        DownloadManager.Query query = new DownloadManager.Query().setFilterById(downloadId);
        try (Cursor cursor = downloadManager.query(query)) {
            if (cursor == null || !cursor.moveToFirst()) {
                scheduleDownloadStatusCheck(missionId, downloadId);
                return;
            }
            int statusIndex = cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS);
            int downloadStatus = cursor.getInt(statusIndex);
            switch (downloadStatus) {
                case DownloadManager.STATUS_SUCCESSFUL:
                case DownloadManager.STATUS_FAILED:
                    handleDownloadComplete(downloadId);
                    return;
                case DownloadManager.STATUS_PENDING:
                case DownloadManager.STATUS_RUNNING:
                case DownloadManager.STATUS_PAUSED:
                    scheduleDownloadStatusCheck(missionId, downloadId);
                    return;
                default:
                    finishFailure(
                            missionId,
                            "알 수 없는 HTTP 다운로드 상태: " + downloadStatus);
            }
        } catch (Exception error) {
            finishFailure(missionId, "HTTP 상태 확인 실패: " + errorMessage(error));
        }
    }

    private void handleDownloadComplete(long downloadId) {
        Mission mission = activeMission;
        if (mission == null
                || !missionRunning
                || mission.phase != Phase.DOWNLOADING
                || mission.pendingDownloadId != downloadId) {
            return;
        }
        long missionId = mission.id;
        if (!ensureMissionActive(missionId, "HTTP 다운로드 완료")) {
            return;
        }

        DownloadManager.Query query = new DownloadManager.Query().setFilterById(downloadId);
        try (Cursor cursor = downloadManager.query(query)) {
            if (cursor == null || !cursor.moveToFirst()) {
                finishFailure(missionId, "HTTP 다운로드 결과 없음");
                return;
            }
            int statusIndex = cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS);
            int reasonIndex = cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON);
            int downloadStatus = cursor.getInt(statusIndex);
            if (downloadStatus != DownloadManager.STATUS_SUCCESSFUL) {
                finishFailure(
                        missionId,
                        "HTTP 다운로드 실패(reason=" + cursor.getInt(reasonIndex) + ")");
                return;
            }
            Uri downloaded = downloadManager.getUriForDownloadedFile(downloadId);
            if (downloaded == null) {
                finishFailure(missionId, "HTTP 다운로드 URI 없음");
                return;
            }
            startTranscodeFromDownload(missionId, downloaded);
        } catch (Exception error) {
            finishFailure(missionId, "HTTP 완료 처리 실패: " + errorMessage(error));
        }
    }

    private void startTranscodeDataUrl(long missionId, String dataUrl) {
        if (!ensureMissionActive(missionId, "data/blob 디코드")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.ACQUIRING) {
            finishFailure(missionId, "data/blob 단계 불일치");
            return;
        }
        mission.phase = Phase.TRANSCODING;
        status("이미지 PNG 변환 중…");
        worker.execute(() -> {
            try {
                byte[] encoded = decodeDataUrlBounded(dataUrl);
                TranscodedPng png = transcodeToPngFile(encoded);
                handler.post(() -> {
                    if (!isCurrent(missionId)) {
                        deleteQuietly(png.file);
                        return;
                    }
                    beginPublish(missionId, png);
                });
            } catch (Throwable error) {
                handler.post(() -> {
                    if (isCurrent(missionId)) {
                        finishFailure(
                                missionId,
                                "data/blob 변환 실패: " + errorMessage(error));
                    }
                });
            }
        });
    }

    private void startTranscodeFromDownload(long missionId, Uri downloadedUri) {
        if (!ensureMissionActive(missionId, "HTTP 이미지 디코드")) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.DOWNLOADING) {
            finishFailure(missionId, "HTTP 변환 단계 불일치");
            return;
        }
        mission.phase = Phase.TRANSCODING;
        status("HTTP 이미지 PNG 변환 중…");
        worker.execute(() -> {
            try {
                byte[] encoded;
                try (InputStream input = getContentResolver().openInputStream(downloadedUri)) {
                    if (input == null) {
                        throw new IOException("다운로드 stream을 열 수 없음");
                    }
                    encoded = readBounded(input, MAX_ENCODED_BYTES);
                }
                TranscodedPng png = transcodeToPngFile(encoded);
                handler.post(() -> {
                    if (!isCurrent(missionId)) {
                        deleteQuietly(png.file);
                        return;
                    }
                    Mission current = activeMission;
                    if (current != null) {
                        clearPendingDownload(current);
                    }
                    beginPublish(missionId, png);
                });
            } catch (Throwable error) {
                handler.post(() -> {
                    if (isCurrent(missionId)) {
                        finishFailure(
                                missionId,
                                "HTTP 이미지 변환 실패: " + errorMessage(error));
                    }
                });
            }
        });
    }

    private byte[] decodeDataUrlBounded(String dataUrl) {
        if (dataUrl == null) {
            throw new IllegalArgumentException("data URL 없음");
        }
        int comma = dataUrl.indexOf(',');
        if (comma <= 0) {
            throw new IllegalArgumentException("잘못된 data URL");
        }
        String header = dataUrl.substring(0, comma).toLowerCase(Locale.ROOT);
        if (!header.matches("^data:image/[a-z0-9.+-]+;base64$")) {
            throw new IllegalArgumentException("base64 image data URL만 허용");
        }
        String payload = dataUrl.substring(comma + 1);
        int maxBase64Chars = ((MAX_ENCODED_BYTES + 2) / 3) * 4 + 4;
        if (payload.length() > maxBase64Chars) {
            throw new IllegalArgumentException("인코딩 이미지가 32 MiB 제한을 초과");
        }
        byte[] decoded;
        try {
            decoded = Base64.decode(payload, Base64.DEFAULT);
        } catch (IllegalArgumentException error) {
            throw new IllegalArgumentException("잘못된 base64 이미지", error);
        }
        if (decoded.length == 0 || decoded.length > MAX_ENCODED_BYTES) {
            throw new IllegalArgumentException("디코드 이미지 크기 제한 위반");
        }
        return decoded;
    }

    private byte[] readBounded(InputStream input, int maximumBytes) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream(
                Math.min(maximumBytes, 8192));
        byte[] buffer = new byte[8192];
        int total = 0;
        int count;
        while ((count = input.read(buffer)) != -1) {
            total += count;
            if (total > maximumBytes) {
                throw new IOException("인코딩 이미지가 32 MiB 제한을 초과");
            }
            output.write(buffer, 0, count);
        }
        if (total == 0) {
            throw new IOException("빈 이미지 응답");
        }
        return output.toByteArray();
    }

    private TranscodedPng transcodeToPngFile(byte[] encoded) throws IOException {
        if (encoded == null || encoded.length == 0 || encoded.length > MAX_ENCODED_BYTES) {
            throw new IOException("인코딩 이미지 크기 제한 위반");
        }

        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(encoded, 0, encoded.length, bounds);
        validateImageBounds(bounds.outWidth, bounds.outHeight);
        validateDecodeHeapBudget(bounds.outWidth, bounds.outHeight);

        Bitmap bitmap = BitmapFactory.decodeByteArray(encoded, 0, encoded.length);
        if (bitmap == null) {
            throw new IOException("이미지 디코드 실패");
        }

        File file = File.createTempFile("gf-transcode-", ".png", getCacheDir());
        boolean success = false;
        try {
            try (OutputStream output = new FileOutputStream(file)) {
                if (!bitmap.compress(Bitmap.CompressFormat.PNG, 100, output)) {
                    throw new IOException("PNG 압축 실패");
                }
            }
            verifyPngFile(file, bounds.outWidth, bounds.outHeight);
            success = true;
            return new TranscodedPng(file, bounds.outWidth, bounds.outHeight);
        } finally {
            bitmap.recycle();
            if (!success) {
                deleteQuietly(file);
            }
        }
    }

    private void validateImageBounds(int width, int height) throws IOException {
        if (width <= 0 || height <= 0) {
            throw new IOException("유효한 이미지가 아님");
        }
        if (width > MAX_IMAGE_EDGE || height > MAX_IMAGE_EDGE) {
            throw new IOException("이미지 한 변이 8192 제한을 초과");
        }
        long pixels = (long) width * (long) height;
        if (pixels > MAX_IMAGE_PIXELS) {
            throw new IOException("이미지 픽셀 수가 16 MP 제한을 초과");
        }
    }

    private void validateDecodeHeapBudget(int width, int height) throws IOException {
        long pixelBytes = (long) width * (long) height * BITMAP_BYTES_PER_PIXEL;
        long decodeOverhead = Math.max(MIN_DECODE_HEADROOM_BYTES, pixelBytes / 4L);
        long requiredHeap = pixelBytes + decodeOverhead;

        Runtime runtime = Runtime.getRuntime();
        long usedHeap = runtime.totalMemory() - runtime.freeMemory();
        long availableHeap = Math.max(0L, runtime.maxMemory() - usedHeap);
        if (requiredHeap > availableHeap) {
            throw new IOException(
                    "이미지 디코드 메모리 여유 부족(required="
                            + (requiredHeap / (1024L * 1024L))
                            + " MiB, available="
                            + (availableHeap / (1024L * 1024L))
                            + " MiB)");
        }
    }

    private void verifyPngFile(File file, int width, int height) throws IOException {
        try (InputStream input = new FileInputStream(file)) {
            assertPngSignature(input);
        }
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(file.getAbsolutePath(), bounds);
        if (bounds.outWidth != width || bounds.outHeight != height) {
            throw new IOException("PNG 파일 크기 재검증 실패");
        }
    }

    private void beginPublish(long missionId, TranscodedPng png) {
        if (!ensureMissionActive(missionId, "PNG 저장")) {
            deleteQuietly(png.file);
            return;
        }
        Mission mission = activeMission;
        if (mission == null || mission.phase != Phase.TRANSCODING) {
            deleteQuietly(png.file);
            finishFailure(missionId, "PNG publish 단계 불일치");
            return;
        }
        try {
            mission.phase = Phase.PUBLISHING;
            mission.pendingPngFile = png.file;
            Uri uri = insertPendingPng(mission.finalName);
            mission.pendingPublishUri = uri;
            worker.execute(() -> {
                try {
                    copyFileToUri(png.file, uri);
                    verifyPublishedPng(uri, png.width, png.height);
                    handler.post(() -> publishPendingAndVerify(
                            missionId,
                            uri,
                            png.width,
                            png.height));
                } catch (Throwable error) {
                    handler.post(() -> {
                        if (isCurrent(missionId)) {
                            finishFailure(
                                    missionId,
                                    "PNG 쓰기/검증 실패: " + errorMessage(error));
                        }
                    });
                }
            });
        } catch (Exception error) {
            deleteQuietly(png.file);
            finishFailure(missionId, "MediaStore 준비 실패: " + errorMessage(error));
        }
    }

    private Uri insertPendingPng(String exactName) {
        ContentValues values = new ContentValues();
        values.put(MediaStore.MediaColumns.DISPLAY_NAME, exactName);
        values.put(MediaStore.MediaColumns.MIME_TYPE, "image/png");
        values.put(
                MediaStore.MediaColumns.RELATIVE_PATH,
                Environment.DIRECTORY_DOWNLOADS + "/");
        values.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri uri = getContentResolver().insert(
                MediaStore.Downloads.EXTERNAL_CONTENT_URI,
                values);
        if (uri == null) {
            throw new IllegalStateException("MediaStore row 생성 실패");
        }
        return uri;
    }

    private void copyFileToUri(File file, Uri uri) throws IOException {
        ContentResolver resolver = getContentResolver();
        try (InputStream input = new FileInputStream(file);
             OutputStream output = resolver.openOutputStream(uri, "w")) {
            if (output == null) {
                throw new IOException("MediaStore output을 열 수 없음");
            }
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) != -1) {
                output.write(buffer, 0, count);
            }
        }
    }

    private void publishPendingAndVerify(
            long missionId,
            Uri uri,
            int width,
            int height) {
        if (!isCurrent(missionId)) {
            return;
        }
        try {
            ContentValues values = new ContentValues();
            values.put(MediaStore.MediaColumns.IS_PENDING, 0);
            int updated = getContentResolver().update(uri, values, null, null);
            if (updated != 1) {
                finishFailure(missionId, "PNG 공개 상태 갱신 실패");
                return;
            }
            verifyPublishedAndFinish(missionId, uri, width, height);
        } catch (Exception error) {
            finishFailure(missionId, "PNG 공개 실패: " + errorMessage(error));
        }
    }

    private void verifyPublishedAndFinish(
            long missionId,
            Uri uri,
            int width,
            int height) {
        if (!isCurrent(missionId)) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || !uri.equals(mission.pendingPublishUri)) {
            finishFailure(missionId, "공개 PNG 미션 상태 불일치");
            return;
        }
        String expectedName = mission.finalName;
        worker.execute(() -> {
            try {
                verifyPublishedPng(uri, width, height);
                verifyPublishedMetadata(uri, expectedName);
                handler.post(() -> {
                    if (isCurrent(missionId)) {
                        finishSuccess(missionId, uri);
                    }
                });
            } catch (Throwable error) {
                handler.post(() -> {
                    if (isCurrent(missionId)) {
                        finishFailure(
                                missionId,
                                "공개 PNG 재검증 실패: " + errorMessage(error));
                    }
                });
            }
        });
    }

    private void verifyPublishedPng(Uri uri, int width, int height) throws IOException {
        ContentResolver resolver = getContentResolver();
        try (InputStream input = resolver.openInputStream(uri)) {
            if (input == null) {
                throw new IOException("PNG 검증 stream을 열 수 없음");
            }
            assertPngSignature(input);
        }
        BitmapFactory.Options bounds = new BitmapFactory.Options();
        bounds.inJustDecodeBounds = true;
        try (InputStream input = resolver.openInputStream(uri)) {
            if (input == null) {
                throw new IOException("PNG bounds stream을 열 수 없음");
            }
            BitmapFactory.decodeStream(input, null, bounds);
        }
        if (bounds.outWidth != width || bounds.outHeight != height) {
            throw new IOException("공개 PNG bounds 불일치");
        }
    }

    private void verifyPublishedMetadata(Uri uri, String expectedName) throws IOException {
        String[] projection = new String[] {
                MediaStore.MediaColumns.DISPLAY_NAME,
                MediaStore.MediaColumns.MIME_TYPE
        };
        try (Cursor cursor = getContentResolver().query(
                uri,
                projection,
                null,
                null,
                null)) {
            if (cursor == null || !cursor.moveToFirst()) {
                throw new IOException("공개 PNG metadata row 없음");
            }
            int nameIndex = cursor.getColumnIndex(MediaStore.MediaColumns.DISPLAY_NAME);
            int mimeIndex = cursor.getColumnIndex(MediaStore.MediaColumns.MIME_TYPE);
            if (nameIndex < 0 || mimeIndex < 0) {
                throw new IOException("공개 PNG metadata column 없음");
            }
            String actualName = cursor.getString(nameIndex);
            String actualMime = cursor.getString(mimeIndex);
            if (!expectedName.equals(actualName)) {
                throw new IOException(
                        "공개 PNG 이름 불일치(expected="
                                + expectedName
                                + ", actual="
                                + actualName
                                + ")");
            }
            if (!"image/png".equals(actualMime)) {
                throw new IOException("공개 PNG MIME 불일치: " + actualMime);
            }
        }
    }

    private void assertPngSignature(InputStream input) throws IOException {
        byte[] actual = new byte[PNG_SIGNATURE.length];
        int offset = 0;
        while (offset < actual.length) {
            int count = input.read(actual, offset, actual.length - offset);
            if (count < 0) {
                break;
            }
            offset += count;
        }
        if (offset != PNG_SIGNATURE.length) {
            throw new IOException("PNG signature가 짧음");
        }
        for (int index = 0; index < PNG_SIGNATURE.length; index++) {
            if (actual[index] != PNG_SIGNATURE[index]) {
                throw new IOException("PNG signature 불일치");
            }
        }
    }

    private String createUniqueFinalName() {
        long now = (System.currentTimeMillis() / 1000L) * 1000L;
        long candidate = Math.max(now, nextNameEpochMillis);
        SimpleDateFormat formatter = new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US);
        for (int attempt = 0; attempt < 3600; attempt++) {
            String name = "sprite_" + formatter.format(new Date(candidate)) + ".png";
            if (!downloadNameExists(name)) {
                nextNameEpochMillis = candidate + 1000L;
                return name;
            }
            candidate += 1000L;
        }
        throw new IllegalStateException("사용 가능한 출력 이름을 만들 수 없음");
    }

    private boolean downloadNameExists(String exactName) {
        String[] projection = new String[] { MediaStore.MediaColumns._ID };
        String selection = MediaStore.MediaColumns.DISPLAY_NAME + "=?";
        try (Cursor cursor = getContentResolver().query(
                MediaStore.Downloads.EXTERNAL_CONTENT_URI,
                projection,
                selection,
                new String[] { exactName },
                null)) {
            return cursor != null && cursor.moveToFirst();
        } catch (SecurityException error) {
            Log.w(TAG, "MediaStore name query unavailable; timestamp monotonicity retained", error);
            return false;
        }
    }

    private void finishFailure(long missionId, String message) {
        if (!isCurrent(missionId)) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null) {
            return;
        }
        handler.removeCallbacksAndMessages(mission);
        cleanupMissionResources(mission, false);
        activeMission = null;
        missionRunning = false;
        generateButton.setEnabled(true);
        status("실패: " + message + " — 다시 시도할 수 있습니다");
    }

    private void finishSuccess(long missionId, Uri uri) {
        if (!isCurrent(missionId)) {
            return;
        }
        Mission mission = activeMission;
        if (mission == null || !uri.equals(mission.pendingPublishUri)) {
            finishFailure(missionId, "완료 URI 불일치");
            return;
        }
        String finalName = mission.finalName;
        mission.pendingPublishUri = null;
        handler.removeCallbacksAndMessages(mission);
        cleanupMissionResources(mission, true);
        activeMission = null;
        missionRunning = false;
        generateButton.setEnabled(true);
        status("완료: Download/" + finalName + " — PC에서 forge pull 하세요");
        Toast.makeText(this, "PNG 저장 완료", Toast.LENGTH_SHORT).show();
    }

    private void cleanupMissionResources(Mission mission, boolean keepPublished) {
        clearPendingDownload(mission);
        if (!keepPublished && mission.pendingPublishUri != null) {
            try {
                getContentResolver().delete(mission.pendingPublishUri, null, null);
            } catch (RuntimeException error) {
                Log.w(TAG, "pending MediaStore cleanup failed", error);
            }
        }
        mission.pendingPublishUri = null;
        deleteQuietly(mission.pendingPngFile);
        mission.pendingPngFile = null;
    }

    private void clearPendingDownload(Mission mission) {
        if (mission.pendingDownloadId != INVALID_DOWNLOAD_ID && downloadManager != null) {
            try {
                downloadManager.remove(mission.pendingDownloadId);
            } catch (RuntimeException error) {
                Log.w(TAG, "DownloadManager cleanup failed", error);
            }
        }
        mission.pendingDownloadId = INVALID_DOWNLOAD_ID;
        if (mission.pendingStagingName != null) {
            deleteStagingFile(mission.pendingStagingName);
        }
        mission.pendingStagingName = null;
    }

    private void deleteStagingFile(String name) {
        File directory = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        if (directory == null || name == null) {
            return;
        }
        File file = new File(directory, name);
        if (file.isFile() && !file.delete()) {
            Log.w(TAG, "Could not delete staging file " + file);
        }
    }

    private void cleanupStaleDownloadStaging() {
        worker.execute(() -> {
            File directory = getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
            if (directory == null) {
                return;
            }
            File[] files = directory.listFiles(
                    file -> file.isFile()
                            && file.getName().startsWith("gf-mission-")
                            && file.getName().endsWith(".part"));
            if (files == null) {
                return;
            }
            for (File file : files) {
                deleteQuietly(file);
            }
        });
    }

    private void deleteQuietly(File file) {
        if (file != null && file.isFile() && !file.delete()) {
            Log.w(TAG, "Could not delete temporary file " + file);
        }
    }

    private String assistantLocatorJs() {
        return "const assistantSelector='[data-message-author-role=\"assistant\"],"
                + "[data-turn=\"assistant\"], article';"
                + "function visible(el){if(!el){return false;}const r=el.getBoundingClientRect();"
                + "const s=getComputedStyle(el);return r.width>0&&r.height>0&&r.bottom>0"
                + "&&r.right>0&&r.top<window.innerHeight&&r.left<window.innerWidth"
                + "&&s.visibility!=='hidden'&&s.display!=='none'&&s.opacity!=='0';}"
                + "function lastAssistantNode(){let cont=window.__androidWtbTurns;"
                + "if(!cont||!cont.isConnected){const any=document.querySelector(assistantSelector);"
                + "cont=any?(any.closest('main')||any.parentElement):null;"
                + "window.__androidWtbTurns=cont;}"
                + "function lastMatch(root){if(!root){return null;}"
                + "if(root.matches&&root.matches(assistantSelector)){return root;}"
                + "const list=root.querySelectorAll?root.querySelectorAll(assistantSelector):[];"
                + "return list.length?list[list.length-1]:null;}"
                + "for(let el=cont&&cont.lastElementChild;el;el=el.previousElementSibling){"
                + "const hit=lastMatch(el);if(hit){return hit;}}"
                + "const all=document.querySelectorAll(assistantSelector);"
                + "return all.length?all[all.length-1]:null;}";
    }

    private String buildBaselineJs() {
        return "(function(){"
                + assistantLocatorJs()
                + "const latest=lastAssistantNode();"
                + "const all=document.querySelectorAll(assistantSelector);"
                + "window.__gfBaselineAssistant=latest;"
                + "window.__gfBaselineAssistantCount=all.length;"
                + "window.__gfBaselineImages=new Set([...document.images]"
                + ".map(img=>img.currentSrc||img.src||'').filter(Boolean));"
                + "window.__gfReadyTurn=null;window.__gfSelectedSource='';"
                + "return JSON.stringify({status:'baseline',assistantCount:all.length,"
                + "imageCount:window.__gfBaselineImages.size});"
                + "})();";
    }

    private String buildPromptInjectionJs(String prompt) {
        String escaped = jsString(prompt);
        return "(function(){"
                + "const text='" + escaped + "';"
                + "function visible(el){if(!el){return false;}const r=el.getBoundingClientRect();"
                + "const s=getComputedStyle(el);return r.width>0&&r.height>0&&r.bottom>0"
                + "&&r.right>0&&r.top<window.innerHeight&&r.left<window.innerWidth"
                + "&&s.visibility!=='hidden'&&s.display!=='none';}"
                + "function pickEditor(){const selectors=['#prompt-textarea',"
                + "'[data-testid=\"composer-text-input\"]','textarea',"
                + "'[contenteditable=\"true\"]','[role=\"textbox\"]'];"
                + "for(const q of selectors){const list=[...document.querySelectorAll(q)]"
                + ".filter(visible);if(list.length){return list[list.length-1];}}return null;}"
                + "function fire(el,type){try{el.dispatchEvent(new InputEvent(type,"
                + "{bubbles:true,cancelable:true,inputType:'insertText',data:text}));}"
                + "catch(e){el.dispatchEvent(new Event(type,{bubbles:true,cancelable:true}));}}"
                + "const el=pickEditor();"
                + "if(!el){return JSON.stringify({status:'no-editor'});}el.focus();"
                + "if('value' in el){let proto=Object.getPrototypeOf(el);let desc=null;"
                + "while(proto&&!desc){desc=Object.getOwnPropertyDescriptor(proto,'value');"
                + "proto=Object.getPrototypeOf(proto);}if(desc&&desc.set){desc.set.call(el,text);}"
                + "else{el.value=text;}fire(el,'beforeinput');fire(el,'input');"
                + "el.dispatchEvent(new Event('change',{bubbles:true}));}"
                + "else{const sel=window.getSelection();const range=document.createRange();"
                + "el.innerHTML='';range.selectNodeContents(el);range.collapse(true);"
                + "sel.removeAllRanges();sel.addRange(range);fire(el,'beforeinput');"
                + "let inserted=false;try{inserted=document.execCommand"
                + "&&document.execCommand('insertText',false,text);}catch(e){}"
                + "if(!inserted){el.textContent=text;}fire(el,'input');"
                + "el.dispatchEvent(new KeyboardEvent('keyup',{key:' ',bubbles:true}));}"
                + "const now=('value' in el)?el.value:(el.innerText||el.textContent||'');"
                + "const ok=now.length>0&&(now.indexOf(text.slice(0,Math.min(30,text.length)))>=0"
                + "||text.indexOf(now.slice(0,Math.min(30,now.length)))>=0);"
                + "return JSON.stringify({status:ok?'prompt-injected':'prompt-empty',"
                + "tag:el.tagName,role:el.getAttribute('role')||'',textLen:text.length,"
                + "editorTextLen:now.length});})();";
    }

    private String buildSendJs() {
        return "(function(){"
                + "function visible(el){if(!el){return false;}const r=el.getBoundingClientRect();"
                + "const s=getComputedStyle(el);return r.width>0&&r.height>0"
                + "&&s.visibility!=='hidden'&&s.display!=='none';}"
                + "const buttons=[...document.querySelectorAll('button')].filter(visible);"
                + "let btn=buttons.find(b=>!b.disabled"
                + "&&(b.getAttribute('data-testid')==='send-button'"
                + "||/send|보내기|전송/i.test(b.innerText||b.ariaLabel||b.title"
                + "||b.getAttribute('aria-label')||'')));"
                + "if(btn){btn.click();return 'clicked-send-button';}"
                + "return 'no-enabled-send';})();";
    }

    private String buildImagePollJs() {
        return "(function(){"
                + assistantLocatorJs()
                + "const node=lastAssistantNode();"
                + "const all=document.querySelectorAll(assistantSelector);"
                + "const baseline=window.__gfBaselineImages||new Set();"
                + "const freshTurn=!!node&&node!==window.__gfBaselineAssistant"
                + "&&all.length>=Number(window.__gfBaselineAssistantCount||0);"
                + "const stopWords=/stop|중지|정지/i;"
                + "const latestBusy=!!node&&[...node.querySelectorAll('button,[role=\"button\"]')]"
                + ".filter(visible).some(el=>stopWords.test(el.innerText||el.ariaLabel"
                + "||el.title||el.getAttribute('aria-label')||''));"
                + "const editor=[...document.querySelectorAll('textarea,[contenteditable=\"true\"],"
                + "[role=\"textbox\"]')].filter(visible).pop();"
                + "const composer=editor&&(editor.closest('form')||editor.parentElement);"
                + "const composerBusy=!!composer&&[...composer.querySelectorAll"
                + "('button,[role=\"button\"]')].filter(visible)"
                + ".some(el=>stopWords.test(el.innerText||el.ariaLabel||el.title"
                + "||el.getAttribute('aria-label')||''));"
                + "const busy=latestBusy||composerBusy;"
                + "const imgs=node?[...node.querySelectorAll('img')]:[];"
                + "const hits=imgs.map(img=>({img,"
                + "src:img.currentSrc||img.src||'',"
                + "area:img.naturalWidth*img.naturalHeight,w:img.naturalWidth}))"
                + ".filter(x=>x.src&&!baseline.has(x.src)&&x.area>9000&&x.w>=256"
                + "&&!/avatar|icon|logo/i.test(x.src)).sort((a,b)=>b.area-a.area);"
                + "const found=freshTurn&&hits.length>0&&!busy;"
                + "if(found){window.__gfReadyTurn=node;}"
                + "return JSON.stringify({status:'poll',found:found,busy:busy,"
                + "freshTurn:freshTurn,imgCount:imgs.length});})();";
    }

    private String buildOriginalSourceProbeJs(boolean allowButtonClick) {
        return "(function(){"
                + assistantLocatorJs()
                + "const allowClick=" + (allowButtonClick ? "true" : "false") + ";"
                + "const node=lastAssistantNode();"
                + "if(!node||node!==window.__gfReadyTurn){"
                + "return JSON.stringify({status:'turn-changed'});}"
                + "function label(el){return (el.innerText||el.ariaLabel||el.title"
                + "||el.getAttribute('aria-label')||el.getAttribute('download')||'').trim();}"
                + "function source(el){return (el.href||el.getAttribute('href')||'').trim();}"
                + "function allowed(url){return /^(blob:|data:image\\/|https?:)/i.test(url);}"
                + "function select(url){window.__gfSelectedSource=url;"
                + "return JSON.stringify({status:'source',scheme:(url.split(':')[0]||'')});}"
                + "const words=/download|save|open image|view image|다운로드|저장|이미지\\s*열기/i;"
                + "const links=[...node.querySelectorAll('a[href],[download]')].filter(visible);"
                + "let link=links.find(el=>allowed(source(el))&&el.querySelector('img'));"
                + "if(!link){link=links.find(el=>allowed(source(el))"
                + "&&(el.hasAttribute('download')||words.test(label(el))));}"
                + "if(link){return select(source(link));}"
                + "if(allowClick){const controls=[...node.querySelectorAll"
                + "('button,[role=\"button\"],a')].filter(visible);"
                + "const button=controls.find(el=>!source(el)&&words.test(label(el)));"
                + "if(button){button.click();return JSON.stringify({status:'clicked'});}}"
                + "return JSON.stringify({status:'no-original'});})();";
    }

    private String buildPreviewFallbackJs() {
        return "(function(){"
                + assistantLocatorJs()
                + "const node=lastAssistantNode();const baseline=window.__gfBaselineImages||new Set();"
                + "if(!node||node!==window.__gfReadyTurn){"
                + "return JSON.stringify({status:'turn-changed'});}"
                + "const imgs=[...node.querySelectorAll('img')].map(img=>({"
                + "src:img.currentSrc||img.src||'',"
                + "area:img.naturalWidth*img.naturalHeight,w:img.naturalWidth}))"
                + ".filter(x=>x.src&&!baseline.has(x.src)&&x.area>9000&&x.w>=256"
                + "&&!/avatar|icon|logo/i.test(x.src)).sort((a,b)=>b.area-a.area);"
                + "if(!imgs.length){return JSON.stringify({status:'no-src'});}"
                + "window.__gfSelectedSource=imgs[0].src;"
                + "return JSON.stringify({status:'source',scheme:"
                + "(imgs[0].src.split(':')[0]||'')});})();";
    }

    private String buildSelectedSourceTransferJs(String nonce) {
        String safeNonce = jsString(nonce);
        return "(function(){const nonce='" + safeNonce + "';"
                + "const src=window.__gfSelectedSource||'';"
                + "if(!src){GameForgeBridge.sourceError(nonce,'no-src');"
                + "return JSON.stringify({status:'no-src'});}"
                + "if(src.startsWith('data:')){GameForgeBridge.submitData(nonce,src);"
                + "return JSON.stringify({status:'started-data'});}"
                + "if(src.startsWith('blob:')){fetch(src).then(response=>{"
                + "if(!response.ok){throw new Error('blob HTTP '+response.status);}"
                + "return response.blob();}).then(blob=>{const reader=new FileReader();"
                + "reader.onloadend=()=>GameForgeBridge.submitData(nonce,String(reader.result||''));"
                + "reader.onerror=()=>GameForgeBridge.sourceError(nonce,'blob-reader-error');"
                + "reader.readAsDataURL(blob);})"
                + ".catch(error=>GameForgeBridge.sourceError(nonce,String(error)));"
                + "return JSON.stringify({status:'started-blob'});}"
                + "if(/^https?:/i.test(src)){GameForgeBridge.submitHttp(nonce,src);"
                + "return JSON.stringify({status:'started-http'});}"
                + "GameForgeBridge.sourceError(nonce,'unsupported-scheme');"
                + "return JSON.stringify({status:'unsupported-scheme'});})();";
    }

    private JSONObject parseJsObject(String value) throws JSONException {
        return new JSONObject(unwrapJsString(value));
    }

    private String unwrapJsString(String value) throws JSONException {
        if (value == null || "null".equals(value)) {
            throw new JSONException("JavaScript 결과 없음");
        }
        return new JSONArray("[" + value + "]").getString(0);
    }

    private String jsString(String text) {
        return text == null ? "" : text
                .replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace("\r", "\\r")
                .replace("\n", "\\n")
                .replace("\u2028", "\\u2028")
                .replace("\u2029", "\\u2029");
    }

    private String errorMessage(Throwable error) {
        if (error == null) {
            return "알 수 없는 오류";
        }
        String message = error.getMessage();
        return message == null || message.trim().isEmpty()
                ? error.getClass().getSimpleName()
                : message;
    }

    void status(String message) {
        runOnUiThread(() -> {
            if (!destroyed && statusView != null) {
                statusView.setText(message);
            }
        });
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        outState.putString(STATE_PROMPT, promptInput.getText().toString());
        outState.putString(STATE_STATUS, statusView.getText().toString());
        super.onSaveInstanceState(outState);
    }

    @Override
    protected void onDestroy() {
        destroyed = true;
        handler.removeCallbacksAndMessages(null);
        Mission mission = activeMission;
        if (mission != null) {
            cleanupMissionResources(mission, false);
        }
        activeMission = null;
        missionRunning = false;
        if (receiverRegistered) {
            try {
                unregisterReceiver(downloadReceiver);
            } catch (IllegalArgumentException error) {
                Log.w(TAG, "receiver already unregistered", error);
            }
            receiverRegistered = false;
        }
        worker.shutdownNow();
        WebView ownedWebView = webView;
        webView = null;
        if (ownedWebView != null) {
            ownedWebView.setDownloadListener(null);
            ownedWebView.stopLoading();
            ownedWebView.removeJavascriptInterface("GameForgeBridge");
            ownedWebView.setWebChromeClient(null);
            ownedWebView.setWebViewClient(null);
            if (ownedWebView.getParent() instanceof ViewGroup) {
                ((ViewGroup) ownedWebView.getParent()).removeView(ownedWebView);
            }
            ownedWebView.destroy();
        }
        super.onDestroy();
    }
}
