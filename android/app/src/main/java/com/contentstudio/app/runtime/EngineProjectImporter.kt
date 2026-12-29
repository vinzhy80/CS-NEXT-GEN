package com.contentstudio.app.runtime

import android.content.Context
import android.net.Uri
import com.contentstudio.app.data.StudioSettings
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.util.UUID

/**
 * Imports a validated .csproject into a new, isolated local Workspace.
 * Validation happens before Workspace creation; any later failure rolls back
 * only the Workspace created by this import operation.
 */
internal object EngineProjectImporter {
    suspend fun importPackage(context: Context, uri: Uri): Result<String> = withContext(Dispatchers.IO) {
        var createdWorkspaceName: String? = null
        try {
            val rawJson = readBoundedContentUri(context, uri)
            val source = EngineProjectPackageContract.parse(rawJson)

            val createResponse = StudioRepository.createWorkspace(uniqueWorkspaceName(source.projectName))
            if (createResponse.optString("status") != "ok") {
                error(createResponse.optString("error", "Workspace baru gagal dibuat"))
            }
            val created = createResponse.optJSONObject("workspace")
                ?.optString("name")
                ?.trim()
                .orEmpty()
            require(created.isNotEmpty()) { "Bridge tidak mengembalikan nama Workspace yang dibuat" }
            createdWorkspaceName = created

            val importedAt = java.text.SimpleDateFormat(
                "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'",
                java.util.Locale.US,
            ).apply {
                timeZone = java.util.TimeZone.getTimeZone("UTC")
            }.format(java.util.Date())

            val nativeProject = EngineProjectPackageMapper.toNativeProject(source, created, importedAt)
            LinuxRuntimeManager.saveProject(created, nativeProject).getOrThrow()

            val workspaceDir = LinuxRuntimeManager.getWorkspaceDir(context, created).canonicalFile
            require(workspaceDir.isDirectory) { "Direktori Workspace hasil impor tidak ditemukan" }
            atomicWriteInsideWorkspace(workspaceDir, "source/web-import.json", rawJson)
            atomicWriteInsideWorkspace(
                workspaceDir,
                "scripts/main.txt",
                EngineProjectPackageMapper.buildMainScript(source),
            )

            val guide = EngineProjectPackageMapper.toWorkspaceGuide(source)
            StudioSettings.saveGuide(created, guide)
            LinuxRuntimeManager.saveWorkspaceGuide(context, created, guide)

            val savedProject = LinuxRuntimeManager.getProject(created).getOrThrow()
            EngineProjectImportVerification.verifyProject(savedProject, source, created)
            EngineProjectImportVerification.verifyWorkspaceFiles(
                workspaceDir = workspaceDir,
                rawPackage = rawJson,
                expectedScript = EngineProjectPackageMapper.buildMainScript(source),
                expectedGuide = guide,
            )
            require(StudioSettings.loadGuide(created) == guide) {
                "Workspace guide di SharedPreferences tidak cocok dengan paket sumber"
            }
            StudioRepository.refreshWorkspaces()
            Result.success(created)
        } catch (error: Exception) {
            val created = createdWorkspaceName
            var rollbackFailure: String? = null
            if (created != null) {
                val rollback = runCatching { StudioRepository.deleteWorkspace(created) }.getOrNull()
                if (rollback?.optString("status") == "ok") {
                    StudioRepository.refreshWorkspaces()
                } else {
                    rollbackFailure = rollback?.optString("error")
                        ?.takeIf { it.isNotBlank() } ?: "Bridge tidak mengonfirmasi rollback"
                }
            }

            if (error is CancellationException) throw error
            if (rollbackFailure != null) {
                Result.failure(
                    IllegalStateException(
                        "${error.message ?: "Impor gagal"}. Workspace sementara '$created' perlu diperiksa: $rollbackFailure",
                        error,
                    ),
                )
            } else {
                Result.failure(error)
            }
        }
    }

    private fun readBoundedContentUri(context: Context, uri: Uri): String {
        require(uri.scheme == "content") {
            "Paket harus dibuka melalui content URI yang diberikan Android"
        }
        val input = context.contentResolver.openInputStream(uri)
            ?: error("Android tidak memberikan akses baca ke file paket")
        return readBoundedUtf8(input)
    }

    internal fun readBoundedUtf8(input: java.io.InputStream): String {
        val bytes = input.use { stream ->
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8 * 1024)
            var total = 0
            while (true) {
                val count = stream.read(buffer)
                if (count < 0) break
                if (count == 0) continue
                total += count
                require(total <= EngineProjectPackageContract.MAX_PACKAGE_BYTES) {
                    "Ukuran paket melebihi batas 512 KiB"
                }
                output.write(buffer, 0, count)
            }
            output.toByteArray()
        }
        require(bytes.isNotEmpty()) { "File paket kosong" }
        val decoder = Charsets.UTF_8.newDecoder()
            .onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT)
        return decoder.decode(ByteBuffer.wrap(bytes)).toString()
    }

    private fun uniqueWorkspaceName(projectName: String): String {
        val slug = projectName
            .trim()
            .replace(Regex("[^a-zA-Z0-9_-]+"), "_")
            .trim('_', '-')
            .take(42)
            .ifBlank { "Project" }
        return "WebImport_${slug}_${UUID.randomUUID().toString().replace("-", "").take(12)}"
    }

    private fun atomicWriteInsideWorkspace(root: File, relativePath: String, content: String) {
        val canonicalRoot = root.canonicalFile
        val destination = File(canonicalRoot, relativePath).canonicalFile
        require(destination.path.startsWith(canonicalRoot.path + File.separator)) {
            "Path impor keluar dari direktori Workspace"
        }
        val parent = destination.parentFile ?: error("Direktori tujuan tidak valid")
        check(parent.exists() || parent.mkdirs()) { "Direktori tujuan tidak dapat dibuat" }
        require(parent.canonicalFile.path.startsWith(canonicalRoot.path + File.separator)) {
            "Direktori tujuan impor tidak aman"
        }
        require(!destination.exists()) { "File tujuan impor sudah ada; tidak akan ditimpa" }

        val temporary = File(parent, ".${destination.name}.${UUID.randomUUID()}.part")
        try {
            FileOutputStream(temporary).use { output ->
                output.write(content.toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            check(temporary.renameTo(destination)) { "File impor tidak dapat disimpan secara atomik" }
        } finally {
            if (temporary.exists()) temporary.delete()
        }
    }
}
