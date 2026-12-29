package com.contentstudio.app.ui.screens.workspace

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Add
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
import com.contentstudio.app.runtime.CsNextProjectSummary
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.ui.theme.StudioPalette
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
fun CsNextWorkspaceDetailsScreen(
    workspaceId: String,
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
    onOpenChat: (String?) -> Unit,
) {
    val colors = StudioPalette.current
    val projectMap by StudioRepository.csNextProjects.collectAsState()
    val projects = projectMap[workspaceId].orEmpty()
    val scope = rememberCoroutineScope()
    var workspace by remember(workspaceId) { mutableStateOf<JSONObject?>(null) }
    var loading by remember(workspaceId) { mutableStateOf(true) }
    var error by remember(workspaceId) { mutableStateOf<String?>(null) }
    var showCreateProject by remember { mutableStateOf(false) }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }
    var showEditDna by remember { mutableStateOf(false) }
    var savingDna by remember { mutableStateOf(false) }
    var dnaIdentity by remember { mutableStateOf("") }
    var dnaDirection by remember { mutableStateOf("") }
    var dnaAudience by remember { mutableStateOf("") }
    var dnaCharacter by remember { mutableStateOf("") }
    var dnaStandards by remember { mutableStateOf("") }

    LaunchedEffect(workspaceId) {
        loading = true
        error = null
        try {
            workspace = StudioRepository.getCsNextWorkspace(workspaceId)
            StudioRepository.refreshCsNextProjects(workspaceId)
            if (workspace == null) error = "Workspace tidak ditemukan."
        } catch (e: Exception) {
            error = e.message ?: "Workspace tidak dapat dimuat."
        } finally {
            loading = false
        }
    }

    LaunchedEffect(workspace) {
        val dna = workspace?.optJSONObject("dna") ?: JSONObject()
        dnaIdentity = dna.optString("identity")
        dnaDirection = dna.optString("direction")
        dnaAudience = dna.optString("audience")
        dnaCharacter = dna.optString("character")
        dnaStandards = dna.optString("content_standards")
    }

    Column(
        modifier = modifier.fillMaxSize().background(colors.bg),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.Outlined.ArrowBack, contentDescription = "Kembali", tint = colors.textPrimary)
            }
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = workspace?.optString("name").orEmpty().ifBlank { "Workspace" },
                    fontSize = 18.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text("CS-next Workspace", fontSize = 10.sp, color = colors.textSecondary)
            }
            TextButton(onClick = { onOpenChat(null) }) { Text("Buka Chat") }
        }

        if (loading) {
            Text("Memuat Workspace...", fontSize = 12.sp, color = colors.textSecondary, modifier = Modifier.padding(18.dp))
        }
        if (!error.isNullOrBlank()) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(error.orEmpty(), fontSize = 12.sp, color = colors.dangerText)
                TextButton(
                    enabled = !loading,
                    onClick = {
                        scope.launch {
                            loading = true
                            error = null
                            try {
                                workspace = StudioRepository.getCsNextWorkspace(workspaceId)
                                StudioRepository.refreshCsNextProjects(workspaceId)
                                if (workspace == null) error = "Workspace tidak ditemukan."
                            } catch (e: Exception) {
                                error = e.message ?: "Workspace tidak dapat dimuat."
                            } finally {
                                loading = false
                            }
                        }
                    },
                ) {
                    Text(if (loading) "Memuat..." else "Coba lagi")
                }
            }
        }

        workspace?.let { record ->
            Text(
                text = record.optString("description").ifBlank { "Belum ada deskripsi Workspace." },
                fontSize = 12.sp,
                color = colors.textSecondary,
                modifier = Modifier.padding(horizontal = 18.dp),
            )
            Column(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)
                    .clip(RoundedCornerShape(10.dp)).background(colors.surface)
                    .border(1.dp, colors.border, RoundedCornerShape(10.dp)).padding(12.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Text("DNA WORKSPACE", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                Text(
                    text = record.optJSONObject("dna")?.toString(2) ?: "DNA belum disetel.",
                    fontSize = 11.sp,
                    color = colors.textPrimary,
                    maxLines = 8,
                    overflow = TextOverflow.Ellipsis,
                )
                TextButton(onClick = { showEditDna = true }) {
                    Text("Atur DNA Workspace")
                }
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column {
                Text("Projects", fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                Text("${projects.size} Project", fontSize = 10.sp, color = colors.textSecondary)
            }
            TextButton(onClick = { showCreateProject = true }) {
                Icon(Icons.Outlined.Add, contentDescription = null)
                Text(" Project")
            }
        }

        LazyColumn(
            modifier = Modifier.fillMaxWidth().weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (projects.isEmpty()) {
                item {
                    Text(
                        "Belum ada Project. Buat Project untuk memulai riset dan produksi.",
                        fontSize = 12.sp,
                        color = colors.textSecondary,
                        modifier = Modifier.padding(horizontal = 18.dp, vertical = 8.dp),
                    )
                }
            }
            items(projects, key = { it.id }) { project ->
                CsNextProjectCard(project) { onOpenChat(project.id) }
            }
        }
    }

    if (showEditDna) {
        AlertDialog(
            onDismissRequest = { if (!savingDna) showEditDna = false },
            title = { Text("DNA Workspace") },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    OutlinedTextField(
                        value = dnaIdentity,
                        onValueChange = { dnaIdentity = it },
                        label = { Text("Identitas") },
                        minLines = 2,
                        maxLines = 3,
                    )
                    OutlinedTextField(
                        value = dnaDirection,
                        onValueChange = { dnaDirection = it },
                        label = { Text("Arah dan tujuan") },
                        minLines = 2,
                        maxLines = 3,
                    )
                    OutlinedTextField(
                        value = dnaAudience,
                        onValueChange = { dnaAudience = it },
                        label = { Text("Audiens") },
                        minLines = 2,
                        maxLines = 3,
                    )
                    OutlinedTextField(
                        value = dnaCharacter,
                        onValueChange = { dnaCharacter = it },
                        label = { Text("Karakter dan gaya") },
                        minLines = 2,
                        maxLines = 3,
                    )
                    OutlinedTextField(
                        value = dnaStandards,
                        onValueChange = { dnaStandards = it },
                        label = { Text("Aturan dan standar konten") },
                        minLines = 2,
                        maxLines = 4,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = !savingDna,
                    onClick = {
                        scope.launch {
                            savingDna = true
                            try {
                                val dna = JSONObject(
                                    workspace?.optJSONObject("dna")?.toString() ?: "{}"
                                )
                                listOf(
                                    "identity" to dnaIdentity,
                                    "direction" to dnaDirection,
                                    "audience" to dnaAudience,
                                    "character" to dnaCharacter,
                                    "content_standards" to dnaStandards,
                                ).forEach { (key, value) ->
                                    if (value.isBlank()) dna.remove(key) else dna.put(key, value.trim())
                                }
                                workspace = StudioRepository.updateCsNextWorkspaceDna(workspaceId, dna)
                                showEditDna = false
                            } catch (e: Exception) {
                                error = e.message ?: "DNA Workspace tidak dapat disimpan."
                            } finally {
                                savingDna = false
                            }
                        }
                    },
                ) { Text(if (savingDna) "Menyimpan..." else "Simpan DNA") }
            },
            dismissButton = {
                TextButton(enabled = !savingDna, onClick = { showEditDna = false }) { Text("Batal") }
            },
        )
    }

    if (showCreateProject) {
        AlertDialog(
            onDismissRequest = { showCreateProject = false },
            title = { Text("Project baru") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = projectTitle,
                        onValueChange = { projectTitle = it },
                        label = { Text("Judul Project") },
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = projectBrief,
                        onValueChange = { projectBrief = it },
                        label = { Text("Brief (opsional)") },
                        minLines = 2,
                        maxLines = 4,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = projectTitle.trim().length >= 2,
                    onClick = {
                        scope.launch {
                            try {
                                StudioRepository.createCsNextProject(
                                    workspaceId, projectTitle.trim(), projectBrief.trim()
                                )
                                projectTitle = ""
                                projectBrief = ""
                                showCreateProject = false
                            } catch (e: Exception) {
                                error = e.message ?: "Project tidak dapat dibuat."
                            }
                        }
                    },
                ) { Text("Buat") }
            },
            dismissButton = { TextButton(onClick = { showCreateProject = false }) { Text("Batal") } },
        )
    }
}

@Composable
private fun CsNextProjectCard(project: CsNextProjectSummary, onClick: () -> Unit) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)
            .clip(RoundedCornerShape(10.dp)).background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(project.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
        if (project.brief.isNotBlank()) {
            Text(project.brief, fontSize = 11.sp, color = colors.textSecondary, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        Text(project.status.uppercase(), fontSize = 9.sp, color = colors.textSecondary)
    }
}
