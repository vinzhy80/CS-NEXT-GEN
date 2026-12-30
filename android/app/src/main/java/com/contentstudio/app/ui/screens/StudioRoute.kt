package com.contentstudio.app.ui.screens

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Explore
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Inbox
import androidx.compose.ui.graphics.vector.ImageVector

enum class StudioTab(val title: String, val icon: ImageVector) {
    HOME("Beranda", Icons.Outlined.Home),
    INBOX("Inbox", Icons.Outlined.Inbox),
    EXPLORE("Explore", Icons.Outlined.Explore),
    COPILOT("Copilot", Icons.Outlined.ChatBubbleOutline),
}

sealed interface StudioRoute {
    object Home : StudioRoute
    object Inbox : StudioRoute
    object Explore : StudioRoute
    object WorkspaceList : StudioRoute
    data class Workspace(val name: String) : StudioRoute
    data class CsNextWorkspace(val id: String) : StudioRoute
    data class WorkspaceConversation(val workspaceId: String, val conversationId: String) : StudioRoute
    object Studio : StudioRoute
    data class StudioSession(val sessionId: String) : StudioRoute
    object Gallery : StudioRoute
    object Settings : StudioRoute
    object Chat : StudioRoute
    data class Board(val name: String) : StudioRoute
    data class Voice(val name: String?) : StudioRoute
    object AiKeys : StudioRoute
    object RuntimeSettings : StudioRoute
    object Extensions : StudioRoute
}
