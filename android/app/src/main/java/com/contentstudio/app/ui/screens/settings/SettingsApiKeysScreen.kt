package com.contentstudio.app.ui.screens.settings

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material.icons.outlined.VisibilityOff
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.contentstudio.app.runtime.HubProviderInfo
import com.contentstudio.app.runtime.HubSettingsSnapshot
import com.contentstudio.app.runtime.LinuxRuntimeManager
import com.contentstudio.app.runtime.StudioRepository
import com.contentstudio.app.ui.theme.StudioPalette
import com.contentstudio.app.ui.theme.StudioPrimaryButton
import com.contentstudio.app.ui.theme.StudioSecondaryButton
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

private enum class KeyFieldStatus {
    Empty,
    Typing,
    Validating,
    Invalid,
    Connected,
}

private data class ProviderFieldState(
    val key: String = "",
    val testing: Boolean = false,
    val status: KeyFieldStatus = KeyFieldStatus.Empty,
    val message: String = "",
)

private val DEFAULT_DIRECT_IDS = listOf("gemini", "groq", "cerebras", "openrouter", "custom")

private fun keylessHint(pid: String): String = when (pid) {
    "kilo" -> "Model gratis gateway Kilo (tanpa kunci, rate limit per IP)."
    "horde" -> "AI Horde: antrean sukarelawan, tanpa kunci (best-effort)."
    else -> "Layanan publik tanpa kunci."
}

private fun localHint(pid: String): String = when (pid) {
    "ollama" -> "Contoh: http://127.0.0.1:11434/v1 atau IP PC di LAN. Model lokal tidak wajib di HP 4 GB."
    else -> "Server OpenAI-compatible lokal/LAN milik pengguna."
}

private fun providerLabel(pid: String): String = when (pid) {
    "gemini" -> "Google Gemini"
    "groq" -> "Groq Cloud"
    "cerebras" -> "Cerebras"
    "openrouter" -> "OpenRouter"
    "nvidia" -> "NVIDIA NIM (Trial)"
    "custom" -> "Endpoint Kustom"
    else -> pid
}

private fun keyHint(pid: String): String = when (pid) {
    "gemini" -> "AIzaSy..."
    "groq" -> "gsk_..."
    "cerebras" -> "csk-..."
    "openrouter" -> "sk-or-v1-..."
    "nvidia" -> "nvapi-..."
    "custom" -> "sk-..."
    else -> "API Key"
}

/**
 * Layar terpadu untuk mengelola API key semua provider AI.
 *
 * Alur:
 * 1. Setiap provider punya field API key (kustom juga punya Base URL dan Model ID).
 * 2. Tombol SIMPAN memverifikasi kunci ke backend lebih dulu.
 * 3. Status badge: Kosong -> Memvalidasi -> Terhubung / Tidak valid.
 * 4. Kunci hanya disimpan ke hub settings setelah verifikasi sukses.
 */
