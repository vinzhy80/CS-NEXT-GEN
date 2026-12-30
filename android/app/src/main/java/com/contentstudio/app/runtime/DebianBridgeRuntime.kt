package com.contentstudio.app.runtime

import android.content.Context
import android.system.Os
import android.system.OsConstants
import java.io.File
import java.io.FileOutputStream
import java.nio.file.Files
import java.nio.file.LinkOption

/**
 * Runs the existing authenticated Node Bridge inside Debian while binding the
 * current app-private home directory to /root. This preserves workspaces,
 * sessions and library data without copying them into a second home tree.
 */
internal class DebianBridgeRuntime(
    context: Context,
    private val sandbox: MikaSandboxLauncher,
) {
    private val appContext = context.applicationContext

    fun start(
        rootfs: File,
        persistentHome: File,
        bridgeToken: String,
        logFile: File? = null,
    ): Process {
        require(bridgeToken.matches(Regex("[A-Za-z0-9_-]{43}"))) {
            "Token Bridge tidak valid"
        }
        val home = requirePrivateHome(persistentHome)
        prepareBridgeAssets(home)
        check(File(home, "ContentStudio/engine/operator.py").isFile) {
            "Python Agent Hub belum disiapkan di home privat"
        }

        val binds = listOf(
            MikaSandboxLauncher.BindMount(home, "/root"),
        )
        val guestEnvironment = mapOf(
            "PREFIX" to "/usr",
            "PORT" to BRIDGE_PORT.toString(),
            "CONTENT_STUDIO_BRIDGE_TOKEN" to bridgeToken,
            "CSNEXT_IMPORT_DIR" to "/root/.cs-next/incoming",
            "PYTHONUNBUFFERED" to "1",
            "SSL_CERT_FILE" to "/etc/ssl/certs/ca-certificates.crt",
            "SSL_CERT_DIR" to "/etc/ssl/certs",
        )
        return sandbox.start(
            rootfs = rootfs,
            command = listOf("/usr/bin/node", "/root/studio-bridge.js"),
            binds = binds,
            guestEnvironment = guestEnvironment,
            allowNetwork = true,
            timeoutSeconds = 0,
            logFile = logFile,
        )
    }

    private fun requirePrivateHome(home: File): File {
        val normalized = home.toPath().toAbsolutePath().normalize()
        val canonical = home.canonicalFile
        val roots = listOf(
            appContext.noBackupFilesDir.canonicalFile,
            appContext.filesDir.canonicalFile,
            appContext.cacheDir.canonicalFile,
        )
        require(canonical.toPath() == normalized && roots.any { root ->
            canonical.path.startsWith(root.path.trimEnd(File.separatorChar) + File.separator)
        }) { "Home Bridge harus berupa direktori privat tanpa symlink" }
        if (!Files.exists(canonical.toPath(), LinkOption.NOFOLLOW_LINKS)) {
            Files.createDirectories(canonical.toPath())
        }
        check(Files.isDirectory(canonical.toPath(), LinkOption.NOFOLLOW_LINKS)) {
            "Home Bridge tidak boleh berupa symlink atau file biasa"
        }
        return canonical
    }

    private fun prepareBridgeAssets(home: File) {
        BRIDGE_ASSETS.forEach { (assetName, executable) ->
            val target = File(home, assetName)
            var temporary: File? = null
            try {
                val tempFile = Files.createTempFile(home.toPath(), ".cs-bridge-", ".tmp").toFile()
                temporary = tempFile
                appContext.assets.open(assetName).use { input ->
                    FileOutputStream(tempFile).use { output ->
                        input.copyTo(output)
                        output.fd.sync()
                    }
                }
                Os.chmod(
                    tempFile.absolutePath,
                    if (executable) {
                        OsConstants.S_IRUSR or OsConstants.S_IWUSR or OsConstants.S_IXUSR
                    } else {
                        OsConstants.S_IRUSR or OsConstants.S_IWUSR
                    },
                )
                Os.rename(tempFile.absolutePath, target.absolutePath)
            } catch (error: Exception) {
                temporary?.delete()
                throw IllegalStateException("Aset Bridge gagal disiapkan: $assetName", error)
            }
        }
        check(File(home, "studio-bridge.js").isFile)
        check(File(home, "bridge-auth.js").isFile)
        check(File(home, "media-path.js").isFile)
        check(File(home, "render-job-store.js").isFile)
        check(File(home, "pty-bridge.py").isFile)
    }

    private companion object {
        const val BRIDGE_PORT = 18950
        val BRIDGE_ASSETS = listOf(
            "bionic-compat.js" to false,
            "bridge-auth.js" to false,
            "media-path.js" to false,
            "render-job-store.js" to false,
            "studio-bridge.js" to false,
            "pty-bridge.py" to true,
        )
    }
}
