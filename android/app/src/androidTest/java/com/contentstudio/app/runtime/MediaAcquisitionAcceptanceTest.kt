package com.contentstudio.app.runtime

import android.Manifest
import android.content.Context
import android.system.Os
import android.util.Base64
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.GrantPermissionRule
import androidx.test.platform.app.InstrumentationRegistry
import com.contentstudio.app.MainActivity
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.After
import org.junit.Assume.assumeTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/**
 * Live Android acceptance for yt-dlp and stock-media acquisition:
 * install/update, YouTube metadata extraction, actual media download,
 * Wikimedia-backed stock fetch, then Bridge Gallery indexing.
 */
@RunWith(AndroidJUnit4::class)
class MediaAcquisitionAcceptanceTest {
    // Only remove a cookie jar this test itself staged from a CI-provided secret.
    // A pre-existing jar imported by the device owner must survive acceptance.
    private var cookieJarStagedByAcceptance = false

    @After
    fun removeAcceptanceStagedCookieJar() {
        if (!cookieJarStagedByAcceptance) return
        cookieJarStagedByAcceptance = false
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        check(YtDlpCookieStore.remove(context)) {
            "Acceptance cleanup could not remove its temporary app-private YouTube cookie jar."
        }
    }

    @get:Rule
    val notificationPermission = GrantPermissionRule.grant(Manifest.permission.POST_NOTIFICATIONS)


    private data class ShellResult(val exitCode: Int, val output: String)

    private fun runInRuntime(context: Context, command: String): ShellResult {
        val output = StringBuilder()
        val exitCode = LinuxRuntimeManager.runInPrefix(context, command) { line ->
            output.append(line).append('\n')
        }
        return ShellResult(exitCode, output.toString())
    }

    private fun resolveStudioPath(studioRoot: File, rawPath: String): File {
        require(rawPath.isNotBlank()) { "Path media dari engine kosong" }
        val reported = File(rawPath)
        return (if (reported.isAbsolute) reported else File(studioRoot, rawPath)).canonicalFile
    }

    private fun awaitRuntimeReady() {
        runBlocking {
            withTimeout(35 * 60 * 1000L) {
                while (!LinuxRuntimeManager.isReady.value) {
                    LinuxRuntimeManager.setupError.value?.let {
                        throw AssertionError("Runtime setup failed: ${it}")
                    }
                    delay(1_000)
                }
            }
        }
    }

    private fun bridgeHealthCheck() {
        assertNotNull("Bridge health check failed", LinuxRuntimeManager.refreshHealth())
    }

