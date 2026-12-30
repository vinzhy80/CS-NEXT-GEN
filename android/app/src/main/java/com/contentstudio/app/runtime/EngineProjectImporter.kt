package com.contentstudio.app.runtime

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.security.MessageDigest
import java.util.UUID

internal data class ImportedCsNextPackage(
    val workspaceId: String,
    val conversationId: String,
)

/**
 * Imports a validated Web package into the current Workspace -> Conversation model.
 * The original package is retained byte-for-byte in app-private storage; no legacy
 * Project Board workspace is created or opened by this import path.
 */
internal object EngineProjectImporter {
    suspend fun importPackage(context: Context, uri: Uri): Result<ImportedCsNextPackage> =
        withContext(Dispatchers.IO) {
            try {
                val rawJson = readBoundedContentUri(context, uri)
                val source = EngineProjectPackageContract.parse(rawJson)

                val createdWorkspace = StudioRepository.createCsNextWorkspace(
                    name = uniqueWorkspaceName(source.projectName),
                    description = "Diimpor dari Content Studio Web · ${source.projectName.take(400)}",
                    dna = EngineProjectPackageMapper.toWorkspaceDna(source),
                ) ?: error("Bridge tidak mengembalikan Workspace hasil impor")
                val workspaceId = createdWorkspace.optString("id").trim()
                require(workspaceId.matches(Regex("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"))) {
                    "ID Workspace hasil impor tidak valid"
                }

                // Workspace creation provisions one default Conversation. Reuse it so
                // "Lanjutkan" opens the imported work instead of an empty placeholder.
                val defaultConversation = createdWorkspace.optJSONObject("conversation")
                    ?: error("Workspace tidak menyediakan Conversation awal")
                val conversationId = defaultConversation.optString("id").trim()
                require(conversationId.matches(Regex("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"))) {
                    "ID Conversation hasil impor tidak valid"
                }

                val archive = File(context.filesDir, "csnext-imports/$workspaceId/source.csproject")
                atomicWrite(archive, rawJson)
                val expectedHash = sha256(rawJson.toByteArray(Charsets.UTF_8))
                require(sha256(archive.readBytes()) == expectedHash) {
                    "Verifikasi arsip .csproject gagal"
                }

                val importContext = JSONObject().put(
                    "source_import",
                    JSONObject()
                        .put("application", "Content Studio Web")
                        .put("source_project_id", source.sourceProjectId)
                        .put("source_workspace_id", source.sourceWorkspaceId)
                        .put("exported_at", source.exportedAt)
                        .put("archive_storage", "android_app_private_files")
                        .put("android_private_archive_relative_path", "csnext-imports/$workspaceId/source.csproject")
                        .put("archive_sha256", expectedHash),
                )
                StudioRepository.updateCsNextConversation(
                    workspaceId = workspaceId,
                    conversationId = conversationId,
                    title = source.projectName.take(120).ifBlank { "Impor Production Plan" },
                    brief = EngineProjectPackageMapper.buildConversationBrief(source),
                    context = importContext,
                ) ?: error("Conversation hasil impor tidak dapat diperbarui")

                Result.success(ImportedCsNextPackage(workspaceId, conversationId))
            } catch (error: Exception) {
                if (error is CancellationException) throw error
                Result.failure(error)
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

    private fun atomicWrite(destination: File, content: String) {
        val parent = destination.parentFile?.absoluteFile
            ?: error("Direktori arsip impor tidak valid")
        val importRoot = parent.parentFile
            ?: error("Direktori induk arsip impor tidak valid")
        check(importRoot.exists() || importRoot.mkdirs()) {
            "Direktori arsip impor tidak dapat dibuat"
        }
        require(!java.nio.file.Files.isSymbolicLink(importRoot.toPath())) {
            "Direktori induk arsip impor tidak aman"
        }
        check(parent.exists() || parent.mkdirs()) {
            "Direktori Workspace arsip impor tidak dapat dibuat"
        }
        require(!java.nio.file.Files.isSymbolicLink(parent.toPath())) {
            "Direktori Workspace arsip impor tidak aman"
        }
        val root = parent.canonicalFile
        val target = File(root, destination.name).canonicalFile
        require(target.parentFile == root) { "Path arsip impor tidak aman" }
        require(!target.exists()) { "Arsip impor sudah ada; tidak akan ditimpa" }
        val temporary = File(root, ".${target.name}.${UUID.randomUUID()}.part")
        try {
            FileOutputStream(temporary).use { output ->
                output.write(content.toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            check(temporary.renameTo(target)) { "Arsip impor tidak dapat disimpan secara atomik" }
        } finally {
            if (temporary.exists()) temporary.delete()
        }
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xff) }
}
