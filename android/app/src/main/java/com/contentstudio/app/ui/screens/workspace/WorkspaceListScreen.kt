package com.contentstudio.app.ui.screens.workspace

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.runtime.WorkspaceSummary
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.launch

@Composable
fun WorkspaceListScreen(
    modifier: Modifier = Modifier,
    onOpenWorkspace: (String) -> Unit,
    onOpenCsNextWorkspace: (String) -> Unit,
) {
    val colors = StudioPalette.current
    val workspaces by StudioRepository.workspaces.collectAsState()
    val refreshState by StudioRepository.workspaceRefreshState.collectAsState()
    val csNextWorkspaces by StudioRepository.csNextWorkspaces.collectAsState()
    val csNextWorkspaceError by StudioRepository.csNextWorkspaceError.collectAsState()
    val scope = rememberCoroutineScope()
    var showCreate by remember { mutableStateOf(false) }
    var createError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        StudioRepository.refreshWorkspaces()
        StudioRepository.refreshCsNextWorkspaces()
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(colors.bg)
            .statusBarsPadding()
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp)
                .padding(top = 10.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Column {
                Text(
                    text = "Workspace",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 22.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary
                )
                Text(
                    text = "${csNextWorkspaces.size} Workspace CS-next · ${workspaces.size} legacy",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 12.sp,
                    color = colors.textSecondary
                )
            }
        }

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 18.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(colors.pill)
                .border(1.dp, colors.border, RoundedCornerShape(10.dp))
                .clickable { showCreate = true }
                .padding(vertical = 11.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.Center
        ) {
            Icon(
                imageVector = Icons.Outlined.Add,
                contentDescription = null,
                tint = colors.textPrimary,
                modifier = Modifier.size(16.dp)
            )
            Text(
                text = "  Workspace Baru",
                fontFamily = FontFamily.SansSerif,
                fontSize = 13.sp,
                fontWeight = FontWeight.Medium,
                color = colors.textPrimary
            )
        }

        if (!refreshState.error.isNullOrBlank() && workspaces.isNotEmpty()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 18.dp, vertical = 6.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(colors.pill)
                    .clickable {
                        scope.launch { StudioRepository.refreshWorkspaces() }
                    }
                    .padding(horizontal = 12.dp, vertical = 9.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "Daftar workspace belum berhasil diperbarui",
                        fontFamily = FontFamily.SansSerif,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Medium,
                        color = colors.dangerText,
                    )
                    Text(
                        text = refreshState.error.orEmpty(),
                        fontFamily = FontFamily.SansSerif,
                        fontSize = 11.sp,
                        color = colors.textSecondary,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Text(
                    text = "COBA LAGI",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 10.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary,
                )
            }
        }

        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .navigationBarsPadding(),
            contentPadding = PaddingValues(start = 18.dp, end = 18.dp, top = 14.dp, bottom = 20.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            item {
                Text(
                    text = "Workspace CS-next",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary,
                    modifier = Modifier.padding(top = 4.dp, bottom = 2.dp)
                )
            }
            if (!csNextWorkspaceError.isNullOrBlank()) {
                item {
                    Text(
                        text = "Workspace CS-next belum dapat diperbarui: ${csNextWorkspaceError.orEmpty()}",
                        fontSize = 11.sp,
                        color = colors.dangerText,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { scope.launch { StudioRepository.refreshCsNextWorkspaces() } }
                            .padding(vertical = 6.dp)
                    )
                }
            }
            if (csNextWorkspaces.isEmpty()) {
                item {
                    Text(
                        text = "Belum ada Workspace CS-next. Buat Workspace untuk menyimpan DNA, referensi, riset, dan Project.",
                        fontFamily = FontFamily.SansSerif,
                        fontSize = 12.sp,
                        color = colors.textSecondary,
                        modifier = Modifier.padding(vertical = 8.dp)
                    )
                }
            }
            items(csNextWorkspaces, key = { "csnext-${it.id}" }) { workspace ->
                CsNextWorkspaceCard(workspace = workspace) {
                    onOpenCsNextWorkspace(workspace.id)
                }
            }

            item {
                Text(
                    text = "Workspace lama",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.textSecondary,
                    modifier = Modifier.padding(top = 12.dp, bottom = 2.dp)
                )
            }
            if (workspaces.isEmpty()) {
                item {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(colors.surface)
                            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                            .padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = when {
                                refreshState.loading -> "Memuat workspace..."
                                !refreshState.error.isNullOrBlank() -> "Workspace tidak dapat dimuat"
                                !refreshState.hasLoaded -> "Memuat workspace..."
                                else -> "Belum ada workspace"
                            },
                            fontFamily = FontFamily.SansSerif,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Medium,
                            color = if (refreshState.error.isNullOrBlank()) colors.textPrimary else colors.dangerText
                        )
                        Text(
                            text = when {
                                refreshState.loading -> "Mengambil daftar proyek dari engine lokal."
                                !refreshState.error.isNullOrBlank() -> refreshState.error.orEmpty()
                                !refreshState.hasLoaded -> "Mengambil daftar proyek dari engine lokal."
                                else -> "Buat workspace pertama untuk menampung proyek, aset, dan panduan kreatif."
                            },
                            fontFamily = FontFamily.SansSerif,
                            fontSize = 12.sp,
                            color = colors.textSecondary
                        )
                        if (!refreshState.error.isNullOrBlank()) {
                            Text(
                                text = "COBA LAGI",
                                fontFamily = FontFamily.SansSerif,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = colors.textPrimary,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(6.dp))
                                    .clickable {
                                        scope.launch { StudioRepository.refreshWorkspaces() }
                                    }
                                    .padding(vertical = 6.dp, horizontal = 8.dp)
                            )
                        }
                    }
                }
            }

            items(workspaces, key = { it.name }) { workspace ->
                WorkspaceCard(workspace = workspace, onClick = { onOpenWorkspace(workspace.name) })
            }
        }
    }

    if (showCreate) {
        CsNextCreateWorkspaceDialog(
            onDismiss = { showCreate = false },
            onCreate = { name, description ->
                createError = null
                scope.launch {
                    try {
                        val created = StudioRepository.createCsNextWorkspace(name, description)
                        val id = created?.optString("id").orEmpty()
                        showCreate = false
                        StudioRepository.refreshCsNextWorkspaces()
                        if (id.isNotBlank()) onOpenCsNextWorkspace(id)
                    } catch (error: Exception) {
                        createError = error.message ?: "Workspace tidak dapat dibuat"
                    }
                }
            },
            error = createError,
        )
    }
}

