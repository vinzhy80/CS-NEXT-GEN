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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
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
import com.contentstudio.app.runtime.CsNextConversationSummary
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
    onOpenStudio: (String) -> Unit = {},
) {
    val colors = StudioPalette.current
    val conversationMap by StudioRepository.csNextConversations.collectAsState()
    val conversations = conversationMap[workspaceId].orEmpty()
    val scope = rememberCoroutineScope()
    var workspace by remember(workspaceId) { mutableStateOf<JSONObject?>(null) }
    var loading by remember(workspaceId) { mutableStateOf(true) }
    var error by remember(workspaceId) { mutableStateOf<String?>(null) }
    var notice by remember(workspaceId) { mutableStateOf<String?>(null) }
    var showCreateConversation by remember { mutableStateOf(false) }
    var conversationTitle by remember { mutableStateOf("") }
    var conversationBrief by remember { mutableStateOf("") }
    var showEditDna by remember { mutableStateOf(false) }
    var savingDna by remember { mutableStateOf(false) }
    var dnaIdentity by remember { mutableStateOf("") }
    var dnaDirection by remember { mutableStateOf("") }
    var dnaAudience by remember { mutableStateOf("") }
    var dnaCharacter by remember { mutableStateOf("") }
    var dnaStandards by remember { mutableStateOf("") }
    var dnaCreative by remember { mutableStateOf("") }
    var transferTarget by remember { mutableStateOf<CsNextConversationSummary?>(null) }
    var deleteTarget by remember { mutableStateOf<CsNextConversationSummary?>(null) }
    var deletingConversationId by remember { mutableStateOf<String?>(null) }
    var transferOutputs by remember { mutableStateOf<JSONObject?>(null) }
    var transferLoading by remember { mutableStateOf(false) }
    var transferError by remember { mutableStateOf<String?>(null) }
    var transferring by remember { mutableStateOf(false) }
    val selectedAssetIds = remember { mutableStateListOf<String>() }
    val selectedEditIds = remember { mutableStateListOf<String>() }
    val selectedContentIds = remember { mutableStateListOf<String>() }

    fun loadWorkspace() {
        scope.launch {
            loading = true
            error = null
            try {
                workspace = StudioRepository.getCsNextWorkspace(workspaceId)
                StudioRepository.refreshCsNextConversations(workspaceId)
                if (workspace == null) error = "Workspace tidak ditemukan."
            } catch (e: Exception) {
                error = e.message ?: "Workspace tidak dapat dimuat."
            } finally {
                loading = false
            }
        }
    }

    fun openTransfer(conversation: CsNextConversationSummary) {
        transferTarget = conversation
        transferOutputs = null
        transferError = null
        selectedAssetIds.clear()
        selectedEditIds.clear()
        selectedContentIds.clear()
        transferLoading = true
        scope.launch {
            try {
                val outputs = StudioRepository.getConversationOutputs(workspaceId, conversation.id)
                transferOutputs = outputs
                // Preselect every available output for an explicit one-tap transfer.
                outputs?.optJSONArray("assets")?.let { rows ->
                    for (i in 0 until rows.length()) {
                        rows.optJSONObject(i)?.optString("id")?.takeIf { it.isNotBlank() }?.let { selectedAssetIds.add(it) }
                    }
                }
                outputs?.optJSONArray("compositions")?.let { rows ->
                    for (i in 0 until rows.length()) {
                        rows.optJSONObject(i)?.optString("id")?.takeIf { it.isNotBlank() }?.let { selectedEditIds.add(it) }
                    }
                }
                outputs?.optJSONArray("content")?.let { rows ->
                    for (i in 0 until rows.length()) {
                        rows.optJSONObject(i)?.optString("id")?.takeIf { it.isNotBlank() }?.let { selectedContentIds.add(it) }
                    }
                }
            } catch (e: Exception) {
                transferError = e.message ?: "Output Conversation tidak dapat dimuat."
            } finally {
                transferLoading = false
            }
        }
    }

    LaunchedEffect(workspaceId) { loadWorkspace() }

    LaunchedEffect(workspace) {
        val dna = workspace?.optJSONObject("dna") ?: JSONObject()
        dnaIdentity = dna.optString("identity")
        dnaDirection = dna.optString("direction")
        dnaAudience = dna.optString("audience")
        dnaCharacter = dna.optString("character")
        dnaStandards = dna.optString("content_standards")
        dnaCreative = dna.optString("creative_dna")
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
                Text("Workspace", fontSize = 10.sp, color = colors.textSecondary)
            }
            TextButton(
                enabled = conversations.isNotEmpty(),
                onClick = {
                    val targetConversation = conversations.firstOrNull { it.kind == "default" }
                        ?: conversations.firstOrNull()
                    targetConversation?.let { onOpenChat(it.id) }
                },
            ) { Text(if (conversations.isEmpty()) "Belum ada Conversation" else "Lanjutkan") }
        }

        if (loading) {
            Text("Memuat Workspace...", fontSize = 12.sp, color = colors.textSecondary, modifier = Modifier.padding(18.dp))
        }
        if (!notice.isNullOrBlank()) {
            Text(
                notice.orEmpty(),
                fontSize = 12.sp,
                color = colors.textPrimary,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp),
            )
        }
        if (!error.isNullOrBlank()) {
            Column(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp),
                verticalArrangement = Arrangement.spacedBy(2.dp),
            ) {
                Text(error.orEmpty(), fontSize = 12.sp, color = colors.dangerText)
                TextButton(enabled = !loading, onClick = { loadWorkspace() }) {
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
            val dna = record.optJSONObject("dna") ?: JSONObject()
            val coreDnaSummary = listOf(
                "Identitas" to dna.optString("identity"),
                "Arah" to dna.optString("direction"),
                "Audiens" to dna.optString("audience"),
                "Karakter" to dna.optString("character"),
                "Standar" to dna.optString("content_standards"),
            ).filter { it.second.isNotBlank() }
            Column(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)
                    .clip(RoundedCornerShape(10.dp)).background(colors.surface)
                    .border(1.dp, colors.border, RoundedCornerShape(10.dp)).padding(12.dp),
                verticalArrangement = Arrangement.spacedBy(7.dp),
            ) {
                Text("DNA INTI", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                if (coreDnaSummary.isEmpty()) {
                    Text("Identitas, arah, audiens, dan standar belum ditetapkan.", fontSize = 11.sp, color = colors.textSecondary)
                } else {
                    coreDnaSummary.forEach { (label, value) ->
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(label.uppercase(), fontSize = 9.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                            Text(value, fontSize = 11.sp, color = colors.textPrimary)
                        }
                    }
                }
                Text("DNA KREATIF", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                Text(
                    dna.optString("creative_dna").ifBlank {
                        "Belum ada catatan kreatif. DNA kreatif dapat berkembang dari referensi dan eksperimen tanpa mengunci variasi."
                    },
                    fontSize = 11.sp,
                    color = if (dna.optString("creative_dna").isBlank()) colors.textSecondary else colors.textPrimary,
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
                Text("Percakapan", fontSize = 15.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                Text("${conversations.size} Conversation", fontSize = 10.sp, color = colors.textSecondary)
            }
            TextButton(onClick = { showCreateConversation = true }) {
                Icon(Icons.Outlined.Add, contentDescription = null)
                Text(" Conversation")
            }
        }

        LazyColumn(
            modifier = Modifier.fillMaxWidth().weight(1f),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (conversations.isEmpty()) {
                item {
                    Text(
                        "Belum ada Conversation. Buat Conversation untuk memulai riset, konsep, produksi, dan review.",
                        fontSize = 12.sp,
                        color = colors.textSecondary,
                        modifier = Modifier.padding(horizontal = 18.dp, vertical = 8.dp),
                    )
                }
            }
            items(conversations, key = { it.id }) { conversation ->
                CsNextConversationCard(
                    conversation = conversation,
                    onOpen = { onOpenChat(conversation.id) },
                    onTransfer = { openTransfer(conversation) },
                    onDelete = { deleteTarget = conversation },
                )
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
                    OutlinedTextField(value = dnaIdentity, onValueChange = { dnaIdentity = it }, label = { Text("Identitas") }, minLines = 2, maxLines = 3)
                    OutlinedTextField(value = dnaDirection, onValueChange = { dnaDirection = it }, label = { Text("Arah dan tujuan") }, minLines = 2, maxLines = 3)
                    OutlinedTextField(value = dnaAudience, onValueChange = { dnaAudience = it }, label = { Text("Audiens") }, minLines = 2, maxLines = 3)
                    OutlinedTextField(value = dnaCharacter, onValueChange = { dnaCharacter = it }, label = { Text("Karakter dan gaya") }, minLines = 2, maxLines = 3)
                    OutlinedTextField(value = dnaStandards, onValueChange = { dnaStandards = it }, label = { Text("Aturan dan standar konten") }, minLines = 2, maxLines = 4)
                    OutlinedTextField(
                        value = dnaCreative,
                        onValueChange = { dnaCreative = it },
                        label = { Text("DNA Kreatif (fleksibel)") },
                        placeholder = { Text("Preferensi kreatif, pola yang dipelajari, dan ruang eksperimen. Tidak perlu menjadi aturan kaku.") },
                        minLines = 3,
                        maxLines = 6,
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
                                val dna = JSONObject(workspace?.optJSONObject("dna")?.toString() ?: "{}")
                                listOf(
                                    "identity" to dnaIdentity,
                                    "direction" to dnaDirection,
                                    "audience" to dnaAudience,
                                    "character" to dnaCharacter,
                                    "content_standards" to dnaStandards,
                                    "creative_dna" to dnaCreative,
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

    if (showCreateConversation) {
        AlertDialog(
            onDismissRequest = { showCreateConversation = false },
            title = { Text("Conversation baru") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = conversationTitle,
                        onValueChange = { conversationTitle = it },
                        label = { Text("Judul Conversation") },
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = conversationBrief,
                        onValueChange = { conversationBrief = it },
                        label = { Text("Brief (opsional)") },
                        minLines = 2,
                        maxLines = 4,
                    )
                }
            },
            confirmButton = {
                TextButton(
                    enabled = conversationTitle.trim().length >= 2,
                    onClick = {
                        scope.launch {
                            try {
                                val created = StudioRepository.createCsNextConversation(
                                    workspaceId, conversationTitle.trim(), conversationBrief.trim()
                                )
                                val createdId = created?.optString("id").orEmpty()
                                conversationTitle = ""
                                conversationBrief = ""
                                showCreateConversation = false
                                if (createdId.isNotBlank()) {
                                    onOpenChat(createdId)
                                } else {
                                    notice = "Conversation dibuat. Pilih dari daftar untuk membukanya."
                                }
                            } catch (e: Exception) {
                                error = e.message ?: "Conversation tidak dapat dibuat."
                            }
                        }
                    },
                ) { Text("Buat") }
            },
            dismissButton = { TextButton(onClick = { showCreateConversation = false }) { Text("Batal") } },
        )
    }

    val target = transferTarget
    if (target != null) {
        AlertDialog(
            onDismissRequest = { if (!transferring) transferTarget = null },
            title = { Text("Transfer ke Studio") },
            text = {
                Column(
                    modifier = Modifier.verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text(target.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
                    Text(
                        "Aset, komposisi, dan konten yang dipilih akan disalin ke Studio dengan provenance Workspace/Conversation ini. Aset yang dipakai komposisi ikut disalin otomatis agar timeline tetap utuh.",
                        fontSize = 11.sp,
                        color = colors.textSecondary,
                    )
                    if (transferLoading) {
                        Text("Memuat output Conversation...", fontSize = 11.sp, color = colors.textSecondary)
                    }
                    if (!transferError.isNullOrBlank()) {
                        Text(transferError.orEmpty(), fontSize = 11.sp, color = colors.dangerText)
                    }
                    transferOutputs?.let { outputs ->
                        val total = selectedAssetIds.size + selectedEditIds.size + selectedContentIds.size
                        Text(
                            "$total item dipilih · Aset ${selectedAssetIds.size} · Komposisi ${selectedEditIds.size} · Konten ${selectedContentIds.size}",
                            fontSize = 11.sp,
                            color = colors.textPrimary,
                        )
                        outputs.optJSONArray("assets")?.let { rows ->
                            if (rows.length() > 0) {
                                Text("ASET", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                                for (index in 0 until rows.length()) {
                                    rows.optJSONObject(index)?.let { item ->
                                        val id = item.optString("id")
                                        if (id.isNotBlank()) {
                                            Row(verticalAlignment = Alignment.CenterVertically) {
                                                Checkbox(
                                                    checked = id in selectedAssetIds,
                                                    onCheckedChange = { checked ->
                                                        if (checked && id !in selectedAssetIds) selectedAssetIds.add(id)
                                                        else if (!checked) selectedAssetIds.remove(id)
                                                    },
                                                )
                                                Column(modifier = Modifier.weight(1f)) {
                                                    Text(item.optString("title").ifBlank { "Aset" }, fontSize = 11.sp, color = colors.textPrimary)
                                                    Text(item.optString("asset_type").ifBlank { "Media" }, fontSize = 9.sp, color = colors.textSecondary)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        outputs.optJSONArray("compositions")?.let { rows ->
                            if (rows.length() > 0) {
                                Text("KOMPOSISI", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                                for (index in 0 until rows.length()) {
                                    rows.optJSONObject(index)?.let { item ->
                                        val id = item.optString("id")
                                        if (id.isNotBlank()) {
                                            Row(verticalAlignment = Alignment.CenterVertically) {
                                                Checkbox(
                                                    checked = id in selectedEditIds,
                                                    onCheckedChange = { checked ->
                                                        if (checked && id !in selectedEditIds) selectedEditIds.add(id)
                                                        else if (!checked) selectedEditIds.remove(id)
                                                    },
                                                )
                                                Column(modifier = Modifier.weight(1f)) {
                                                    Text(item.optString("title").ifBlank { "Komposisi" }, fontSize = 11.sp, color = colors.textPrimary)
                                                    Text("Revisi ${item.optInt("revision", 1)}", fontSize = 9.sp, color = colors.textSecondary)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        outputs.optJSONArray("content")?.let { rows ->
                            if (rows.length() > 0) {
                                Text("KONTEN", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = colors.textSecondary)
                                for (index in 0 until rows.length()) {
                                    rows.optJSONObject(index)?.let { item ->
                                        val id = item.optString("id")
                                        if (id.isNotBlank()) {
                                            Row(verticalAlignment = Alignment.CenterVertically) {
                                                Checkbox(
                                                    checked = id in selectedContentIds,
                                                    onCheckedChange = { checked ->
                                                        if (checked && id !in selectedContentIds) selectedContentIds.add(id)
                                                        else if (!checked) selectedContentIds.remove(id)
                                                    },
                                                )
                                                Column(modifier = Modifier.weight(1f)) {
                                                    Text(item.optString("title").ifBlank { "Konten" }, fontSize = 11.sp, color = colors.textPrimary)
                                                    Text(item.optString("content_type").ifBlank { "Dokumen" }, fontSize = 9.sp, color = colors.textSecondary)
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        val available = (outputs.optJSONArray("assets")?.length() ?: 0) +
                            (outputs.optJSONArray("compositions")?.length() ?: 0) +
                            (outputs.optJSONArray("content")?.length() ?: 0)
                        if (available == 0) {
                            Text(
                                "Conversation ini belum memiliki aset, komposisi, atau konten untuk ditransfer. Buat output terlebih dahulu.",
                                fontSize = 11.sp,
                                color = colors.textSecondary,
                            )
                        } else if (total == 0) {
                            Text(
                                "Pilih minimal satu item untuk melanjutkan transfer.",
                                fontSize = 11.sp,
                                color = colors.textSecondary,
                            )
                        }
                    }
                }
            },
            confirmButton = {
                val total = selectedAssetIds.size + selectedEditIds.size + selectedContentIds.size
                TextButton(
                    enabled = !transferring && !transferLoading && total > 0,
                    onClick = {
                        scope.launch {
                            transferring = true
                            transferError = null
                            try {
                                val session = StudioRepository.transferConversationToStudio(
                                    workspaceId = workspaceId,
                                    conversationId = target.id,
                                    assetIds = selectedAssetIds.toList(),
                                    editIds = selectedEditIds.toList(),
                                    contentIds = selectedContentIds.toList(),
                                )
                                val studioId = session?.optString("id").orEmpty()
                                if (studioId.isBlank()) {
                                    transferError = "Transfer berhasil dibuat, tetapi ID sesi Studio tidak diterima. Buka Studio untuk menemukannya."
                                } else {
                                    notice = "Output Conversation berhasil dipindahkan ke Studio."
                                    transferTarget = null
                                    onOpenStudio(studioId)
                                }
                            } catch (e: Exception) {
                                transferError = e.message ?: "Transfer ke Studio gagal."
                            } finally {
                                transferring = false
                            }
                        }
                    },
                ) { Text(if (transferring) "Mentransfer..." else "Transfer") }
            },
            dismissButton = {
                TextButton(enabled = !transferring, onClick = { transferTarget = null }) { Text("Batal") }
            },
        )
    }
    if (deleteTarget != null) {
        val target = deleteTarget!!
        AlertDialog(
            onDismissRequest = { if (deletingConversationId == null) deleteTarget = null },
            title = { Text("Hapus Conversation?") },
            text = {
                Text(
                    "“${target.title}” beserta pesan dan seluruh data kerja khusus Conversation ini akan dihapus permanen. Aset dan referensi bersama di Workspace tetap dipertahankan."
                )
            },
            confirmButton = {
                TextButton(
                    enabled = deletingConversationId == null,
                    onClick = {
                        if (deletingConversationId != null) return@TextButton
                        deletingConversationId = target.id
                        scope.launch {
                            try {
                                StudioRepository.deleteCsNextConversation(workspaceId, target.id)
                                notice = "Conversation berhasil dihapus."
                                error = null
                            } catch (e: Exception) {
                                error = e.message ?: "Conversation gagal dihapus."
                            } finally {
                                deletingConversationId = null
                                deleteTarget = null
                            }
                        }
                    },
                ) { Text(if (deletingConversationId == target.id) "Menghapus..." else "Hapus permanen") }
            },
            dismissButton = {
                TextButton(
                    enabled = deletingConversationId == null,
                    onClick = { deleteTarget = null },
                ) { Text("Batal") }
            },
        )
    }


}

@Composable
private fun CsNextConversationCard(
    conversation: CsNextConversationSummary,
    onOpen: () -> Unit,
    onTransfer: () -> Unit,
    onDelete: () -> Unit,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp)
            .clip(RoundedCornerShape(10.dp)).background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(10.dp))
            .clickable(onClick = onOpen)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(conversation.title, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = colors.textPrimary)
        if (conversation.brief.isNotBlank()) {
            Text(conversation.brief, fontSize = 11.sp, color = colors.textSecondary, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Text(
                text = conversation.status.uppercase() +
                    if (conversation.migratedFrom.isNotBlank()) " · dipindahkan dari data lama" else "",
                fontSize = 9.sp,
                color = colors.textSecondary,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                TextButton(onClick = onTransfer) { Text("Ke Studio") }
                TextButton(onClick = onDelete) { Icon(Icons.Outlined.Delete, contentDescription = null); Text("Hapus") }
            }
        }
    }
}
