package com.contentstudio.app.ui.screens

import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.Explore
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.ui.graphics.vector.ImageVector

enum class StudioTab(val title: String, val icon: ImageVector) {
    HOME("Beranda", Icons.Outlined.Home),
    WORKSPACE("Workspace", Icons.Outlined.FolderOpen),
    STUDIO("Studio", Icons.Outlined.Edit),
    GALLERY("Galeri", Icons.Outlined.PhotoLibrary),
    SETTINGS("Pengaturan", Icons.Outlined.Settings),
}

sealed interface StudioRoute {
    object Home : StudioRoute
    object WorkspaceList : StudioRoute
    data class Workspace(val name: String) : StudioRoute
    data class CsNextWorkspace(val id: String) : StudioRoute
    data class WorkspaceConversation(
        val workspaceId: String,
        val conversationId: String,
        val fromWorkspace: Boolean = false,
    ) : StudioRoute
    data class WorkspaceStudio(val sessionId: String) : StudioRoute
    object Gallery : StudioRoute
    object Settings : StudioRoute
    data class Board(val name: String) : StudioRoute
    data class Voice(val name: String?) : StudioRoute
    object AiKeys : StudioRoute
    object RuntimeSettings : StudioRoute
    object Extensions : StudioRoute
}
