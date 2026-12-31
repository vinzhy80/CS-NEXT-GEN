package com.contentstudio.app.runtime

import com.contentstudio.app.runtime.media.Media3StudioCompositionMapper

import android.content.Context
import android.net.Uri

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

/**
 * Do not convert coroutine cancellation into an ordinary refresh failure.
 */
internal fun rethrowCancellationIfNeeded(
    error: Exception,
    onCancellation: () -> Unit,
) {
    if (error is CancellationException) {
        onCancellation()
        throw error
    }
}

/** Model terverifikasi untuk pemilih model (tidak ada hardcode model BYOK). */
data class VerifiedModel(
    val provider: String,
    val id: String,
    val label: String,
    val free: Boolean = false,
)

/** Daftar provider yang dikenali berasal dari snapshot server (SSOT registry), bukan hardcode UI. */
internal fun knownProviderIds(snapshotProviderIds: Collection<String>): Set<String> =
    (snapshotProviderIds.map { it.trim().lowercase() }.filter { it.isNotBlank() } + "auto").toSet()

internal fun sanitizeActiveProvider(requested: String, known: Set<String>): String {
    val clean = requested.trim().lowercase()
    return if (clean in known) clean else "auto"
}

internal fun pickerProviderIds(snapshotProviderIds: Collection<String>): Set<String> =
    knownProviderIds(snapshotProviderIds) - "auto"

internal fun findVerifiedFreeModel(providerId: String, models: List<VerifiedModel>): VerifiedModel? {
    val requestedProvider = providerId.trim().lowercase()
    if (requestedProvider.isBlank()) return null
    return models.firstOrNull { it.provider == requestedProvider && it.free }
}

data class ModelsState(
    val activeProvider: String = "auto",
    val activeModel: String = "smart-auto",
    val effort: String = "medium",
    val autoFallback: Boolean = true,
    val verified: List<VerifiedModel> = emptyList(),
    val configuredProviders: Set<String> = emptySet(),
    val providers: List<HubProviderInfo> = emptyList(),
    val loading: Boolean = false,
    val error: String? = null,
) {
    val activeLabel: String
        get() = when {
            activeProvider == "auto" -> "Auto"
            else -> verified.firstOrNull { it.provider == activeProvider && it.id == activeModel }?.label
                ?: activeModel.ifBlank { activeProvider }
        }
}

data class RuntimeStatus(
    val serverRunning: Boolean = false,
    val bridgeReady: Boolean = false,
    val port: Int = LinuxRuntimeManager.BRIDGE_PORT,
    val activeWorkspace: String = "",
    val lastError: String? = null,
)

data class GalleryRefreshState(
    val loading: Boolean = false,
    val error: String? = null,
    val hasLoaded: Boolean = false,
    val lastSuccessAt: Long = 0L,
)

data class WorkspaceRefreshState(
    val loading: Boolean = false,
    val error: String? = null,
    val hasLoaded: Boolean = false,
    val lastSuccessAt: Long = 0L,
)

data class CsNextWorkspaceSummary(
    val id: String,
    val name: String,
    val description: String,
    val updatedAt: String,
)

data class CsNextProjectSummary(
    val id: String,
    val title: String,
    val brief: String,
    val status: String,
)

data class CsNextConversationSummary(
    val id: String,
    val title: String,
    val brief: String,
    val status: String,
    val kind: String,
    val migratedFrom: String,
    val updatedAt: String = "",
)

data class StudioSessionSummary(
    val id: String,
    val title: String,
    val description: String,
    val status: String,
    val updatedAt: String,
    val sourceTitle: String = "",
    val sourceWorkspaceId: String = "",
    val sourceConversationId: String = "",
)

/**
 * SSOT data studio. Setiap mutasi memperbarui StateFlow lebih dulu (optimistic),
 * lalu menyegarkan ulang dari server agar UI tidak pernah menampilkan data zombie.
 */
object StudioRepository {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    private val _workspaces = MutableStateFlow<List<WorkspaceSummary>>(emptyList())
    val workspaces: StateFlow<List<WorkspaceSummary>> = _workspaces.asStateFlow()

