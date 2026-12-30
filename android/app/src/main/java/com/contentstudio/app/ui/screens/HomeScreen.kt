package com.contentstudio.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.ArrowForward
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Settings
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import android.widget.Toast
import androidx.compose.ui.platform.LocalContext
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.runtime.StudioRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import com.contentstudio.app.ui.theme.StudioPalette

@Composable
fun HomeScreen(
    modifier: Modifier = Modifier,
    onOpenWorkspace: () -> Unit,
    onOpenConversation: (String, String, String) -> Unit,
    onOpenSettings: () -> Unit,
) {
    val colors = StudioPalette.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val activeWorkspaceId by LinuxRuntimeManager.activeCsNextWorkspaceId.collectAsState()
    val activeConversationId by LinuxRuntimeManager.activeCsNextProjectId.collectAsState()
    var openingConversation by remember { mutableStateOf(false) }
    val workspaces by StudioRepository.csNextWorkspaces.collectAsState()
    val conversations by StudioRepository.csNextConversations.collectAsState()
    var prompt by remember { mutableStateOf("") }

    LaunchedEffect(Unit) {
        try {
            StudioRepository.refreshCsNextWorkspaces().forEach { workspace ->
                try {
                    StudioRepository.refreshCsNextConversations(workspace.id)
                } catch (cancel: CancellationException) {
                    throw cancel
                } catch (_: Exception) {
                    // Keep the last known-good Home list; retry when the user opens the Workspace.
                }
            }
        } catch (cancel: CancellationException) {
            throw cancel
        } catch (_: Exception) {
            // A failed refresh must not turn Home into a crash or a false empty state.
        }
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
                onOpenConversation(workspace.id, selected.id, initialPrompt.trim())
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

    val recent = remember(workspaces, conversations) {
        workspaces.flatMap { workspace ->
            conversations[workspace.id].orEmpty().map { conversation ->
                Triple(workspace, conversation, conversation.title.ifBlank { "Conversation baru" })
            }
        }.take(8)
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(colors.bg)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 24.dp, bottom = 22.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column {
                Text("BERANDA", color = colors.textMuted, fontSize = 11.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 1.2.sp)
                Text("Content Studio", color = colors.textPrimary, fontSize = 25.sp, fontWeight = FontWeight.SemiBold)
            }
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(colors.surface)
                    .clickable(onClick = onOpenSettings),
                contentAlignment = Alignment.Center
            ) {
                Icon(Icons.Outlined.Settings, contentDescription = "Pengaturan", tint = colors.textPrimary)
            }
        }

        Text("Mulai dari ide.", color = colors.textPrimary, fontSize = 22.sp, fontWeight = FontWeight.SemiBold)
        Text(
            "Jelaskan hasil yang ingin dibuat. AI akan membantu menentukan langkah dan bahan yang diperlukan.",
            color = colors.textMuted,
            fontSize = 13.sp,
            lineHeight = 19.sp,
            modifier = Modifier.padding(top = 7.dp, bottom = 16.dp)
        )

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(18.dp))
                .background(colors.surface)
                .padding(14.dp)
        ) {
            BasicTextField(
                value = prompt,
                onValueChange = { prompt = it },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(82.dp),
                textStyle = androidx.compose.ui.text.TextStyle(
                    color = colors.textPrimary,
                    fontSize = 15.sp,
                    lineHeight = 21.sp
                ),
                cursorBrush = androidx.compose.ui.graphics.SolidColor(colors.action),
                decorationBox = { inner ->
                    Box {
                        if (prompt.isBlank()) {
                            Text("Apa yang ingin kamu buat atau cari?", color = colors.textMuted, fontSize = 15.sp)
                        }
                        inner()
                    }
                }
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .clickable {
                            openWorkspaceConversation(createNew = true)
                        }
                        .padding(horizontal = 9.dp, vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Outlined.Add, contentDescription = null, tint = colors.textMuted, modifier = Modifier.size(17.dp))
                    Spacer(Modifier.width(5.dp))
                    Text("Chat baru", color = colors.textMuted, fontSize = 12.sp)
                }
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(12.dp))
                        .background(colors.action)
                        .clickable {
                            val text = prompt.trim()
                            openWorkspaceConversation(
                                createNew = text.isBlank(),
                                initialPrompt = text,
                            )
                            prompt = ""
                        }
                        .padding(horizontal = 15.dp, vertical = 10.dp),
                    contentAlignment = Alignment.Center
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(if (openingConversation) "Membuka…" else "Mulai chat", color = colors.onAction, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.width(7.dp))
                        Icon(Icons.Outlined.ArrowForward, contentDescription = null, tint = colors.onAction, modifier = Modifier.size(16.dp))
                    }
                }
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 28.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text("Conversation terbaru", color = colors.textPrimary, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
            Text(
                "Semua",
                color = colors.action,
                fontSize = 12.sp,
                modifier = Modifier.clickable(onClick = onOpenWorkspace).padding(5.dp)
            )
        }

        if (recent.isEmpty()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(colors.surface)
                    .clickable(onClick = onOpenWorkspace)
                    .padding(16.dp)
            ) {
                Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = null, tint = colors.textMuted, modifier = Modifier.size(20.dp))
                Text("Belum ada Conversation", color = colors.textPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium, modifier = Modifier.padding(top = 9.dp))
                Text("Buat Workspace dan Conversation untuk menyimpan proses konten.", color = colors.textMuted, fontSize = 12.sp, lineHeight = 17.sp, modifier = Modifier.padding(top = 4.dp))
            }
        } else {
            recent.forEach { (workspace, conversation, title) ->
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { onOpenConversation(workspace.id, conversation.id, "") }
                        .padding(vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Box(
                        modifier = Modifier
                            .size(38.dp)
                            .clip(RoundedCornerShape(11.dp))
                            .background(colors.surface),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(Icons.Outlined.ChatBubbleOutline, contentDescription = null, tint = colors.textMuted, modifier = Modifier.size(18.dp))
                    }
                    Column(modifier = Modifier.weight(1f).padding(horizontal = 11.dp)) {
                        Text(title, color = colors.textPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(workspace.name, color = colors.textMuted, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 3.dp))
                    }
                    Icon(Icons.Outlined.ArrowForward, contentDescription = "Buka Conversation", tint = colors.textMuted, modifier = Modifier.size(17.dp))
                }
                Box(Modifier.fillMaxWidth().height(1.dp).background(colors.pill))
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 22.dp, bottom = 28.dp)
                .clip(RoundedCornerShape(14.dp))
                .clickable(onClick = onOpenWorkspace)
                .background(colors.surface)
                .padding(15.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(Icons.Outlined.FolderOpen, contentDescription = null, tint = colors.textMuted, modifier = Modifier.size(20.dp))
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text("Workspace", color = colors.textPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
                Text("Kelola identitas konten dan Conversation.", color = colors.textMuted, fontSize = 11.sp, modifier = Modifier.padding(top = 3.dp))
            }
            Icon(Icons.Outlined.ArrowForward, contentDescription = null, tint = colors.textMuted, modifier = Modifier.size(17.dp))
        }
    }
}
