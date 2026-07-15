from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent
MODULE = ROOT / "app"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


class ScaffoldContractTest(unittest.TestCase):
    def read(self, relative_path: str) -> str:
        path = ROOT / relative_path
        self.assertTrue(path.is_file(), f"missing required file: {path}")
        return path.read_text(encoding="utf-8")

    def main_activity_source(self) -> str:
        return self.read(
            "app/src/main/java/com/gameforge/spriteapp/MainActivity.java"
        )

    def java_method_body(self, source: str, name: str) -> str:
        match = re.search(
            rf"\b{re.escape(name)}\s*\([^)]*\)\s*(?:throws\s+[^{{]+)?\{{",
            source,
        )
        self.assertIsNotNone(match, f"missing Java method: {name}")
        assert match is not None
        opening = source.find("{", match.start())
        depth = 0
        state = "code"
        index = opening
        while index < len(source):
            char = source[index]
            nxt = source[index + 1] if index + 1 < len(source) else ""
            if state == "code":
                if char == '"':
                    state = "string"
                elif char == "'":
                    state = "char"
                elif char == "/" and nxt == "/":
                    state = "line_comment"
                    index += 1
                elif char == "/" and nxt == "*":
                    state = "block_comment"
                    index += 1
                elif char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        return source[opening + 1:index]
            elif state in {"string", "char"}:
                if char == "\\":
                    index += 1
                elif (state == "string" and char == '"') or (
                    state == "char" and char == "'"
                ):
                    state = "code"
            elif state == "line_comment" and char == "\n":
                state = "code"
            elif state == "block_comment" and char == "*" and nxt == "/":
                state = "code"
                index += 1
            index += 1
        self.fail(f"unterminated Java method: {name}")

    def method_reaches_finish_failure(
        self,
        source: str,
        name: str,
        seen: set[str] | None = None,
    ) -> bool:
        seen = set() if seen is None else seen
        if name in seen:
            return False
        seen.add(name)
        body = self.java_method_body(source, name)
        if re.search(r"\bfinishFailure\s*\(", body):
            return True
        ignored = {
            "if", "for", "while", "switch", "catch", "return", "new",
            "equals", "toString", "valueOf", "getString", "post", "execute",
        }
        for callee in re.findall(r"(?<!\.)\b([A-Za-z_]\w*)\s*\(", body):
            if callee in ignored or callee in seen:
                continue
            if not re.search(rf"\b{re.escape(callee)}\s*\([^)]*\)\s*(?:throws\s+[^{{]+)?\{{", source):
                continue
            if self.method_reaches_finish_failure(source, callee, seen):
                return True
        return False

    def test_gradle_toolchain_contract(self) -> None:
        settings = self.read("settings.gradle")
        root_build = self.read("build.gradle")
        module_build = self.read("app/build.gradle")
        wrapper = self.read("gradle/wrapper/gradle-wrapper.properties")

        self.assertIn('include ":app"', settings)
        self.assertIn('version "8.7.3"', root_build)
        self.assertIn("gradle-8.9-bin.zip", wrapper)
        for expected in (
            'namespace "com.gameforge.spriteapp"',
            'applicationId "com.gameforge.spriteapp"',
            "compileSdk 35",
            "minSdk 29",
            "targetSdk 35",
            "JavaVersion.VERSION_17",
        ):
            self.assertIn(expected, module_build)
        self.assertNotIn("dependencies {", module_build)

    def test_manifest_is_https_only_and_exports_launcher(self) -> None:
        manifest = ROOT / "app/src/main/AndroidManifest.xml"
        self.assertTrue(manifest.is_file(), f"missing required file: {manifest}")
        root = ET.parse(manifest).getroot()

        permissions = {
            item.attrib[ANDROID_NS + "name"]
            for item in root.findall("uses-permission")
        }
        self.assertEqual({"android.permission.INTERNET"}, permissions)

        application = root.find("application")
        self.assertIsNotNone(application)
        assert application is not None
        self.assertEqual("false", application.attrib[ANDROID_NS + "allowBackup"])
        self.assertEqual("false", application.attrib[ANDROID_NS + "usesCleartextTraffic"])
        self.assertEqual(
            "@xml/network_security_config",
            application.attrib[ANDROID_NS + "networkSecurityConfig"],
        )
        self.assertEqual(
            "@xml/data_extraction_rules",
            application.attrib[ANDROID_NS + "dataExtractionRules"],
        )
        self.assertEqual("@drawable/ic_launcher", application.attrib[ANDROID_NS + "icon"])

        activity = application.find("activity")
        self.assertIsNotNone(activity)
        assert activity is not None
        self.assertEqual("true", activity.attrib[ANDROID_NS + "exported"])
        self.assertEqual("adjustResize", activity.attrib[ANDROID_NS + "windowSoftInputMode"])
        actions = {
            item.attrib[ANDROID_NS + "name"]
            for item in activity.findall("intent-filter/action")
        }
        categories = {
            item.attrib[ANDROID_NS + "name"]
            for item in activity.findall("intent-filter/category")
        }
        self.assertIn("android.intent.action.MAIN", actions)
        self.assertIn("android.intent.category.LAUNCHER", categories)

    def test_network_config_disallows_cleartext(self) -> None:
        config = self.read("app/src/main/res/xml/network_security_config.xml")
        self.assertIn('cleartextTrafficPermitted="false"', config)

    def test_backup_and_device_transfer_exclude_all_app_data(self) -> None:
        rules_path = ROOT / "app/src/main/res/xml/data_extraction_rules.xml"
        self.assertTrue(rules_path.is_file(), f"missing required file: {rules_path}")
        rules = ET.parse(rules_path).getroot()
        for section_name in ("cloud-backup", "device-transfer"):
            section = rules.find(section_name)
            self.assertIsNotNone(section)
            assert section is not None
            excluded = {(item.attrib["domain"], item.attrib["path"])
                        for item in section.findall("exclude")}
            self.assertIn(("root", "."), excluded)

    def test_main_activity_keeps_task10_contract_and_one_secure_webview(self) -> None:
        source = self.main_activity_source()
        for declaration in (
            "TextView statusView;",
            "EditText promptInput;",
            "Button generateButton;",
            "WebView webView;",
            "void status(String message)",
            "void installNavigationPolicy()",
            "void installDownloadHandling()",
        ):
            self.assertIn(declaration, source)

        self.assertEqual(1, len(re.findall(r"new\s+WebView\s*\(", source)))
        for secure_setting in (
            "setAllowFileAccess(false)",
            "setAllowContentAccess(false)",
            "setAllowFileAccessFromFileURLs(false)",
            "setAllowUniversalAccessFromFileURLs(false)",
            "MIXED_CONTENT_NEVER_ALLOW",
            "setJavaScriptCanOpenWindowsAutomatically(false)",
            "setSupportMultipleWindows(false)",
            "setSafeBrowsingEnabled(true)",
        ):
            self.assertIn(secure_setting, source)

        self.assertIn('"https".equalsIgnoreCase(uri.getScheme())', source)
        self.assertIn('isTrustedHost(uri.getHost())', source)
        self.assertIn('host.equals("chatgpt.com")', source)
        self.assertIn('host.equals("auth.openai.com")', source)
        self.assertIn('host.equals("auth0.openai.com")', source)
        self.assertNotIn('host.equals("openai.com")', source)
        self.assertIn("WindowInsets.Type.systemBars()", source)
        self.assertEqual(
            1,
            source.count("setDownloadListener(new SpriteDownloadListener())"),
        )
        self.assertEqual(1, source.count("addJavascriptInterface("))
        self.assertIn(
            'webView.addJavascriptInterface(gameForgeBridge, "GameForgeBridge")',
            source,
        )
        self.assertIn(
            "webView.setDownloadListener(new SpriteDownloadListener())",
            source,
        )
        self.assertIn('@SuppressLint("SetJavaScriptEnabled")', source)

    def test_default_prompt_requests_machine_sliceable_fixed_root_sheet(self) -> None:
        source = self.main_activity_source()

        for required in (
            "4열 × 4행, 총 16프레임",
            "격자선, 셀 테두리, 가이드선은 절대 그리지 말 것",
            "넓고 완전히 비어 있는 순수 흰색(#FFFFFF) 가터",
            "고정 카메라",
            "동일한 캐릭터 크기·비율·픽셀 밀도",
            "골반(root)을 셀 안의 같은 상대 좌표에 유지",
            "그림자, 바닥선, 플랫폼, 파티클, 텍스트, 번호, 색상 마커 없음",
            "점프의 실제 위아래 이동은 게임 물리가 담당",
            "골반 위치를 고정한 채 포즈만 바꿀 것",
            "한 장의 정사각형 PNG 스프라이트 시트",
        ):
            self.assertIn(required, source)

    def test_task10_mission_has_absolute_timeout_and_stale_callback_guards(self) -> None:
        source = self.main_activity_source()
        for expected in (
            "enum Phase",
            "BASELINE",
            "INJECTING",
            "SENDING",
            "POLLING",
            "ACQUIRING",
            "DOWNLOADING",
            "TRANSCODING",
            "PUBLISHING",
            "class Mission",
            "final long id;",
            "final String nonce;",
            "final long deadlineUptime;",
            "final String finalName;",
            "boolean sourceClaimed;",
            "long pendingDownloadId",
            "Uri pendingPublishUri;",
            "Mission activeMission;",
            "boolean missionRunning",
            "boolean isCurrent(long missionId)",
            "boolean claimSource(long missionId",
            "void scheduleMissionTimeout(long missionId)",
            "void finishFailure(long missionId",
            "void finishSuccess(long missionId",
            "generateButton.setEnabled(false)",
            "generateButton.setEnabled(true)",
            "SecureRandom",
        ):
            self.assertIn(expected, source)
        self.assertRegex(source, r"POLL_MS\s*=\s*3000L?")
        self.assertRegex(source, r"TIMEOUT_MS\s*=\s*5\s*\*\s*60\s*\*\s*1000L?")
        self.assertGreaterEqual(source.count("isCurrent("), 12)

    def test_task10_strict_js_flow_scopes_polling_and_prefers_original_source(self) -> None:
        source = self.main_activity_source()
        for method in (
            "buildBaselineJs",
            "buildPromptInjectionJs",
            "buildSendJs",
            "buildImagePollJs",
            "buildOriginalSourceProbeJs",
            "buildPreviewFallbackJs",
            "buildSelectedSourceTransferJs",
            "handleBaselineResult",
            "handleInjectionResult",
            "handleSendResult",
            "handlePollResult",
            "handleSourceProbeResult",
        ):
            self.java_method_body(source, method)
        for expected in (
            "window.__androidWtbTurns",
            "lastElementChild",
            "previousElementSibling",
            "window.__gfBaselineAssistant",
            "window.__gfBaselineImages",
            "latestBusy",
            "composerBusy",
            "clicked-send-button",
            "no-enabled-send",
            "currentSrc||img.src",
            "naturalWidth*img.naturalHeight",
            "GameForgeBridge.submitData",
            "GameForgeBridge.submitHttp",
            "GameForgeBridge.sourceError",
        ):
            self.assertIn(expected, source)
        send_handler = self.java_method_body(source, "handleSendResult")
        self.assertIn('"clicked-send-button".equals', send_handler)
        self.assertIn("finishFailure", send_handler)
        acquire = self.java_method_body(source, "beginAcquire")
        self.assertLess(
            acquire.index("buildOriginalSourceProbeJs"),
            acquire.index("probePreviewFallback"),
        )
        probe_handler = self.java_method_body(source, "handleSourceProbeResult")
        self.assertIn("scheduleOriginalControlFollowup", probe_handler)
        self.assertIn("probePreviewFallback", probe_handler)

    def test_task10_locator_recognizes_current_chatgpt_assistant_turns(self) -> None:
        source = self.main_activity_source()
        locator = self.java_method_body(source, "assistantLocatorJs")

        self.assertIn('[data-message-author-role=\\"assistant\\"]', locator)
        self.assertIn('[data-turn=\\"assistant\\"]', locator)

    def test_task10_image_candidates_do_not_require_viewport_visibility(self) -> None:
        source = self.main_activity_source()
        poll = self.java_method_body(source, "buildImagePollJs")
        preview = self.java_method_body(source, "buildPreviewFallbackJs")

        self.assertIn("const hits=imgs.map", poll)
        self.assertNotIn("const hits=imgs.filter(visible).map", poll)
        self.assertIn("const imgs=[...node.querySelectorAll('img')].map", preview)
        self.assertNotIn(
            "const imgs=[...node.querySelectorAll('img')].filter(visible)",
            preview,
        )

    def test_task10_send_click_requires_explicit_send_semantics(self) -> None:
        source = self.main_activity_source()
        send = self.java_method_body(source, "buildSendJs")

        self.assertIn("data-testid", send)
        self.assertIn("send|보내기|전송", send)
        self.assertIn("no-enabled-send", send)
        self.assertNotIn("window.innerHeight*0.55", send)
        self.assertNotIn("window.innerWidth*0.55", send)

    def test_task10_decode_has_static_and_runtime_heap_budget(self) -> None:
        source = self.main_activity_source()
        self.assertIn("MAX_IMAGE_PIXELS = 16L * 1024 * 1024", source)
        self.assertIn("BITMAP_BYTES_PER_PIXEL = 4L", source)
        self.assertIn("MIN_DECODE_HEADROOM_BYTES = 16L * 1024 * 1024", source)

        heap_gate = self.java_method_body(source, "validateDecodeHeapBudget")
        for expected in (
            "Runtime.getRuntime()",
            "runtime.maxMemory()",
            "runtime.totalMemory()",
            "runtime.freeMemory()",
            "BITMAP_BYTES_PER_PIXEL",
            "MIN_DECODE_HEADROOM_BYTES",
            "이미지 디코드 메모리 여유 부족",
        ):
            self.assertIn(expected, heap_gate)

        transcode = self.java_method_body(source, "transcodeToPngFile")
        self.assertLess(
            transcode.index("validateDecodeHeapBudget"),
            transcode.index("Bitmap bitmap = BitmapFactory.decodeByteArray"),
        )
        bounds = self.java_method_body(source, "validateImageBounds")
        self.assertIn("16 MP 제한", bounds)

    def test_task10_common_png_gate_is_bounded_and_publishes_exact_png(self) -> None:
        source = self.main_activity_source()
        for expected in (
            "MAX_ENCODED_BYTES = 32 * 1024 * 1024",
            "MAX_IMAGE_EDGE = 8192",
            "MAX_IMAGE_PIXELS = 16L * 1024 * 1024",
            "decodeDataUrlBounded",
            "readBounded",
            "transcodeToPngFile",
            "insertPendingPng",
            "verifyPublishedPng",
            "BitmapFactory.Options",
            "inJustDecodeBounds = true",
            "Bitmap.CompressFormat.PNG",
            "MediaStore.MediaColumns.IS_PENDING",
            'MediaStore.MediaColumns.MIME_TYPE, "image/png"',
            "PNG_SIGNATURE",
            'new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US)',
            '"sprite_" +',
            '+ ".png"',
        ):
            self.assertIn(expected, source)
        for forbidden in (
            "MimeTypeMap",
            "setDestinationInExternalPublicDir",
            "suggestedName",
            'fileName += "."',
        ):
            self.assertNotIn(forbidden, source)

    def test_task10_published_row_keeps_exact_name_and_png_mime(self) -> None:
        source = self.main_activity_source()
        verifier = self.java_method_body(source, "verifyPublishedMetadata")
        for expected in (
            "MediaStore.MediaColumns.DISPLAY_NAME",
            "MediaStore.MediaColumns.MIME_TYPE",
            "getContentResolver().query",
            "expectedName.equals",
            '"image/png".equals',
        ):
            self.assertIn(expected, verifier)

        finish = self.java_method_body(source, "verifyPublishedAndFinish")
        self.assertIn("verifyPublishedMetadata(uri, expectedName)", finish)
        self.assertLess(
            finish.index("verifyPublishedMetadata(uri, expectedName)"),
            finish.index("finishSuccess"),
        )

    def test_task10_http_waits_for_download_completion_before_png_success(self) -> None:
        source = self.main_activity_source()
        for expected in (
            "DownloadManager.ACTION_DOWNLOAD_COMPLETE",
            "Context.RECEIVER_NOT_EXPORTED",
            "DownloadManager.Query",
            "DownloadManager.STATUS_SUCCESSFUL",
            "DownloadManager.COLUMN_REASON",
            "getUriForDownloadedFile",
            "setDestinationInExternalFilesDir",
            'request.addRequestHeader("Cookie"',
            'request.addRequestHeader("User-Agent"',
            "handleDownloadComplete",
        ):
            self.assertIn(expected, source)
        enqueue = self.java_method_body(source, "enqueueHttpDownload")
        self.assertIn("downloadManager.enqueue", enqueue)
        self.assertNotIn("finishSuccess", enqueue)
        self.assertNotIn("Toast", enqueue)
        completion = self.java_method_body(source, "handleDownloadComplete")
        self.assertIn("startTranscodeFromDownload", completion)

    def test_task10_http_download_has_status_poll_fallback(self) -> None:
        source = self.main_activity_source()
        enqueue = self.java_method_body(source, "enqueueHttpDownload")

        self.assertIn("DOWNLOAD_STATUS_POLL_MS", source)
        self.assertIn(
            "scheduleDownloadStatusCheck(missionId, downloadId)",
            enqueue,
        )

        schedule = self.java_method_body(source, "scheduleDownloadStatusCheck")
        self.assertIn("handler.postAtTime", schedule)
        self.assertIn("mission", schedule)

        poll = self.java_method_body(source, "pollDownloadStatus")
        for expected in (
            "DownloadManager.STATUS_PENDING",
            "DownloadManager.STATUS_RUNNING",
            "DownloadManager.STATUS_PAUSED",
            "DownloadManager.STATUS_SUCCESSFUL",
            "DownloadManager.STATUS_FAILED",
            "handleDownloadComplete(downloadId)",
            "scheduleDownloadStatusCheck(missionId, downloadId)",
        ):
            self.assertIn(expected, poll)

    def test_task10_navigation_allows_subresources_but_rejects_untrusted_main_frames(self) -> None:
        source = self.main_activity_source()
        for expected in (
            "if (!request.isForMainFrame())",
            "onPageStarted",
            "onReceivedError",
            "onReceivedHttpError",
            "onRenderProcessGone",
            "isTrustedTopLevelUrl",
            "handleNavigationFailure",
        ):
            self.assertIn(expected, source)
        self.assertIn('host.endsWith(".chatgpt.com")', source)
        self.assertIn('host.endsWith(".auth.openai.com")', source)
        self.assertNotIn('host.endsWith(".openai.com")', source)

    def test_task10_renderer_death_is_terminal_for_the_dead_webview(self) -> None:
        source = self.main_activity_source()
        callback = self.java_method_body(source, "onRenderProcessGone")
        self.assertIn("handleRenderProcessGone", callback)

        recovery = self.java_method_body(source, "handleRenderProcessGone")
        for expected in (
            "cleanupMissionResources",
            "generateButton.setEnabled(false)",
            "Toast.makeText",
            "deadWebView.destroy()",
            "webView = null",
            "finish()",
        ):
            self.assertIn(expected, recovery)
        self.assertNotIn("generateButton.setEnabled(true)", recovery)
        self.assertEqual(1, len(re.findall(r"new\s+WebView\s*\(", source)))

    def test_task10_terminal_error_entrypoints_reach_finish_failure(self) -> None:
        source = self.main_activity_source()
        entrypoints = (
            "handleBaselineResult",
            "handleInjectionResult",
            "handleSendResult",
            "handlePollResult",
            "handleSourceProbeResult",
            "handleSelectedSourceResult",
            "routeSource",
            "enqueueHttpDownload",
            "handleDownloadComplete",
            "startTranscodeDataUrl",
            "startTranscodeFromDownload",
            "beginPublish",
            "verifyPublishedAndFinish",
            "handleNavigationFailure",
            "handleBridgeFailure",
        )
        for name in entrypoints:
            with self.subTest(entrypoint=name):
                self.assertTrue(
                    self.method_reaches_finish_failure(source, name),
                    f"{name} does not converge on finishFailure",
                )

    def test_task10_lifecycle_cleans_receivers_workers_and_pending_state(self) -> None:
        source = self.main_activity_source()
        self.assertEqual(1, len(re.findall(r"new\s+WebView\s*\(", source)))
        for expected in (
            "unregisterReceiver(downloadReceiver)",
            "worker.shutdownNow()",
            "cleanupMissionResources",
            "cleanupStaleDownloadStaging",
            "handler.removeCallbacksAndMessages",
        ):
            self.assertIn(expected, source)
        on_destroy = self.java_method_body(source, "onDestroy")
        self.assertIn("webView = null", on_destroy)
        self.assertIn("ownedWebView.destroy()", on_destroy)
        self.assertNotIn("isFinishing()", on_destroy)

    def test_deprecated_api_suppressions_are_scoped_to_compatibility_methods(self) -> None:
        source = self.main_activity_source()
        self.assertIn(
            '@SuppressWarnings("deprecation")\n    private void applySystemBarInsets',
            source,
        )
        self.assertIn(
            '@SuppressWarnings("deprecation")\n    private void configureWebView',
            source,
        )
        self.assertIn(
            '@SuppressWarnings("deprecation")\n    private void registerDownloadReceiver',
            source,
        )
        self.assertEqual(3, source.count('@SuppressWarnings("deprecation")'))


if __name__ == "__main__":
    unittest.main(verbosity=2)