    private val _workspaceRefreshState = MutableStateFlow(WorkspaceRefreshState())
    val workspaceRefreshState: StateFlow<WorkspaceRefreshState> = _workspaceRefreshState.asStateFlow()

    private val workspaceRefreshMutex = Mutex()

    private val _csNextWorkspaces = MutableStateFlow<List<CsNextWorkspaceSummary>>(emptyList())
    val csNextWorkspaces: StateFlow<List<CsNextWorkspaceSummary>> = _csNextWorkspaces.asStateFlow()

    private val _csNextWorkspaceError = MutableStateFlow<String?>(null)
    val csNextWorkspaceError: StateFlow<String?> = _csNextWorkspaceError.asStateFlow()

    private val _csNextProjects = MutableStateFlow<Map<String, List<CsNextProjectSummary>>>(emptyMap())
    val csNextProjects: StateFlow<Map<String, List<CsNextProjectSummary>>> = _csNextProjects.asStateFlow()

    private val _csNextConversations = MutableStateFlow<Map<String, List<CsNextConversationSummary>>>(emptyMap())
    val csNextConversations: StateFlow<Map<String, List<CsNextConversationSummary>>> = _csNextConversations.asStateFlow()

    private val _studioSessions = MutableStateFlow<List<StudioSessionSummary>>(emptyList())
    val studioSessions: StateFlow<List<StudioSessionSummary>> = _studioSessions.asStateFlow()

    private val csNextWorkspaceMutex = Mutex()

    private val _galleryTree = MutableStateFlow(GalleryTreeResult())
    val galleryTree: StateFlow<GalleryTreeResult> = _galleryTree.asStateFlow()

    private val _galleryRefreshState = MutableStateFlow(GalleryRefreshState())
    val galleryRefreshState: StateFlow<GalleryRefreshState> = _galleryRefreshState.asStateFlow()

    private val _modelsState = MutableStateFlow(ModelsState())
    val modelsState: StateFlow<ModelsState> = _modelsState.asStateFlow()

    private val _runtimeStatus = MutableStateFlow(RuntimeStatus())
    val runtimeStatus: StateFlow<RuntimeStatus> = _runtimeStatus.asStateFlow()

    private var bootstrapped = false

    // ── Refresh ──────────────────────────────────────────────────────────────

    suspend fun refreshWorkspaces(): List<WorkspaceSummary> = withContext(Dispatchers.IO) {
        workspaceRefreshMutex.withLock {
            _workspaceRefreshState.value = _workspaceRefreshState.value.copy(
                loading = true,
                error = null,
            )
            try {
                val parsed = WorkspaceResponseContract.parse(
                    StudioApiClient.getBlocking("/workspaces"),
                )
                _workspaces.value = parsed
                if (_runtimeStatus.value.activeWorkspace.isBlank() && parsed.isNotEmpty()) {
                    LinuxRuntimeManager.setActiveWorkspace(parsed.first().name)
                }
                _workspaceRefreshState.value = WorkspaceRefreshState(
                    loading = false,
                    hasLoaded = true,
                    lastSuccessAt = System.currentTimeMillis(),
                )
                parsed
            } catch (error: Exception) {
                rethrowCancellationIfNeeded(error) {
                    _workspaceRefreshState.value = _workspaceRefreshState.value.copy(loading = false)
                }
                // Keep the last successful list. An HTTP/network/schema failure
                // must never be presented as a valid empty workspace collection.
                _workspaceRefreshState.value = _workspaceRefreshState.value.copy(
                    loading = false,
                    error = error.message ?: "Daftar workspace tidak dapat diperbarui",
                )
                _workspaces.value
            }
        }
    }

