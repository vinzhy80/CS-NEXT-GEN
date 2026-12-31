package com.contentstudio.app.ui.screens

import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.AttachFile
import androidx.compose.material.icons.outlined.ArrowForward
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Menu
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.ChatController
import com.contentstudio.app.runtime.HubAttachmentContract
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.ui.components.StudioModelPickerSheet
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
fun HomeScreen(
    modifier: Modifier = Modifier,
    onOpenNavigation: () -> Unit,
    onOpenWorkspace: () -> Unit,
    onOpenConversation: (String, String, String) -> Unit,
    onOpenSettings: () -> Unit,
    onNavigateToExtensions: () -> Unit = {},
) {
    val colors = StudioPalette.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val activeWorkspaceId by LinuxRuntimeManager.activeCsNextWorkspaceId.collectAsState()
    val activeConversationId by LinuxRuntimeManager.activeCsNextConversationId.collectAsState()
    val runningSessionIds by ChatController.runningSessionIds.collectAsState()
    val pendingAttachments by ChatController.pendingAttachments.collectAsState()
    val hubProvider by ChatController.hubProvider.collectAsState()
    var showModelPicker by remember { mutableStateOf(false) }
    val workspaces by StudioRepository.csNextWorkspaces.collectAsState()
    val conversations by StudioRepository.csNextConversations.collectAsState()
    var prompt by remember { mutableStateOf("") }
    var filter by remember { mutableStateOf("Semua") }
    var openingConversation by remember { mutableStateOf(false) }
    var embeddedConversation by remember { mutableStateOf<Pair<String, String>?>(null) }
    BackHandler(enabled = embeddedConversation != null) { embeddedConversation = null }

    val pickAttachment = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            scope.launch {
                try {
                    val uploaded = withContext(Dispatchers.IO) {
                        LinuxRuntimeManager.uploadHubAttachment(context, uri)
                    }
                    val displayName = uri.lastPathSegment?.substringAfterLast('/')?.ifBlank { "file" } ?: "file"
                    when (val result = HubAttachmentContract.resolveUpload(uploaded, displayName)) {
                        is HubAttachmentContract.UploadResult.Uploaded -> ChatController.addAttachment(result.bridgePath)
                        is HubAttachmentContract.UploadResult.Rejected ->
                            Toast.makeText(context, result.message, Toast.LENGTH_LONG).show()
                    }
                } catch (error: Exception) {
                    Toast.makeText(context, error.message ?: "Lampiran gagal ditambahkan.", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    LaunchedEffect(Unit) {
        try {
            StudioRepository.refreshCsNextWorkspaces().forEach { workspace ->
                try {
                    StudioRepository.refreshCsNextConversations(workspace.id)
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (_: Exception) {
                    // Keep the last known-good conversation list.
                }
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (_: Exception) {
            // Home remains usable with the last successful snapshot.
        }
    }

    fun openConversationInline(workspaceId: String, conversationId: String, initialPrompt: String = "") {
        onOpenConversation(workspaceId, conversationId, initialPrompt)
        embeddedConversation = workspaceId to conversationId
    }

    fun openWorkspaceConversation(createNew: Boolean, initialPrompt: String = "") {
        if (openingConversation) return
        openingConversation = true
        scope.launch {
            try {
                var availableWorkspaces = StudioRepository.refreshCsNextWorkspaces()
                var workspace = availableWorkspaces.firstOrNull { it.id == activeWorkspaceId }
                    ?: availableWorkspaces.firstOrNull()
                if (workspace == null) {
                    StudioRepository.createCsNextWorkspace("Workspace Utama")
                    availableWorkspaces = StudioRepository.refreshCsNextWorkspaces()
                    workspace = availableWorkspaces.firstOrNull()
                        ?: throw IllegalStateException("Workspace baru tidak berhasil dibuat")
                }

                val existing = StudioRepository.refreshCsNextConversations(workspace.id)
                val active = existing.firstOrNull { it.id == activeConversationId }
                val selected = if (!createNew && active != null) {
                    active
                } else if (!createNew && existing.isNotEmpty()) {
                    existing.first()
                } else {
                    val title = initialPrompt.trim().take(64).ifBlank { "Conversation baru" }
                    val created = StudioRepository.createCsNextConversation(
                        workspaceId = workspace.id,
                        title = title,
                        brief = "",
                    )
                    val refreshed = StudioRepository.refreshCsNextConversations(workspace.id)
                    val createdId = created?.optString("id").orEmpty()
                    refreshed.firstOrNull { it.id == createdId }
                        ?: refreshed.firstOrNull { it.title == title }
                        ?: refreshed.firstOrNull()
                        ?: throw IllegalStateException("Conversation baru tidak berhasil dibuat")
                }

                LinuxRuntimeManager.setActiveCsNextWorkspaceId(workspace.id, selected.id)
                if (initialPrompt.isNotBlank()) prompt = ""
                openConversationInline(workspace.id, selected.id, initialPrompt.trim())
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (error: Exception) {
                Toast.makeText(
                    context,
                    error.message?.takeIf { it.isNotBlank() }
                        ?: "Conversation tidak dapat dibuka. Coba lagi.",
                    Toast.LENGTH_LONG,
                ).show()
            } finally {
                openingConversation = false
            }
        }
    }

    val activeWorkspace = workspaces.firstOrNull { it.id == activeWorkspaceId }
    val activeConversation = conversations[activeWorkspaceId]
        .orEmpty()
        .firstOrNull { it.id == activeConversationId }
    val recent = remember(workspaces, conversations) {
        workspaces.flatMap { workspace ->
            conversations[workspace.id].orEmpty().map { conversation ->
                Triple(workspace, conversation, conversation.title.ifBlank { "Conversation baru" })
            }
        }.sortedByDescending { it.second.updatedAt }
            .take(12)
    }
    val visibleRecent = remember(recent, filter) {
        when (filter) {
            "Aktif" -> recent.filter { it.second.status.equals("active", ignoreCase = true) }
            "Draft" -> recent.filter { it.second.status.equals("draft", ignoreCase = true) }
            else -> recent
        }
    }

    var activeMessages by remember(activeWorkspaceId, activeConversationId) {
        mutableStateOf<List<JSONObject>>(emptyList())
    }
    var activeMessagesLoading by remember(activeWorkspaceId, activeConversationId) {
        mutableStateOf(false)
    }
    var activeMessagesError by remember(activeWorkspaceId, activeConversationId) {
        mutableStateOf<String?>(null)
    }
    LaunchedEffect(activeWorkspaceId, activeConversationId) {
        if (activeWorkspaceId.isBlank() || activeConversationId.isBlank()) {
            activeMessages = emptyList()
            activeMessagesError = null
            activeMessagesLoading = false
        } else {
            activeMessagesLoading = true
            activeMessagesError = null
            try {
                activeMessages = StudioRepository.listCsNextConversationMessages(
                    activeWorkspaceId, activeConversationId, limit = 12,
                )
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (error: Exception) {
                activeMessages = emptyList()
                activeMessagesError = error.message ?: "Pratinjau Conversation tidak dapat dimuat."
            } finally {
                activeMessagesLoading = false
            }
        }
    }

    embeddedConversation?.let { (workspaceId, conversationId) ->
        ChatScreen(
            modifier = modifier,
            workspaceId = workspaceId,
            conversationId = conversationId,
            bindConversationContext = true,
            onOpenWorkspace = { onOpenWorkspace() },
            onNavigateToExtensions = onNavigateToExtensions,
            onOpenSettings = onOpenSettings,
            onBack = { embeddedConversation = null },
        )
        return
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(colors.bg),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(start = 18.dp, end = 18.dp, top = 15.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            HomeIconAction(
                icon = Icons.Outlined.Menu,
                label = "Buka navigasi",
                colors = colors,
                onClick = onOpenNavigation,
            )
            Column(
                modifier = Modifier.weight(1f).padding(start = 12.dp),
                verticalArrangement = Arrangement.spacedBy(1.dp),
            ) {
                Text(
                    "Beranda",
                    color = colors.textPrimary,
                    fontSize = 21.sp,
                    fontWeight = FontWeight.SemiBold,
                )
                Text(
                    activeWorkspace?.name ?: "Ruang kerja konten",
                    color = colors.textMuted,
                    fontSize = 11.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            HomeIconAction(
                icon = Icons.Outlined.Add,
                label = "Conversation baru",
                colors = colors,
                onClick = { openWorkspaceConversation(createNew = true) },
            )
        }

        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp),
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 15.dp, bottom = 19.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    Icons.Outlined.FolderOpen,
                    contentDescription = null,
                    tint = colors.textSecondary,
                    modifier = Modifier.size(16.dp),
                )
                Text(
                    activeWorkspace?.name ?: "Belum ada Workspace",
                    color = colors.textSecondary,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier
                        .weight(1f)
                        .padding(start = 8.dp),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    "Kelola",
                    color = colors.action,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier
                        .clip(RoundedCornerShape(7.dp))
                        .clickable(onClick = onOpenWorkspace)
                        .padding(horizontal = 8.dp, vertical = 6.dp),
                )
            }

            Text(
                "Ruang untuk ide\nyang ingin diwujudkan.",
                color = colors.textPrimary,
                fontSize = 27.sp,
                lineHeight = 32.sp,
                fontWeight = FontWeight.SemiBold,
                letterSpacing = (-0.65).sp,
            )
            Text(
                "Ceritakan hasil yang kamu inginkan. AI akan membantu menentukan langkah dan alat yang diperlukan.",
                color = colors.textMuted,
                fontSize = 12.sp,
                lineHeight = 18.sp,
                modifier = Modifier.padding(top = 8.dp, bottom = 21.dp),
            )

            if (runningSessionIds.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(bottom = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(colors.successText),
                    )
                    Text(
                        "AI sedang bekerja · ${runningSessionIds.size} sesi",
                        color = colors.successText,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
            }

            if (activeConversation != null) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(13.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(13.dp))
                        .clickable {
                            onOpenConversation(activeWorkspaceId, activeConversation.id, "")
                        }
                        .padding(horizontal = 14.dp, vertical = 13.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            "LANJUTKAN PEKERJAAN",
                            color = colors.textMuted,
                            fontSize = 9.sp,
                            fontWeight = FontWeight.SemiBold,
                            letterSpacing = 0.85.sp,
                            modifier = Modifier.weight(1f),
                        )
                        if (activeMessagesLoading) {
                            Text("Memuat…", color = colors.textMuted, fontSize = 10.sp)
                        } else {
                            Icon(
                                Icons.Outlined.ArrowForward,
                                contentDescription = "Buka Conversation",
                                tint = colors.action,
                                modifier = Modifier.size(17.dp),
                            )
                        }
                    }
                    Text(
                        activeConversation.title.ifBlank { "Conversation baru" },
                        color = colors.textPrimary,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(top = 6.dp),
                    )
                    if (!activeMessagesError.isNullOrBlank()) {
                        Text(
                            "Buka percakapan untuk memuat ulang konteks.",
                            color = colors.textMuted,
                            fontSize = 11.sp,
                            modifier = Modifier.padding(top = 7.dp),
                        )
                    } else {
                        activeMessages.takeLast(2).forEach { message ->
                            val role = message.optString("role")
                            val body = message.optString("content").trim()
                            if (body.isNotBlank() && (role == "user" || role == "assistant")) {
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(top = 10.dp),
                                ) {
                                    Text(
                                        if (role == "assistant") "AI" else "KAMU",
                                        color = if (role == "assistant") colors.action else colors.textMuted,
                                        fontSize = 8.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        letterSpacing = 0.65.sp,
                                    )
                                    Text(
                                        body,
                                        color = colors.textSecondary,
                                        fontSize = 11.sp,
                                        lineHeight = 16.sp,
                                        maxLines = 3,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.padding(top = 3.dp),
                                    )
                                }
                            }
                        }
                        if (activeMessages.isEmpty() && !activeMessagesLoading) {
                            Text(
                                "Conversation siap dilanjutkan. Beri arahan berikutnya melalui kolom pesan.",
                                color = colors.textMuted,
                                fontSize = 11.sp,
                                lineHeight = 16.sp,
                                modifier = Modifier.padding(top = 8.dp),
                            )
                        }
                    }
                }
            } else {
                Text(
                    "Mulai dari percakapan baru. Konteks, referensi, dan hasil kerja akan tersimpan di Workspace.",
                    color = colors.textSecondary,
                    fontSize = 12.sp,
                    lineHeight = 18.sp,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(colors.surface)
                        .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                        .padding(14.dp),
                )
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 25.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "Pekerjaan terbaru",
                    color = colors.textPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    "Semua Workspace",
                    color = colors.action,
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier
                        .clip(RoundedCornerShape(7.dp))
                        .clickable(onClick = onOpenWorkspace)
                        .padding(horizontal = 6.dp, vertical = 5.dp),
                )
            }

            val otherRecent = visibleRecent.filterNot { it.second.id == activeConversationId }
            if (otherRecent.isEmpty()) {
                Text(
                    if (recent.isEmpty()) "Conversation yang kamu mulai akan muncul di sini." else "Belum ada pekerjaan lain.",
                    color = colors.textMuted,
                    fontSize = 11.sp,
                    modifier = Modifier.padding(vertical = 15.dp),
                )
            } else {
                otherRecent.take(6).forEach { (workspace, conversation, title) ->
                    val status = when (conversation.status.lowercase()) {
                        "active" -> "Aktif"
                        "completed" -> "Selesai"
                        "archived" -> "Arsip"
                        else -> "Draft"
                    }
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable {
                                openConversationInline(workspace.id, conversation.id, "")
                            }
                            .padding(vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(34.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(colors.surface),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                Icons.Outlined.ChatBubbleOutline,
                                contentDescription = null,
                                tint = colors.textSecondary,
                                modifier = Modifier.size(16.dp),
                            )
                        }
                        Column(
                            modifier = Modifier
                                .weight(1f)
                                .padding(start = 10.dp, end = 8.dp),
                            verticalArrangement = Arrangement.spacedBy(3.dp),
                        ) {
                            Text(
                                title,
                                color = colors.textPrimary,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Medium,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Text(
                                "${workspace.name} · $status",
                                color = colors.textMuted,
                                fontSize = 10.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Icon(
                            Icons.Outlined.ArrowForward,
                            contentDescription = "Buka Conversation",
                            tint = colors.textMuted,
                            modifier = Modifier.size(14.dp),
                        )
                    }
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .height(1.dp)
                            .background(colors.border),
                    )
                }
            }
            Spacer(Modifier.height(14.dp))
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(colors.bg)
                .padding(horizontal = 15.dp, vertical = 9.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp),
        ) {
            if (pendingAttachments.isNotEmpty()) {
                Row(
                    modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    pendingAttachments.forEach { attachment ->
                        Row(
                            modifier = Modifier
                                .clip(RoundedCornerShape(8.dp))
                                .background(colors.pill)
                                .border(1.dp, colors.border, RoundedCornerShape(8.dp))
                                .clickable { ChatController.removeAttachment(attachment) }
                                .padding(horizontal = 9.dp, vertical = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                attachment.substringAfterLast('/').take(20),
                                color = colors.textSecondary,
                                fontSize = 10.sp,
                            )
                            Text("  ×", color = colors.textMuted, fontSize = 11.sp)
                        }
                    }
                }
            }
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(15.dp))
                    .background(colors.surface)
                    .border(1.dp, colors.border, RoundedCornerShape(15.dp))
                    .padding(horizontal = 8.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                HomeIconAction(
                    icon = Icons.Outlined.AttachFile,
                    label = "Tambah lampiran",
                    colors = colors,
                    onClick = { pickAttachment.launch(HubAttachmentContract.supportedMimeTypes) },
                    compact = true,
                )
                BasicTextField(
                    value = prompt,
                    onValueChange = { prompt = it },
                    modifier = Modifier
                        .weight(1f)
                        .padding(horizontal = 10.dp)
                        .heightIn(min = 38.dp, max = 100.dp),
                    textStyle = TextStyle(
                        color = colors.textPrimary,
                        fontSize = 14.sp,
                        lineHeight = 19.sp,
                    ),
                    cursorBrush = SolidColor(colors.action),
                    maxLines = 4,
                    decorationBox = { inner ->
                        Box {
                            if (prompt.isBlank()) {
                                Text(
                                    "Apa yang ingin kamu kerjakan?",
                                    color = colors.textMuted,
                                    fontSize = 12.sp,
                                )
                            }
                            inner()
                        }
                    },
                )
                Box(
                    modifier = Modifier
                        .padding(start = 6.dp)
                        .size(38.dp)
                        .clip(RoundedCornerShape(11.dp))
                        .background(colors.action)
                        .clickable(enabled = !openingConversation) {
                            val text = prompt.trim()
                            openWorkspaceConversation(
                                createNew = text.isBlank(),
                                initialPrompt = text,
                            )
                        },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        Icons.Outlined.ArrowForward,
                        contentDescription = if (openingConversation) "Membuka Conversation" else "Kirim pesan",
                        tint = colors.onAction,
                        modifier = Modifier.size(18.dp),
                    )
                }
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "Lampiran",
                    color = colors.textMuted,
                    fontSize = 9.sp,
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    when (hubProvider.lowercase()) {
                        "auto" -> "AI Auto"
                        "openrouter" -> "OpenRouter"
                        "gemini" -> "Gemini"
                        "ollama" -> "Local"
                        "custom" -> "Custom"
                        else -> hubProvider.replaceFirstChar { it.uppercase() }
                    },
                    color = colors.textSecondary,
                    fontSize = 9.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable { showModelPicker = true }
                        .padding(horizontal = 6.dp, vertical = 3.dp),
                )
                Spacer(Modifier.weight(1f))
                Text(
                    "Konteks Workspace aktif",
                    color = colors.textMuted,
                    fontSize = 9.sp,
                )
            }
        }

        if (showModelPicker) {
            StudioModelPickerSheet(
                onDismiss = { showModelPicker = false },
                onOpenSettings = {
                    showModelPicker = false
                    onOpenSettings()
                },
            )
        }
    }
}

@Composable
private fun HomeIconAction(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    label: String,
    colors: com.contentstudio.app.ui.theme.StudioColors,
    onClick: () -> Unit,
    compact: Boolean = false,
) {
    Box(
        modifier = Modifier
            .size(if (compact) 38.dp else 38.dp)
            .clip(RoundedCornerShape(11.dp))
            .background(if (compact) colors.pill else colors.surface)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            icon,
            contentDescription = label,
            tint = colors.textSecondary,
            modifier = Modifier.size(18.dp),
        )
    }
}