@Composable
private fun WorkspaceCard(workspace: WorkspaceSummary, onClick: () -> Unit) {
    val colors = StudioPalette.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
            .clickable { onClick() }
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Box(
            modifier = Modifier
                .size(38.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(colors.pill),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = workspace.name.take(2).uppercase(),
                fontFamily = FontFamily.SansSerif,
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.textPrimary
            )
        }

        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                text = workspace.name,
                fontFamily = FontFamily.SansSerif,
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.textPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = "${workspace.filesCount} proyek · ${formatStudioDate(workspace.updatedAt)}",
                fontFamily = FontFamily.SansSerif,
                fontSize = 11.sp,
                color = colors.textSecondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }

        Box(
            modifier = Modifier
                .clip(RoundedCornerShape(8.dp))
                .background(colors.pill)
                .padding(horizontal = 8.dp, vertical = 3.dp)
        ) {
            Text(
                text = workspace.aspectRatio,
                fontFamily = FontFamily.SansSerif,
                fontSize = 10.sp,
                fontWeight = FontWeight.Medium,
                color = colors.textSecondary
            )
        }
    }
}

@Composable
private fun CsNextWorkspaceCard(workspace: com.contentstudio.app.runtime.CsNextWorkspaceSummary, onClick: () -> Unit) {
    val colors = StudioPalette.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
            .clickable { onClick() }
            .padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Box(
            modifier = Modifier
                .size(38.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(colors.pill),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = workspace.name.take(2).uppercase(),
                fontSize = 13.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.textPrimary
            )
        }
        Column(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(
                text = workspace.name,
                fontSize = 14.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.textPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = workspace.description.ifBlank { "DNA, referensi, riset, dan Projects" },
                fontSize = 11.sp,
                color = colors.textSecondary,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
        }
        Text(
            text = "BUKA",
            fontSize = 9.sp,
            fontWeight = FontWeight.SemiBold,
            color = colors.textPrimary
        )
    }
}

@Composable
private fun CsNextCreateWorkspaceDialog(
    onDismiss: () -> Unit,
    onCreate: (String, String) -> Unit,
    error: String?,
) {
    var name by remember { mutableStateOf("") }
    var description by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Workspace baru") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    label = { Text("Nama Workspace") },
                    singleLine = true,
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("Deskripsi (opsional)") },
                    minLines = 2,
                    maxLines = 3,
                )
                if (!error.isNullOrBlank()) {
                    Text(error, color = StudioPalette.current.dangerText, fontSize = 11.sp)
                }
            }
        },
        confirmButton = {
            TextButton(
                enabled = name.trim().length >= 2,
                onClick = { onCreate(name.trim(), description.trim()) },
            ) { Text("Buat") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Batal") } },
    )
}