    suspend fun refreshCsNextWorkspaces(): List<CsNextWorkspaceSummary> = withContext(Dispatchers.IO) {
        csNextWorkspaceMutex.withLock {
            try {
                val response = StudioApiClient.getBlocking("/csnext/workspaces")
                if (!response.isOk) throw IllegalStateException(response.error)
                val rows = response.optJSONObject("result")?.optJSONArray("workspaces") ?: JSONArray()
                val parsed = (0 until rows.length()).mapNotNull { index ->
                    rows.optJSONObject(index)?.let { row ->
                        val id = row.optString("id").trim()
                        val name = row.optString("name").trim()
                        if (id.isBlank() || name.isBlank()) null else CsNextWorkspaceSummary(
                            id = id,
                            name = name,
                            description = row.optString("description"),
                            updatedAt = row.optString("updated_at", row.optString("created_at")),
                        )
                    }
                }
                _csNextWorkspaces.value = parsed
                _csNextWorkspaceError.value = null
                parsed
            } catch (error: Exception) {
                rethrowCancellationIfNeeded(error) { }
                _csNextWorkspaceError.value = error.message ?: "Workspace CS-next tidak dapat diperbarui"
                _csNextWorkspaces.value
            }
        }
    }

    suspend fun createCsNextWorkspace(
        name: String,
        description: String = "",
        dna: JSONObject = JSONObject(),
    ): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.postBlocking(
            "/csnext/workspaces",
            JSONObject().put("name", name).put("description", description).put("dna", dna),
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshCsNextWorkspaces()
        response.optJSONObject("result")
    }

    suspend fun importCsNextWorkspace(
        name: String,
        description: String,
        dna: JSONObject,
        conversationTitle: String,
        brief: String,
        context: JSONObject,
        archiveBase64: String,
        archiveSha256: String,
    ): JSONObject = withContext(Dispatchers.IO) {
        val response = StudioApiClient.postBlocking(
            "/csnext/imports",
            JSONObject()
                .put("name", name)
                .put("description", description)
                .put("dna", dna)
                .put("conversation_title", conversationTitle)
                .put("brief", brief)
                .put("context", context)
                .put("archive_base64", archiveBase64)
                .put("archive_sha256", archiveSha256),
            timeoutMs = 90_000,
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshCsNextWorkspaces()
        response.optJSONObject("result")
            ?: throw IllegalStateException("Bridge tidak mengembalikan hasil impor Workspace")
    }

    suspend fun getCsNextWorkspace(workspaceId: String): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking("/csnext/workspaces/${Uri.encode(workspaceId)}")
        if (!response.isOk) throw IllegalStateException(response.error)
        response.optJSONObject("result")
    }

    suspend fun refreshCsNextProjects(workspaceId: String): List<CsNextProjectSummary> = withContext(Dispatchers.IO) {
        try {
            val response = StudioApiClient.getBlocking(
                "/csnext/workspaces/${Uri.encode(workspaceId)}/projects"
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            val rows = response.optJSONObject("result")?.optJSONArray("projects") ?: JSONArray()
            val parsed = (0 until rows.length()).mapNotNull { index ->
                rows.optJSONObject(index)?.let { row ->
                    val id = row.optString("id").trim()
                    val title = row.optString("title").trim()
                    if (id.isBlank() || title.isBlank()) null else CsNextProjectSummary(
                        id = id,
                        title = title,
                        brief = row.optString("brief"),
                        status = row.optString("status", "draft"),
                    )
                }
            }
            _csNextProjects.value = _csNextProjects.value + (workspaceId to parsed)
            parsed
        } catch (error: Exception) {
            rethrowCancellationIfNeeded(error) { }
            // Keep the last known-good list, but propagate the failure so the
            // screen can show a retryable error instead of a false empty state.
            throw error
        }
    }

    suspend fun createCsNextProject(
        workspaceId: String,
        title: String,
        brief: String = "",
    ): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.postBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/projects",
            JSONObject().put("title", title).put("brief", brief),
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshCsNextProjects(workspaceId)
        response.optJSONObject("result")
    }