    @Test
    fun directMp4DownloadUsesCurlWithoutYtDlpAndAppearsInGallery() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        ActivityScenario.launch(MainActivity::class.java).use {
            awaitRuntimeReady()
            bridgeHealthCheck()

            val paths = BootstrapInstaller.getPaths(context)
            val studioRoot = File(paths.homeDir, "ContentStudio")
            val projectId = "qa_direct_mp4_" + System.currentTimeMillis()
            val workspace = File(studioRoot, "workspaces/" + projectId)
            val assetsDir = File(workspace, "assets")
            assertTrue("Cannot create direct-MP4 QA workspace", assetsDir.mkdirs() || assetsDir.isDirectory)
            File(workspace, "audio").mkdirs()
            File(workspace, "project.json").writeText(
                JSONObject().put("name", projectId).put("title", "Direct MP4 Acquisition QA").put("aspect_ratio", "16:9").toString(),
                Charsets.UTF_8,
            )

            val downloadJson = File(paths.tmpDir, "direct-mp4-download-" + projectId + ".json")
            val ffprobeJson = File(paths.tmpDir, "direct-mp4-ffprobe-" + projectId + ".json")
            downloadJson.delete()
            ffprobeJson.delete()
            var libraryPath: String? = null
            try {
                val command = "cd \"" + paths.homeDir + "/ContentStudio\" && " +
                    "python3 engine/media_fetcher.py download --url 'https://media.w3.org/2010/05/sintel/trailer.mp4' " +
                    "--project '" + projectId + "' > \"" + downloadJson.absolutePath + "\""
                val download = runInRuntime(context, command)
                assertTrue(
                    "Direct MP4 download failed (exit=" + download.exitCode + "): " + download.output,
                    download.exitCode == 0,
                )
                assertTrue("Direct MP4 downloader returned no result JSON", downloadJson.isFile)
                val result = JSONObject(downloadJson.readText(Charsets.UTF_8))
                assertTrue("Direct MP4 downloader did not return status=ok: " + result, result.optString("status") == "ok")
                val qa = result.optJSONObject("qa")
                assertNotNull("Direct MP4 downloader omitted FFprobe QA", qa)
                assertTrue("Direct MP4 failed FFprobe QA: " + qa, qa!!.optBoolean("passed"))
                val projectPath = result.optString("projectFile")
                assertTrue("Direct MP4 result omitted projectFile", projectPath.isNotBlank())
                val projectFile = resolveStudioPath(studioRoot, projectPath)
                assertTrue(
                    "Direct MP4 was not copied into project assets",
                    projectFile.isFile && projectFile.length() > 0L && projectFile.parentFile?.canonicalFile == assetsDir.canonicalFile,
                )

                val rawLibraryPath = result.optString("file")
                assertTrue("Direct MP4 result omitted library file", rawLibraryPath.isNotBlank())
                libraryPath = rawLibraryPath
                val libraryFile = resolveStudioPath(studioRoot, rawLibraryPath)
                assertTrue(
                    "Direct MP4 was not retained in library/media",
                    libraryFile.isFile && libraryFile.length() == projectFile.length() &&
                        libraryFile.parentFile?.canonicalFile == File(studioRoot, "library/media").canonicalFile,
                )

                val ffprobeCommand = "ffprobe -v error -show_entries stream=codec_type,codec_name -of json \"" +
                    projectFile.absolutePath + "\" > \"" + ffprobeJson.absolutePath + "\" && test -s \"" + ffprobeJson.absolutePath + "\""
                val ffprobe = runInRuntime(context, ffprobeCommand)
                assertTrue("Direct MP4 FFprobe process failed: " + ffprobe.output, ffprobe.exitCode == 0)
                val streams = JSONObject(ffprobeJson.readText(Charsets.UTF_8)).optJSONArray("streams")
                assertNotNull("Direct MP4 FFprobe produced no streams", streams)
                assertTrue(
                    "Direct MP4 has no video stream",
                    (0 until streams!!.length()).any { streams.optJSONObject(it)?.optString("codec_type") == "video" },
                )

                val tree = runBlocking { StudioRepository.refreshGallery() }
                val galleryState = StudioRepository.galleryRefreshState.value
                assertTrue(
                    "Gallery refresh failed after direct MP4 download: " + galleryState.error,
                    galleryState.error == null && galleryState.hasLoaded,
                )
                val project = tree.projects.firstOrNull { it.projectId == projectId }
                assertNotNull("Gallery did not index direct-MP4 QA project", project)
                assertTrue(
                    "Gallery did not index direct MP4 project asset",
                    project!!.raw.any { it.name == projectFile.name },
                )
            } finally {
                downloadJson.delete()
                ffprobeJson.delete()
                libraryPath?.let { relative ->
                    runCatching {
                        val libraryRoot = File(studioRoot, "library/media").canonicalFile
                        val candidate = resolveStudioPath(studioRoot, relative)
                        if (candidate.parentFile == libraryRoot) candidate.delete()
                    }
                }
                workspace.deleteRecursively()
            }
        }
    }

    @Test
    fun stockScraperDownloadsAndGalleryIndexesAssetWithoutYouTubeCookies() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        ActivityScenario.launch(MainActivity::class.java).use {
            awaitRuntimeReady()
            bridgeHealthCheck()

            val paths = BootstrapInstaller.getPaths(context)
            val studioRoot = File(paths.homeDir, "ContentStudio")
            val projectId = "qa_stock_gallery_" + System.currentTimeMillis()
            val workspace = File(studioRoot, "workspaces/" + projectId)
            val assetsDir = File(workspace, "assets")
            assertTrue("Cannot create isolated stock-media QA workspace", assetsDir.mkdirs() || assetsDir.isDirectory)
            File(workspace, "audio").mkdirs()
            File(workspace, "project.json").writeText(
                JSONObject().put("name", projectId).put("title", "Stock Media Gallery QA").put("aspect_ratio", "16:9").toString(),
                Charsets.UTF_8,
            )

            val stockJson = File(paths.tmpDir, "stock-gallery-" + projectId + ".json")
            stockJson.delete()
            try {
                val command = "cd \"" + paths.homeDir + "/ContentStudio\" && " +
                    "python3 engine/assets/stock_worker.py --project '" + projectId + "' " +
                    "--out 'workspaces/" + projectId + "/assets/stock-gallery-qa.jpg' " +
                    "--query 'nature landscape' --aspect-ratio '16:9' > \"" + stockJson.absolutePath + "\""
                val stock = runInRuntime(context, command)
                assertTrue("Stock scraper command failed (exit=" + stock.exitCode + "): " + stock.output, stock.exitCode == 0)
                assertTrue("Stock scraper returned no result JSON", stockJson.isFile)
                val result = JSONObject(stockJson.readText(Charsets.UTF_8))
                assertTrue("Stock scraper did not return status=ok: " + result, result.optString("status") == "ok")
                assertTrue("Stock scraper has no source provider: " + result, result.optString("provider").isNotBlank())
                val assetPath = result.optString("file")
                assertTrue("Stock scraper returned no asset path: " + result, assetPath.isNotBlank())
                val asset = resolveStudioPath(studioRoot, assetPath)
                assertTrue(
                    "Stock asset is missing, empty, or outside its project assets folder",
                    asset.isFile && asset.length() > 0L && asset.parentFile?.canonicalFile == assetsDir.canonicalFile,
                )

                val tree = runBlocking { StudioRepository.refreshGallery() }
                val state = StudioRepository.galleryRefreshState.value
                assertTrue("Gallery refresh returned an error: " + state.error, state.error == null && state.hasLoaded)
                val project = tree.projects.firstOrNull { it.projectId == projectId }
                assertNotNull("Gallery did not index the stock-media QA workspace", project)
                assertTrue("Gallery is missing the stock-scraped asset " + asset.name, project!!.raw.any { it.name == asset.name })
            } finally {
                stockJson.delete()
                workspace.deleteRecursively()
            }
        }
    }

    @Test
    fun liveYtDlpAndStockScraperAssetsAreVisibleInGallery() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        ActivityScenario.launch(MainActivity::class.java).use {
            awaitRuntimeReady()
            bridgeHealthCheck()

            val paths = BootstrapInstaller.getPaths(context)
            val importIsolation = runInRuntime(
                context,
                "cd \"" + paths.homeDir + "/ContentStudio\" && python3 -c 'import sys; import engine.media_fetcher; from engine.egress_proxy import PublicEgressProxy; print(\"SSL_MODULE_LOADED=\" + str(\"ssl\" in sys.modules)); print(\"ENGINE_FETCH_MODULE_LOADED=\" + str(\"engine.fetch\" in sys.modules))'",
            )
            assertTrue(
                "yt-dlp parent must not load Python ssl/libcrypto: exit=" + importIsolation.exitCode + "; output=" + importIsolation.output,
                importIsolation.exitCode == 0 &&
                    importIsolation.output.contains("SSL_MODULE_LOADED=False") &&
                    importIsolation.output.contains("ENGINE_FETCH_MODULE_LOADED=False"),
            )
            val studioRoot = File(paths.homeDir, "ContentStudio")
            // Keep product/test failures available to the optional cookie-staging
            // block below, before the runtime network checks begin.
            val failures = mutableListOf<String>()
            // Optional CI-provided Netscape cookie jar. Read the instrumentation
            // argument directly; never interpolate secrets into shell commands or logs.
            val cookieArgument = InstrumentationRegistry.getArguments()
                .getString("YOUTUBE_COOKIES_BASE64")
                ?.trim()
                .orEmpty()
            if (cookieArgument.isNotEmpty()) {
                try {
                    require(cookieArgument.length <= 65_536) {
                        "YOUTUBE_COOKIES_BASE64 exceeds the 48 KiB GitHub secret transport limit"
                    }
                    val decoded = Base64.decode(cookieArgument, Base64.DEFAULT)
                    require(decoded.isNotEmpty() && decoded.size <= 2 * 1024 * 1024) {
                        "YouTube cookie payload size is invalid"
                    }
                    val home = File(paths.homeDir).canonicalFile
                    val configDir = File(home, ".config")
                    val appConfigDir = File(configDir, "contentstudio")
                    val cookieFile = File(appConfigDir, "yt-dlp-cookies.txt")
                    require(!java.nio.file.Files.isSymbolicLink(configDir.toPath())) {
                        "YouTube cookie config directory must not be a symlink"
                    }
                    require(!java.nio.file.Files.isSymbolicLink(appConfigDir.toPath())) {
                        "YouTube cookie application directory must not be a symlink"
                    }
                    require(!java.nio.file.Files.isSymbolicLink(cookieFile.toPath())) {
                        "YouTube cookie file must not be a symlink"
                    }
                    configDir.mkdirs()
                    appConfigDir.mkdirs()
                    require(configDir.isDirectory && appConfigDir.isDirectory) {
                        "Private YouTube cookie directory could not be created"
                    }
                    if (cookieFile.exists()) {
                        // Never overwrite a pre-existing jar belonging to the device user.
                        System.err.println("[ACCEPTANCE] Existing app-private YouTube cookie jar retained.")
                    } else {
                        // Mark before writing so @After can also remove a partial
                        // file if an I/O or permission error interrupts staging.
                        cookieJarStagedByAcceptance = true
                        cookieFile.writeBytes(decoded)
                        Os.chmod(cookieFile.absolutePath, 0x180) // 0600
                        require(cookieFile.isFile) { "YouTube cookie file was not created" }
                        System.err.println("[ACCEPTANCE] Optional private YouTube cookie jar staged.")
                    }
                    java.util.Arrays.fill(decoded, 0.toByte())
                } catch (error: Throwable) {
                    failures += "Optional YouTube cookie secret could not be staged: ${error.message ?: error.javaClass.simpleName}"
                }
            }
            val projectId = "qa_media_acquisition_${System.currentTimeMillis()}"
            val workspace = File(studioRoot, "workspaces/$projectId")
            val assetsDir = File(workspace, "assets")
            assertTrue("Cannot create isolated QA workspace", assetsDir.mkdirs() || assetsDir.isDirectory)
            File(workspace, "audio").mkdirs()
            File(workspace, "project.json").writeText(
                JSONObject()
                    .put("name", projectId)
                    .put("title", "Media Acquisition QA")
                    .put("aspect_ratio", "16:9")
                    .toString(),
                Charsets.UTF_8,
            )

            val environmentSkips = mutableListOf<String>()
            var ytDlpReady = false
            var youtubeVideoId: String? = null
            var downloadedProjectName: String? = null
            var downloadedLibraryPath: String? = null
            var scrapedAssetName: String? = null

                // Compare fresh Python processes across child-spawn and proxy teardown
                // paths with and without Termux exec preload. These probes are network-free.
                val probeModes = listOf(
                    "runtime-facts",
                    "import-only",
                    "child-python-failure",
                    "child-python-failure-posixspawn-off",
                    "child-python-failure-forced-fork",
                    "proxy-idle",
                    "proxy-rejected-request",
                    "proxy-child-python-failure",
                    "proxy-child-python-failure-posixspawn-off",
                    "proxy-child-python-failure-fork-exec",
                    "search-mock-success",
                    "search-mock-challenge",
                    "search-child-success",
                    "search-child-challenge",
                )
                val probeFailures = mutableListOf<String>()
                for ((preloadLabel, pythonCommand) in listOf(
                    "default-preload" to "python3",
                    "without-termux-exec-preload" to "env -u LD_PRELOAD python3",
                )) {
                    for (mode in probeModes) {
                        val command = "cd \"\$HOME/ContentStudio\" && timeout 30s " +
                            pythonCommand + " scripts/diagnose_ytdlp_runtime.py " + mode
                        val probe = runInRuntime(context, command)
                        val probeLabel = preloadLabel + "/" + mode
                        val probeOutput = probe.output.trim().takeLast(1800)
                        if (probe.exitCode != 0 || !probe.output.contains("PROBE_OK=" + mode)) {
                            probeFailures += probeLabel + " exit=" +
                                probe.exitCode + ": " + probeOutput
                            System.err.println("[RUNTIME-PROBE] " + probeLabel + " exit=" + probe.exitCode + " " + probeOutput)
                        } else {
                            // Capture the structured runtime facts and every probe's marker/details
                            // in logcat; otherwise a passing diagnostic would be thrown away.
                            System.err.println("[RUNTIME-PROBE] " + probeLabel + " exit=0 " + probeOutput)
                        }
                    }
                }
                if (probeFailures.isNotEmpty()) {
                    failures += "Android Python/yt-dlp isolation probes failed:\n" +
                        probeFailures.joinToString("\n")
                }

            val update = runInRuntime(
                context,
                """cd "${'$'}HOME/ContentStudio" &&
                   python3 engine/media_fetcher.py update-ytdlp &&
                   "${'$'}HOME/.cache/bin/yt-dlp" --version""".trimIndent(),
            )
            val version = Regex("""\d{4}\.\d{2}\.\d{2}(?:\.\d+)?""")
                .findAll(update.output)
                .lastOrNull()
                ?.value
            if (update.exitCode == 0 && version != null) {
                ytDlpReady = true
            } else {
                failures += "yt-dlp install/version failed (exit=${update.exitCode}): ${update.output.takeLast(1200)}"
            }

            if (ytDlpReady) {
                // Report only whether a valid app-private cookie jar exists.
                // Never expose cookie values or the private cookie path in logs.
                val cookieProbe = runInRuntime(
                    context,
                    """cd "${'$'}HOME/ContentStudio" &&
                       python3 -c 'from engine.media_fetcher import _ytdlp_cookie_args; print("YTDLP_COOKIES_AVAILABLE=" + ("yes" if _ytdlp_cookie_args() else "no"))'""".trimIndent(),
                )
                val youtubeCookiesAvailable =
                    cookieProbe.exitCode == 0 &&
                        cookieProbe.output.contains("YTDLP_COOKIES_AVAILABLE=yes")
                if (cookieProbe.exitCode != 0) {
                    failures += "Could not inspect app-private YouTube cookie status (exit=${cookieProbe.exitCode}): ${cookieProbe.output.takeLast(500)}"
                }

                // Execute the real installed yt-dlp path twice: production's normal
                // Termux exec preload first, then a diagnostic comparison without it.
                // Faulthandler records Python frames if native Scudo aborts the process.
                // Exit 134/SIGABRT remains a hard product failure, never an upstream skip.
                val searchModes = listOf(
                    "default-preload" to "",
                    "without-termux-exec-preload" to "env -u LD_PRELOAD ",
                )
                for ((mode, launcher) in searchModes) {
                    val searchJson = File(paths.tmpDir, "media-search-$projectId-$mode.json")
                    searchJson.parentFile?.mkdirs()
                    searchJson.delete()
                    val pythonCommand = launcher +
                        "PYTHONFAULTHANDLER=1 python3 -X faulthandler"
                    val command =
                        "cd \"\$HOME/ContentStudio\" && " +
                            pythonCommand +
                            " engine/media_fetcher.py search --query 'Sintel trailer Blender Foundation' " +
                            "--source ytdlp --type video --limit 8 > \"${searchJson.absolutePath}\""
                    val search = runInRuntime(context, command)
                    System.err.println(
                        "[YTDLP-REAL-SEARCH] $mode exit=" + search.exitCode + " " +
                            search.output.takeLast(3_000),
                    )
                    try {
                        assertTrue(
                            "yt-dlp YouTube search command failed in $mode (exit=" +
                                search.exitCode + "): " + search.output,
                            search.exitCode == 0,
                        )
                        assertTrue("yt-dlp search returned no JSON output in $mode", searchJson.isFile)
                        val results = JSONArray(searchJson.readText(Charsets.UTF_8))
                        assertTrue("yt-dlp YouTube extractor returned no results in $mode", results.length() > 0)
                        val first = results.getJSONObject(0)
                        val videoId = first.optString("id")
                        assertTrue("yt-dlp result has no video ID in $mode", videoId.isNotBlank())
                        assertTrue(
                            "yt-dlp result did not contain a valid 11-character YouTube video ID in $mode",
                            Regex("^[A-Za-z0-9_-]{11}$").matches(videoId),
                        )
                        assertTrue("yt-dlp result has no title in $mode", first.optString("title").isNotBlank())
                        assertTrue(
                            "yt-dlp returned the wrong source in $mode",
                            first.optString("provider") == "yt-dlp",
                        )
                        if (youtubeVideoId == null) youtubeVideoId = videoId
                    } catch (error: Throwable) {
                        val detail = search.output + "\n" + (error.message ?: "")
                        if (isRecoverableYtDlpBotChallenge(search.exitCode, detail) ||
                            isRecoverableYtDlpVideoUnavailable(search.exitCode, detail)) {
                            val isBotChallenge = isRecoverableYtDlpBotChallenge(search.exitCode, detail)
                            val cookieContext = if (!isBotChallenge) {
                                ""
                            } else when {
                                cookieProbe.exitCode != 0 ->
                                    "The app-private cookie status could not be verified."
                                youtubeCookiesAvailable ->
                                    "App-private YouTube cookies were detected, but the current network egress was still challenged."
                                else ->
                                    "No app-private YouTube cookies are configured. Import a Netscape cookies.txt through Settings → Akses YouTube (opsional) before retrying on the physical device."
                            }
                            val upstreamReason = if (isBotChallenge) {
                                "The current network returned a YouTube bot/sign-in challenge."
                            } else {
                                "The returned YouTube candidates were unavailable upstream; no valid video ID was selected."
                            }
                            val message =
                                "YouTube search was not verified in $mode: $cookieContext " +
                                    upstreamReason + " (exit=" + search.exitCode + "); this is not a successful search."
                            environmentSkips += message
                            System.err.println("[NOT-VERIFIED] $message")
                        } else {
                            failures += "yt-dlp YouTube search/extraction failed in $mode (exit=" +
                                search.exitCode + "): " +
                                (error.message ?: error.javaClass.simpleName) +
                                "; output=" + search.output.takeLast(1_800)
                        }
                    } finally {
                        searchJson.delete()
                    }
                }

                val videoId = youtubeVideoId
                if (videoId.isNullOrBlank()) {
                    if (environmentSkips.isNotEmpty()) {
                        environmentSkips += "YouTube download was not run because search did not produce a verified video ID after the upstream challenge."
                    } else {
                        failures += "YouTube download was not run because yt-dlp did not produce a verified video ID"
                    }
                } else {
                    val youtubeUrl = "https://www.youtube.com/watch?v=$videoId"
                    val downloadJson = File(paths.tmpDir, "media-download-$projectId.json")
                    downloadJson.delete()
                    val download = runInRuntime(
                        context,
                        """cd "${'$'}HOME/ContentStudio" &&
                           python3 engine/media_fetcher.py download --url '$youtubeUrl' --project '$projectId' > "${downloadJson.absolutePath}"""".trimIndent(),
                    )
                    try {
                        assertTrue("yt-dlp real YouTube download failed (exit=${download.exitCode}): ${download.output}", download.exitCode == 0)
                        assertTrue("yt-dlp download returned no result JSON", downloadJson.isFile)
                        val result = JSONObject(downloadJson.readText(Charsets.UTF_8))
                        assertTrue("yt-dlp did not return status=ok: $result", result.optString("status") == "ok")
                        assertTrue(
                            "yt-dlp extracted a different YouTube video than the search result",
                            result.optString("videoId") == videoId,
                        )
                        val qa = result.optJSONObject("qa")
                        assertNotNull("Downloaded media has no FFprobe QA result", qa)
                        assertTrue("Downloaded media failed FFprobe QA: $qa", qa!!.optBoolean("passed"))
                        val projectPath = result.optString("projectFile")
                        assertTrue("yt-dlp result has no projectFile path", projectPath.isNotBlank())
                        val projectFile = resolveStudioPath(studioRoot, projectPath)
                        assertTrue(
                            "Downloaded media was not copied into the expected project assets folder " +
                                "(reported=$projectPath, resolved=${projectFile.absolutePath}, " +
                                "exists=${projectFile.isFile}, bytes=${projectFile.length()}, " +
                                "expected=${assetsDir.canonicalPath})",
                            projectFile.isFile && projectFile.length() > 0L &&
                                projectFile.parentFile?.canonicalFile == assetsDir.canonicalFile,
                        )
                        downloadedProjectName = projectFile.name

                        val libraryPath = result.optString("file")
                        if (libraryPath.isNotBlank()) downloadedLibraryPath = libraryPath
                        val libraryFile = resolveStudioPath(studioRoot, libraryPath)
                        val expectedLibraryDir = File(studioRoot, "library/media").canonicalFile
                        assertTrue(
                            "Downloaded media was not retained in the media library " +
                                "(reported=$libraryPath, resolved=${libraryFile.absolutePath}, " +
                                "exists=${libraryFile.isFile}, bytes=${libraryFile.length()})",
                            libraryFile.isFile && libraryFile.length() > 0L &&
                                libraryFile.parentFile?.canonicalFile == expectedLibraryDir,
                        )
                    } catch (error: Throwable) {
                        failures += "yt-dlp real YouTube download/QA/project-copy failed: ${error.message ?: error.javaClass.simpleName}"
                    } finally {
                        downloadJson.delete()
                    }
                }
            } else {
                failures += "YouTube search and yt-dlp download were not run because binary installation failed"
            }

            val stockOut = "workspaces/$projectId/assets/stock-scrape-qa.jpg"
            val stockJson = File(paths.tmpDir, "stock-scrape-$projectId.json")
            stockJson.delete()
            val stock = runInRuntime(
                context,
                """cd "${'$'}HOME/ContentStudio" &&
                   python3 engine/assets/stock_worker.py --project '$projectId' --out '$stockOut' --query 'nature landscape' --aspect-ratio '16:9' > "${stockJson.absolutePath}"""".trimIndent(),
            )
            try {
                assertTrue("Stock scraper command failed (exit=${stock.exitCode}): ${stock.output}", stock.exitCode == 0)
                assertTrue("Stock scraper returned no result JSON", stockJson.isFile)
                val result = JSONObject(stockJson.readText(Charsets.UTF_8))
                assertTrue("Stock scraper did not return status=ok: $result", result.optString("status") == "ok")
                assertTrue("Stock scraper has no source provider", result.optString("provider").isNotBlank())
                val asset = File(studioRoot, result.optString("file"))
                assertTrue("Scraped stock asset is missing or empty", asset.isFile && asset.length() > 0)
                scrapedAssetName = asset.name
            } catch (error: Throwable) {
                failures += "Wikimedia/Pexels/Pixabay stock scraping/download failed: ${error.message ?: error.javaClass.simpleName}"
            } finally {
                stockJson.delete()
            }

            try {
                val tree = runBlocking { StudioRepository.refreshGallery() }
                val state = StudioRepository.galleryRefreshState.value
                assertTrue("Gallery refresh returned an error: ${state.error}", state.error == null && state.hasLoaded)
                val project = tree.projects.firstOrNull { it.projectId == projectId }
                assertNotNull("Gallery did not index the QA workspace", project)
                val rawNames = project!!.raw.map { it.name }.toSet()
                downloadedProjectName?.let {
                    assertTrue("Gallery is missing the yt-dlp downloaded video $it", it in rawNames)
                }
                scrapedAssetName?.let {
                    assertTrue("Gallery is missing the scraped stock image $it", it in rawNames)
                }
                assertTrue(
                    "Gallery contains neither the yt-dlp nor stock-scraper result",
                    downloadedProjectName != null || scrapedAssetName != null,
                )
            } catch (error: Throwable) {
                failures += "Bridge Gallery indexing/refresh failed: ${error.message ?: error.javaClass.simpleName}"
            } finally {
                // Remove only this test's library artifact and workspace; preserve installed yt-dlp.
                downloadedLibraryPath?.let { relative ->
                    val libraryRoot = File(studioRoot, "library/media").canonicalFile
                    val candidate = resolveStudioPath(studioRoot, relative)
                    if (candidate.parentFile == libraryRoot) candidate.delete()
                }
                workspace.deleteRecursively()
            }

            if (environmentSkips.isNotEmpty()) {
                System.err.println("[ACCEPTANCE] Checks not verified: ${environmentSkips.joinToString(" | ")}")
            }
            assertTrue(
                "Android media-acquisition product checks failed:\n" + failures.joinToString("\n"),
                failures.isEmpty(),
            )
            // A challenge/unavailable result in one client mode must not
            // invalidate acceptance when another mode produced a verified ID,
            // downloaded that exact ID, passed FFprobe, and copied the asset.
            assumeTrue(
                "YouTube acquisition was not verified because all bounded client modes were blocked or returned unavailable candidates: " +
                    environmentSkips.joinToString(" | "),
                environmentSkips.isEmpty() || downloadedProjectName != null,
            )
        }
    }
}
