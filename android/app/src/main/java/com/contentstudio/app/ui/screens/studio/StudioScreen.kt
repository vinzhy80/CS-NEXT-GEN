package com.contentstudio.app.ui.screens.studio

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.runtime.DisposableEffect
import androidx.media3.ui.PlayerView
import com.contentstudio.app.runtime.media.Media3CompositionRuntime
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.StudioMediaFile
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.runtime.StudioSessionSummary
import com.contentstudio.app.ui.components.StudioMediaPlayerDialog
import com.contentstudio.app.ui.components.StudioMediaThumbnail
import com.contentstudio.app.ui.screens.ChatScreen
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun StudioScreen(
    modifier: Modifier = Modifier,
    workspaceId: String,
    conversationId: String,
    onOpenWorkspace: (String) -> Unit = {},
    onNavigateToExtensions: () -> Unit = {},
    onOpenSettings: () -> Unit = {},
    onBackFromSession: (() -> Unit)? = null,
) {
    val colors = StudioPalette.current
    var selected by remember { mutableStateOf<StudioSessionSummary?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(true) }

    LaunchedEffect(workspaceId, conversationId) {
        loading = true
        error = null
        if (workspaceId.isBlank() || conversationId.isBlank()) {
            selected = null
            error = "Studio harus dibuka dari Conversation aktif di Workspace."
            loading = false
            return@LaunchedEffect
        }
        try {
            val bound = StudioRepository.bindStudioToConversation(workspaceId, conversationId)
            val sessionId = bound?.optString("id").orEmpty()
            val refreshed = StudioRepository.refreshStudioSessions()
            selected = refreshed.firstOrNull { it.id == sessionId }
                ?: refreshed.firstOrNull {
                    it.sourceWorkspaceId == workspaceId && it.sourceConversationId == conversationId
                }
            if (selected == null) error = "Editor untuk Conversation ini belum tersedia. Coba buka ulang."
        } catch (e: Exception) {
            error = e.message ?: "Studio tidak dapat dimuat dari Conversation aktif."
        } finally {
            loading = false
        }
    }

    val active = selected
    if (active != null) {
        StudioSessionDetail(
            session = active,
            modifier = modifier,
            onBack = { onBackFromSession?.invoke() ?: run { selected = null } },
            onOpenWorkspace = onOpenWorkspace,
            onNavigateToExtensions = onNavigateToExtensions,
            onOpenSettings = onOpenSettings,
        )
        return
    }

    Column(
        modifier = modifier.fillMaxSize().background(colors.bg).statusBarsPadding()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            if (loading) "Menyiapkan Studio untuk Conversation…"
            else if (selected == null) "Studio Conversation tidak tersedia"
            else "Studio terhubung ke Conversation",
            fontSize = 18.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary,
        )
        Text(
            error ?: "Editor, aset, dan timeline mengikuti konteks Conversation aktif.",
            fontSize = 12.sp, color = colors.textSecondary,
        )
        TextButton(onClick = { onBackFromSession?.invoke() ?: onOpenWorkspace("") }) {
            Text("Kembali ke Conversation")
        }
    }
    return

}

