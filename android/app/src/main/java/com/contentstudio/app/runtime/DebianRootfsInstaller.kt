package com.contentstudio.app.runtime

import android.content.Context
import android.system.Os
import android.system.OsConstants
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.TimeUnit

/**
 * App-private installer adapter for the Rust Debian rootfs helper.
 *
 * This class is intentionally not wired into first-run setup yet. The caller
 * must supply an archive and SHA-256 obtained from a separately trusted
 * release manifest. Existing runtime state is not deleted by this adapter.
 */
internal class DebianRootfsInstaller(context: Context) {
    private val appContext = context.applicationContext

    suspend fun install(archive: File, expectedSha256: String): File = withContext(Dispatchers.IO) {
        require(expectedSha256.matches(Regex("[A-Fa-f0-9]{64}"))) {
            "Checksum rootfs tidak valid"
        }
        val archiveFile = requireAppPrivateFile(archive)
        require(archiveFile.isFile && archiveFile.length() > 0L) {
            "Arsip Debian tidak ditemukan atau kosong"
        }

        val runtimeHome = File(appContext.noBackupFilesDir, "debian-runtime")
        if (!runtimeHome.exists() && !runtimeHome.mkdirs()) {
            error("Tidak dapat membuat direktori runtime privat")
        }
        val destination = File(runtimeHome, "rootfs")
        val logFile = File(runtimeHome, "installer.log")
        val helper = ensureHelper()

        val process = ProcessBuilder(
            helper.absolutePath,
            "install",
            archiveFile.absolutePath,
            expectedSha256.lowercase(),
            destination.absolutePath
        )
            .directory(runtimeHome)
            .redirectErrorStream(true)
            .redirectOutput(logFile)
            .start()

        if (!process.waitFor(INSTALL_TIMEOUT_MINUTES, TimeUnit.MINUTES)) {
            process.destroy()
            if (!process.waitFor(2, TimeUnit.SECONDS)) process.destroyForcibly()
            error("Instalasi Debian melewati batas waktu; runtime sebelumnya dipertahankan")
        }
        val output = readBoundedLog(logFile)
        check(process.exitValue() == 0) {
            "Installer Debian gagal (exit ${process.exitValue()}): $output"
        }
        check(destination.isDirectory && File(destination, "etc/os-release").exists()) {
            "Installer selesai tetapi rootfs Debian tidak lolos pemeriksaan akhir"
        }
        destination
    }

    suspend fun rollback(): File = withContext(Dispatchers.IO) {
        val runtimeHome = File(appContext.noBackupFilesDir, "debian-runtime")
        val destination = File(runtimeHome, "rootfs")
        val helper = ensureHelper()
        val logFile = File(runtimeHome, "rollback.log")
        val process = ProcessBuilder(helper.absolutePath, "rollback", destination.absolutePath)
            .directory(runtimeHome)
            .redirectErrorStream(true)
            .redirectOutput(logFile)
            .start()

        if (!process.waitFor(2, TimeUnit.MINUTES)) {
            process.destroyForcibly()
            error("Rollback Debian melewati batas waktu")
        }
        val output = readBoundedLog(logFile)
        check(process.exitValue() == 0) {
            "Rollback Debian gagal (exit ${process.exitValue()}): $output"
        }
        check(destination.isDirectory) { "Direktori runtime sebelumnya tidak ditemukan setelah rollback" }
        destination
    }

    private fun ensureHelper(): File {
        val toolsDir = File(appContext.noBackupFilesDir, "runtime-tools")
        if (!toolsDir.exists() && !toolsDir.mkdirs()) {
            error("Tidak dapat membuat direktori runtime-tools")
        }
        val target = File(toolsDir, "cs-runtime")
        if (target.isFile && target.canExecute()) return target

        val temp = File(toolsDir, "cs-runtime.tmp")
        appContext.assets.open(HELPER_ASSET).use { input ->
            FileOutputStream(temp).use { output ->
                input.copyTo(output)
                output.fd.sync()
            }
        }
        Os.chmod(temp.absolutePath, OsConstants.S_IRUSR or OsConstants.S_IWUSR or OsConstants.S_IXUSR)
        if (target.exists() && !target.delete()) {
            temp.delete()
            error("Tidak dapat mengganti runtime helper lama")
        }
        if (!temp.renameTo(target)) {
            temp.delete()
            error("Tidak dapat memasang runtime helper")
        }
        return target
    }

    private fun requireAppPrivateFile(file: File): File {
        val canonical = file.canonicalFile
        val allowedRoots = listOf(
            appContext.noBackupFilesDir.canonicalFile,
            appContext.cacheDir.canonicalFile,
            appContext.filesDir.canonicalFile
        )
        require(allowedRoots.any { canonical.toPath().startsWith(it.toPath()) }) {
            "Arsip runtime harus berada di penyimpanan privat aplikasi"
        }
        return canonical
    }

    private fun readBoundedLog(file: File): String {
        if (!file.isFile) return "(tidak ada log)"
        return file.inputStream().bufferedReader().use { reader ->
            val text = reader.readText()
            if (text.length <= MAX_LOG_CHARS) text else text.takeLast(MAX_LOG_CHARS)
        }
    }

    private companion object {
        const val HELPER_ASSET = "runtime/cs-runtime-android-arm64"
        const val INSTALL_TIMEOUT_MINUTES = 45L
        const val MAX_LOG_CHARS = 4_000
    }
}
