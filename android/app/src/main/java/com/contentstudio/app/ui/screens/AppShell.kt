package com.contentstudio.app.ui.screens

import android.widget.Toast
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.data.StudioSettings
import com.contentstudio.app.runtime.ChatController
import com.contentstudio.app.runtime.EngineProjectImporter
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.runtime.StudioForegroundService
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.ui.screens.gallery.GalleryScreen
import com.contentstudio.app.ui.screens.settings.SettingsApiKeysScreen
import com.contentstudio.app.ui.screens.settings.SettingsHomeScreen
import com.contentstudio.app.ui.screens.studio.StudioScreen
import com.contentstudio.app.ui.screens.workspace.WorkspaceDetailsScreen
import com.contentstudio.app.ui.screens.workspace.CsNextWorkspaceDetailsScreen
import com.contentstudio.app.ui.screens.workspace.WorkspaceListScreen
import com.contentstudio.app.ui.theme.StudioDesignSystem
import com.contentstudio.app.ui.theme.StudioPalette
import com.contentstudio.app.ui.theme.TextMuted
import com.contentstudio.app.ui.theme.TextPrimary

/** Kerangka aplikasi: navigasi tunggal, sticky workspace, dan hierarki tombol Back. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun AppShell(
    modifier: Modifier = Modifier,
    incomingPackageUri: Uri? = null,
    onIncomingPackageHandled: () -> Unit = {},
) {
    val context = LocalContext.current
    val stack = remember { mutableStateListOf<StudioRoute>(StudioRoute.Home) }
    var stickyWorkspace by remember { mutableStateOf<String?>(null) }
    var exitArmedAt by remember { mutableLongStateOf(0L) }

    val route = stack.lastOrNull() ?: StudioRoute.Home
    val isImeVisible = WindowInsets.isImeVisible
    val colors = StudioPalette.current
    val userStopped by StudioSettings.runtimeUserStopped.collectAsState()
    val activeWorkspace by LinuxRuntimeManager.activeWorkspace.collectAsState()
    val activeCsNextWorkspaceId by LinuxRuntimeManager.activeCsNextWorkspaceId.collectAsState()
    val activeCsNextConversationId by LinuxRuntimeManager.activeCsNextProjectId.collectAsState()

    LaunchedEffect(activeWorkspace) {
        if (stickyWorkspace.isNullOrBlank() && activeWorkspace.isNotBlank()) {
            stickyWorkspace = activeWorkspace
        }
    }

    LaunchedEffect(Unit) {
        ChatController.ensureInitialized()
        StudioRepository.bootstrap()
    }

    LaunchedEffect(incomingPackageUri) {
        val uri = incomingPackageUri ?: return@LaunchedEffect
        val imported = EngineProjectImporter.importPackage(context, uri)
        onIncomingPackageHandled()
        imported.onSuccess { workspaceName ->
            stickyWorkspace = workspaceName
            LinuxRuntimeManager.setActiveWorkspace(workspaceName)
            stack.clear()
            stack.add(StudioRoute.Home)
            stack.add(StudioRoute.Workspace(workspaceName))
            stack.add(StudioRoute.Board(workspaceName))
            Toast.makeText(context, "Production plan berhasil diimpor ke Workspace baru", Toast.LENGTH_LONG).show()
        }.onFailure { error ->
            Toast.makeText(
                context,
                "Impor .csproject gagal: ${error.message ?: "File tidak dapat diproses"}",
                Toast.LENGTH_LONG,
            ).show()
        }
    }

    fun push(next: StudioRoute) {
        stack.add(next)
    }

    fun goRoot(next: StudioRoute) {
        stack.clear()
        stack.add(StudioRoute.Home)
        if (next !== StudioRoute.Home) stack.add(next)
    }

    fun openWorkspace(name: String) {
        if (name.isBlank()) return
        stickyWorkspace = name
        LinuxRuntimeManager.setActiveWorkspace(name)
        push(StudioRoute.Workspace(name))
    }

    fun selectTab(tab: StudioTab) {
        when (tab) {
            StudioTab.HOME -> goRoot(StudioRoute.Home)
            StudioTab.INBOX -> goRoot(StudioRoute.Inbox)
            StudioTab.EXPLORE -> goRoot(StudioRoute.Explore)
            StudioTab.COPILOT -> {
                val workspaceId = activeCsNextWorkspaceId.trim()
                val conversationId = activeCsNextConversationId.trim()
                if (workspaceId.isNotBlank() && conversationId.isNotBlank()) {
                    stack.clear()
                    stack.add(StudioRoute.Home)
                    stack.add(StudioRoute.WorkspaceConversation(workspaceId, conversationId))
                } else {
                    goRoot(StudioRoute.Home)
                    Toast.makeText(
                        context,
                        "Mulai Conversation dari Beranda untuk membuka Copilot.",
                        Toast.LENGTH_SHORT,
                    ).show()
                }
            }
        }
    }

    BackHandler {
        when (route) {
            is StudioRoute.Workspace, is StudioRoute.CsNextWorkspace -> {
                stack.removeAt(stack.lastIndex)
                if (stack.lastOrNull() !is StudioRoute.WorkspaceList) {
                    stack.add(StudioRoute.WorkspaceList)
                }
            }

            is StudioRoute.StudioSession -> {
                if (stack.size > 1) stack.removeAt(stack.lastIndex) else goRoot(StudioRoute.Studio)
            }

            is StudioRoute.WorkspaceList, is StudioRoute.Gallery, is StudioRoute.Studio,
            is StudioRoute.Inbox, is StudioRoute.Explore -> goRoot(StudioRoute.Home)

            is StudioRoute.WorkspaceConversation -> {
                // Copilot is a child surface of Home, never an app-exit root.
                if (stack.size > 1) stack.removeAt(stack.lastIndex)
                else goRoot(StudioRoute.Home)
            }

            is StudioRoute.Chat -> {
                if (stack.size > 1) {
                    stack.removeAt(stack.lastIndex)
                } else {
                    val now = System.currentTimeMillis()
                    if (now - exitArmedAt < 2000L) {
                        (context as? android.app.Activity)?.finish()
                    } else {
                        exitArmedAt = now
                        Toast.makeText(context, "Tekan sekali lagi untuk keluar", Toast.LENGTH_SHORT).show()
                    }
                }
            }

            is StudioRoute.Home -> {
                val now = System.currentTimeMillis()
                if (now - exitArmedAt < 2000L) {
                    (context as? android.app.Activity)?.finish()
                } else {
                    exitArmedAt = now
                    Toast.makeText(context, "Tekan sekali lagi untuk keluar", Toast.LENGTH_SHORT).show()
                }
            }

            else -> if (stack.size > 1) stack.removeAt(stack.lastIndex)
        }
    }

    val showBottomBar = !isImeVisible && when (route) {
        is StudioRoute.Home,
        is StudioRoute.Inbox,
        is StudioRoute.Explore,
        is StudioRoute.WorkspaceList,
        is StudioRoute.Workspace,
        is StudioRoute.CsNextWorkspace,
        is StudioRoute.WorkspaceConversation,
        is StudioRoute.Chat,
        is StudioRoute.Studio,
        is StudioRoute.Gallery -> true

        else -> false
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(StudioDesignSystem.BgCanvas)
            .imePadding()
    ) {
        if (userStopped) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(colors.surface)
                    .padding(horizontal = 12.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text(
                    text = "Mesin Lokal Berhenti",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.textPrimary
                )
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(colors.action)
                        .clickable {
                            StudioSettings.setRuntimeUserStopped(false)
                            StudioForegroundService.start(context)
                            Thread {
                                LinuxRuntimeManager.ensureServerRunning(context)
                            }.start()
                        }
                        .padding(horizontal = 12.dp, vertical = 6.dp)
                ) {
                    Text(
                        text = "Nyalakan",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = colors.onAction
                    )
                }
            }
        }
        Box(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
        ) {
            when (route) {
                // Beranda stays a real home surface; its composer opens a durable Workspace Conversation.
                is StudioRoute.Home -> HomeScreen(
                    onOpenWorkspace = { goRoot(StudioRoute.WorkspaceList) },
                    onOpenConversation = { workspaceId, conversationId, initialPrompt ->
                        ChatController.setCsNextWorkspaceContext(workspaceId, conversationId)
                        if (initialPrompt.isNotBlank()) {
                            ChatController.setDraftPrompt(initialPrompt)
                        }
                        push(StudioRoute.WorkspaceConversation(workspaceId, conversationId))
                    },
                    onOpenSettings = { push(StudioRoute.Settings) },
                )

                is StudioRoute.Inbox -> InboxScreen(
                    onOpenCopilot = { selectTab(StudioTab.COPILOT) },
                )

                is StudioRoute.Explore -> ExploreScreen(
                    onOpenWorkspace = { goRoot(StudioRoute.WorkspaceList) },
                    onOpenStudio = { goRoot(StudioRoute.Studio) },
                    onOpenLibrary = { goRoot(StudioRoute.Gallery) },
                )

                is StudioRoute.WorkspaceList -> WorkspaceListScreen(
                    onOpenCsNextWorkspace = { id -> push(StudioRoute.CsNextWorkspace(id)) },
                )

                is StudioRoute.CsNextWorkspace -> CsNextWorkspaceDetailsScreen(
                    workspaceId = route.id,
                    onBack = {
                        stack.removeAt(stack.lastIndex)
                        if (stack.lastOrNull() !is StudioRoute.WorkspaceList) {
                            stack.add(StudioRoute.WorkspaceList)
                        }
                    },
                    onOpenChat = { conversationId ->
                        ChatController.setCsNextWorkspaceContext(route.id, conversationId)
                        // Workspace/Conversation scope is carried by the authenticated bridge,
                        // not injected as a fake user message. Existing history is resumed.
                        push(StudioRoute.WorkspaceConversation(route.id, conversationId.orEmpty()))
                    },
                    onOpenStudio = { sessionId -> push(StudioRoute.StudioSession(sessionId)) },
                )

                is StudioRoute.Workspace -> WorkspaceDetailsScreen(
                    workspaceName = route.name,
                    onBack = {
                        stack.removeAt(stack.lastIndex)
                        if (stack.lastOrNull() !is StudioRoute.WorkspaceList) {
                            stack.add(StudioRoute.WorkspaceList)
                        }
                    },
                    onOpenBoard = { push(StudioRoute.Board(route.name)) },
                    onOpenVoice = { push(StudioRoute.Voice(route.name)) },
                    onOpenChat = { goRoot(StudioRoute.Home) },
                )

                is StudioRoute.Studio -> StudioScreen(
                    onOpenWorkspace = { goRoot(StudioRoute.WorkspaceList) },
                )

                is StudioRoute.StudioSession -> StudioScreen(
                    initialSessionId = route.sessionId,
                    onOpenWorkspace = { goRoot(StudioRoute.WorkspaceList) },
                    onBackFromSession = {
                        if (stack.size > 1) stack.removeAt(stack.lastIndex)
                        else goRoot(StudioRoute.Studio)
                    },
                )

                is StudioRoute.Gallery -> GalleryScreen()

                is StudioRoute.Settings -> SettingsHomeScreen(
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                    onOpenAiKeys = { push(StudioRoute.AiKeys) },
                    onOpenRuntime = { push(StudioRoute.RuntimeSettings) },
                    onOpenExtensions = { push(StudioRoute.Extensions) },
                )

                is StudioRoute.WorkspaceConversation -> ChatScreen(
                    workspaceId = route.workspaceId,
                    conversationId = route.conversationId,
                    bindConversationContext = true,
                    onOpenWorkspace = { workspaceId ->
                        if (stack.lastOrNull() is StudioRoute.WorkspaceConversation) {
                            stack.removeAt(stack.lastIndex)
                        }
                        if (stack.lastOrNull() !is StudioRoute.CsNextWorkspace) {
                            push(StudioRoute.CsNextWorkspace(workspaceId))
                        }
                    },
                    onNavigateToExtensions = { push(StudioRoute.Extensions) },
                    onOpenSettings = { push(StudioRoute.Settings) },
                )

                is StudioRoute.Chat -> ChatScreen(
                    onOpenWorkspace = { id -> push(StudioRoute.CsNextWorkspace(id)) },
                    onNavigateToExtensions = { push(StudioRoute.Extensions) },
                    onOpenSettings = { push(StudioRoute.Settings) },
                )

                is StudioRoute.Board -> ProjectBoardScreen(
                    workspaceName = route.name,
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                    onNavigateToVoice = { push(StudioRoute.Voice(route.name)) },
                    onNavigateToAgent = {
                        if (route.name.isNotBlank()) {
                            stickyWorkspace = route.name
                            LinuxRuntimeManager.setActiveWorkspace(route.name)
                            push(StudioRoute.Home)
                        }
                    },
                )

                is StudioRoute.Voice -> VoiceoverScreen(
                    targetWorkspace = route.name,
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                )

                is StudioRoute.AiKeys -> SettingsApiKeysScreen(
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                )

                is StudioRoute.RuntimeSettings -> SettingsRuntimeScreen(
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                )

                is StudioRoute.Extensions -> ExtensionsScreen(
                    onMenuClick = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                )
            }
        }

        if (showBottomBar) {
            StudioBottomBar(
                activeTab = when (route) {
                    is StudioRoute.Home -> StudioTab.HOME
                    is StudioRoute.Inbox -> StudioTab.INBOX
                    is StudioRoute.Explore,
                    is StudioRoute.Gallery,
                    is StudioRoute.Workspace,
                    is StudioRoute.WorkspaceList,
                    is StudioRoute.CsNextWorkspace,
                    is StudioRoute.Studio -> StudioTab.EXPLORE
                    is StudioRoute.Chat, is StudioRoute.WorkspaceConversation -> StudioTab.COPILOT
                    else -> StudioTab.HOME
                },
                onSelectTab = { selectTab(it) },
            )
        }
    }

    // Menjaga preferensi runtime tetap sinkron dengan status berhenti manual.
    LaunchedEffect(Unit) {
        StudioSettings.initialize(context)
    }
}

@Composable
private fun StudioBottomBar(
    activeTab: StudioTab,
    onSelectTab: (StudioTab) -> Unit,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(colors.bg)
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(1.dp)
                .background(colors.border)
        )

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .height(58.dp)
                .padding(horizontal = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceEvenly
        ) {
            StudioTab.entries.forEach { item ->
                val isActive = activeTab == item
                val tint = if (isActive) colors.textPrimary else colors.textMuted

                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .clickable { onSelectTab(item) }
                        .padding(vertical = 6.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(10.dp))
                            .background(if (isActive) colors.pill else colors.bg)
                            .padding(horizontal = 14.dp, vertical = 3.dp),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            imageVector = item.icon,
                            contentDescription = item.title,
                            tint = tint,
                            modifier = Modifier.size(20.dp)
                        )
                    }
                    Text(
                        text = item.title,
                        fontSize = 11.sp,
                        fontWeight = if (isActive) FontWeight.SemiBold else FontWeight.Normal,
                        color = tint
                    )
                }
            }
        }
    }
}

@Composable
fun StudioPlaceholderNote(text: String, modifier: Modifier = Modifier) {
    Text(
        text = text,
        fontSize = 12.sp,
        color = TextMuted,
        modifier = modifier
    )
}

@Composable
fun StudioEmptyTitle(text: String, modifier: Modifier = Modifier) {
    Text(
        text = text,
        fontSize = 15.sp,
        fontWeight = FontWeight.Medium,
        color = TextPrimary,
        modifier = modifier
    )
}
