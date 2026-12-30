package com.contentstudio.app.ui.screens.studio

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.runtime.StudioSessionSummary
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
fun StudioScreen(
    modifier: Modifier = Modifier,
    onOpenWorkspace: () -> Unit = {},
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

    LaunchedEffect(Unit) {
        loading = true
        error = null
        try {
            StudioRepository.refreshStudioSessions()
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
            onBack = { selected = null },
        )
        return
    }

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
            "Studio adalah ruang editing dan post-production terpisah dengan chat editing sendiri.",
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
                                StudioRepository.createStudioSession(createTitle.trim(), createDescription.trim())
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
private fun StudioSessionDetail(
    session: StudioSessionSummary,
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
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

    fun refresh() {
        scope.launch {
            error = null
            try {
                messages = StudioRepository.listStudioMessages(session.id)
                assets = StudioRepository.listStudioAssets(session.id)
                compositions = StudioRepository.listStudioCompositions(session.id)
            } catch (e: Exception) {
                error = e.message ?: "Detail Studio tidak dapat dimuat."
            }
        }
    }

    LaunchedEffect(session.id) { refresh() }

    Column(
        modifier = modifier.fillMaxSize().background(colors.bg).statusBarsPadding(),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.Outlined.ArrowBack, contentDescription = "Kembali", tint = colors.textPrimary)
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(session.title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("Studio · chat editing", fontSize = 10.sp, color = colors.textSecondary)
            }
            TextButton(onClick = { refresh() }) { Text("Muat ulang") }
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
            Text("ASET STUDIO (${assets.size})", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
            if (assets.isEmpty()) {
                Text("Belum ada aset. Transfer output dari Conversation Workspace untuk mulai mengedit.", fontSize = 11.sp, color = colors.textSecondary)
            }
            assets.forEach { asset ->
                Text(
                    "${asset.optString("title").ifBlank { "Aset" }} · ${asset.optString("asset_type")} · ${asset.optString("rights_state", "unknown")}",
                    fontSize = 11.sp, color = colors.textPrimary,
                )
            }
            Text("KOMPOSISI (${compositions.size})", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
            if (compositions.isEmpty()) {
                Text("Belum ada komposisi.", fontSize = 11.sp, color = colors.textSecondary)
            }
            compositions.forEach { composition ->
                val id = composition.optString("id")
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(composition.optString("title").ifBlank { "Komposisi" }, fontSize = 12.sp, color = colors.textPrimary)
                        Text(
                            "revisi ${composition.optInt("revision", 1)} · ${composition.optJSONObject("data")?.optString("deliverable_type", "video")}",
                            fontSize = 10.sp, color = colors.textSecondary,
                        )
                    }
                    TextButton(
                        enabled = renderingId.isNullOrBlank(),
                        onClick = {
                            scope.launch {
                                renderingId = id
                                status = null
                                error = null
                                try {
                                    val rendered = StudioRepository.renderStudioComposition(session.id, id)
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
                    ) { Text(if (renderingId == id) "Merender..." else "Render") }
                }
            }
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
                }
            }
            OutlinedTextField(
                value = chatInput,
                onValueChange = { chatInput = it },
                label = { Text("Instruksi editing") },
                minLines = 2,
                maxLines = 4,
                modifier = Modifier.fillMaxWidth(),
            )
            TextButton(
                enabled = chatInput.trim().isNotBlank() && !sending,
                onClick = {
                    val text = chatInput.trim()
                    if (text.isBlank() || sending) return@TextButton
                    sending = true
                    error = null
                    status = null
                    chatInput = ""
                    scope.launch {
                        try {
                            StudioRepository.sendStudioChatTurn(session.id, text)
                            status = "Balasan editing tersimpan."
                            refresh()
                        } catch (e: Exception) {
                            error = e.message ?: "Chat editing gagal diproses. Coba lagi."
                            refresh()
                        } finally {
                            sending = false
                        }
                    }
                },
            ) { Text(if (sending) "Memproses..." else "Kirim") }
        }
    }
}
