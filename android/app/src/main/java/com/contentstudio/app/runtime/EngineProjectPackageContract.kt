package com.contentstudio.app.runtime

import org.json.JSONArray
import org.json.JSONObject

internal data class EnginePackageScene(
    val id: String,
    val title: String,
    val purpose: String,
    val visualDirection: String,
    val narrationIntent: String,
    val durationSeconds: Int,
)

internal data class EnginePackageVideoSettings(
    val cameraStyle: String,
    val lens: String,
    val cameraMovement: String,
    val lighting: String,
    val frameRate: Int,
)

internal data class EnginePackagePlan(
    val aspectRatio: String,
    val estimatedDurationSeconds: Int,
    val summary: String,
    val assumptions: List<String>,
    val scenes: List<EnginePackageScene>,
    val videoSettings: EnginePackageVideoSettings? = null,
)

internal data class EngineProjectPackage(
    val exportedAt: String,
    val sourceProjectId: String,
    val sourceWorkspaceId: String,
    val sourceWorkspaceName: String,
    val sourceWorkspaceSummary: String,
    val sourceDnaProfile: String,
    val projectId: String,
    val projectName: String,
    val projectBrief: String,
    val references: List<String>,
    val plan: EnginePackagePlan,
)

/**
 * Validates the Web -> Android handoff envelope before any local Workspace is created.
 * The input is deliberately bounded and parsed into immutable values so callers never
 * mutate application state from untrusted JSON.
 */
internal object EngineProjectPackageContract {
    const val MIME_TYPE = "application/vnd.contentstudio.engine-project+json"
    const val PACKAGE_TYPE = "com.contentstudio.engine-project"
    const val SCHEMA_VERSION = 1
    const val MAX_PACKAGE_BYTES = 512 * 1024
    private const val MAX_TEXT_LENGTH = 20_000
    private val supportedRatios = setOf("16:9", "9:16", "1:1", "4:5")

    fun parse(json: String): EngineProjectPackage {
        return try {
            parseValidated(json)
        } catch (error: IllegalArgumentException) {
            throw error
        } catch (error: Exception) {
            throw IllegalArgumentException("Struktur paket .csproject tidak valid", error)
        }
    }

