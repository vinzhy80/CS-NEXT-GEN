package com.contentstudio.app.runtime

import java.io.File

/** Pure runtime-presence checks shared by setup routing and the setup screen. */
internal object RuntimeInstallState {
    private val mikaLibraries = listOf("libmikarun.so", "libproot.so", "libproot_loader.so")
    private val debianTools = listOf(
        "usr/bin/node",
        "usr/bin/python3",
        "usr/bin/ffmpeg",
        "usr/bin/ffprobe",
    )
    private val ytDlpPaths = listOf("usr/local/bin/yt-dlp", "usr/bin/yt-dlp")

    fun hasMikaNativeRuntime(nativeLibraryDir: File): Boolean =
        mikaLibraries.all { name ->
            File(nativeLibraryDir, name).let { it.isFile && it.canExecute() }
        }

    fun hasMikaDebianRuntime(nativeLibraryDir: File, rootfs: File): Boolean {
        val ytDlpAvailable = ytDlpPaths.any { File(rootfs, it).canExecute() }
        return hasMikaNativeRuntime(nativeLibraryDir) &&
            rootfs.isDirectory &&
            File(rootfs, "etc/os-release").isFile &&
            debianTools.all { File(rootfs, it).canExecute() } &&
            ytDlpAvailable
    }

    fun hasUsableRuntime(
        nativeLibraryDir: File,
        rootfs: File,
        bootstrapInstalled: Boolean,
        prefixDir: File,
    ): Boolean =
        if (hasMikaNativeRuntime(nativeLibraryDir)) {
            // When the APK bundles Mika, setup selects the Debian path and
            // must not report a legacy Termux prefix as ready.
            hasMikaDebianRuntime(nativeLibraryDir, rootfs)
        } else {
            // Older APKs without Mika libraries keep their Termux fallback.
            hasLegacyTermuxRuntime(bootstrapInstalled, prefixDir)
        }

    fun hasLegacyTermuxRuntime(bootstrapInstalled: Boolean, prefixDir: File): Boolean {
        if (!bootstrapInstalled) return false
        val hasNode = File(prefixDir, "bin/node").isFile
        val hasPython = File(prefixDir, "bin/python3").isFile ||
            File(prefixDir, "bin/python").isFile
        val hasNpm = File(prefixDir, "lib/node_modules/npm/bin/npm-cli.js").isFile
        return hasNode && hasPython && hasNpm
    }
}