    suspend fun updateCsNextWorkspaceDna(workspaceId: String, dna: JSONObject): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.putBlocking(
                "/csnext/workspaces/${Uri.encode(workspaceId)}/dna",
                JSONObject().put("dna", dna),
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    // ── Conversation sebagai unit kerja durable di Workspace ───────────────

    suspend fun refreshCsNextConversations(workspaceId: String): List<CsNextConversationSummary> =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.getBlocking(
                "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations"
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            val rows = response.optJSONObject("result")?.optJSONArray("conversations") ?: JSONArray()
            val parsed = (0 until rows.length()).mapNotNull { index ->
                rows.optJSONObject(index)?.let { row ->
                    val id = row.optString("id").trim()
                    val title = row.optString("title").trim()
                    if (id.isBlank() || title.isBlank()) null else CsNextConversationSummary(
                        id = id,
                        title = title,
                        brief = row.optString("brief"),
                        status = row.optString("status", "draft"),
                        kind = row.optString("kind", "workspace"),
                        migratedFrom = row.optString("migrated_from", ""),
                        updatedAt = row.optString("updated_at", row.optString("created_at")),
                    )
                }
            }
            _csNextConversations.value = _csNextConversations.value + (workspaceId to parsed)
            parsed
        }

    suspend fun listCsNextConversationMessages(
        workspaceId: String,
        conversationId: String,
        limit: Int = 12,
    ): List<JSONObject> = withContext(Dispatchers.IO) {
        require(limit in 1..100) { "Batas pesan Conversation tidak valid." }
        val response = StudioApiClient.getBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}/messages?limit=$limit&tail=true"
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        val rows = response.optJSONObject("result")?.optJSONArray("messages") ?: JSONArray()
        (0 until rows.length()).mapNotNull { rows.optJSONObject(it) }
    }

