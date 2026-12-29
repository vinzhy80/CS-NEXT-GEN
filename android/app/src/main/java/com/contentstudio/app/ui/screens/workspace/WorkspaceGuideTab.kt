package com.contentstudio.app.ui.screens.workspace

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.data.StudioGuide
import com.contentstudio.app.data.StudioSettings
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.ui.theme.StudioPalette
import com.contentstudio.app.ui.theme.StudioPrimaryButton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** Ringkasan DNA yang ditampilkan di tab DNA workspace. */
data class WorkspaceDnaView(
    val formatScale: String = "",
    val aspectRatio: String = "",
    val resolution: String = "",
    val avgSceneSec: String = "",
    val pacingStyle: String = "",
    val audioModality: String = "",
    val styleAnchor: String = "",
    val mechanics: String = "",
    val traits: List<String> = emptyList(),
    val sourceType: String = "",
    val source: String = "",
    val extractedAt: String = "",
)

internal fun parseWorkspaceDnaView(obj: JSONObject?): WorkspaceDnaView? {
    if (obj == null) return null
    val pacing = obj.optJSONObject("pacing_profile") ?: JSONObject()
    val extraction = obj.optJSONObject("extraction") ?: JSONObject()
    val traitsArr = obj.optJSONArray("extracted_traits")
    val traits = mutableListOf<String>()
    if (traitsArr != null) {
        for (i in 0 until traitsArr.length()) {
            val value = traitsArr.optString(i, "").trim()
            if (value.isNotEmpty()) traits.add(value)
        }
    }
    val avg = pacing.optDouble("avg_scene_sec", 0.0)
    return WorkspaceDnaView(
        formatScale = obj.optString("format_scale", ""),
        aspectRatio = obj.optString("aspect_ratio", ""),
        resolution = obj.optString("resolution", ""),
        avgSceneSec = if (avg > 0) String.format("%.2f dtk", avg) else "",
        pacingStyle = pacing.optString("style", ""),
        audioModality = obj.optString("audio_modality", ""),
        styleAnchor = obj.optString("visual_style_anchor", ""),
        mechanics = obj.optString("mechanics_summary", ""),
        traits = traits,
        sourceType = extraction.optString("source_type", ""),
        source = extraction.optString("source", ""),
        extractedAt = extraction.optString("extracted_at", ""),
    )
}

private data class WorkspaceVideoFile(val name: String, val relPath: String)

private const val DNA_MODE_CHANNEL = "channel"
private const val DNA_MODE_VIDEO_LINK = "video_link"
private const val DNA_MODE_VIDEO_FILE = "video_file"