    private fun parseValidated(json: String): EngineProjectPackage {
        require(json.toByteArray(Charsets.UTF_8).size in 1..MAX_PACKAGE_BYTES) {
            "Ukuran paket harus 1–512 KiB"
        }
        val root = JSONObject(json)
        require(root.requiredString("type") == PACKAGE_TYPE) { "Tipe paket tidak dikenal" }
        require(root.requiredInt("schemaVersion") == SCHEMA_VERSION) { "Versi paket tidak didukung" }

        val exportedAt = root.requiredString("exportedAt")
        val source = root.getJSONObject("source")
        require(source.requiredString("application") == "Content Studio Web") {
            "Sumber paket tidak dikenal"
        }
        val sourceProjectId = source.requiredString("projectId")
        val sourceWorkspaceId = source.requiredString("workspaceId")

        val workspace = root.getJSONObject("workspace")
        val workspaceId = workspace.requiredString("id")
        require(workspaceId == sourceWorkspaceId) { "Identitas workspace sumber tidak cocok" }
        val workspaceName = workspace.requiredString("name")
        val workspaceSummary = workspace.optBoundedString("summary")
        val dnaProfile = workspace.optBoundedString("dnaProfile")

        val project = root.getJSONObject("project")
        val projectId = project.requiredString("id")
        require(projectId == sourceProjectId) { "Identitas proyek sumber tidak cocok" }
        val projectName = project.requiredString("name")
        val projectBrief = project.optBoundedString("brief")
        require(project.requiredString("status") == "approved") {
            "Hanya production plan yang disetujui dapat diimpor"
        }
        val references = project.getJSONArray("references").toStringList(5)
        val planJson = project.getJSONObject("plan")
        require(planJson.requiredString("format") == "video") {
            "Android Engine hanya menerima production plan video"
        }
        val ratio = planJson.requiredString("aspectRatio")
        require(ratio in supportedRatios) { "Rasio video belum didukung" }
        val total = planJson.requiredInt("estimatedDurationSeconds")
        require(total in 1..1800) { "Durasi total harus 1–1.800 detik" }
        val summary = planJson.optBoundedString("summary")
        val assumptions = planJson.getJSONArray("assumptions").toStringList(14)
        val videoSettings = when (val raw = planJson.opt("videoSettings")) {
            null, JSONObject.NULL -> null
            is JSONObject -> {
                val cameraStyle = raw.requiredString("cameraStyle")
                val lens = raw.requiredString("lens")
                val cameraMovement = raw.requiredString("cameraMovement")
                val lighting = raw.requiredString("lighting")
                val frameRate = raw.requiredInt("frameRate")
                require(cameraStyle in setOf("documentary", "cinematic", "commercial", "observational")) {
                    "Gaya kamera video tidak didukung"
                }
                require(lens in setOf("wide-angle", "standard", "telephoto", "macro")) {
                    "Kelas lensa video tidak didukung"
                }
                require(cameraMovement in setOf("static", "pan", "tilt", "dolly", "tracking", "handheld", "drone")) {
                    "Gerakan kamera video tidak didukung"
                }
                require(lighting in setOf("natural", "soft", "dramatic", "backlight", "high-key", "low-key")) {
                    "Pencahayaan video tidak didukung"
                }
                require(frameRate in setOf(24, 25, 30, 60)) {
                    "Frame rate video tidak didukung"
                }
                EnginePackageVideoSettings(cameraStyle, lens, cameraMovement, lighting, frameRate)
            }
            else -> throw IllegalArgumentException("Pengaturan video harus berupa objek")
        }
        val sceneArray = planJson.getJSONArray("scenes")
        require(sceneArray.length() in 1..12) { "Paket video harus berisi 1–12 scene" }

        val seenSceneIds = mutableSetOf<String>()
        val scenes = (0 until sceneArray.length()).map { index ->
            val scene = sceneArray.getJSONObject(index)
            val sceneId = scene.requiredString("id")
            require(seenSceneIds.add(sceneId)) { "ID scene tidak boleh duplikat" }
            val duration = scene.requiredInt("durationSeconds")
            require(duration in 1..1800) { "Durasi scene harus 1–1.800 detik" }
            EnginePackageScene(
                id = sceneId,
                title = scene.requiredString("title"),
                purpose = scene.requiredString("purpose"),
                visualDirection = scene.requiredString("visualDirection"),
                narrationIntent = scene.requiredString("narrationIntent"),
                durationSeconds = duration,
            )
        }
        require(scenes.sumOf { it.durationSeconds } == total) {
            "Durasi total rencana tidak cocok dengan jumlah durasi scene"
        }

        return EngineProjectPackage(
            exportedAt = exportedAt,
            sourceProjectId = sourceProjectId,
            sourceWorkspaceId = sourceWorkspaceId,
            sourceWorkspaceName = workspaceName,
            sourceWorkspaceSummary = workspaceSummary,
            sourceDnaProfile = dnaProfile,
            projectId = projectId,
            projectName = projectName,
            projectBrief = projectBrief,
            references = references,
            plan = EnginePackagePlan(ratio, total, summary, assumptions, scenes, videoSettings),
        )
    }

    private fun JSONObject.requiredString(key: String): String {
        val raw = opt(key)
        require(raw is String) { "Field '$key' harus berupa teks" }
        val value = raw.trim()
        require(value.isNotEmpty() && value.length <= MAX_TEXT_LENGTH) {
            "Field '$key' wajib diisi dan maksimal $MAX_TEXT_LENGTH karakter"
        }
        return value
    }

    private fun JSONObject.requiredInt(key: String): Int {
        val raw = opt(key)
        require(raw is Number) { "Field '$key' harus berupa bilangan bulat" }
        val value = raw.toDouble()
        require(value.isFinite() && value % 1.0 == 0.0 &&
            value >= Int.MIN_VALUE.toDouble() && value <= Int.MAX_VALUE.toDouble()) {
            "Field '$key' harus berupa bilangan bulat yang valid"
        }
        return value.toInt()
    }

    private fun JSONObject.optBoundedString(key: String): String {
        val raw = opt(key) ?: return ""
        require(raw is String) { "Field '$key' harus berupa teks" }
        val value = raw.trim()
        require(value.length <= MAX_TEXT_LENGTH) { "Field '$key' terlalu panjang" }
        return value
    }

    private fun JSONArray.toStringList(maxItems: Int): List<String> {
        require(length() <= maxItems) { "Jumlah item melebihi batas" }
        return (0 until length()).map { index ->
            val raw = opt(index)
            require(raw is String) { "Item array harus berupa teks" }
            val value = raw.trim()
            require(value.isNotEmpty() && value.length <= MAX_TEXT_LENGTH) {
                "Item array tidak valid"
            }
            value
        }
    }
}