@Composable
fun SettingsApiKeysScreen(
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
) {
    val colors = StudioPalette.current
    val scope = rememberCoroutineScope()

    val models by StudioRepository.modelsState.collectAsState()

    var snapshot by remember { mutableStateOf<HubSettingsSnapshot?>(null) }
    val providerStates = remember { mutableStateMapOf<String, ProviderFieldState>() }
    var customBaseUrl by remember { mutableStateOf("") }
    var customModel by remember { mutableStateOf("") }
    var busyProvider by remember { mutableStateOf("") }
    val localBaseUrls = remember { mutableStateMapOf<String, String>() }
    val localModels = remember { mutableStateMapOf<String, String>() }
    val keylessMessages = remember { mutableStateMapOf<String, String>() }
    val directProviderIds = remember(models.providers) {
        models.providers
            .filter { it.kind == "direct" || it.kind.isBlank() }
            .map { it.id }
            .ifEmpty { DEFAULT_DIRECT_IDS }
    }

    suspend fun loadSettings() {
        val snap = withContext(Dispatchers.IO) { LinuxRuntimeManager.getHubSettings() }
        if (snap != null) {
            snapshot = snap
            customBaseUrl = snap.customBaseUrl
            customModel = snap.customModel
            snap.localBaseUrls.forEach { (pid, url) ->
                if (localBaseUrls[pid].isNullOrBlank()) localBaseUrls[pid] = url
            }
            snap.localModelIds.forEach { (pid, model) ->
                if (localModels[pid].isNullOrBlank()) localModels[pid] = model
            }
        }
    }

    LaunchedEffect(Unit) {
        runCatching { StudioRepository.refreshModels() }
        loadSettings()
    }

    // Inisialisasi status dari snapshot backend.
    LaunchedEffect(snapshot, models.providers) {
        directProviderIds.forEach { pid ->
            val info = models.providers.firstOrNull { it.id == pid }
            val configured = info?.configured
                ?: snapshot?.configured?.get(pid)
                ?: false
            val current = providerStates[pid] ?: ProviderFieldState()
            if (current.status == KeyFieldStatus.Empty || current.status == KeyFieldStatus.Connected) {
                providerStates[pid] = current.copy(
                    status = if (configured) KeyFieldStatus.Connected else KeyFieldStatus.Empty,
                    message = if (configured) "Terhubung" else "",
                )
            }
        }
    }

    fun onKeyChange(pid: String, newValue: String) {
        val current = providerStates[pid] ?: ProviderFieldState()
        providerStates[pid] = if (newValue.isBlank()) {
            current.copy(key = newValue, status = KeyFieldStatus.Empty, message = "")
        } else {
            current.copy(
                key = newValue,
                status = KeyFieldStatus.Typing,
                message = "Tekan SIMPAN untuk memverifikasi kunci",
            )
        }
    }

    fun testAndSave(pid: String) {
        if (busyProvider.isNotBlank()) return
        val current = providerStates[pid] ?: ProviderFieldState()
        val key = current.key.trim()
        if (key.isEmpty() && pid != "custom") {
            providerStates[pid] = current.copy(
                status = KeyFieldStatus.Empty,
                message = "Kunci API masih kosong",
            )
            return
        }
        if (pid == "custom" && customBaseUrl.isBlank()) {
            providerStates[pid] = current.copy(
                status = KeyFieldStatus.Invalid,
                message = "Base URL endpoint masih kosong",
            )
            return
        }

        busyProvider = pid
        providerStates[pid] = current.copy(
            testing = true,
            status = KeyFieldStatus.Validating,
            message = "Memvalidasi kunci...",
        )

        scope.launch {
            val res = withContext(Dispatchers.IO) {
                if (pid == "custom") {
                    StudioRepository.testAndSaveProvider(
                        provider = "custom",
                        apiKey = key,
                        baseUrl = customBaseUrl.trim(),
                        modelId = customModel.trim(),
                    )
                } else {
                    StudioRepository.testAndSaveProvider(pid, key)
                }
            }
            val ok = res.optBoolean("ok", false)
            if (ok) {
                val payload = if (pid == "custom") {
                    JSONObject().apply {
                        put(
                            "custom",
                            JSONObject().apply {
                                put("base_url", customBaseUrl.trim())
                                put("model", customModel.trim())
                                put("model_id", customModel.trim())
                                if (key.isNotBlank()) put("api_key", key)
                            },
                        )
                    }
                } else {
                    JSONObject().apply {
                        put("keys", JSONObject().apply { put(pid, key) })
                    }
                }
                val saved = withContext(Dispatchers.IO) {
                    LinuxRuntimeManager.saveHubSettings(payload)
                }
                val saveOk = saved.optString("status") != "error"
                if (saveOk) {
                    val count = res.optJSONArray("models")?.length() ?: res.optInt("count", 0)
                    providerStates[pid] = ProviderFieldState(
                        key = "",
                        testing = false,
                        status = KeyFieldStatus.Connected,
                        message = if (count > 0) "Tersimpan & terverifikasi · $count model" else "Tersimpan & terverifikasi",
                    )
                    loadSettings()
                    runCatching { StudioRepository.refreshModels() }
                } else {
                    providerStates[pid] = ProviderFieldState(
                        key = key,
                        testing = false,
                        status = KeyFieldStatus.Invalid,
                        message = saved.optString("error", "Gagal menyimpan kunci ke hub"),
                    )
                }
            } else {
                providerStates[pid] = ProviderFieldState(
                    key = key,
                    testing = false,
                    status = KeyFieldStatus.Invalid,
                    message = res.optString("error", "Verifikasi gagal")
                        .takeIf { it.isNotBlank() }
                        ?: "Gagal memverifikasi kunci API",
                )
            }
            busyProvider = ""
        }
    }

    fun toggleKeyless(info: HubProviderInfo) {
        if (busyProvider.isNotBlank()) return
        val target = !info.isReady
        busyProvider = info.id
        keylessMessages[info.id] = if (target) "Mengaktifkan..." else "Menonaktifkan..."
        scope.launch {
            val res = withContext(Dispatchers.IO) {
                try {
                    StudioRepository.setProviderEnabled(info.id, target)
                } catch (e: Exception) {
                    JSONObject().put("status", "error").put("error", e.message ?: "Gagal mengubah status")
                }
            }
            keylessMessages[info.id] = if (res.optString("status") == "error") {
                res.optString("error", "Gagal mengubah status")
            } else {
                if (target) "Aktif" else "Nonaktif"
            }
            busyProvider = ""
            loadSettings()
            runCatching { StudioRepository.refreshModels() }
        }
    }

    fun testKeyless(info: HubProviderInfo) {
        if (busyProvider.isNotBlank()) return
        busyProvider = info.id
        keylessMessages[info.id] = "Menguji katalog + chat..."
        scope.launch {
            val res = withContext(Dispatchers.IO) {
                try {
                    StudioRepository.testProviderConnection(info.id)
                } catch (e: Exception) {
                    JSONObject().put("status", "error").put("error", e.message ?: "Gagal menguji")
                }
            }
            keylessMessages[info.id] = when {
                res.optString("status") == "error" -> res.optString("error", "Gagal menguji")
                res.optString("auth_status") == "connected" -> res.optString("detail", "Terhubung + uji chat OK")
                else -> res.optString("detail", res.optString("error", "Gagal diverifikasi"))
            }
            busyProvider = ""
            loadSettings()
            runCatching { StudioRepository.refreshModels() }
        }
    }

    fun saveLocal(pid: String, alsoTest: Boolean) {
        if (busyProvider.isNotBlank()) return
        val base = localBaseUrls[pid].orEmpty().trim()
        val model = localModels[pid].orEmpty().trim()
        if (base.isBlank()) {
            keylessMessages[pid] = "Base URL lokal masih kosong"
            return
        }
        busyProvider = pid
        keylessMessages[pid] = if (alsoTest) "Menguji server lokal..." else "Menyimpan..."
        scope.launch {
            if (alsoTest) {
                val res = withContext(Dispatchers.IO) {
                    StudioRepository.testAndSaveProvider(pid, "", base, model)
                }
                keylessMessages[pid] = if (res.optBoolean("ok", false)) {
                    "Server lokal tersimpan + uji chat OK"
                } else {
                    res.optString("error", "Server lokal gagal diverifikasi")
                }
            } else {
                val payload = JSONObject().apply {
                    put("local", JSONObject().put(pid, JSONObject().apply {
                        put("base_url", base)
                        put("model_id", model)
                    }))
                }
                val saved = withContext(Dispatchers.IO) { LinuxRuntimeManager.saveHubSettings(payload) }
                keylessMessages[pid] = if (saved.optString("status") == "error") {
                    saved.optString("error", "Gagal menyimpan")
                } else {
                    "Server lokal tersimpan"
                }
            }
            busyProvider = ""
            loadSettings()
            runCatching { StudioRepository.refreshModels() }
        }
    }

    fun clearKey(pid: String) {
        if (busyProvider.isNotBlank()) return
        busyProvider = pid
        val current = providerStates[pid] ?: ProviderFieldState()
        providerStates[pid] = current.copy(testing = true, message = "Menghapus kunci...")
        scope.launch {
            val payload = if (pid == "custom") {
                JSONObject().apply {
                    put("custom", JSONObject().apply { put("api_key", "") })
                }
            } else {
                JSONObject().apply {
                    put("keys", JSONObject().apply { put(pid, "") })
                }
            }
            val saved = withContext(Dispatchers.IO) {
                LinuxRuntimeManager.saveHubSettings(payload)
            }
            if (saved.optString("status") != "error") {
                providerStates[pid] = ProviderFieldState(
                    key = "",
                    status = KeyFieldStatus.Empty,
                    message = "Kunci dihapus",
                )
                loadSettings()
                runCatching { StudioRepository.refreshModels() }
            } else {
                providerStates[pid] = current.copy(
                    testing = false,
                    message = saved.optString("error", "Gagal menghapus kunci"),
                )
            }
            busyProvider = ""
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(colors.bg)
            .statusBarsPadding()
            .imePadding(),
    ) {
        // ── Header ───────────────────────────────────────────────────
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(
                    imageVector = Icons.Outlined.ArrowBack,
                    contentDescription = "Kembali",
                    tint = colors.textPrimary,
                )
            }
            Text(
                text = "Kunci API AI",
                fontSize = 18.sp,
                fontWeight = FontWeight.SemiBold,
                color = colors.textPrimary,
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .padding(horizontal = 18.dp)
                .padding(top = 4.dp, bottom = 24.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Text(
                text = "Masukkan kunci API untuk penyedia yang ingin digunakan. Kunci diverifikasi ke backend sebelum disimpan.",
                fontSize = 12.sp,
                color = colors.textSecondary,
            )

            // ── Tanpa Kunci (Publik) ───────────────────────────────────
            val keylessProviders = models.providers.filter { it.kind == "no-auth" }
            if (keylessProviders.isNotEmpty()) {
                Text(
                    text = "Tanpa Kunci (Publik)",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary,
                    modifier = Modifier.padding(top = 6.dp),
                )
                keylessProviders.forEach { info ->
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(colors.surface)
                            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                            .padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = info.label.ifBlank { info.id },
                                fontSize = 13.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = colors.textPrimary,
                            )
                            Text(
                                text = info.statusLabel,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Medium,
                                color = if (info.isReady) colors.successText else colors.textMuted,
                            )
                        }
                        Text(
                            text = info.authDetail.ifBlank { keylessHint(info.id) },
                            fontSize = 10.sp,
                            color = colors.textMuted,
                        )
                        val msg = keylessMessages[info.id].orEmpty()
                        if (msg.isNotBlank()) {
                            Text(text = msg, fontSize = 10.sp, color = colors.textSecondary)
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            StudioSecondaryButton(
                                text = if (info.isReady) "NONAKTIFKAN" else "AKTIFKAN",
                                onClick = { toggleKeyless(info) },
                                enabled = busyProvider.isBlank(),
                                height = 36.dp,
                            )
                            StudioPrimaryButton(
                                text = if (busyProvider == info.id) "MENGUJI..." else "TES KONEKSI",
                                onClick = { testKeyless(info) },
                                enabled = busyProvider.isBlank(),
                                height = 36.dp,
                            )
                        }
                    }
                }
            }

            // ── Lokal (Opsional) ───────────────────────────────────────
            val localProviders = models.providers.filter { it.kind == "local" }
            if (localProviders.isNotEmpty()) {
                Text(
                    text = "Lokal (Opsional)",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = colors.textPrimary,
                    modifier = Modifier.padding(top = 6.dp),
                )
                localProviders.forEach { info ->
                    val base = localBaseUrls[info.id] ?: snapshot?.localBaseUrls?.get(info.id).orEmpty()
                    val model = localModels[info.id].orEmpty()
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(colors.surface)
                            .border(1.dp, colors.border, RoundedCornerShape(12.dp))
                            .padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Text(
                                text = info.label.ifBlank { info.id },
                                fontSize = 13.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = colors.textPrimary,
                            )
                            Text(
                                text = info.statusLabel,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Medium,
                                color = if (info.isReady) colors.successText else colors.textMuted,
                            )
                        }
                        Text(text = localHint(info.id), fontSize = 10.sp, color = colors.textMuted)
                        SettingsField(
                            label = "Base URL",
                            value = base,
                            placeholder = "http://192.168.1.10:11434/v1",
                            onValueChange = { localBaseUrls[info.id] = it },
                        )
                        SettingsField(
                            label = "Model ID (opsional, jika /models tidak tersedia)",
                            value = model,
                            placeholder = "llama3.1:8b",
                            onValueChange = { localModels[info.id] = it },
                        )
                        val msg = keylessMessages[info.id].orEmpty()
                        if (msg.isNotBlank()) {
                            Text(text = msg, fontSize = 10.sp, color = colors.textSecondary)
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            StudioSecondaryButton(
                                text = "SIMPAN",
                                onClick = { saveLocal(info.id, alsoTest = false) },
                                enabled = busyProvider.isBlank(),
                                height = 36.dp,
                            )
                            StudioPrimaryButton(
                                text = if (busyProvider == info.id) "MENGUJI..." else "TES & SIMPAN",
                                onClick = { saveLocal(info.id, alsoTest = true) },
                                enabled = busyProvider.isBlank(),
                                height = 36.dp,
                            )
                        }
                    }
                }
            }

            directProviderIds.forEach { pid ->
                val state = providerStates[pid] ?: ProviderFieldState()
                val info = models.providers.firstOrNull { it.id == pid }
                val configured = info?.configured
                    ?: snapshot?.configured?.get(pid)
                    ?: false
                val maskedKey = if (pid == "custom") {
                    snapshot?.customKeyMasked.orEmpty()
                } else {
                    snapshot?.keysMasked?.get(pid).orEmpty()
                }
                var showingPassword by remember(pid) { mutableStateOf(false) }

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(colors.surface)
                        .border(
                            1.dp,
                            if (state.status == KeyFieldStatus.Invalid) colors.dangerBorder else colors.border,
                            RoundedCornerShape(12.dp),
                        )
                        .padding(14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Text(
                            text = providerLabel(pid),
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = colors.textPrimary,
                        )
                        KeyStatusBadge(state.status)
                    }

                    if (configured && maskedKey.isNotBlank()) {
                        Text(
                            text = "Tersimpan: $maskedKey",
                            fontSize = 10.sp,
                            fontFamily = FontFamily.Monospace,
                            color = colors.textMuted,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }

                    if (pid == "custom") {
                        SettingsField(
                            label = "Base URL",
                            value = customBaseUrl,
                            placeholder = "https://api.openai.com/v1",
                            onValueChange = { customBaseUrl = it },
                        )
                        SettingsField(
                            label = "Model ID",
                            value = customModel,
                            placeholder = "model-terverifikasi",
                            onValueChange = { customModel = it },
                        )
                    }

                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(10.dp))
                            .background(colors.bg)
                            .border(1.dp, colors.border, RoundedCornerShape(10.dp))
                            .padding(start = 12.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            BasicTextField(
                                value = state.key,
                                onValueChange = { onKeyChange(pid, it) },
                                singleLine = true,
                                enabled = busyProvider.isBlank(),
                                textStyle = TextStyle(
                                    color = colors.textPrimary,
                                    fontSize = 12.sp,
                                    fontFamily = FontFamily.Monospace,
                                ),
                                cursorBrush = SolidColor(colors.textPrimary),
                                visualTransformation = if (showingPassword) {
                                    VisualTransformation.None
                                } else {
                                    PasswordVisualTransformation()
                                },
                                modifier = Modifier.weight(1f),
                                decorationBox = { inner ->
                                    if (state.key.isEmpty()) {
                                        Text(
                                            text = maskedKey.ifBlank { keyHint(pid) },
                                            fontSize = 12.sp,
                                            fontFamily = FontFamily.Monospace,
                                            color = colors.textMuted,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                        )
                                    }
                                    inner()
                                },
                            )
                            IconButton(
                                onClick = { showingPassword = !showingPassword },
                                modifier = Modifier.size(32.dp),
                            ) {
                                Icon(
                                    imageVector = if (showingPassword) {
                                        Icons.Outlined.VisibilityOff
                                    } else {
                                        Icons.Outlined.Visibility
                                    },
                                    contentDescription = if (showingPassword) "Sembunyikan kunci" else "Tampilkan kunci",
                                    tint = colors.textMuted,
                                    modifier = Modifier.size(16.dp),
                                )
                            }
                        }
                    }

                    if (pid == "gemini") {
                        Text(
                            text = "Kunci dari Google AI Studio (aistudio.google.com). Hanya model Free Tier yang dipakai Auto Router.",
                            fontSize = 10.sp,
                            color = colors.textMuted,
                        )
                    }

                    val detailText = info?.authDetail?.takeIf { it.isNotBlank() }
                    if (detailText != null && detailText != state.message) {
                        Text(
                            text = detailText,
                            fontSize = 10.sp,
                            color = colors.textMuted,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }

                    val showMessage = (state.status == KeyFieldStatus.Invalid || state.message.isNotBlank()) &&
                        !(state.status == KeyFieldStatus.Connected && state.message.isBlank())
                    if (showMessage && state.message.isNotBlank()) {
                        Text(
                            text = state.message,
                            fontSize = 10.sp,
                            color = when (state.status) {
                                KeyFieldStatus.Invalid -> colors.dangerText
                                KeyFieldStatus.Connected -> colors.successText
                                else -> colors.textSecondary
                            },
                        )
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (configured) {
                            StudioSecondaryButton(
                                text = "HAPUS KUNCI",
                                onClick = { clearKey(pid) },
                                enabled = busyProvider.isBlank(),
                                height = 36.dp,
                            )
                        }
                        StudioPrimaryButton(
                            text = when {
                                state.testing || state.status == KeyFieldStatus.Validating -> "MEMVERIFIKASI…"
                                else -> "SIMPAN"
                            },
                            onClick = { testAndSave(pid) },
                            enabled = busyProvider.isBlank() && state.key.isNotBlank().let { hasKey ->
                                if (pid == "custom") hasKey || customBaseUrl.isNotBlank() else hasKey
                            },
                            height = 36.dp,
                        )
                    }
                }
            }

            Text(
                text = "Auto Router memilih provider gratis terbaik yang sudah terverifikasi. Kunci yang disimpan hanya dipakai untuk provider yang Anda pilih.",
                fontSize = 10.sp,
                color = colors.textMuted,
            )
        }
    }
}

