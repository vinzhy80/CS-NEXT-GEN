package com.contentstudio.app.ui.screens

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.CollectionsBookmark
import androidx.compose.material.icons.outlined.ChatBubbleOutline
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.VideoLibrary
import androidx.compose.ui.graphics.vector.ImageVector

enum class StudioTab(val title: String, val icon: ImageVector) {
    CHAT("Chat", Icons.Outlined.ChatBubbleOutline),
    HOME("Beranda", Icons.Outlined.Home),
    WORKSPACE("Workspace", Icons.Outlined.VideoLibrary),
    STUDIO("Studio", Icons.Outlined.Edit),
    GALLERY("Galeri", Icons.Outlined.CollectionsBookmark),
}

sealed interface StudioRoute {
    object Home : StudioRoute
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
