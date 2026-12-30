package com.contentstudio.app.runtime

import android.content.Context
import android.os.Build
import android.system.Os
import android.system.OsConstants
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile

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

        if (!waitForProcess(process, INSTALL_TIMEOUT_MINUTES * 60_000L)) {
            stopProcess(process)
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

        if (!waitForProcess(process, 2 * 60_000L)) {
            stopProcess(process)
            error("Rollback Debian melewati batas waktu")
        }
        val output = readBoundedLog(logFile)
        check(process.exitValue() == 0) {
            "Rollback Debian gagal (exit ${process.exitValue()}): $output"
        }
        check(destination.isDirectory) { "Direktori runtime sebelumnya tidak ditemukan setelah rollback" }
        destination
    }

    /**
     * Recover the rename gap left if installation stopped after moving the
     * previous rootfs aside but before activating the new one.
     */
    suspend fun recoverInterruptedActivation(): Boolean = withContext(Dispatchers.IO) {
        val runtimeHome = File(appContext.noBackupFilesDir, "debian-runtime")
        val destination = File(runtimeHome, "rootfs")
        val backup = File(runtimeHome, ".rootfs.previous")
        if (!runtimeHome.isDirectory || destination.exists() || !backup.exists()) {
            return@withContext false
        }
        rollback()
        true
    }

    /**
     * Remove the retained previous runtime only after the caller has completed
     * guest, Bridge, media and persistence health checks successfully.
     */
    suspend fun finalizeAfterHealthCheck(): File = withContext(Dispatchers.IO) {
        val runtimeHome = File(appContext.noBackupFilesDir, "debian-runtime")
        val destination = File(runtimeHome, "rootfs")
        val helper = ensureHelper()
        val logFile = File(runtimeHome, "finalize.log")
        val process = ProcessBuilder(helper.absolutePath, "finalize", destination.absolutePath)
            .directory(runtimeHome)
            .redirectErrorStream(true)
            .redirectOutput(logFile)
            .start()

        if (!waitForProcess(process, 2 * 60_000L)) {
            stopProcess(process)
            error("Finalisasi runtime Debian melewati batas waktu")
        }
        val output = readBoundedLog(logFile)
        check(process.exitValue() == 0) {
            "Finalisasi runtime Debian gagal (exit ${process.exitValue()}): $output"
        }
        check(destination.isDirectory) { "Rootfs Debian tidak ditemukan setelah finalisasi" }
        destination
    }

    private fun ensureHelper(): File {
        val toolsDir = File(appContext.noBackupFilesDir, "runtime-tools")
        if (!toolsDir.exists() && !toolsDir.mkdirs()) {
            error("Tidak dapat membuat direktori runtime-tools")
        }
        val target = File(toolsDir, "cs-runtime")
        // Always refresh the app-private helper from the signed APK asset.
        // A previous executable may be from an older app version and must not
        // silently remain active after the runtime installer is updated.
        val temp = File(toolsDir, "cs-runtime.tmp")
        try {
            appContext.assets.open(HELPER_ASSET).use { input ->
                FileOutputStream(temp).use { output ->
                    input.copyTo(output)
                    output.fd.sync()
                }
            }
            Os.chmod(temp.absolutePath, OsConstants.S_IRUSR or OsConstants.S_IWUSR or OsConstants.S_IXUSR)
            // Same-directory rename atomically replaces the old helper on Android filesystems.
            Os.rename(temp.absolutePath, target.absolutePath)
        } catch (error: Exception) {
            temp.delete()
            throw IllegalStateException("Tidak dapat memperbarui runtime helper", error)
        }
        check(target.isFile && target.canExecute()) {
            "Runtime helper tidak tersedia setelah pembaruan"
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
        require(allowedRoots.any { root ->
            canonical.path == root.path ||
                canonical.path.startsWith(root.path.trimEnd(File.separatorChar) + File.separator)
        }) {
            "Arsip runtime harus berada di penyimpanan privat aplikasi"
        }
        return canonical
    }

    private fun waitForProcess(process: Process, timeoutMs: Long): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            return process.waitFor(timeoutMs, java.util.concurrent.TimeUnit.MILLISECONDS)
        }
        val deadline = System.nanoTime() + timeoutMs * 1_000_000L
        while (System.nanoTime() < deadline) {
            try {
                process.exitValue()
                return true
            } catch (_: IllegalThreadStateException) {
                Thread.sleep(250)
            }
        }
        return try {
            process.exitValue()
            true
        } catch (_: IllegalThreadStateException) {
            false
        }
    }

    private fun stopProcess(process: Process) {
        process.destroy()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            if (!process.waitFor(2, java.util.concurrent.TimeUnit.SECONDS)) {
                process.destroyForcibly()
                process.waitFor(2, java.util.concurrent.TimeUnit.SECONDS)
            }
            return
        }

        // Process.waitFor(timeout, unit) and destroyForcibly() are unavailable
        // on API 24-25. Never fall back to an unbounded wait during setup.
        val deadline = System.nanoTime() + 2_000_000_000L
        while (System.nanoTime() < deadline) {
            try {
                process.exitValue()
                return
            } catch (_: IllegalThreadStateException) {
                Thread.sleep(100)
            }
        }
    }

    private fun readBoundedLog(file: File): String {
        if (!file.isFile) return "(tidak ada log)"
        return RandomAccessFile(file, "r").use { input ->
            val length = input.length()
            val start = (length - MAX_LOG_CHARS).coerceAtLeast(0L)
            input.seek(start)
            val bytes = ByteArray((length - start).toInt())
            input.readFully(bytes)
            String(bytes, Charsets.UTF_8)
        }
    }

    private companion object {
        const val HELPER_ASSET = "runtime/cs-runtime-android-arm64"
        const val INSTALL_TIMEOUT_MINUTES = 45L
        const val MAX_LOG_CHARS = 4_000
    }
}