@Composable
private fun StudioSessionDetail(
    session: StudioSessionSummary,
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
    onOpenWorkspace: (String) -> Unit,
    onNavigateToExtensions: () -> Unit,
    onOpenSettings: () -> Unit,
) {
    val colors = StudioPalette.current
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var assets by remember(session.id) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var compositions by remember(session.id) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var importingMedia by remember { mutableStateOf(false) }
    val mediaPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            scope.launch {
                importingMedia = true
                error = null
                status = null
                try {
                    val imported = StudioRepository.importConversationMedia(context, uri, session)
                    status = "Media ditambahkan: ${imported.optString("title").ifBlank { "Aset baru" }}"
                    assets = StudioRepository.listStudioAssets(session.id)
                } catch (e: Exception) {
                    error = e.message ?: "Media tidak dapat diimpor ke Conversation."
                } finally {
                    importingMedia = false
                }
            }
        }
    }
    var renderingId by remember { mutableStateOf<String?>(null) }
    var creatingComposition by remember { mutableStateOf(false) }
    var compositionActionBusy by remember { mutableStateOf(false) }
    var activePane by remember(session.id) { mutableStateOf("editor") }
    var activeCompositionId by remember(session.id) { mutableStateOf("") }
    var timelineZoom by remember(session.id) { mutableStateOf(1f) }
    var previewMedia by remember { mutableStateOf<StudioMediaFile?>(null) }
    var previewUrl by remember { mutableStateOf("") }
    var showPreviewDialog by remember { mutableStateOf(false) }
    var previewingId by remember { mutableStateOf<String?>(null) }
    var media3PreviewRuntime by remember(session.id) { mutableStateOf<Media3CompositionRuntime?>(null) }
    var clipEditorTarget by remember { mutableStateOf<Pair<String, JSONObject>?>(null) }
    var clipTitleInput by remember { mutableStateOf("") }
    var clipXInput by remember { mutableStateOf("0.5") }
    var clipYInput by remember { mutableStateOf("0.5") }
    var clipScaleInput by remember { mutableStateOf("1.0") }
    var clipOpacityInput by remember { mutableStateOf("1.0") }
    var clipGainInput by remember { mutableStateOf("0.0") }
    var clipFadeInInput by remember { mutableStateOf("0") }
    var clipFadeOutInput by remember { mutableStateOf("0") }
    var clipTransitionInInput by remember { mutableStateOf("") }
    var clipTransitionOutInput by remember { mutableStateOf("") }
    var clipTransitionInMsInput by remember { mutableStateOf("250") }
    var clipTransitionOutMsInput by remember { mutableStateOf("250") }
    var textClipTargetTrackId by remember { mutableStateOf<String?>(null) }
    var textClipStartAtMs by remember { mutableStateOf(0L) }
    var textClipInput by remember { mutableStateOf("") }
    var textClipDurationInput by remember { mutableStateOf("5") }
    val studioBusy = importingMedia || compositionActionBusy || !renderingId.isNullOrBlank() || !previewingId.isNullOrBlank()

    fun openAssetPreview(asset: JSONObject, showDialog: Boolean = true) {
        val assetId = asset.optString("id")
        val type = asset.optString("asset_type").lowercase()
        if (assetId.isBlank() || type !in setOf("video", "image", "audio")) {
            error = "Pratinjau hanya tersedia untuk aset video, gambar, dan audio."
            return
        }
        scope.launch {
            try {
                val url = StudioRepository.studioAssetDownloadUrl(session.id, assetId)
                val thumbnailUrl = if (type == "image" || type == "video") {
                    StudioRepository.studioAssetThumbnailUrl(session.id, assetId)
                } else {
                    ""
                }
                previewUrl = url
                previewMedia = StudioMediaFile(
                    id = assetId,
                    name = asset.optString("title").ifBlank { "Aset Studio" },
                    type = type,
                    category = type,
                    project = session.id,
                    relativePath = asset.optString("relative_path"),
                    sizeBytes = asset.optLong("size_bytes"),
                    updatedAt = 0L,
                    streamUrl = url,
                    thumbUrl = thumbnailUrl,
                )
                showPreviewDialog = showDialog
            } catch (e: Exception) {
                error = e.message ?: "Aset tidak dapat dibuka."
            }
        }
    }

    fun refresh() {
        scope.launch {
            error = null
            try {
                assets = StudioRepository.listStudioAssets(session.id)
                compositions = StudioRepository.listStudioCompositions(session.id)
            } catch (e: Exception) {
                error = e.message ?: "Detail Studio tidak dapat dimuat."
            }
        }
    }

    DisposableEffect(media3PreviewRuntime) {
        onDispose { media3PreviewRuntime?.close() }
    }

    LaunchedEffect(session.id) { refresh() }

    LaunchedEffect(compositions) {
        val availableIds = compositions.map { it.optString("id") }.filter { it.isNotBlank() }
        if (activeCompositionId !in availableIds) {
            activeCompositionId = availableIds.firstOrNull().orEmpty()
        }
    }

    Column(
        modifier = modifier.fillMaxSize().background(colors.bg).statusBarsPadding(),
    ) {
        Column(
            modifier = Modifier.fillMaxWidth()
                .background(colors.surface)
                .border(width = 1.dp, color = colors.border, shape = RoundedCornerShape(bottomStart = 18.dp, bottomEnd = 18.dp))
                .padding(horizontal = 12.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(3.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onBack) {
                    Icon(Icons.Outlined.ArrowBack, contentDescription = "Kembali", tint = colors.textPrimary)
                }
                Column(modifier = Modifier.weight(1f)) {
                    Text("WORKSPACE · STUDIO", fontSize = 9.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp, color = colors.textMuted)
                    Text(session.title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                TextButton(onClick = { refresh() }) { Text("Refresh") }
            }
            Text(
                if (session.sourceTitle.isNotBlank()) "Konteks: " + session.sourceTitle else "Editor · Media · Timeline",
                fontSize = 10.sp, color = colors.textSecondary,
                modifier = Modifier.padding(start = 52.dp, bottom = 2.dp),
                maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 8.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(colors.surface)
                .border(1.dp, colors.border, RoundedCornerShape(14.dp))
                .padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            listOf("editor" to "Editor", "conversation" to "Conversation", "media" to "Media").forEach { (key, label) ->
                val selectedPane = activePane == key
                Column(
                    modifier = Modifier.weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (selectedPane) colors.action else Color.Transparent)
                        .clickable { activePane = key }
                        .padding(vertical = 10.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(
                        when (key) { "editor" -> "EDIT"; "media" -> "ASSET"; else -> "CHAT" },
                        fontSize = 9.sp, letterSpacing = 1.sp,
                        fontWeight = FontWeight.Bold,
                        color = if (selectedPane) colors.onAction else colors.textMuted,
                    )
                    Text(
                        label, fontSize = 11.sp,
                        fontWeight = if (selectedPane) FontWeight.SemiBold else FontWeight.Medium,
                        color = if (selectedPane) colors.onAction else colors.textPrimary,
                    )
                }
            }
        }
        if (activePane == "conversation") {
            ChatScreen(
                modifier = Modifier.weight(1f).fillMaxWidth(),
                workspaceId = session.sourceWorkspaceId,
                conversationId = session.sourceConversationId,
                bindConversationContext = true,
                onOpenWorkspace = onOpenWorkspace,
                onNavigateToExtensions = onNavigateToExtensions,
                onOpenSettings = onOpenSettings,
            )
        } else {
            Column(
                modifier = Modifier.weight(1f).fillMaxWidth()
                    .verticalScroll(rememberScrollState()).navigationBarsPadding()
                    .padding(horizontal = 18.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (error != null) {
                    Text(error.orEmpty(), fontSize = 11.sp, color = colors.dangerText)
                }
                if (status != null) {
                    Text(status.orEmpty(), fontSize = 11.sp, color = colors.textPrimary)
                }
            if (activePane == "media") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("MEDIA CONVERSATION", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                        Text("${assets.size} aset tersimpan", fontSize = 10.sp, color = colors.textMuted)
                    }
                    TextButton(
                        enabled = !studioBusy,
                        onClick = { mediaPicker.launch(arrayOf("image/*", "video/*", "audio/*")) },
                    ) { Text(if (importingMedia) "Mengimpor…" else "+ Tambah media") }
                }
                if (assets.isEmpty()) {
                    Text("Pilih gambar, video, atau audio. File akan disimpan langsung pada Conversation aktif.", fontSize = 11.sp, color = colors.textSecondary)
                }
            assets.forEach { asset ->
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(asset.optString("title").ifBlank { "Aset" }, fontSize = 11.sp, color = colors.textPrimary)
                        Text("${asset.optString("asset_type")} · ${asset.optString("rights_state", "unknown")}", fontSize = 9.sp, color = colors.textSecondary)
                    }
                    TextButton(onClick = { openAssetPreview(asset) }) { Text("Lihat") }
                }
            }
            }
            if (activePane == "editor") {
            val activeSettings = compositions.firstOrNull { it.optString("id") == activeCompositionId }
                ?.optJSONObject("data")?.optJSONObject("settings")
            val (canvasAspectRatio, canvasAspectLabel) = studioAspectRatio(activeSettings)
            StudioMediaPreviewStage(
                aspectRatio = canvasAspectRatio,
                aspectLabel = canvasAspectLabel,
                title = compositions.firstOrNull { it.optString("id") == activeCompositionId }
                    ?.optString("title").orEmpty().ifBlank { session.title },
                trackCount = compositions.firstOrNull { it.optString("id") == activeCompositionId }
                    ?.optJSONObject("data")?.optJSONArray("tracks")?.length() ?: 0,
                assetCount = assets.size,
                previewMedia = previewMedia,
                previewUrl = previewUrl,
                media3PreviewRuntime = media3PreviewRuntime,
                onOpenPreview = { if (previewMedia != null) showPreviewDialog = true },
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text("TIMELINE & KOMPOSISI", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                TextButton(
                    enabled = !creatingComposition,
                    onClick = {
                        scope.launch {
                            creatingComposition = true
                            error = null
                            try {
                                val created = StudioRepository.createStudioComposition(session.id, "Komposisi ${compositions.size + 1}")
                                activeCompositionId = created?.optString("id").orEmpty()
                                status = "Komposisi baru siap diedit."
                                refresh()
                            } catch (e: Exception) {
                                error = e.message ?: "Komposisi tidak dapat dibuat."
                            } finally {
                                creatingComposition = false
                            }
                        }
                    },
                ) { Text(if (creatingComposition) "Membuat..." else "+ Komposisi") }
            }
            if (compositions.isEmpty()) {
                Text("Belum ada komposisi. Buat komposisi untuk mulai menyusun timeline.", fontSize = 11.sp, color = colors.textSecondary)
            } else {
                Row(
                    modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    compositions.forEach { item ->
                        val itemId = item.optString("id")
                        val selectedComposition = itemId == activeCompositionId
                        Box(
                            modifier = Modifier.clip(RoundedCornerShape(8.dp))
                                .background(if (selectedComposition) colors.action else colors.surface)
                                .border(1.dp, colors.border, RoundedCornerShape(8.dp))
                                .clickable { activeCompositionId = itemId }
                                .padding(horizontal = 12.dp, vertical = 8.dp),
                        ) {
                            Text(
                                item.optString("title").ifBlank { "Komposisi" },
                                fontSize = 11.sp,
                                fontWeight = if (selectedComposition) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (selectedComposition) colors.onAction else colors.textPrimary,
                                maxLines = 1,
                            )
                        }
                    }
                }
            }
            compositions.firstOrNull { it.optString("id") == activeCompositionId }?.let { composition ->
                val compositionId = composition.optString("id")
                val data = composition.optJSONObject("data") ?: JSONObject()
                val tracks = data.optJSONArray("tracks") ?: JSONArray()
                val compositionContentEndMs = (0 until tracks.length()).mapNotNull { trackIndex ->
                    val trackClips = tracks.optJSONObject(trackIndex)?.optJSONArray("clips") ?: return@mapNotNull null
                    (0 until trackClips.length()).mapNotNull { clipIndex ->
                        trackClips.optJSONObject(clipIndex)?.let {
                            it.optLong("start_ms") + it.optLong("duration_ms")
                        }
                    }.maxOrNull()
                }.maxOrNull() ?: 0L
                val timelineEnd = (compositionContentEndMs + maxOf(compositionContentEndMs / 4L, 2_000L))
                    .coerceAtLeast(10_000L)
                val timelineWidthDp = (timelineEnd.toFloat() / 1000f * 36f * timelineZoom)
                    .coerceAtLeast(320f)
                val timelineScrollState = remember(compositionId) { ScrollState(0) }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(composition.optString("title").ifBlank { "Komposisi" }, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                        Text(
                            "Revisi ${composition.optInt("revision", 1)} · ${data.optString("deliverable_type", "video")} · ${tracks.length()} track",
                            fontSize = 10.sp, color = colors.textSecondary,
                        )
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(2.dp), verticalAlignment = Alignment.CenterVertically) {
                        TextButton(
                            enabled = timelineZoom > 0.5f,
                            onClick = { timelineZoom = (timelineZoom / 1.25f).coerceAtLeast(0.5f) },
                        ) { Text("−") }
                        Text(
                            "${(timelineZoom * 100).toInt()}%",
                            fontSize = 9.sp,
                            color = colors.textMuted,
                        )
                        TextButton(
                            enabled = timelineZoom < 4f,
                            onClick = { timelineZoom = (timelineZoom * 1.25f).coerceAtMost(4f) },
                        ) { Text("+") }
                        TextButton(
                            enabled = !studioBusy && tracks.length() > 0,
                            onClick = {
                                scope.launch {
                                    previewingId = compositionId
                                    status = null
                                    error = null
                                    try {
                                        val media3Plan = StudioRepository.media3StudioPreviewPlan(session.id, compositionId)
                                        media3PreviewRuntime = null
                                        var media3FallbackReason = media3Plan.reasons.take(2).joinToString("; ")
                                        var localPreviewStarted = false
                                        if (media3Plan.supported && media3Plan.plan != null) {
                                            var runtime: Media3CompositionRuntime? = null
                                            try {
                                                runtime = Media3CompositionRuntime(context)
                                                runtime.preparePreview(media3Plan.plan)
                                                runtime.player.playWhenReady = true
                                                media3PreviewRuntime = runtime
                                                previewMedia = null
                                                previewUrl = ""
                                                showPreviewDialog = false
                                                status = "Preview lokal Media3 aktif."
                                                localPreviewStarted = true
                                            } catch (mediaError: Exception) {
                                                runtime?.close()
                                                media3FallbackReason = mediaError.message
                                                    ?: "Media3 tidak dapat memulai preview pada perangkat ini."
                                            }
                                        }
                                        if (!localPreviewStarted) {
                                            val rendered = StudioRepository.renderStudioComposition(
                                                session.id, compositionId, preview = true, previewDurationMs = 8_000L,
                                            )
                                            val assetId = rendered?.optJSONObject("output")?.optString("asset_id").orEmpty()
                                            val latestAssets = StudioRepository.listStudioAssets(session.id)
                                            assets = latestAssets
                                            val previewAsset = latestAssets.firstOrNull { it.optString("id") == assetId }
                                            if (previewAsset != null) {
                                                openAssetPreview(previewAsset, showDialog = false)
                                                status = "Preview backend aktif; Media3 fallback: " + media3FallbackReason
                                            } else {
                                                status = "Preview selesai dibuat, tetapi aset hasil tidak ditemukan."
                                            }
                                        }
                                    } catch (e: Exception) {
                                        error = e.message ?: "Preview Studio gagal."
                                    } finally {
                                        previewingId = null
                                    }
                                }
                            },
                        ) { Text(if (previewingId == compositionId) "Preview..." else "Preview") }
                        TextButton(
                            enabled = !studioBusy && tracks.length() > 0,
                            onClick = {
                                scope.launch {
                                    renderingId = compositionId
                                status = null
                                error = null
                                try {
                                    val rendered = StudioRepository.renderStudioComposition(session.id, compositionId)
                                    val assetId = rendered?.optJSONObject("output")?.optString("asset_id").orEmpty()
                                    status = if (assetId.isNotBlank()) "Render selesai: aset $assetId" else "Render selesai."
                                    refresh()
                                } catch (e: Exception) {
                                    error = e.message ?: "Render Studio gagal."
                                } finally {
                                    renderingId = null
                                }
                            }
                        },
                    ) { Text(if (renderingId == compositionId) "Merender..." else "Render") }
                    }
                }
                Row(
                    modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    listOf("video", "audio", "image", "text", "graphics").forEach { type ->
                        TextButton(
                            enabled = !studioBusy,
                            onClick = {
                                scope.launch {
                                    compositionActionBusy = true
                                    error = null
                                    try {
                                        StudioRepository.studioCompositionAction(
                                            session.id, compositionId,
                                            JSONObject().put("studio_action", "track.add")
                                                .put("name", type.replaceFirstChar { it.uppercase() })
                                                .put("track_type", type),
                                        )
                                        status = "Track $type ditambahkan."
                                        refresh()
                                    } catch (e: Exception) {
                                        error = e.message ?: "Track tidak dapat ditambahkan."
                                    } finally {
                                        compositionActionBusy = false
                                    }
                                }
                            },
                        ) { Text("+ ${type.replaceFirstChar { it.uppercase() }}") }
                    }
                }
                if (tracks.length() == 0) {
                    Text("Timeline masih kosong. Tambahkan track, lalu masukkan aset.", fontSize = 11.sp, color = colors.textSecondary)
                }
                for (trackIndex in 0 until tracks.length()) {
                    val track = tracks.optJSONObject(trackIndex) ?: continue
                    val trackId = track.optString("id")
                    val trackType = track.optString("track_type")
                    val clips = track.optJSONArray("clips") ?: JSONArray()
                    Column(
                        modifier = Modifier.fillMaxWidth()
                            .clip(RoundedCornerShape(8.dp)).background(colors.surface)
                            .border(1.dp, colors.border, RoundedCornerShape(8.dp))
                            .padding(9.dp),
                        verticalArrangement = Arrangement.spacedBy(5.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text("${track.optString("name")} · $trackType", fontSize = 11.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                            TextButton(
                                enabled = !compositionActionBusy,
                                onClick = {
                                    scope.launch {
                                        compositionActionBusy = true
                                        try {
                                            StudioRepository.studioCompositionAction(
                                                session.id, compositionId,
                                                JSONObject().put("studio_action", "track.update")
                                                    .put("track_id", trackId)
                                                    .put("muted", !track.optBoolean("muted", false)),
                                            )
                                            status = if (track.optBoolean("muted", false)) "Track diaktifkan." else "Track dibisukan."
                                            refresh()
                                        } catch (e: Exception) {
                                            error = e.message ?: "Track tidak dapat diperbarui."
                                        } finally {
                                            compositionActionBusy = false
                                        }
                                    }
                                },
                            ) { Text(if (track.optBoolean("muted", false)) "Aktifkan" else "Mute") }
                            TextButton(
                                enabled = !studioBusy,
                                onClick = {
                                    scope.launch {
                                        compositionActionBusy = true
                                        error = null
                                        try {
                                            StudioRepository.studioCompositionAction(
                                                session.id, compositionId,
                                                JSONObject().put("studio_action", "track.update")
                                                    .put("track_id", trackId)
                                                    .put("locked", !track.optBoolean("locked", false)),
                                            )
                                            status = if (track.optBoolean("locked", false)) "Track dibuka." else "Track dikunci."
                                            refresh()
                                        } catch (e: Exception) {
                                            error = e.message ?: "Status lock track tidak dapat diperbarui."
                                        } finally {
                                            compositionActionBusy = false
                                        }
                                    }
                                },
                            ) { Text(if (track.optBoolean("locked", false)) "Unlock" else "Lock") }
                        }
                        if (trackType == "text" || trackType == "captions") {
                            TextButton(
                                enabled = !studioBusy && !track.optBoolean("locked", false),
                                onClick = {
                                    textClipTargetTrackId = trackId
                                    textClipStartAtMs = (0 until clips.length()).mapNotNull { index ->
                                        clips.optJSONObject(index)?.let {
                                            it.optLong("start_ms") + it.optLong("duration_ms")
                                        }
                                    }.maxOrNull() ?: 0L
                                    textClipInput = ""
                                    textClipDurationInput = "5"
                                },
                            ) { Text("+ Tambah teks") }
                        }
                        if (clips.length() == 0) {
                            Text("Track kosong", fontSize = 10.sp, color = colors.textSecondary)
                        } else {
                            val clipItems = (0 until clips.length()).mapNotNull { clips.optJSONObject(it) }
                                .sortedBy { it.optLong("start_ms") }
                            Row(
                                modifier = Modifier.fillMaxWidth().horizontalScroll(timelineScrollState),
                            ) {
                                Column(
                                    modifier = Modifier.width(timelineWidthDp.dp),
                                    verticalArrangement = Arrangement.spacedBy(3.dp),
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                    ) {
                                        for (tickIndex in 0..4) {
                                            val tickMs = timelineEnd * tickIndex / 4L
                                            Text(
                                                "${tickMs / 1000}s",
                                                fontSize = 8.sp,
                                                color = colors.textMuted,
                                            )
                                        }
                                    }
                                    Box(
                                        modifier = Modifier.fillMaxWidth()
                                            .height(1.dp)
                                            .background(colors.border),
                                    )
                                }
                            }
                            var timelineWidthPx by remember(trackId, timelineEnd) { mutableStateOf(0) }
                            Row(
                                modifier = Modifier.fillMaxWidth().horizontalScroll(timelineScrollState),
                            ) {
                                Row(
                                    modifier = Modifier.width(timelineWidthDp.dp).height(34.dp)
                                        .onSizeChanged { timelineWidthPx = it.width }
                                        .clip(RoundedCornerShape(5.dp)).background(colors.pill),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                var cursorMs = 0L
                                clipItems.forEach { clip ->
                                    val originalStartMs = clip.optLong("start_ms").coerceAtLeast(0L)
                                    val startMs = originalStartMs.coerceAtLeast(cursorMs)
                                    val gapMs = (startMs - cursorMs).coerceAtLeast(0L)
                                    if (gapMs > 0L) {
                                        Spacer(Modifier.weight((gapMs.toFloat() / timelineEnd).coerceAtLeast(0.001f)))
                                    }
                                    val durationMs = clip.optLong("duration_ms").coerceAtLeast(1L)
                                    var dragDeltaPx by remember(clip.optString("id")) { mutableStateOf(0f) }
                                    val clipIdForDrag = clip.optString("id")
                                    Box(
                                        modifier = Modifier.weight((durationMs.toFloat() / timelineEnd).coerceAtLeast(0.0001f))
                                            .fillMaxHeight().padding(horizontal = 1.dp)
                                            .clip(RoundedCornerShape(4.dp)).background(colors.action)
                                            .pointerInput(clipIdForDrag, originalStartMs, timelineEnd, timelineWidthPx) {
                                                detectDragGestures(
                                                    onDragStart = { dragDeltaPx = 0f },
                                                    onDragCancel = { dragDeltaPx = 0f },
                                                    onDragEnd = {
                                                        val width = timelineWidthPx
                                                        if (width > 0 && dragDeltaPx != 0f && !track.optBoolean("locked", false)) {
                                                            val deltaMs = (dragDeltaPx / width.toFloat() * timelineEnd).toLong()
                                                            val targetStartMs = (originalStartMs + deltaMs).coerceAtLeast(0L)
                                                            if (targetStartMs != originalStartMs && !studioBusy) {
                                                                scope.launch {
                                                                    compositionActionBusy = true
                                                                    error = null
                                                                    try {
                                                                        StudioRepository.studioCompositionAction(
                                                                            session.id, compositionId,
                                                                            JSONObject().put("studio_action", "clip.move")
                                                                                .put("track_id", trackId)
                                                                                .put("clip_id", clipIdForDrag)
                                                                                .put("target_track_id", trackId)
                                                                                .put("position_ms", targetStartMs),
                                                                        )
                                                                        status = "Posisi clip diperbarui."
                                                                        refresh()
                                                                    } catch (e: Exception) {
                                                                        error = e.message ?: "Posisi clip tidak dapat diperbarui."
                                                                    } finally {
                                                                        compositionActionBusy = false
                                                                    }
                                                                }
                                                            }
                                                        }
                                                        dragDeltaPx = 0f
                                                    },
                                                    onDrag = { _, dragAmount -> dragDeltaPx += dragAmount.x },
                                                )
                                            },
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text(
                                            clip.optString("title").ifBlank { clip.optString("clip_type") },
                                            fontSize = 8.sp, color = colors.onAction, maxLines = 1,
                                        )
                                    }
                                    cursorMs = startMs + durationMs
                                }
                                val trailingMs = (timelineEnd - cursorMs).coerceAtLeast(0L)
                                if (trailingMs > 0L) {
                                    Spacer(
                                        Modifier.weight(
                                            (trailingMs.toFloat() / timelineEnd).coerceAtLeast(0.001f)
                                        )
                                    )
                                }
                                }
                            }
                            clipItems.forEachIndexed { clipIndex, clip ->
                                val clipId = clip.optString("id")
                                val start = clip.optLong("start_ms")
                                val duration = clip.optLong("duration_ms")
                                Column(
                                    modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                                    verticalArrangement = Arrangement.spacedBy(2.dp),
                                ) {
                                    Text(
                                        "${clip.optString("title").ifBlank { clip.optString("clip_type") }} · ${start / 1000.0}s / ${duration / 1000.0}s",
                                        fontSize = 9.sp, color = colors.textPrimary,
                                    )
                                    TextButton(
                                        enabled = !studioBusy && !track.optBoolean("locked", false),
                                        onClick = {
                                            val properties = clip.optJSONObject("properties") ?: JSONObject()
                                            clipEditorTarget = trackId to JSONObject(clip.toString())
                                            clipTitleInput = clip.optString("title")
                                            clipXInput = properties.optDouble("x", 0.5).toString()
                                            clipYInput = properties.optDouble("y", 0.5).toString()
                                            clipScaleInput = properties.optDouble("scale", 1.0).toString()
                                            clipOpacityInput = properties.optDouble("opacity", 1.0).toString()
                                            clipGainInput = properties.optDouble("gain_db", 0.0).toString()
                                            clipFadeInInput = properties.optInt("fade_in_ms", 0).toString()
                                            clipFadeOutInput = properties.optInt("fade_out_ms", 0).toString()
                                            val transitionIn = clip.optJSONObject("transition_in")
                                            val transitionOut = clip.optJSONObject("transition_out")
                                            clipTransitionInInput = transitionIn?.optString("type").orEmpty()
                                            clipTransitionOutInput = transitionOut?.optString("type").orEmpty()
                                            clipTransitionInMsInput = transitionIn?.optInt("duration_ms", 250)?.toString() ?: "250"
                                            clipTransitionOutMsInput = transitionOut?.optInt("duration_ms", 250)?.toString() ?: "250"
                                        },
                                    ) { Text("Setelan") }
                                    Row(
                                        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                                        horizontalArrangement = Arrangement.spacedBy(2.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false) && duration >= 2_000L,
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.trim")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("duration_ms", (duration - 1_000L).coerceAtLeast(1_000L))
                                                                .put("ripple", true),
                                                        )
                                                        status = "Durasi clip dikurangi 1 detik."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Clip tidak dapat dipangkas."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("−1s") }
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false),
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.trim")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("duration_ms", duration + 1_000L)
                                                                .put("ripple", true),
                                                        )
                                                        status = "Durasi clip ditambah 1 detik."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Durasi clip tidak dapat ditambah."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("+1s") }
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false) && clipIndex > 0,
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.move")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("target_track_id", trackId)
                                                                .put("position", clipIndex - 1),
                                                        )
                                                        status = "Clip dipindahkan ke kiri."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Clip tidak dapat dipindahkan."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("←") }
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false) && clipIndex < clipItems.lastIndex,
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.move")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("target_track_id", trackId)
                                                                .put("position", clipIndex + 1),
                                                        )
                                                        status = "Clip dipindahkan ke kanan."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Clip tidak dapat dipindahkan."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("→") }
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false) && duration >= 2_000L,
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.split")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("at_ms", duration / 2L),
                                                        )
                                                        status = "Clip berhasil dipisah."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Clip tidak dapat dipisah."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("Pisah") }
                                        TextButton(
                                            enabled = !studioBusy && !track.optBoolean("locked", false),
                                            onClick = {
                                                scope.launch {
                                                    compositionActionBusy = true
                                                    error = null
                                                    try {
                                                        StudioRepository.studioCompositionAction(
                                                            session.id, compositionId,
                                                            JSONObject().put("studio_action", "clip.remove")
                                                                .put("track_id", trackId)
                                                                .put("clip_id", clipId)
                                                                .put("ripple", true),
                                                        )
                                                        status = "Clip dihapus dari timeline."
                                                        refresh()
                                                    } catch (e: Exception) {
                                                        error = e.message ?: "Clip tidak dapat dihapus."
                                                    } finally {
                                                        compositionActionBusy = false
                                                    }
                                                }
                                            },
                                        ) { Text("Hapus") }
                                    }
                                }
                            }
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            assets.filter { asset ->
                                val kind = asset.optString("asset_type").lowercase()
                                when (trackType) {
                                    "video" -> kind == "video" || kind == "image" || kind == "graphic"
                                    "audio" -> kind == "audio"
                                    "image" -> kind == "image" || kind == "graphic"
                                    "text", "captions" -> false
                                    "graphics" -> kind == "image" || kind == "graphic"
                                    else -> false
                                }
                            }.forEach { asset ->
                                TextButton(
                                    enabled = !studioBusy && !track.optBoolean("locked", false),
                                    onClick = {
                                        scope.launch {
                                            compositionActionBusy = true
                                            error = null
                                            try {
                                                val kind = asset.optString("asset_type").lowercase()
                                                val clipType = if (kind == "graphic") "graphic" else kind
                                                val startAt = (0 until clips.length()).mapNotNull { idx ->
                                                    clips.optJSONObject(idx)?.let { it.optLong("start_ms") + it.optLong("duration_ms") }
                                                }.maxOrNull() ?: 0L
                                                StudioRepository.studioCompositionAction(
                                                    session.id, compositionId,
                                                    JSONObject().put("studio_action", "clip.add")
                                                        .put("track_id", trackId)
                                                        .put("clip_type", clipType)
                                                        .put("asset_id", asset.optString("id"))
                                                        .put("title", asset.optString("title").ifBlank { "Aset" })
                                                        .put("start_ms", startAt)
                                                        .put("duration_ms", asset.optLong("duration_ms").takeIf { it > 0 } ?: 5000L),
                                                )
                                                status = "Aset ditambahkan ke timeline."
                                                refresh()
                                            } catch (e: Exception) {
                                                error = e.message ?: "Aset tidak dapat dimasukkan ke timeline."
                                            } finally {
                                                compositionActionBusy = false
                                            }
                                        }
                                    },
                                ) { Text("+ ${asset.optString("title").ifBlank { "Aset" }}") }
                            }
                        }
                    }
                }
            }
            }

            }
        }
    }
    textClipTargetTrackId?.let { targetTrackId ->
        AlertDialog(
            onDismissRequest = { if (!compositionActionBusy) textClipTargetTrackId = null },
            title = { Text("Tambah teks ke timeline") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = textClipInput,
                        onValueChange = { textClipInput = it.take(500) },
                        label = { Text("Teks") },
                        supportingText = { Text("${textClipInput.length}/500 karakter") },
                        minLines = 2,
                        maxLines = 4,
                    )
                    OutlinedTextField(
                        value = textClipDurationInput,
                        onValueChange = { value -> textClipDurationInput = value.filter(Char::isDigit).take(4) },
                        label = { Text("Durasi (detik)") },
                        singleLine = true,
                    )
                }
            },
            confirmButton = {
                val durationSeconds = textClipDurationInput.toIntOrNull()
                TextButton(
                    enabled = !compositionActionBusy &&
                        textClipInput.isNotBlank() &&
                        durationSeconds != null && durationSeconds in 1..3600,
                    onClick = {
                        val textValue = textClipInput.trim()
                        val durationMs = (durationSeconds ?: 5) * 1000L
                        scope.launch {
                            compositionActionBusy = true
                            error = null
                            try {
                                StudioRepository.studioCompositionAction(
                                    session.id,
                                    activeCompositionId,
                                    JSONObject()
                                        .put("studio_action", "clip.add")
                                        .put("track_id", targetTrackId)
                                        .put("clip_type", "text")
                                        .put("title", textValue.take(80))
                                        .put("start_ms", textClipStartAtMs)
                                        .put("duration_ms", durationMs)
                                        .put(
                                            "properties",
                                            JSONObject()
                                                .put("text", textValue)
                                                .put("font_size", 48)
                                                .put("font_color", "#FFFFFF")
                                                .put("align", "center")
                                                .put("box", false),
                                        ),
                                )
                                status = "Teks ditambahkan ke timeline."
                                textClipTargetTrackId = null
                                refresh()
                            } catch (e: Exception) {
                                error = e.message ?: "Teks tidak dapat ditambahkan ke timeline."
                            } finally {
                                compositionActionBusy = false
                            }
                        }
                    },
                ) { Text(if (compositionActionBusy) "Menambahkan…" else "Tambah") }
            },
            dismissButton = {
                TextButton(
                    enabled = !compositionActionBusy,
                    onClick = { textClipTargetTrackId = null },
                ) { Text("Batal") }
            },
        )
    }

    clipEditorTarget?.let { (trackId, clip) ->
        val clipType = clip.optString("clip_type")
        AlertDialog(
            onDismissRequest = { if (!compositionActionBusy) clipEditorTarget = null },
            title = { Text("Setelan clip") },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(7.dp),
                ) {
                    OutlinedTextField(
                        value = clipTitleInput, onValueChange = { clipTitleInput = it },
                        label = { Text("Nama clip") }, singleLine = true,
                    )
                    if (clipType == "video" || clipType == "image" || clipType == "graphic") {
                        Text("Posisi dan tampilan · nilai 0–1", fontSize = 10.sp, color = colors.textSecondary)
                        OutlinedTextField(value = clipXInput, onValueChange = { clipXInput = it }, label = { Text("Posisi X") }, singleLine = true)
                        OutlinedTextField(value = clipYInput, onValueChange = { clipYInput = it }, label = { Text("Posisi Y") }, singleLine = true)
                        OutlinedTextField(value = clipScaleInput, onValueChange = { clipScaleInput = it }, label = { Text("Skala (0,05–1)") }, singleLine = true)
                        OutlinedTextField(value = clipOpacityInput, onValueChange = { clipOpacityInput = it }, label = { Text("Opasitas (0–1)") }, singleLine = true)
                    }
                    if (clipType != "audio") {
                        Text("Transisi clip", fontSize = 10.sp, color = colors.textSecondary)
                        OutlinedTextField(value = clipTransitionInInput, onValueChange = { clipTransitionInInput = it }, label = { Text("Transisi masuk · fade / wipeleft / slideleft") }, singleLine = true)
                        OutlinedTextField(value = clipTransitionInMsInput, onValueChange = { clipTransitionInMsInput = it }, label = { Text("Durasi masuk (ms)") }, singleLine = true)
                        OutlinedTextField(value = clipTransitionOutInput, onValueChange = { clipTransitionOutInput = it }, label = { Text("Transisi keluar · fade / wipeleft / slideleft") }, singleLine = true)
                        OutlinedTextField(value = clipTransitionOutMsInput, onValueChange = { clipTransitionOutMsInput = it }, label = { Text("Durasi keluar (ms)") }, singleLine = true)
                    }
                    if (clipType == "audio" || clipType == "video") {
                        Text("Audio clip", fontSize = 10.sp, color = colors.textSecondary)
                        OutlinedTextField(value = clipGainInput, onValueChange = { clipGainInput = it }, label = { Text("Gain (dB, −60 sampai 24)") }, singleLine = true)
                        OutlinedTextField(value = clipFadeInInput, onValueChange = { clipFadeInInput = it }, label = { Text("Fade-in (ms)") }, singleLine = true)
                        OutlinedTextField(value = clipFadeOutInput, onValueChange = { clipFadeOutInput = it }, label = { Text("Fade-out (ms)") }, singleLine = true)
                    }
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !compositionActionBusy,
                    onClick = {
                        val properties = JSONObject(clip.optJSONObject("properties")?.toString() ?: "{}")
                        var valid = clipTitleInput.isNotBlank()
                        fun number(value: String, low: Double, high: Double): Double? =
                            value.toDoubleOrNull()?.takeIf { it.isFinite() && it in low..high }
                        if (clipType == "video" || clipType == "image" || clipType == "graphic") {
                            val x = number(clipXInput, 0.0, 1.0)
                            val y = number(clipYInput, 0.0, 1.0)
                            val scale = number(clipScaleInput, 0.05, 1.0)
                            val opacity = number(clipOpacityInput, 0.0, 1.0)
                            valid = valid && x != null && y != null && scale != null && opacity != null
                            if (valid) {
                                properties.put("x", x!!).put("y", y!!).put("scale", scale!!).put("opacity", opacity!!)
                            }
                        }
                        val transitionTypes = setOf("fade", "fadeblack", "fadewhite", "wipeleft", "wiperight", "wipeup", "wipedown", "slideleft", "slideright", "slideup", "slidedown", "dissolve", "pixelize", "zoomin")
                        val transitionInMs = clipTransitionInMsInput.toIntOrNull()?.takeIf { it in 1..clip.optLong("duration_ms").toInt() }
                        val transitionOutMs = clipTransitionOutMsInput.toIntOrNull()?.takeIf { it in 1..clip.optLong("duration_ms").toInt() }
                        val transitionInType = clipTransitionInInput.trim().lowercase()
                        val transitionOutType = clipTransitionOutInput.trim().lowercase()
                        if (clipType != "audio") {
                            valid = valid && (transitionInType.isBlank() || (transitionInType in transitionTypes && transitionInMs != null))
                            valid = valid && (transitionOutType.isBlank() || (transitionOutType in transitionTypes && transitionOutMs != null))
                        }
                        val gain = if (clipType == "audio" || clipType == "video") number(clipGainInput, -60.0, 24.0) else null
                        val fadeIn = if (clipType == "audio" || clipType == "video") clipFadeInInput.toIntOrNull()?.takeIf { it >= 0 && it <= clip.optLong("duration_ms") } else null
                        val fadeOut = if (clipType == "audio" || clipType == "video") clipFadeOutInput.toIntOrNull()?.takeIf { it >= 0 && it <= clip.optLong("duration_ms") } else null
                        if (clipType == "audio" || clipType == "video") {
                            valid = valid && gain != null && fadeIn != null && fadeOut != null && fadeIn + fadeOut <= clip.optLong("duration_ms")
                        }
                        if (!valid) {
                            error = "Periksa nilai: posisi/opasitas 0–1, skala 0,05–1, gain −60–24 dB, total fade tidak melebihi durasi, serta jenis/durasi transisi valid."
                        } else {
                            scope.launch {
                                compositionActionBusy = true
                                error = null
                                try {
                                    StudioRepository.studioCompositionAction(
                                        session.id, activeCompositionId,
                                        JSONObject().put("studio_action", "clip.update")
                                            .put("track_id", trackId)
                                            .put("clip_id", clip.optString("id"))
                                            .put("title", clipTitleInput.trim())
                                            .put("properties", properties)
                                            .apply {
                                                if (clipType != "audio") {
                                                    put("transition_in", if (transitionInType.isBlank()) JSONObject.NULL else JSONObject().put("type", transitionInType).put("duration_ms", transitionInMs))
                                                    put("transition_out", if (transitionOutType.isBlank()) JSONObject.NULL else JSONObject().put("type", transitionOutType).put("duration_ms", transitionOutMs))
                                                }
                                                if (gain != null) put("gain_db", gain)
                                                if (fadeIn != null) put("fade_in_ms", fadeIn)
                                                if (fadeOut != null) put("fade_out_ms", fadeOut)
                                            },
                                    )
                                    status = "Setelan clip disimpan."
                                    clipEditorTarget = null
                                    refresh()
                                } catch (e: Exception) {
                                    error = e.message ?: "Setelan clip gagal disimpan."
                                } finally {
                                    compositionActionBusy = false
                                }
                            }
                        }
                    },
                ) { Text(if (compositionActionBusy) "Menyimpan…" else "Simpan") }
            },
            dismissButton = {
                TextButton(enabled = !compositionActionBusy, onClick = { clipEditorTarget = null }) { Text("Batal") }
            },
        )
    }

    val mediaToPreview = previewMedia
    if (mediaToPreview != null && showPreviewDialog) {
        StudioMediaPlayerDialog(
            media = mediaToPreview,
            fullUrl = previewUrl,
            onDismiss = { showPreviewDialog = false },
        )
    }
}