@Composable
fun WorkspaceGuideTab(workspaceName: String, modifier: Modifier = Modifier) {
    val colors = StudioPalette.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var guide by remember(workspaceName) { mutableStateOf(StudioSettings.loadGuide(workspaceName)) }
    var openBlock by remember(workspaceName) { mutableIntStateOf(0) }

    var dnaView by remember(workspaceName) { mutableStateOf<WorkspaceDnaView?>(null) }
    var dnaLoading by remember(workspaceName) { mutableStateOf(true) }
    var dnaLoadError by remember(workspaceName) { mutableStateOf("") }
    var mode by remember(workspaceName) { mutableStateOf(DNA_MODE_VIDEO_LINK) }
    var linkInput by remember(workspaceName) { mutableStateOf("") }
    var directionInput by remember(workspaceName) { mutableStateOf("") }
    var videoFiles by remember(workspaceName) { mutableStateOf<List<WorkspaceVideoFile>>(emptyList()) }
    var selectedVideo by remember(workspaceName) { mutableStateOf("") }
    var extracting by remember(workspaceName) { mutableStateOf(false) }
    var extractMessage by remember(workspaceName) { mutableStateOf("") }
    var extractError by remember(workspaceName) { mutableStateOf("") }

    fun update(next: StudioGuide) {
        guide = next
        StudioSettings.saveGuide(workspaceName, next)
        runCatching { LinuxRuntimeManager.saveWorkspaceGuide(context, workspaceName, next) }
    }

    LaunchedEffect(workspaceName) {
        dnaLoading = true
        dnaLoadError = ""
        val result = withContext(Dispatchers.IO) { LinuxRuntimeManager.getWorkspaceDna(workspaceName) }
        if (result.optBoolean("ok", true) && result.optString("error").isBlank()) {
            dnaView = parseWorkspaceDnaView(result.optJSONObject("dna"))
        } else {
            dnaLoadError = result.optString("error", "DNA workspace belum dapat dimuat")
        }
        dnaLoading = false

        val filesRes = withContext(Dispatchers.IO) { LinuxRuntimeManager.getWorkspaceFiles(workspaceName) }
        val arr = filesRes.optJSONArray("files")
        val videos = mutableListOf<WorkspaceVideoFile>()
        if (arr != null) {
            for (i in 0 until arr.length()) {
                val f = arr.optJSONObject(i) ?: continue
                val rel = f.optString("rel_path", "")
                val name = f.optString("name", "")
                val lower = rel.lowercase()
                if (lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".mkv") ||
                    lower.endsWith(".webm") || lower.endsWith(".avi") || lower.endsWith(".m4v")
                ) {
                    videos.add(WorkspaceVideoFile(name.ifBlank { rel }, rel))
                }
            }
        }
        videoFiles = videos
        if (selectedVideo.isBlank() && videos.isNotEmpty()) selectedVideo = videos.first().relPath
    }

    fun looksLikeChannelUrl(raw: String): Boolean {
        val u = raw.trim().lowercase()
        if (!(u.startsWith("http://") || u.startsWith("https://"))) return false
        val noQuery = u.substringBefore("?")
        if ("/watch" in noQuery) return false
        if ("/@" in noQuery || "/channel/" in noQuery || "/c/" in noQuery || "/user/" in noQuery) return true
        if (noQuery.endsWith("/videos") || noQuery.endsWith("/shorts") || noQuery.endsWith("/streams") || noQuery.endsWith("/playlists")) return true
        if ("?list=" in u || "&list=" in u) return true
        return false
    }

    fun runExtract() {
        if (extracting) return
        if (mode == DNA_MODE_VIDEO_FILE) {
            if (selectedVideo.isBlank()) {
                extractError = "Pilih file video di workspace terlebih dahulu."
                extractMessage = ""
                return
            }
        } else {
            val url = linkInput.trim()
            if (url.isEmpty() || !(url.startsWith("http://") || url.startsWith("https://"))) {
                extractError = "Masukkan link http:// atau https:// yang valid."
                extractMessage = ""
                return
            }
        }
        extracting = true
        extractError = ""
        extractMessage = ""
        scope.launch {
            val res = withContext(Dispatchers.IO) {
                when (mode) {
                    DNA_MODE_VIDEO_FILE -> LinuxRuntimeManager.extractWorkspaceDna(workspaceName, video = selectedVideo, direction = directionInput.trim())
                    else -> {
                        val url = linkInput.trim()
                        if (looksLikeChannelUrl(url)) {
                            LinuxRuntimeManager.extractWorkspaceDna(workspaceName, channel = url, direction = directionInput.trim())
                        } else {
                            LinuxRuntimeManager.extractWorkspaceDna(workspaceName, url = url, direction = directionInput.trim())
                        }
                    }
                }
            }
            extracting = false
            if (res.optBoolean("ok", false)) {
                val obj = res.optJSONObject("dna")
                dnaView = parseWorkspaceDnaView(obj)
                extractMessage = "DNA berhasil diekstrak dan disimpan ke reference_dna.json."
                extractError = ""
                // Isi kolom panduan yang masih kosong dari hasil ekstraksi nyata.
                val view = dnaView
                if (view != null) {
                    val patch = mutableListOf<Pair<String, String>>()
                    if (guide.format.isBlank() && view.formatScale.isNotBlank() && view.aspectRatio.isNotBlank()) {
                        patch.add("format" to "${view.formatScale} ${view.aspectRatio}".trim())
                    }
                    if (guide.referenceNotes.isBlank() && view.styleAnchor.isNotBlank()) {
                        patch.add("referenceNotes" to view.styleAnchor.take(600))
                    }
                    if (guide.referenceAssets.isBlank() && view.resolution.isNotBlank()) {
                        patch.add("referenceAssets" to "${view.resolution}${if (view.avgSceneSec.isNotBlank()) ", rata-rata ${view.avgSceneSec}/adegan" else ""}")
                    }
                    if (patch.isNotEmpty()) {
                        var next = guide
                        patch.forEach { (field, value) ->
                            next = when (field) {
                                "format" -> next.copy(format = value)
                                "referenceNotes" -> next.copy(referenceNotes = value)
                                "referenceAssets" -> next.copy(referenceAssets = value)
                                else -> next
                            }
                        }
                        update(next)
                    }
                }
            } else {
                extractError = res.optString("error", "").ifBlank { "Ekstraksi DNA gagal." }
            }
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp)
            .padding(bottom = 20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        GuideBlockCard(
            title = "Ekstrak DNA dari Referensi",
            subtitle = "Link channel, link video, atau file video di workspace",
            expanded = openBlock == 0,
            onToggle = { openBlock = if (openBlock == 0) -1 else 0 },
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                DnaModeChip("Link (otomatis)", mode != DNA_MODE_VIDEO_FILE, Modifier.weight(1f)) { mode = DNA_MODE_VIDEO_LINK }
                DnaModeChip("File Video", mode == DNA_MODE_VIDEO_FILE, Modifier.weight(1f)) { mode = DNA_MODE_VIDEO_FILE }
            }
            if (mode == DNA_MODE_VIDEO_FILE) {
                if (videoFiles.isEmpty()) {
                    Text(
                        text = "Belum ada file video (.mp4/.mov/.mkv/.webm) di workspace ini.",
                        fontFamily = FontFamily.SansSerif,
                        fontSize = 11.sp,
                        color = colors.textMuted
                    )
                } else {
                    videoFiles.take(8).forEach { file ->
                        val selected = selectedVideo == file.relPath
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(8.dp))
                                .background(if (selected) colors.pill else colors.surface)
                                .border(1.dp, if (selected) colors.textSecondary else colors.border, RoundedCornerShape(8.dp))
                                .clickable { selectedVideo = file.relPath }
                                .padding(horizontal = 10.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = file.relPath,
                                fontFamily = FontFamily.Monospace,
                                fontSize = 10.sp,
                                color = colors.textPrimary,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.weight(1f)
                            )
                            if (selected) {
                                Text(
                                    text = "DIPILIH",
                                    fontFamily = FontFamily.Monospace,
                                    fontSize = 8.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = colors.successText
                                )
                            }
                        }
                    }
                }
            } else {
                GuideField(
                    label = "Link video atau channel",
                    value = linkInput,
                    placeholder = "mis. https://www.youtube.com/watch?v=... atau https://www.youtube.com/@namachannel",
                    onValueChange = { linkInput = it },
                )
            }
            GuideField(
                label = "Arahan ekstraksi (opsional)",
                value = directionInput,
                placeholder = "mis. fokus pada hook 3 detik, pacing cepat, gaya subtitle",
                onValueChange = { directionInput = it },
            )
            StudioPrimaryButton(
                text = if (extracting) "MENGEKSTRAK..." else "EKSTRAK DNA",
                onClick = { runExtract() },
                enabled = !extracting,
                modifier = Modifier.fillMaxWidth()
            )
            if (extracting) {
                Text(
                    text = "Membaca metadata/sampel referensi... Proses ini bisa memakan waktu sampai 1-2 menit.",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 10.sp,
                    color = colors.textMuted
                )
            }
            if (extractMessage.isNotBlank()) {
                Text(
                    text = extractMessage,
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 11.sp,
                    color = colors.successText
                )
            }
            if (extractError.isNotBlank()) {
                Text(
                    text = extractError,
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 11.sp,
                    color = colors.dangerText
                )
            }
        }

        GuideBlockCard(
            title = "DNA Workspace",
            subtitle = if (dnaView != null) "Kontrak DNA tersimpan dari ekstraksi" else "Belum ada DNA terekstrak",
            expanded = openBlock == 1,
            onToggle = { openBlock = if (openBlock == 1) -1 else 1 },
        ) {
            if (dnaLoading) {
                Text(
                    text = "Memuat DNA workspace...",
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 11.sp,
                    color = colors.textMuted
                )
            } else if (dnaView != null) {
                val view = dnaView!!
                DnaSummaryRow("Format", "${view.formatScale.ifBlank { "-" }} · ${view.aspectRatio.ifBlank { "-" }} · ${view.resolution.ifBlank { "-" }}")
                DnaSummaryRow("Pacing", listOf(view.pacingStyle, view.avgSceneSec).filter { it.isNotBlank() }.joinToString(" · ").ifBlank { "-" })
                DnaSummaryRow("Audio", view.audioModality.ifBlank { "-" })
                if (view.styleAnchor.isNotBlank()) {
                    DnaSummaryRow("Anchor gaya", view.styleAnchor)
                }
                if (view.traits.isNotEmpty()) {
                    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                        Text(
                            text = "SIFAT TEREKSTRAK",
                            fontFamily = FontFamily.Monospace,
                            fontSize = 9.sp,
                            fontWeight = FontWeight.Bold,
                            color = colors.textMuted
                        )
                        view.traits.take(8).forEach { trait ->
                            Text(
                                text = "· $trait",
                                fontFamily = FontFamily.SansSerif,
                                fontSize = 11.sp,
                                color = colors.textSecondary
                            )
                        }
                    }
                }
                if (view.source.isNotBlank()) {
                    Text(
                        text = "Sumber: ${view.source}${if (view.extractedAt.isNotBlank()) " · ${view.extractedAt}" else ""}",
                        fontFamily = FontFamily.Monospace,
                        fontSize = 9.sp,
                        color = colors.textMuted,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            } else {
                Text(
                    text = dnaLoadError.ifBlank { "Belum ada DNA. Gunakan ekstraktor di atas atau isi DNA manual di bawah." },
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 11.sp,
                    color = colors.textMuted
                )
            }

            GuideField(
                label = "Niche",
                value = guide.niche,
                placeholder = "mis. eksperimen sains rumahan",
                onValueChange = { update(guide.copy(niche = it)) },
            )
            GuideField(
                label = "Target audiens",
                value = guide.audience,
                placeholder = "mis. dewasa muda 18–30, suka eksperimen",
                onValueChange = { update(guide.copy(audience = it)) },
            )
            GuideField(
                label = "Format & rasio",
                value = guide.format,
                placeholder = "mis. short 9:16, 30–45 detik",
                onValueChange = { update(guide.copy(format = it)) },
            )
            GuideField(
                label = "Gaya narasi",
                value = guide.narration,
                placeholder = "mis. santai, langsung, tanpa basa-basi",
                onValueChange = { update(guide.copy(narration = it)) },
            )
            GuideField(
                label = "Larangan",
                value = guide.banned,
                placeholder = "mis. tanpa klikbait, tanpa emoji",
                onValueChange = { update(guide.copy(banned = it)) },
            )
        }

        GuideBlockCard(
            title = "Referensi Gaya",
            subtitle = "Anchor Reference Lock: patokan visual & audio",
            expanded = openBlock == 2,
            onToggle = { openBlock = if (openBlock == 2) -1 else 2 },
        ) {
            GuideField(
                label = "Catatan referensi",
                value = guide.referenceNotes,
                placeholder = "Apa yang dikunci dari referensi: pacing, ritme, transisi",
                onValueChange = { update(guide.copy(referenceNotes = it)) },
            )
            GuideField(
                label = "Aset patokan",
                value = guide.referenceAssets,
                placeholder = "mis. 3 frame warna, BGM 90 bpm, LUT hangat",
                onValueChange = { update(guide.copy(referenceAssets = it)) },
            )
        }

        GuideBlockCard(
            title = "Aset & Preset Agen",
            subtitle = "Tool, pipeline, dan preset khusus workspace",
            expanded = openBlock == 3,
            onToggle = { openBlock = if (openBlock == 3) -1 else 3 },
        ) {
            GuideField(
                label = "Preset agen & pipeline",
                value = guide.agentPresets,
                placeholder = "mis. voiceover Ardi + median, BGM 0.18, render 1080p",
                onValueChange = { update(guide.copy(agentPresets = it)) },
            )
        }

        Text(
            text = "Tersimpan otomatis untuk workspace ${workspaceName.ifBlank { "ini" }}.",
            fontFamily = FontFamily.SansSerif,
            fontSize = 11.sp,
            color = colors.textMuted
        )
    }
}