    suspend fun createCsNextConversation(
        workspaceId: String,
        title: String,
        brief: String = "",
    ): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.postBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations",
            JSONObject().put("title", title).put("brief", brief),
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshCsNextConversations(workspaceId)
        response.optJSONObject("result")
    }


    suspend fun updateCsNextConversation(
        workspaceId: String,
        conversationId: String,
        title: String,
        brief: String,
        context: JSONObject,
    ): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.patchBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}",
            JSONObject()
                .put("title", title)
                .put("brief", brief)
                .put("context", context),
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshCsNextConversations(workspaceId)
        response.optJSONObject("result")
    }

    suspend fun deleteCsNextConversation(workspaceId: String, conversationId: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.deleteBlocking(
                "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}"
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            refreshCsNextConversations(workspaceId)
            response.optJSONObject("result")
        }

    suspend fun getConversationOutputs(workspaceId: String, conversationId: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.getBlocking(
                "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}/outputs"
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    suspend fun importConversationMedia(
        context: Context,
        uri: Uri,
        session: StudioSessionSummary,
    ): JSONObject = LinuxRuntimeManager.uploadWorkspaceConversationMedia(
        context = context,
        uri = uri,
        workspaceId = session.sourceWorkspaceId,
        conversationId = session.sourceConversationId,
    )

    suspend fun bindStudioToConversation(
        workspaceId: String,
        conversationId: String,
    ): JSONObject? = withContext(Dispatchers.IO) {
        require(workspaceId.isNotBlank()) { "Workspace ID wajib." }
        require(conversationId.isNotBlank()) { "Conversation ID wajib." }
        val response = StudioApiClient.postBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}/studio",
            JSONObject(),
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        response.optJSONObject("result")
    }

    suspend fun transferConversationToStudio(
        workspaceId: String,
        conversationId: String,
        title: String = "",
        assetIds: List<String> = emptyList(),
        editIds: List<String> = emptyList(),
        contentIds: List<String> = emptyList(),
    ): JSONObject? = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            if (title.isNotBlank()) put("title", title.trim())
            put("asset_ids", JSONArray(assetIds))
            put("edit_ids", JSONArray(editIds))
            put("content_ids", JSONArray(contentIds))
        }
        val response = StudioApiClient.postBlocking(
            "/csnext/workspaces/${Uri.encode(workspaceId)}/conversations/${Uri.encode(conversationId)}/transfer",
            payload,
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        refreshStudioSessions()
        response.optJSONObject("result")
    }

    // ── Studio mandiri (sesi editing, chat, aset, komposisi) ───────────────

    suspend fun refreshStudioSessions(): List<StudioSessionSummary> = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking("/csnext/studio/sessions")
        if (!response.isOk) throw IllegalStateException(response.error)
        val rows = response.optJSONObject("result")?.optJSONArray("sessions") ?: JSONArray()
        val parsed = (0 until rows.length()).mapNotNull { index ->
            rows.optJSONObject(index)?.let { row ->
                val id = row.optString("id").trim()
                val title = row.optString("title").trim()
                if (id.isBlank() || title.isBlank()) null else StudioSessionSummary(
                    id = id,
                    title = title,
                    description = row.optString("description"),
                    status = row.optString("status", "active"),
                    updatedAt = row.optString("updated_at", row.optString("created_at")),
                    sourceTitle = row.optString("source_title"),
                    sourceWorkspaceId = row.optString("source_workspace_id"),
                    sourceConversationId = row.optString("source_conversation_id"),
                )
            }
        }
        _studioSessions.value = parsed
        parsed
    }

    suspend fun createStudioSession(title: String, description: String = ""): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.postBlocking(
                "/csnext/studio/sessions",
                JSONObject().put("title", title).put("description", description),
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            refreshStudioSessions()
            response.optJSONObject("result")
        }

    suspend fun getStudioSession(studioId: String): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking("/csnext/studio/sessions/${Uri.encode(studioId)}")
        if (!response.isOk) throw IllegalStateException(response.error)
        response.optJSONObject("result")
    }

    suspend fun listStudioMessages(studioId: String): List<JSONObject> = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/messages"
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        val rows = response.optJSONObject("result")?.optJSONArray("messages") ?: JSONArray()
        (0 until rows.length()).mapNotNull { rows.optJSONObject(it) }
    }

    suspend fun appendStudioMessage(studioId: String, role: String, content: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.postBlocking(
                "/csnext/studio/sessions/${Uri.encode(studioId)}/messages",
                JSONObject().put("role", role).put("content", content),
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    suspend fun sendStudioChatTurn(studioId: String, content: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.postBlocking(
                "/csnext/studio/sessions/${Uri.encode(studioId)}/chat",
                JSONObject().put("content", content),
                190_000,
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    suspend fun listStudioAssets(studioId: String): List<JSONObject> = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/assets"
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        val rows = response.optJSONObject("result")?.optJSONArray("assets") ?: JSONArray()
        (0 until rows.length()).mapNotNull { rows.optJSONObject(it) }
    }

    suspend fun listStudioCompositions(studioId: String): List<JSONObject> = withContext(Dispatchers.IO) {
        val response = StudioApiClient.getBlocking(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/compositions"
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        val rows = response.optJSONObject("result")?.optJSONArray("compositions") ?: JSONArray()
        (0 until rows.length()).mapNotNull { rows.optJSONObject(it) }
    }

    suspend fun createStudioComposition(studioId: String, title: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val data = JSONObject()
                .put("deliverable_type", "video")
                .put("tracks", JSONArray())
            val response = StudioApiClient.postBlocking(
                "/csnext/studio/sessions/${Uri.encode(studioId)}/compositions",
                JSONObject().put("title", title).put("data", data),
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    suspend fun getStudioComposition(studioId: String, compositionId: String): JSONObject? =
        withContext(Dispatchers.IO) {
            val response = StudioApiClient.getBlocking(
                "/csnext/studio/sessions/${Uri.encode(studioId)}/compositions/${Uri.encode(compositionId)}"
            )
            if (!response.isOk) throw IllegalStateException(response.error)
            response.optJSONObject("result")
        }

    suspend fun studioCompositionAction(
        studioId: String,
        compositionId: String,
        payload: JSONObject,
    ): JSONObject? = withContext(Dispatchers.IO) {
        val response = StudioApiClient.postBlocking(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/compositions/${Uri.encode(compositionId)}/actions",
            payload,
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        response.optJSONObject("result")
    }

    suspend fun renderStudioComposition(
        studioId: String,
        compositionId: String,
        preview: Boolean = false,
        previewDurationMs: Long = 8_000L,
    ): JSONObject? = withContext(Dispatchers.IO) {
        val payload = JSONObject().put("preview", preview)
        if (preview) payload.put("preview_duration_ms", previewDurationMs)
        val response = StudioApiClient.postBlocking(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/compositions/${Uri.encode(compositionId)}/render",
            payload,
            120_000,
        )
        if (!response.isOk) throw IllegalStateException(response.error)
        response.optJSONObject("result")
    }

    suspend fun studioAssetDownloadUrl(studioId: String, assetId: String): String =
        StudioApiClient.absoluteUrl(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/assets/${Uri.encode(assetId)}/download"
        )

    /**
     * Media3 cannot attach the bridge Authorization header to every media request.
     * Convert only the known Studio download endpoint to its short-lived-in-process
     * loopback token URL; never expose arbitrary remote URLs to the editing engine.
     */
    suspend fun studioAssetMediaUrl(studioId: String, assetId: String): String {
        val path = "/v1/studio/media/download?studio_id=${Uri.encode(studioId)}&asset_id=${Uri.encode(assetId)}"
        return LinuxRuntimeManager.authenticatedMediaUrl(StudioApiClient.absoluteUrl(path))
    }

    /**
     * Resolve the authoritative persisted composition and its referenced assets
     * into the bounded on-device Media3 preview plan.
     */
    suspend fun media3StudioPreviewPlan(
        studioId: String,
        compositionId: String,
    ): Media3StudioCompositionMapper.Result = withContext(Dispatchers.IO) {
        val composition = getStudioComposition(studioId, compositionId)
            ?: return@withContext Media3StudioCompositionMapper.Result(null, listOf("Komposisi Studio tidak ditemukan."))
        val assets = listStudioAssets(studioId)
        val data = composition.optJSONObject("data") ?: composition
        val tracks = data.optJSONArray("tracks") ?: JSONArray()
        val referencedIds = buildSet {
            for (trackIndex in 0 until tracks.length()) {
                val clips = tracks.optJSONObject(trackIndex)?.optJSONArray("clips") ?: continue
                for (clipIndex in 0 until clips.length()) {
                    clips.optJSONObject(clipIndex)?.optString("asset_id")
                        ?.takeIf { it.isNotBlank() }?.let(::add)
                }
            }
        }
        val knownIds = assets.mapNotNull { it.optString("id").takeIf { it.isNotBlank() } }.toSet()
        val missing = referencedIds - knownIds
        if (missing.isNotEmpty()) {
            return@withContext Media3StudioCompositionMapper.Result(
                null,
                missing.map { "Aset Studio $it tidak ditemukan." },
            )
        }
        val mediaUris = referencedIds.associateWith { assetId ->
            studioAssetMediaUrl(studioId, assetId)
        }
        Media3StudioCompositionMapper.map(composition, assets, mediaUris)
    }

    suspend fun studioAssetThumbnailUrl(studioId: String, assetId: String): String =
        StudioApiClient.absoluteUrl(
            "/csnext/studio/sessions/${Uri.encode(studioId)}/assets/${Uri.encode(assetId)}/thumb"
        )

    suspend fun refreshGallery(): GalleryTreeResult = withContext(Dispatchers.IO) {
        _galleryRefreshState.value = _galleryRefreshState.value.copy(loading = true, error = null)
        try {
            val tree = LinuxRuntimeManager.fetchGalleryTree()
            _galleryTree.value = tree
            _galleryRefreshState.value = GalleryRefreshState(
                loading = false,
                hasLoaded = true,
                lastSuccessAt = System.currentTimeMillis(),
            )
            tree
        } catch (error: Exception) {
            rethrowCancellationIfNeeded(error) {
                _galleryRefreshState.value = _galleryRefreshState.value.copy(loading = false)
            }
            // Keep the last known-good snapshot. An outage must never look like
            // a successful empty Gallery and must not erase previously shown media.
            _galleryRefreshState.value = _galleryRefreshState.value.copy(
                loading = false,
                error = error.message ?: "Gallery tidak dapat diperbarui",
            )
            _galleryTree.value
        }
    }

    suspend fun refreshRuntime(): RuntimeStatus = withContext(Dispatchers.IO) {
        val running = LinuxRuntimeManager.isServerRunning.value
        val health = try {
            LinuxRuntimeManager.refreshHealth()
        } catch (_: Exception) {
            null
        }
        val bridgeReady = health?.optString("status") == "ok"
        val status = RuntimeStatus(
            serverRunning = running && bridgeReady,
            bridgeReady = bridgeReady,
            port = LinuxRuntimeManager.BRIDGE_PORT,
            activeWorkspace = LinuxRuntimeManager.activeWorkspace.value,
            lastError = if (bridgeReady) null else health?.optString("error")
                ?.takeIf { it.isNotBlank() } ?: if (running) "Bridge belum merespons health check yang valid" else "Engine lokal belum berjalan",
        )
        _runtimeStatus.value = status
        status
    }

    suspend fun refreshModels(): ModelsState = withContext(Dispatchers.IO) {
        _modelsState.value = _modelsState.value.copy(loading = true, error = null)
        val snapshot = try {
            LinuxRuntimeManager.getHubSettings()
        } catch (_: Exception) {
            null
        }
        val next = if (snapshot == null) {
            _modelsState.value.copy(loading = false, error = "Pengaturan model tidak dapat dimuat")
        } else {
            val known = knownProviderIds(snapshot.providers.map { it.id })
            val verified = mutableListOf<VerifiedModel>()
            snapshot.providers.forEach { provider ->
                if (!provider.isReady) return@forEach
                provider.models.forEach { m ->
                    verified.add(
                        VerifiedModel(
                            provider = provider.id,
                            id = m.id,
                            label = m.label.ifBlank { m.id },
                            free = m.free,
                        ),
                    )
                }
            }
            _modelsState.value.copy(
                activeProvider = sanitizeActiveProvider(snapshot.activeProvider.ifBlank { "auto" }, known),
                activeModel = snapshot.activeModel.ifBlank { "smart-auto" },
                effort = snapshot.effort.ifBlank { "medium" },
                autoFallback = snapshot.autoFallback,
                verified = verified.distinctBy { it.provider to it.id },
                configuredProviders = snapshot.configured.filterValues { it }.keys,
                providers = snapshot.providers,
                loading = false,
                error = null,
            )
        }
        _modelsState.value = next
        next
    }

    /** Muat semua data sekali saat aplikasi pertama tampil. */
    fun bootstrap() {
        if (bootstrapped) return
        bootstrapped = true
        scope.launch {
            refreshRuntime()
            refreshWorkspaces()
            refreshModels()
        }
    }

    fun refreshAll() {
        scope.launch {
            refreshRuntime()
            refreshWorkspaces()
            refreshGallery()
            refreshModels()
        }
    }

    // ── Mutasi ───────────────────────────────────────────────────────────────

    /** Hapus proyek secara fisik (anti-zombie) lalu segarkan SSOT. */
    fun deleteWorkspace(name: String): JSONObject {
        val res = StudioApiClient.deleteBlocking("/workspaces/$name")
        if (res.isOk) {
            val remaining = _workspaces.value.filterNot { it.name == name }
            _workspaces.value = remaining
            _galleryTree.value = GalleryTreeResult(
                projects = _galleryTree.value.projects.filterNot { it.projectName == name },
                general = _galleryTree.value.general,
            )
            if (LinuxRuntimeManager.activeWorkspace.value == name) {
                LinuxRuntimeManager.setActiveWorkspace(remaining.firstOrNull()?.name.orEmpty())
            }
            scope.launch { refreshWorkspaces() }
            scope.launch { refreshGallery() }
        }
        return res.body
    }

    fun createWorkspace(name: String, channelId: String? = null): JSONObject {
        val payload = JSONObject().apply {
            put("name", name)
            if (!channelId.isNullOrBlank()) put("channel_id", channelId)
        }
        val res = StudioApiClient.postBlocking("/workspaces", payload)
        if (!res.isOk) return res.body

        val createdName = try {
            WorkspaceCreationContract.parse(
                WorkspaceCreationPayload(
                    successful = true,
                    httpStatus = res.status,
                    workspaceName = res.body.optJSONObject("workspace")?.optString("name"),
                    error = res.error,
                ),
            )
        } catch (error: Exception) {
            return JSONObject().apply {
                put("status", "error")
                put("error", error.message ?: "Bridge tidak mengembalikan nama workspace yang valid")
            }
        }

        // The Bridge canonicalizes names (for example, spaces become underscores).
        // Keep the active-workspace pointer aligned with the actual directory it created.
        LinuxRuntimeManager.setActiveWorkspace(createdName)
        scope.launch { refreshWorkspaces() }
        return res.body
    }

    suspend fun deleteMedia(paths: List<String>): Boolean = withContext(Dispatchers.IO) {
        if (paths.isEmpty()) return@withContext false
        val arr = org.json.JSONArray()
        paths.forEach { arr.put(it) }
        val res = StudioApiClient.postBlocking("/api/media/delete", JSONObject().put("paths", arr))
        val ok = res.isOk && res.body.optBoolean("ok", false) &&
            (res.body.optJSONArray("failed")?.length() ?: 0) == 0
        if (ok) {
            _galleryTree.value = stripDeleted(_galleryTree.value, paths.toSet())
            scope.launch { refreshGallery() }
        }
        ok
    }

    suspend fun setActiveModel(provider: String, model: String, effort: String? = null): JSONObject =
        withContext(Dispatchers.IO) {
            val requestedProvider = provider.trim().lowercase().ifBlank { "auto" }
            val known = knownProviderIds(_modelsState.value.providers.map { it.id })
            val cleanProvider = sanitizeActiveProvider(requestedProvider, known)
            val cleanModel = if (cleanProvider == "auto") "smart-auto" else model.trim()
            val payload = JSONObject().apply {
                put("active_provider", cleanProvider)
                put("active_model", cleanModel)
                put("reasoning_effort", effort ?: _modelsState.value.effort)
                put("auto_fallback", _modelsState.value.autoFallback)
            }
            val res = StudioApiClient.postBlocking("/api/settings/providers", payload)
            if (res.isOk) {
                _modelsState.value = _modelsState.value.copy(
                    activeProvider = cleanProvider,
                    activeModel = cleanModel,
                    effort = effort ?: _modelsState.value.effort,
                )
                ChatController.setHubSelection(cleanProvider, cleanModel, effort ?: _modelsState.value.effort)
            }
            scope.launch { refreshModels() }
            res.body
        }

    /** Tes koneksi nyata provider API lalu segarkan katalog status. */
    suspend fun testProviderConnection(provider: String): JSONObject = withContext(Dispatchers.IO) {
        val res = LinuxRuntimeManager.getProviderStatus(provider, force = true)
        scope.launch { refreshModels() }
        res
    }

    /** Aktif/nonaktifkan provider no-auth atau local (tanpa field API key). */
    suspend fun setProviderEnabled(provider: String, enabled: Boolean): JSONObject = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            put("enabled", JSONObject().put(provider.trim().lowercase(), enabled))
        }
        val res = LinuxRuntimeManager.saveHubSettings(payload)
        if (res.optString("status") != "error") {
            scope.launch { refreshModels() }
        }
        res
    }

    suspend fun testAndSaveProvider(
        provider: String,
        apiKey: String,
        baseUrl: String = "",
        modelId: String = "",
    ): JSONObject = withContext(Dispatchers.IO) {
        val payload = JSONObject().apply {
            put("provider", provider.trim().lowercase())
            put("api_key", apiKey.trim())
            if (baseUrl.isNotBlank()) put("base_url", baseUrl.trim())
            if (modelId.isNotBlank()) put("model_id", modelId.trim())
        }
        val test = StudioApiClient.postBlocking("/api/settings/providers/test", payload, 70_000)
        val ok = test.isOk && test.body.optBoolean("ok", false)
        if (ok) {
            scope.launch { refreshModels() }
            test.body
        } else {
            JSONObject().apply {
                put("ok", false)
                put("error", test.body.optString("error", "Verifikasi gagal"))
            }
        }
    }

    // ── Parsing defensif ─────────────────────────────────────────────────────

    private fun stripDeleted(tree: GalleryTreeResult, removed: Set<String>): GalleryTreeResult {
        fun keep(item: GalleryFileItem) = item.path !in removed && item.fullPath !in removed
        fun prune(folder: GalleryProjectFolder): GalleryProjectFolder {
            val fin = folder.finished.filter(::keep)
            val raw = folder.raw.filter(::keep)
            return folder.copy(
                finished = fin,
                raw = raw,
                finishedCount = fin.size,
                rawCount = raw.size,
            )
        }
        return GalleryTreeResult(
            projects = tree.projects.map(::prune),
            general = tree.general.copy(items = tree.general.items.filter(::keep)),
        )
    }

}