private fun studioAspectRatio(settings: JSONObject?): Pair<Float, String> {
    val raw = settings?.optString("aspect_ratio").orEmpty().trim()
    val parts = raw.split(":")
    val width = if (parts.size == 2) parts[0].toFloatOrNull() else settings?.optInt("width")?.toFloat()
    val height = if (parts.size == 2) parts[1].toFloatOrNull() else settings?.optInt("height")?.toFloat()
    if (width != null && height != null && width > 0f && height > 0f) {
        val label = if (parts.size == 2) raw else "${width.toInt()}:${height.toInt()}"
        return (width / height).coerceIn(0.25f, 4f) to label
    }
    return (16f / 9f) to "16:9"
}

@Composable
private fun StudioMediaPreviewStage(
    aspectRatio: Float,
    aspectLabel: String,
    title: String,
    trackCount: Int,
    assetCount: Int,
    previewMedia: StudioMediaFile?,
    previewUrl: String,
    media3PreviewRuntime: Media3CompositionRuntime?,
    onOpenPreview: () -> Unit,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("PRATINJAU MEDIA", fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.1.sp, color = colors.textPrimary)
                Text("Aset terpilih ditampilkan pada rasio output Conversation", fontSize = 10.sp, color = colors.textSecondary)
            }
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(7.dp))
                    .background(colors.pill)
                    .border(1.dp, colors.border, RoundedCornerShape(7.dp))
                    .padding(horizontal = 9.dp, vertical = 5.dp),
            ) {
                Text(aspectLabel, fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
            }
        }
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(aspectRatio)
                .clip(RoundedCornerShape(13.dp))
                .background(Color(0xFF111318))
                .border(1.dp, Color(0xFF343942), RoundedCornerShape(13.dp))
                .then(if (previewMedia != null && previewUrl.isNotBlank()) Modifier.clickable(onClick = onOpenPreview) else Modifier),
        ) {
            if (media3PreviewRuntime != null) {
                AndroidView(
                    modifier = Modifier.fillMaxSize(),
                    factory = { viewContext ->
                        PlayerView(viewContext).apply {
                            player = media3PreviewRuntime.player
                            useController = true
                        }
                    },
                    update = { it.player = media3PreviewRuntime.player },
                )
            } else if (previewMedia != null && previewUrl.isNotBlank()) {
                StudioMediaThumbnail(
                    media = previewMedia,
                    fullUrl = previewUrl,
                    modifier = Modifier.fillMaxSize(),
                )
            } else {
            androidx.compose.foundation.Canvas(modifier = Modifier.fillMaxSize()) {
                val step = size.width / 12f
                for (index in 1..11) {
                    val x = step * index
                    drawLine(
                        color = Color.White.copy(alpha = 0.035f),
                        start = androidx.compose.ui.geometry.Offset(x, 0f),
                        end = androidx.compose.ui.geometry.Offset(x, size.height),
                        strokeWidth = 1f,
                    )
                }
                val rowStep = size.height / 8f
                for (index in 1..7) {
                    val y = rowStep * index
                    drawLine(
                        color = Color.White.copy(alpha = 0.035f),
                        start = androidx.compose.ui.geometry.Offset(0f, y),
                        end = androidx.compose.ui.geometry.Offset(size.width, y),
                        strokeWidth = 1f,
                    )
                }
            }
            Column(
                modifier = Modifier.align(Alignment.Center).padding(horizontal = 20.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(7.dp),
            ) {
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(50))
                        .background(Color.White.copy(alpha = 0.10f))
                        .border(1.dp, Color.White.copy(alpha = 0.16f), RoundedCornerShape(50))
                        .padding(horizontal = 10.dp, vertical = 5.dp),
                ) {
                    Text(
                        if (previewMedia != null) "MEDIA TERPILIH" else "BELUM ADA MEDIA DIPILIH",
                        fontSize = 8.sp,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = 1.1.sp,
                        color = Color.White.copy(alpha = 0.78f),
                    )
                }
                Text(
                    title,
                    fontSize = 17.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = Color.White,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                )
                Text(
                    if (previewMedia != null) "Menampilkan aset terpilih atau hasil render Preview komposisi"
                    else "Pilih aset atau jalankan Preview komposisi untuk melihat hasil di sini",
                    fontSize = 10.sp,
                    color = Color.White.copy(alpha = 0.58f),
                    textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                )
            }
            }
            Row(
                modifier = Modifier.align(Alignment.BottomStart).fillMaxWidth()
                    .background(Color.Black.copy(alpha = 0.32f))
                    .padding(horizontal = 11.dp, vertical = 7.dp),
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text("MEDIA PREVIEW", fontSize = 8.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp, color = Color.White.copy(alpha = 0.72f))
                Text("Rasio output · $aspectLabel", fontSize = 8.sp, color = Color.White.copy(alpha = 0.62f))
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf(
                "TRACK" to trackCount.toString(),
                "MEDIA" to assetCount.toString(),
                "FORMAT" to aspectLabel,
            ).forEach { (label, value) ->
                Column(
                    modifier = Modifier.weight(1f)
                        .clip(RoundedCornerShape(9.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(9.dp))
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Text(label, fontSize = 8.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.9.sp, color = colors.textMuted)
                    Text(value, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                }
            }
        }
    }
}
