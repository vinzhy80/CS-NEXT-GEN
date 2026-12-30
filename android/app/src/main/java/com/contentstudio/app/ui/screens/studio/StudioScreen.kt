package com.contentstudio.app.ui.screens.studio

import androidx.compose.foundation.background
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.StudioMediaFile
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.runtime.StudioSessionSummary
import com.contentstudio.app.ui.components.StudioMediaPlayerDialog
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

@Composable
fun StudioScreen(
    modifier: Modifier = Modifier,
    initialSessionId: String? = null,
    onOpenWorkspace: () -> Unit = {},
    onBackFromSession: (() -> Unit)? = null,
    integratedConversation: Boolean = false,
) {
    val colors = StudioPalette.current
    val sessions by StudioRepository.studioSessions.collectAsState()
    val scope = rememberCoroutineScope()
    var selected by remember { mutableStateOf<StudioSessionSummary?>(null) }
    var showCreate by remember { mutableStateOf(false) }
    var createTitle by remember { mutableStateOf("") }
    var createDescription by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(true) }

    LaunchedEffect(initialSessionId) {
        loading = true
        error = null
        if (initialSessionId.isNullOrBlank()) {
            selected = null
            loading = false
            return@LaunchedEffect
        }
        try {
            val refreshed = StudioRepository.refreshStudioSessions()
            selected = refreshed.firstOrNull { it.id == initialSessionId }
            if (selected == null) error = "Editor Conversation tidak ditemukan. Buka ulang dari Workspace."
        } catch (e: Exception) {
            error = e.message ?: "Sesi Studio tidak dapat dimuat."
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
            integratedConversation = integratedConversation,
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
            if (initialSessionId.isNullOrBlank()) "Studio terhubung ke Conversation"
            else if (loading) "Memuat editor Conversation…"
            else "Editor Conversation tidak tersedia",
            fontSize = 18.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary,
        )
        Text(
            error ?: "Pilih Conversation di Workspace untuk membuka editor, aset, dan timeline dalam konteks kerja yang sama.",
            fontSize = 12.sp, color = colors.textSecondary,
        )
        TextButton(onClick = { onBackFromSession?.invoke() ?: onOpenWorkspace() }) {
            Text(if (initialSessionId.isNullOrBlank()) "Buka Workspace" else "Kembali ke Conversation")
        }
    }
    return

    Column(
        modifier = modifier.fillMaxSize().background(colors.bg).statusBarsPadding(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp).padding(top = 10.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column {
                Text("Studio", fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                Text("${sessions.size} sesi editing", fontSize = 12.sp, color = colors.textSecondary)
            }
            TextButton(onClick = onOpenWorkspace) { Text("Dari Workspace") }
        }
        Text(
            "Editor ini terikat pada Workspace Conversation aktif; konteks dan aset tidak dipindahkan ke ruang kerja lain.",
            fontSize = 11.sp,
            color = colors.textSecondary,
            modifier = Modifier.padding(horizontal = 18.dp, vertical = 4.dp),
        )
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 8.dp)
                .clip(RoundedCornerShape(10.dp)).background(colors.pill)
                .border(1.dp, colors.border, RoundedCornerShape(10.dp))
                .clickable { showCreate = true }
                .padding(vertical = 11.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center,
        ) {
            Icon(Icons.Outlined.Add, contentDescription = null, tint = colors.textPrimary)
            Text("  Sesi Studio Baru", fontSize = 13.sp, fontWeight = FontWeight.Medium, color = colors.textPrimary)
        }
        if (error != null) {
            Text(error.orEmpty(), fontSize = 11.sp, color = colors.dangerText, modifier = Modifier.padding(horizontal = 18.dp, vertical = 4.dp))
        }
        if (loading) {
            Text("Memuat Studio...", fontSize = 12.sp, color = colors.textSecondary, modifier = Modifier.padding(horizontal = 18.dp, vertical = 8.dp))
        }
        if (!loading && sessions.isEmpty() && error == null) {
            Text(
                "Belum ada sesi Studio. Mulai langsung di Studio atau transfer output dari Conversation Workspace.",
                fontSize = 12.sp, color = colors.textSecondary,
                modifier = Modifier.padding(horizontal = 18.dp, vertical = 8.dp),
            )
        }
        LazyColumn(
            modifier = Modifier.fillMaxSize().navigationBarsPadding(),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(sessions, key = { it.id }) { session ->
                Column(
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)
                        .clip(RoundedCornerShape(10.dp)).background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(10.dp))
                        .clickable { selected = session }
                        .padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(3.dp),
                ) {
                    Text(session.title, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                    if (session.description.isNotBlank()) {
                        Text(
                            session.description, fontSize = 11.sp, color = colors.textSecondary,
                            maxLines = 2, overflow = TextOverflow.Ellipsis,
                        )
                    }
                    if (session.sourceTitle.isNotBlank()) {
                        Text(
                            "Dari Conversation · " + session.sourceTitle,
                            fontSize = 10.sp,
                            color = colors.action,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    Text(session.status.uppercase(), fontSize = 9.sp, color = colors.textSecondary)
                }
            }
        }
    }

    if (showCreate) {
        AlertDialog(
            onDismissRequest = { showCreate = false },
            title = { Text("Sesi Studio Baru") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = createTitle, onValueChange = { createTitle = it },
                        label = { Text("Judul Studio") }, singleLine = true,
                    )
                    OutlinedTextField(
                        value = createDescription, onValueChange = { createDescription = it },
                        label = { Text("Deskripsi (opsional)") }, minLines = 2, maxLines = 3,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = createTitle.trim().length >= 2,
                    onClick = {
                        scope.launch {
                            try {
                                val created = StudioRepository.createStudioSession(createTitle.trim(), createDescription.trim())
                                val createdId = created?.optString("id").orEmpty()
                                val refreshed = StudioRepository.refreshStudioSessions()
                                selected = refreshed.firstOrNull { it.id == createdId }
                                if (selected == null) {
                                    error = "Sesi berhasil dibuat, tetapi belum dapat dibuka. Pilih sesi dari daftar."
                                }
                                createTitle = ""
                                createDescription = ""
                                showCreate = false
                            } catch (e: Exception) {
                                error = e.message ?: "Sesi Studio tidak dapat dibuat."
                            }
                        }
                    },
                ) { Text("Buat") }
            },
            dismissButton = { TextButton(onClick = { showCreate = false }) { Text("Batal") } },
        )
    }
}