@Composable
private fun DnaModeChip(label: String, selected: Boolean, modifier: Modifier, onClick: () -> Unit) {
    val colors = StudioPalette.current
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(8.dp))
            .background(if (selected) colors.pill else colors.surface)
            .border(1.dp, if (selected) colors.textSecondary else colors.border, RoundedCornerShape(8.dp))
            .clickable { onClick() }
            .padding(vertical = 8.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            fontFamily = FontFamily.SansSerif,
            fontSize = 11.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) colors.textPrimary else colors.textMuted
        )
    }
}

@Composable
private fun DnaSummaryRow(label: String, value: String) {
    val colors = StudioPalette.current
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = label.uppercase(),
            fontFamily = FontFamily.Monospace,
            fontSize = 9.sp,
            fontWeight = FontWeight.Bold,
            color = colors.textMuted
        )
        Text(
            text = value,
            fontFamily = FontFamily.SansSerif,
            fontSize = 12.sp,
            color = colors.textPrimary
        )
    }
}

@Composable
private fun GuideBlockCard(
    title: String,
    subtitle: String,
    expanded: Boolean,
    onToggle: () -> Unit,
    content: @Composable () -> Unit,
) {
    val colors = StudioPalette.current
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(colors.surface)
            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { onToggle() }
                .padding(14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary
                )
                Text(
                    text = subtitle,
                    fontFamily = FontFamily.SansSerif,
                    fontSize = 11.sp,
                    color = colors.textSecondary
                )
            }
            Text(
                text = if (expanded) "^" else "v",
                fontSize = 11.sp,
                color = colors.textMuted
            )
        }

        if (expanded) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(start = 14.dp, end = 14.dp, bottom = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                content()
            }
        }
    }
}

@Composable
private fun GuideField(
    label: String,
    value: String,
    placeholder: String,
    onValueChange: (String) -> Unit,
) {
    val colors = StudioPalette.current
    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
            text = label,
            fontFamily = FontFamily.SansSerif,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium,
            color = colors.textSecondary
        )
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            minLines = 2,
            maxLines = 5,
            textStyle = TextStyle(
                color = colors.textPrimary,
                fontSize = 13.sp,
                fontFamily = FontFamily.SansSerif
            ),
            cursorBrush = SolidColor(colors.textPrimary),
            modifier = Modifier.fillMaxWidth(),
            decorationBox = { inner ->
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(10.dp))
                        .background(colors.pill)
                        .border(1.dp, colors.border, RoundedCornerShape(10.dp))
                        .padding(horizontal = 10.dp, vertical = 8.dp)
                ) {
                    if (value.isEmpty()) {
                        Text(
                            text = placeholder,
                            fontSize = 12.sp,
                            color = colors.textMuted
                        )
                    }
                    inner()
                }
            }
        )
    }
}