@Composable
private fun KeyStatusBadge(status: KeyFieldStatus) {
    val colors = StudioPalette.current
    when (status) {
        KeyFieldStatus.Connected -> Box(
            modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(colors.successBg)
                .padding(horizontal = 6.dp, vertical = 2.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Filled.CheckCircle,
                    contentDescription = null,
                    tint = colors.successText,
                    modifier = Modifier.size(13.dp),
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Terhubung",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.successText,
                )
            }
        }
        KeyFieldStatus.Invalid -> Box(
            modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(colors.dangerBg)
                .padding(horizontal = 6.dp, vertical = 2.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Filled.Error,
                    contentDescription = null,
                    tint = colors.dangerText,
                    modifier = Modifier.size(13.dp),
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Tidak valid",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.dangerText,
                )
            }
        }
        KeyFieldStatus.Validating -> Box(
            modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(colors.pill)
                .padding(horizontal = 6.dp, vertical = 2.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                CircularProgressIndicator(
                    modifier = Modifier.size(11.dp),
                    strokeWidth = 2.dp,
                    color = colors.accent,
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Memvalidasi…",
                    fontSize = 10.sp,
                    fontWeight = FontWeight.Medium,
                    color = colors.textSecondary,
                )
            }
        }
        KeyFieldStatus.Typing -> Box(
            modifier = Modifier
                .clip(RoundedCornerShape(6.dp))
                .background(colors.pill)
                .padding(horizontal = 6.dp, vertical = 2.dp),
        ) {
            Text(
                text = "Belum disimpan",
                fontSize = 10.sp,
                fontWeight = FontWeight.Medium,
                color = colors.textMuted,
            )
        }
        KeyFieldStatus.Empty -> Unit
    }
}