@Composable
private fun StudioPreviewStage(
    title: String,
    trackCount: Int,
    assetCount: Int,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier.fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(18.dp))
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text("CANVAS PREVIEW", fontSize = 9.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold, color = colors.textMuted)
                Text(title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Box(
                modifier = Modifier.clip(RoundedCornerShape(7.dp))
                    .background(colors.pill).padding(horizontal = 9.dp, vertical = 5.dp),
            ) {
                Text("CANVAS", fontSize = 8.sp, letterSpacing = 0.7.sp, fontWeight = FontWeight.Bold, color = colors.textSecondary)
            }
        }
        Box(
            modifier = Modifier.fillMaxWidth()
                .aspectRatio(16f / 9f)
                .clip(RoundedCornerShape(12.dp))
                .background(Color(0xFF111318))
                .border(1.dp, Color(0xFF343943), RoundedCornerShape(12.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Box(
                    modifier = Modifier.clip(RoundedCornerShape(50))
                        .background(Color(0xFF252B35))
                        .padding(horizontal = 12.dp, vertical = 7.dp),
                ) {
                    Text("PREVIEW", fontSize = 9.sp, letterSpacing = 1.4.sp, fontWeight = FontWeight.Bold, color = Color(0xFFE6EAF0))
                }
                Text(
                    if (trackCount == 0) "Canvas belum berisi media" else "Komposisi siap dipreview",
                    fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = Color(0xFFF4F5F7),
                )
                Text(
                    if (trackCount == 0) "Tambahkan media atau track untuk mulai menyusun." else "$trackCount track · $assetCount aset tersedia",
                    fontSize = 10.sp, color = Color(0xFF9CA3AF),
                )
            }
            Box(
                modifier = Modifier.align(Alignment.BottomStart)
                    .padding(10.dp)
                    .clip(RoundedCornerShape(6.dp))
                    .background(Color(0x99212630))
                    .padding(horizontal = 8.dp, vertical = 5.dp),
            ) {
                Text("AREA PREVIEW  ·  16:9", fontSize = 9.sp, color = Color(0xFFE6EAF0), fontWeight = FontWeight.Medium)
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(7.dp),
        ) {
            listOf("Video" to trackCount, "Media" to assetCount, "Rasio" to 1).forEach { (label, value) ->
                Column(
                    modifier = Modifier.weight(1f)
                        .clip(RoundedCornerShape(9.dp))
                        .background(colors.pill)
                        .padding(horizontal = 10.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(label.uppercase(), fontSize = 8.sp, letterSpacing = 0.8.sp, color = colors.textMuted, fontWeight = FontWeight.Bold)
                    Text(if (label == "Rasio") "16:9" else value.toString(), fontSize = 12.sp, color = colors.textPrimary, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}

@Composable
private fun StudioSessionDetail(
    session: StudioSessionSummary,
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
    integratedConversation: Boolean = false,
) {
    val colors = StudioPalette.current
    val scope = rememberCoroutineScope()
    var messages by remember(session.id) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var assets by remember(session.id) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var compositions by remember(session.id) { mutableStateOf<List<JSONObject>>(emptyList()) }
    var chatInput by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var renderingId by remember { mutableStateOf<String?>(null) }
    var creatingComposition by remember { mutableStateOf(false) }
    var compositionActionBusy by remember { mutableStateOf(false) }
    var activePane by remember(session.id) { mutableStateOf("editor") }
    var activeCompositionId by remember(session.id) { mutableStateOf("") }
    var previewMedia by remember { mutableStateOf<StudioMediaFile?>(null) }
    var previewUrl by remember { mutableStateOf("") }
    var previewingId by remember { mutableStateOf<String?>(null) }
    val studioBusy = compositionActionBusy || !renderingId.isNullOrBlank() || !previewingId.isNullOrBlank()

    fun openAssetPreview(asset: JSONObject) {
        val assetId = asset.optString("id")
        val type = asset.optString("asset_type").lowercase()
        if (assetId.isBlank() || type !in setOf("video", "image", "audio")) {
            error = "Pratinjau hanya tersedia untuk aset video, gambar, dan audio."
            return
        }
        scope.launch {
            try {
                val url = StudioRepository.studioAssetDownloadUrl(session.id, assetId)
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
                )
            } catch (e: Exception) {
                error = e.message ?: "Aset tidak dapat dibuka."
            }
        }
    }

    fun refresh() {
        scope.launch {
            error = null
            try {
                if (!integratedConversation) {
                    messages = StudioRepository.listStudioMessages(session.id)
                }
                assets = StudioRepository.listStudioAssets(session.id)
                compositions = StudioRepository.listStudioCompositions(session.id)
            } catch (e: Exception) {
                error = e.message ?: "Detail Studio tidak dapat dimuat."
            }
        }
    }

    fun sendEditingInstruction() {
        val text = chatInput.trim()
        if (text.isBlank() || sending) return
        sending = true
        error = null
        status = null
        scope.launch {
            try {
                val turn = StudioRepository.sendStudioChatTurn(session.id, text)
                if (chatInput == text) chatInput = ""
                val executed = turn?.optJSONArray("tool_steps")?.length() ?: 0
                status = if (executed > 0) "$executed operasi Studio tercatat." else "Balasan editing tersimpan."
                refresh()
            } catch (e: Exception) {
                error = e.message ?: "Chat editing gagal diproses. Coba lagi."
                refresh()
            } finally {
                sending = false
            }
        }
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
                    Text(if (integratedConversation) "WORKSPACE · STUDIO" else "CREATIVE WORKSPACE", fontSize = 9.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.2.sp, color = colors.textMuted)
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

        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).navigationBarsPadding()
                .padding(horizontal = 18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (error != null) {
                Text(error.orEmpty(), fontSize = 11.sp, color = colors.dangerText)
            }
            if (status != null) {
                Text(status.orEmpty(), fontSize = 11.sp, color = colors.textPrimary)
            }
            Row(
                modifier = Modifier.fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(colors.surface)
                    .border(1.dp, colors.border, RoundedCornerShape(14.dp))
                    .padding(4.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                (if (integratedConversation) listOf("editor" to "Editor", "media" to "Media") else listOf("editor" to "Workspace", "media" to "Media", "chat" to "Assistant")).forEach { (key, label) ->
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
                            when (key) { "editor" -> "EDIT"; "media" -> "ASSET"; else -> "AI" },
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
            if (activePane == "media") {
                Text("ASET STUDIO (${assets.size})", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
            if (assets.isEmpty()) {
                Text("Belum ada aset. Transfer output dari Conversation Workspace untuk mulai mengedit.", fontSize = 11.sp, color = colors.textSecondary)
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
            StudioPreviewStage(
                title = compositions.firstOrNull { it.optString("id") == activeCompositionId }
                    ?.optString("title").orEmpty().ifBlank { session.title },
                trackCount = compositions.firstOrNull { it.optString("id") == activeCompositionId }
                    ?.optJSONObject("data")?.optJSONArray("tracks")?.length() ?: 0,
                assetCount = assets.size,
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
                    Row(horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                        TextButton(
                            enabled = !studioBusy && tracks.length() > 0,
                            onClick = {
                                scope.launch {
                                    previewingId = compositionId
                                    status = null
                                    error = null
                                    try {
                                        val rendered = StudioRepository.renderStudioComposition(
                                            session.id, compositionId, preview = true, previewDurationMs = 8_000L,
                                        )
                                        val assetId = rendered?.optJSONObject("output")?.optString("asset_id").orEmpty()
                                        val latestAssets = StudioRepository.listStudioAssets(session.id)
                                        assets = latestAssets
                                        val previewAsset = latestAssets.firstOrNull { it.optString("id") == assetId }
                                        if (previewAsset != null) {
                                            openAssetPreview(previewAsset)
                                            status = "Preview siap diputar."
                                        } else {
                                            status = "Preview selesai dibuat, tetapi aset hasil tidak ditemukan."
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
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 12.dp)
                        .clip(RoundedCornerShape(12.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                        .padding(12.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text("COPILOT STUDIO", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary, letterSpacing = 0.7.sp)
                            Text("Instruksi langsung ke timeline dan aset", fontSize = 10.sp, color = colors.textMuted, modifier = Modifier.padding(top = 2.dp))
                        }
                        if (!integratedConversation) {
                            TextButton(onClick = { activePane = "chat" }) { Text("Riwayat chat") }
                        }
                    }
                    messages.lastOrNull { it.optString("role") == "assistant" }?.let { latest ->
                        Text(
                            latest.optString("content"),
                            fontSize = 11.sp,
                            lineHeight = 16.sp,
                            color = colors.textSecondary,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    OutlinedTextField(
                        value = chatInput,
                        onValueChange = { chatInput = it },
                        enabled = !sending,
                        label = { Text("Minta perubahan pada komposisi…") },
                        minLines = 1,
                        maxLines = 3,
                        modifier = Modifier.fillMaxWidth(),
                    )
                    TextButton(
                        enabled = chatInput.trim().isNotBlank() && !sending && !studioBusy,
                        onClick = { sendEditingInstruction() },
                    ) { Text(if (sending) "Memproses…" else "Kirim ke Copilot") }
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
                        }
                        if (clips.length() == 0) {
                            Text("Track kosong", fontSize = 10.sp, color = colors.textSecondary)
                        } else {
                            val clipItems = (0 until clips.length()).mapNotNull { clips.optJSONObject(it) }
                                .sortedBy { it.optLong("start_ms") }
                            val timelineEnd = clipItems.maxOfOrNull {
                                it.optLong("start_ms") + it.optLong("duration_ms")
                            }?.coerceAtLeast(1L) ?: 1L
                            Row(
                                modifier = Modifier.fillMaxWidth().height(34.dp)
                                    .clip(RoundedCornerShape(5.dp)).background(colors.pill),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                var cursorMs = 0L
                                clipItems.forEach { clip ->
                                    val startMs = clip.optLong("start_ms").coerceAtLeast(cursorMs)
                                    val gapMs = (startMs - cursorMs).coerceAtLeast(0L)
                                    if (gapMs > 0L) {
                                        Spacer(Modifier.weight((gapMs.toFloat() / timelineEnd).coerceAtLeast(0.001f)))
                                    }
                                    val durationMs = clip.optLong("duration_ms").coerceAtLeast(1L)
                                    Box(
                                        modifier = Modifier.weight((durationMs.toFloat() / timelineEnd).coerceAtLeast(0.02f))
                                            .fillMaxHeight().padding(horizontal = 1.dp)
                                            .clip(RoundedCornerShape(4.dp)).background(colors.action),
                                        contentAlignment = Alignment.Center,
                                    ) {
                                        Text(
                                            clip.optString("title").ifBlank { clip.optString("clip_type") },
                                            fontSize = 8.sp, color = colors.onAction, maxLines = 1,
                                        )
                                    }
                                    cursorMs = startMs + durationMs
                                }
                            }
                            clipItems.forEach { clip ->
                                val clipId = clip.optString("id")
                                val start = clip.optLong("start_ms")
                                val duration = clip.optLong("duration_ms")
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Text(
                                        "${clip.optString("title").ifBlank { clip.optString("clip_type") }} · ${start / 1000.0}s / ${duration / 1000.0}s",
                                        fontSize = 9.sp, color = colors.textPrimary,
                                        modifier = Modifier.weight(1f),
                                    )
                                    TextButton(
                                        enabled = !studioBusy && duration >= 2_000L,
                                        onClick = {
                                            scope.launch {
                                                compositionActionBusy = true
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
                                        enabled = !compositionActionBusy,
                                        onClick = {
                                            scope.launch {
                                                compositionActionBusy = true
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
                                    enabled = !compositionActionBusy,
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
            if (activePane == "chat") {
            Text("CHAT EDITING (${messages.size})", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
            if (messages.isEmpty()) {
                Text("Belum ada pesan editing. Tulis instruksi editing di bawah.", fontSize = 11.sp, color = colors.textSecondary)
            }
            messages.forEach { message ->
                Column(
                    modifier = Modifier.fillMaxWidth()
                        .clip(RoundedCornerShape(8.dp)).background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(8.dp))
                        .padding(10.dp),
                ) {
                    Text(message.optString("role").uppercase(), fontSize = 9.sp, color = colors.textSecondary)
                    Text(message.optString("content"), fontSize = 12.sp, color = colors.textPrimary)
                    val toolSteps = message.optJSONObject("metadata")?.optJSONArray("tool_steps")
                    if (toolSteps != null && toolSteps.length() > 0) {
                        Text("OPERASI STUDIO", fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                        for (stepIndex in 0 until toolSteps.length()) {
                            Text("• ${toolSteps.optString(stepIndex)}", fontSize = 9.sp, color = colors.textSecondary)
                        }
                    }
                }
            }
            OutlinedTextField(
                value = chatInput,
                onValueChange = { chatInput = it },
                enabled = !sending,
                label = { Text("Instruksi editing") },
                minLines = 2,
                maxLines = 4,
                modifier = Modifier.fillMaxWidth(),
            )
            TextButton(
                enabled = chatInput.trim().isNotBlank() && !sending,
                onClick = { sendEditingInstruction() },
            ) { Text(if (sending) "Memproses..." else "Kirim") }
            }
        }
    }
    val mediaToPreview = previewMedia
    if (mediaToPreview != null) {
        StudioMediaPlayerDialog(
            media = mediaToPreview,
            fullUrl = previewUrl,
            onDismiss = { previewMedia = null; previewUrl = "" },
        )
    }
}
