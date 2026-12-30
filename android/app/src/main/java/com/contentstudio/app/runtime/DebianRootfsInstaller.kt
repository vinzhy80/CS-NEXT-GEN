package com.contentstudio.app.runtime

import android.content.Context
import android.os.Build
import android.os.StatFs
import android.system.Os
import android.system.OsConstants
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/**
 * App-private installer adapter for the Rust Debian rootfs helper.
 *
 * This class is intentionally not wired into first-run setup yet. The caller
 * must supply an archive and SHA-256 obtained from a separately trusted
 * release manifest. Existing runtime state is not deleted by this adapter.
 */
internal class DebianRootfsInstaller(context: Context) {
    private val appContext = context.applicationContext

    /**
     * Download the pinned Debian rootfs release asset, verify its exact size and
     * SHA-256, then install it. The release must be published separately after
     * the package redistribution review; this method is not called by setup yet.
     */
    suspend fun downloadAndInstall(onProgress: (Long, Long) -> Unit = { _, _ -> }): File =
        withContext(Dispatchers.IO) {
            val runtimeHome = File(appContext.noBackupFilesDir, "debian-runtime")
            if (!runtimeHome.exists() && !runtimeHome.mkdirs()) {
                error("Tidak dapat membuat direktori runtime privat")
            }
            val destination = File(runtimeHome, "rootfs")
            val previousRootfs = File(runtimeHome, ".rootfs.previous")
            if (!destination.exists() && previousRootfs.exists()) {
                // Recover the rename gap before attempting another installation.
                recoverInterruptedActivation()
            }
            check(!(destination.exists() && previousRootfs.exists())) {
                "Runtime sebelumnya masih disimpan; selesaikan health check dan finalisasi sebelum instalasi berikutnya"
            }

            // During an in-place update, the active rootfs is retained as a
            // rollback backup while the replacement is staged. Reserve space
            // for both trees, not just the new archive and extracted tree.
            val retainedRootfsBytes = if (destination.exists()) ROOTFS_UNPACKED_BYTES else 0L
            val requiredFree = ROOTFS_ARCHIVE_BYTES + ROOTFS_UNPACKED_BYTES +
                retainedRootfsBytes + INSTALL_SAFETY_BYTES
            val available = StatFs(runtimeHome.absolutePath).availableBytes
            require(available >= requiredFree) {
                "Ruang penyimpanan privat tidak cukup: perlu sekitar ${requiredFree / 1_000_000} MB"
            }

            val downloads = File(runtimeHome, "downloads")
            if (!downloads.exists() && !downloads.mkdirs()) {
                error("Tidak dapat membuat direktori unduhan runtime")
            }
            val temporary = File(downloads, "debian-trixie-arm64.tar.gz.part")
            val archive = File(downloads, "debian-trixie-arm64.tar.gz")
            if (archive.exists() && !archive.delete()) {
                error("Tidak dapat membersihkan arsip rootfs lama")
            }
            val connection = (URL(ROOTFS_URL).openConnection() as HttpURLConnection).apply {
                requestMethod = "GET"
                connectTimeout = 30_000
                readTimeout = 120_000
                instanceFollowRedirects = true
                setRequestProperty("Accept-Encoding", "identity")
            }

            try {
                val response = connection.responseCode
                check(response == HttpURLConnection.HTTP_OK) {
                    "Unduhan rootfs gagal: HTTP $response"
                }
                val contentLength = connection.contentLengthLong
                require(contentLength == ROOTFS_ARCHIVE_BYTES) {
                    "Ukuran rootfs tidak sesuai manifest: $contentLength"
                }

                val digest = MessageDigest.getInstance("SHA-256")
                var downloaded = 0L
                connection.inputStream.use { input ->
                    FileOutputStream(temporary).use { output ->
                        val buffer = ByteArray(128 * 1024)
                        while (true) {
                            currentCoroutineContext().ensureActive()
                            val count = input.read(buffer)
                            if (count < 0) break
                            downloaded += count
                            require(downloaded <= ROOTFS_ARCHIVE_BYTES) {
                                "Unduhan rootfs melebihi ukuran yang diharapkan"
                            }
                            digest.update(buffer, 0, count)
                            output.write(buffer, 0, count)
                            onProgress(downloaded, ROOTFS_ARCHIVE_BYTES)
                        }
                        output.fd.sync()
                    }
                }
                require(downloaded == ROOTFS_ARCHIVE_BYTES) {
                    "Unduhan rootfs terpotong: $downloaded byte"
                }
                val actualSha = digest.digest().joinToString("") { "%02x".format(it) }
                require(actualSha.equals(ROOTFS_SHA256, ignoreCase = true)) {
                    "Checksum rootfs tidak cocok"
                }
                check(temporary.renameTo(archive)) {
                    "Tidak dapat menyimpan arsip rootfs terverifikasi"
                }
            } catch (error: Exception) {
                temporary.delete()
                throw error
            } finally {
                connection.disconnect()
            }

            try {
                install(archive, ROOTFS_SHA256)
            } finally {
                archive.delete()
            }
        }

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

        val completed = try {
            waitForProcess(process, INSTALL_TIMEOUT_MINUTES * 60_000L)
        } catch (cancelled: CancellationException) {
            stopProcess(process)
            throw cancelled
        }
        if (!completed) {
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

        val completed = try {
            waitForProcess(process, 2 * 60_000L)
        } catch (cancelled: CancellationException) {
            stopProcess(process)
            throw cancelled
        }
        if (!completed) {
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

        val completed = try {
            waitForProcess(process, 2 * 60_000L)
        } catch (cancelled: CancellationException) {
            stopProcess(process)
            throw cancelled
        }
        if (!completed) {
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

    private suspend fun waitForProcess(process: Process, timeoutMs: Long): Boolean {
        val deadline = System.nanoTime() + timeoutMs * 1_000_000L
        while (System.nanoTime() < deadline) {
            currentCoroutineContext().ensureActive()
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                if (process.waitFor(250, java.util.concurrent.TimeUnit.MILLISECONDS)) return true
            } else {
                try {
                    process.exitValue()
                    return true
                } catch (_: IllegalThreadStateException) {
                    Thread.sleep(250)
                }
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
        const val ROOTFS_URL = "https://github.com/vinzhy80/CS-NEXT-GEN/releases/download/cs-debian-trixie-arm64-v1/debian-trixie-arm64.tar.gz"
        const val ROOTFS_SHA256 = "708aed7391e1abfb0fffc62e6210ae8936d73ce3effce6bbfe112a664d08be4d"
        const val ROOTFS_ARCHIVE_BYTES = 283_473_391L
        const val ROOTFS_UNPACKED_BYTES = 804_961_083L
        const val INSTALL_SAFETY_BYTES = 128L * 1024L * 1024L
        const val INSTALL_TIMEOUT_MINUTES = 45L
        const val MAX_LOG_CHARS = 4_000
    }
}
