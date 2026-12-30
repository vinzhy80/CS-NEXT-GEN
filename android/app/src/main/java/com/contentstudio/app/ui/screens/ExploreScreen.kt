package com.contentstudio.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowForward
import androidx.compose.material.icons.outlined.CollectionsBookmark
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.FolderOpen
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.ui.theme.StudioPalette

@Composable
fun ExploreScreen(
    onOpenWorkspace: () -> Unit,
    onOpenStudio: () -> Unit,
    onOpenLibrary: () -> Unit,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(colors.bg)
            .padding(horizontal = 18.dp),
    ) {
        Text(
            "Explore",
            color = colors.textPrimary,
            fontSize = 23.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(top = 20.dp),
        )
        Text(
            "Ruang kerja dan alat produksi konten",
            color = colors.textMuted,
            fontSize = 12.sp,
            modifier = Modifier.padding(top = 3.dp, bottom = 22.dp),
        )

        ExploreDestination(
            title = "Workspace",
            description = "DNA, Conversation, referensi, dan konteks kerja",
            icon = Icons.Outlined.FolderOpen,
            colors = colors,
            onClick = onOpenWorkspace,
        )
        ExploreDestination(
            title = "Studio",
            description = "Editing, komposisi, timeline, preview, dan render",
            icon = Icons.Outlined.Edit,
            colors = colors,
            onClick = onOpenStudio,
        )
        ExploreDestination(
            title = "Library",
            description = "Aset media dan hasil yang tersimpan",
            icon = Icons.Outlined.CollectionsBookmark,
            colors = colors,
            onClick = onOpenLibrary,
        )
    }
}

@Composable
private fun ExploreDestination(
    title: String,
    description: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    colors: com.contentstudio.app.ui.theme.StudioColors,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 15.dp, horizontal = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(icon, contentDescription = null, tint = colors.textSecondary, modifier = Modifier.size(21.dp))
        Column(
            modifier = Modifier
                .weight(1f)
                .padding(horizontal = 13.dp),
        ) {
            Text(title, color = colors.textPrimary, fontSize = 14.sp, fontWeight = FontWeight.Medium)
            Text(description, color = colors.textMuted, fontSize = 11.sp, modifier = Modifier.padding(top = 3.dp))
        }
        Icon(Icons.Outlined.ArrowForward, contentDescription = "Buka $title", tint = colors.textMuted, modifier = Modifier.size(16.dp))
    }
    Box(Modifier.fillMaxWidth().height(1.dp).background(colors.border))
}
