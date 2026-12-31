package com.contentstudio.app.runtime

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class RuntimeInstallStateTest {
    private fun withTempDir(block: (File) -> Unit) {
        val root = Files.createTempDirectory("runtime-install-state").toFile()
        try {
            block(root)
        } finally {
            root.deleteRecursively()
        }
    }

    private fun executable(root: File, relativePath: String): File {
        val file = File(root, relativePath)
        file.parentFile?.mkdirs()
        file.writeText("#!/bin/sh\nexit 0\n")
        check(file.setExecutable(true, true) || file.canExecute())
        return file
    }

    private fun installMikaLibraries(nativeDir: File) {
        listOf("libmikarun.so", "libproot.so", "libproot_loader.so")
            .forEach { executable(nativeDir, it) }
    }

    @Test
    fun mikaRuntimeRequiresAllThreeNativeLibraries() = withTempDir { root ->
        val nativeDir = File(root, "lib")
        nativeDir.mkdirs()
        executable(nativeDir, "libmikarun.so")
        executable(nativeDir, "libproot.so")
        assertFalse(RuntimeInstallState.hasMikaNativeRuntime(nativeDir))
        executable(nativeDir, "libproot_loader.so")
        assertTrue(RuntimeInstallState.hasMikaNativeRuntime(nativeDir))
    }

    @Test
    fun DebianRuntimeRequiresNativeLibrariesRootfsToolsAndYtDlp() = withTempDir { root ->
        val nativeDir = File(root, "lib")
        val rootfs = File(root, "rootfs")
        installMikaLibraries(nativeDir)
        File(rootfs, "etc").mkdirs()
        File(rootfs, "etc/os-release").writeText("ID=debian\nVERSION_CODENAME=trixie\n")
        listOf(
            "usr/bin/node",
            "usr/bin/python3",
            "usr/bin/ffmpeg",
            "usr/bin/ffprobe",
            "usr/local/bin/yt-dlp",
        ).forEach { executable(rootfs, it) }

        assertTrue(RuntimeInstallState.hasMikaDebianRuntime(nativeDir, rootfs))
        File(rootfs, "usr/local/bin/yt-dlp").delete()
        assertFalse(RuntimeInstallState.hasMikaDebianRuntime(nativeDir, rootfs))
    }

    @Test
    fun incompleteDebianRootfsIsNotReportedReady() = withTempDir { root ->
        val nativeDir = File(root, "lib")
        val rootfs = File(root, "rootfs")
        installMikaLibraries(nativeDir)
        File(rootfs, "etc").mkdirs()
        File(rootfs, "etc/os-release").writeText("ID=debian\n")
        listOf("usr/bin/node", "usr/bin/python3", "usr/bin/ffmpeg", "usr/bin/ffprobe")
            .forEach { executable(rootfs, it) }

        assertFalse(RuntimeInstallState.hasMikaDebianRuntime(nativeDir, rootfs))
    }

    @Test
    fun bundledMikaRuntimeTakesPrecedenceOverLegacyTermuxFallback() = withTempDir { root ->
        val nativeDir = File(root, "lib")
        val rootfs = File(root, "rootfs")
        val prefix = File(root, "prefix")
        installMikaLibraries(nativeDir)
        executable(prefix, "bin/node")
        executable(prefix, "bin/python3")
        executable(prefix, "lib/node_modules/npm/bin/npm-cli.js")

        // A ready Termux prefix must not make the Mika-first setup screen
        // report ready when its selected Debian guest is still missing.
        assertFalse(
            RuntimeInstallState.hasUsableRuntime(
                nativeLibraryDir = nativeDir,
                rootfs = rootfs,
                bootstrapInstalled = true,
                prefixDir = prefix,
            ),
        )

        File(rootfs, "etc").mkdirs()
        File(rootfs, "etc/os-release").writeText("ID=debian\\n")
        listOf(
            "usr/bin/node",
            "usr/bin/python3",
            "usr/bin/ffmpeg",
            "usr/bin/ffprobe",
            "usr/local/bin/yt-dlp",
        ).forEach { executable(rootfs, it) }
        assertTrue(
            RuntimeInstallState.hasUsableRuntime(
                nativeLibraryDir = nativeDir,
                rootfs = rootfs,
                bootstrapInstalled = true,
                prefixDir = prefix,
            ),
        )

        // An older APK without Mika still uses its legacy Termux fallback.
        val legacyNativeDir = File(root, "legacy-lib").apply { mkdirs() }
        assertTrue(
            RuntimeInstallState.hasUsableRuntime(
                nativeLibraryDir = legacyNativeDir,
                rootfs = rootfs,
                bootstrapInstalled = true,
                prefixDir = prefix,
            ),
        )
    }

    @Test
    fun legacyTermuxRuntimeRequiresBootstrapAndNodePythonAndNpm() = withTempDir { root ->
        val prefix = File(root, "prefix")
        executable(prefix, "bin/node")
        executable(prefix, "bin/python3")
        executable(prefix, "lib/node_modules/npm/bin/npm-cli.js")

        assertFalse(RuntimeInstallState.hasLegacyTermuxRuntime(false, prefix))
        assertTrue(RuntimeInstallState.hasLegacyTermuxRuntime(true, prefix))
        File(prefix, "lib/node_modules/npm/bin/npm-cli.js").delete()
        assertFalse(RuntimeInstallState.hasLegacyTermuxRuntime(true, prefix))
    }
}
