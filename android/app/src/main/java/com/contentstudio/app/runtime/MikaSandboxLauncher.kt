package com.contentstudio.app.runtime

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import java.io.File
import java.io.FileOutputStream
import java.net.Inet6Address
import java.net.InetAddress
import java.nio.file.Files
import java.nio.file.LinkOption
import java.time.ZoneId

/**
 * CS adapter for the pinned Mika native sandbox components.
 * Executables are loaded from Android's extracted nativeLibraryDir.
 * PRoot is always supervised by mikarun; callers do not launch PRoot directly.
 */
internal class MikaSandboxLauncher(context: Context) {
    private val appContext = context.applicationContext
    private val connectivity = appContext.getSystemService(ConnectivityManager::class.java)
    private val dnsFile = File(appContext.noBackupFilesDir, "runtime-tools/mika/resolv.conf")
    private val prepareLock = Any()
    @Volatile private var callbackRegistered = false

    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) = refreshDns(network)
        override fun onLinkPropertiesChanged(network: Network, linkProperties: LinkProperties) {
            writeResolvConf(linkProperties.dnsServers)
        }
        override fun onLost(network: Network) {
            val active = connectivity?.activeNetwork
            writeResolvConf(active?.let { connectivity?.getLinkProperties(it)?.dnsServers }.orEmpty())
        }
    }

    data class RuntimeFiles(val runner: File, val proot: File, val loader: File, val temp: File)
    data class BindMount(val host: File, val guestPath: String)

    fun prepareRuntime(): RuntimeFiles = synchronized(prepareLock) {
        val nativeDir = File(appContext.applicationInfo.nativeLibraryDir)
        val runner = File(nativeDir, "libmikarun.so")
        val proot = File(nativeDir, "libproot.so")
        val loader = File(nativeDir, "libproot_loader.so")
        listOf(runner, proot, loader).forEach { binary ->
            check(binary.isFile && binary.canExecute()) {
                "Komponen sandbox native tidak tersedia atau tidak executable: ${binary.name}"
            }
        }
        val temp = ensurePrivateDirectory("runtime-tools", "mika", "tmp")
        prepareResolvConf()
        registerNetworkCallback()
        RuntimeFiles(runner, proot, loader, temp)
    }

    fun start(
        rootfs: File,
        command: List<String>,
        binds: List<BindMount> = emptyList(),
        guestEnvironment: Map<String, String> = emptyMap(),
        allowNetwork: Boolean = false,
        timeoutSeconds: Int = 0,
        maxFileMb: Long = DEFAULT_MAX_FILE_MB,
        logFile: File? = null,
    ): Process {
        require(command.isNotEmpty() && command.first().startsWith("/")) {
            "Perintah sandbox harus menggunakan path executable absolut"
        }
        require(command.all { it.isNotBlank() && !it.contains('\u0000') && !it.contains('\n') && !it.contains('\r') }) {
            "Argumen perintah sandbox tidak valid"
        }
        val guestRoot = requirePrivateRootfs(rootfs)
        val runtime = prepareRuntime()
        require(timeoutSeconds in 0..3600) { "Batas waktu sandbox tidak valid" }
        require(maxFileMb in 1..1_048_576) { "Batas ukuran file sandbox tidak valid" }

        val deviceBinds = DEVICE_BINDS.filter { File(it).exists() }
        require(binds.none { it.guestPath == "/etc/resolv.conf" }) { "DNS guest dikelola otomatis oleh runtime Android" }
        val normalizedBinds = binds.map(::validateBind) + BindMount(dnsFile, "/etc/resolv.conf")
        val arguments = buildArguments(
            runtime.runner, runtime.proot, guestRoot, command, normalizedBinds, deviceBinds,
            allowNetwork, timeoutSeconds, maxFileMb,
        )
        val builder = ProcessBuilder(arguments).directory(runtime.temp).redirectErrorStream(true)
        if (logFile != null) {
            logFile.parentFile?.let { if (!it.exists() && !it.mkdirs()) error("Tidak dapat membuat log sandbox") }
            builder.redirectOutput(logFile)
        }
        builder.environment().clear()
        builder.environment().putAll(buildEnvironment(runtime.loader, runtime.temp, guestEnvironment))
        return builder.start()
    }

    fun close() {
        if (!callbackRegistered) return
        synchronized(prepareLock) {
            if (!callbackRegistered) return
            runCatching { connectivity?.unregisterNetworkCallback(networkCallback) }
            callbackRegistered = false
        }
    }

    private fun requirePrivateRootfs(rootfs: File): File {
        val expected = File(appContext.noBackupFilesDir, "debian-runtime/rootfs")
        require(rootfs.toPath().toAbsolutePath().normalize() == expected.toPath().toAbsolutePath().normalize()) {
            "Rootfs harus berada di direktori Debian privat aplikasi"
        }
        val runtimeHome = expected.parentFile ?: error("Direktori Debian privat tidak valid")
        require(Files.isDirectory(runtimeHome.toPath(), LinkOption.NOFOLLOW_LINKS) &&
            Files.isDirectory(expected.toPath(), LinkOption.NOFOLLOW_LINKS) &&
            Files.isRegularFile(File(expected, "etc/os-release").toPath(), LinkOption.NOFOLLOW_LINKS)
        ) { "Rootfs Debian belum terpasang atau tidak valid" }
        return expected.canonicalFile
    }

    private fun ensurePrivateDirectory(vararg segments: String): File {
        var current = appContext.noBackupFilesDir.canonicalFile
        for (segment in segments) {
            require(segment.isNotBlank() && '/' !in segment && '\\\\' !in segment) {
                "Nama direktori runtime privat tidak valid"
            }
            val next = File(current, segment)
            if (!Files.exists(next.toPath(), LinkOption.NOFOLLOW_LINKS)) {
                Files.createDirectory(next.toPath())
            }
            check(Files.isDirectory(next.toPath(), LinkOption.NOFOLLOW_LINKS)) {
                "Direktori runtime privat tidak boleh berupa symlink"
            }
            current = next
        }
        val root = appContext.noBackupFilesDir.canonicalFile
        check(current.canonicalPath.startsWith(root.canonicalPath.trimEnd(File.separatorChar) + File.separator)) {
            "Direktori runtime keluar dari penyimpanan privat aplikasi"
        }
        return current
    }

    private fun validateBind(bind: BindMount): BindMount {
        val host = bind.host.canonicalFile
        val allowed = listOf(
            appContext.noBackupFilesDir.canonicalFile,
            appContext.filesDir.canonicalFile,
            appContext.cacheDir.canonicalFile,
        )
        require(allowed.any { root ->
            host.path == root.path || host.path.startsWith(root.path.trimEnd(File.separatorChar) + File.separator)
        }) { "Bind mount hanya boleh berasal dari penyimpanan privat aplikasi" }
        require(host.exists()) { "Sumber bind mount tidak ditemukan" }
        require(isSafeGuestBindPath(bind.guestPath)) { "Target bind mount guest tidak valid" }
        return BindMount(host, bind.guestPath)
    }

    private fun prepareResolvConf() {
        val active = connectivity?.activeNetwork
        writeResolvConf(active?.let { connectivity?.getLinkProperties(it)?.dnsServers }.orEmpty())
        check(dnsFile.isFile) { "Tidak dapat menyiapkan DNS resolver privat" }
    }

    private fun refreshDns(network: Network) {
        writeResolvConf(connectivity?.getLinkProperties(network)?.dnsServers.orEmpty())
    }

    private fun registerNetworkCallback() {
        val manager = connectivity ?: return
        synchronized(prepareLock) {
            if (callbackRegistered) return
            try {
                manager.registerDefaultNetworkCallback(networkCallback)
                callbackRegistered = true
            } catch (_: RuntimeException) {
                // Initial DNS file remains available; later prepare calls refresh it.
            }
        }
    }

    private fun writeResolvConf(servers: List<InetAddress>) = synchronized(prepareLock) {
        val parent = dnsFile.parentFile ?: return@synchronized
        val root = appContext.noBackupFilesDir.canonicalFile
        val parentCanonical = parent.canonicalFile
        if (!parentCanonical.path.startsWith(root.path.trimEnd(File.separatorChar) + File.separator)) {
            return@synchronized
        }
        var temporary: File? = null
        try {
            val tempFile = Files.createTempFile(parent.toPath(), "resolv-", ".tmp").toFile()
            temporary = tempFile
            FileOutputStream(tempFile).use { output ->
                output.write(buildResolvConf(servers).toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            android.system.Os.chmod(
                tempFile.absolutePath,
                android.system.OsConstants.S_IRUSR or android.system.OsConstants.S_IWUSR or
                    android.system.OsConstants.S_IRGRP or android.system.OsConstants.S_IROTH,
            )
            android.system.Os.rename(tempFile.absolutePath, dnsFile.absolutePath)
        } catch (_: Exception) {
            temporary?.delete()
        }
    }

    internal companion object {
        private const val DEFAULT_MAX_FILE_MB = 2048L
        private val DEVICE_BINDS = listOf(
            "/dev/null", "/dev/zero", "/dev/random", "/dev/urandom",
            "/dev/tty", "/dev/ptmx", "/dev/pts",
        )
        private val RESERVED_ENV = setOf(
            "PROOT_LOADER", "PROOT_TMP_DIR", "HOME", "PATH", "LANG", "TMPDIR", "TZ",
            "LD_LIBRARY_PATH", "LD_PRELOAD",
        )

        internal fun isSafeGuestBindPath(path: String): Boolean {
            if (!path.startsWith("/") || path == "/" || path.contains(':') ||
                path.contains('\u0000') || path.contains('\n') || path.contains('\r') || path.contains('\\')
            ) return false
            if (listOf("/dev", "/proc", "/sys", "/etc").any { path == it || path.startsWith("$it/") }) return false
            return path.drop(1).split('/').all { it.isNotBlank() && it != "." && it != ".." }
        }

        internal fun buildResolvConf(servers: List<InetAddress>): String {
            val addresses = servers.asSequence()
                .filterNot {
                    it.isAnyLocalAddress || it.isMulticastAddress ||
                        (it is Inet6Address && it.isLinkLocalAddress)
                }
                .mapNotNull { it.hostAddress?.substringBefore('%')?.takeIf(String::isNotBlank) }
                .distinct()
                .take(3)
                .toList()
            return buildString {
                append("# Managed by CS from Android active-network DNS.\n")
                addresses.forEach { append("nameserver ").append(it).append('\n') }
                if (addresses.isNotEmpty()) append("options timeout:2 attempts:2\n")
            }
        }

        internal fun buildEnvironment(
            loader: File,
            temp: File,
            guestEnvironment: Map<String, String>,
            timezone: String = runCatching { ZoneId.systemDefault().id }.getOrDefault("UTC"),
        ): Map<String, String> {
            val environment = linkedMapOf(
                "PROOT_LOADER" to loader.absolutePath,
                "PROOT_TMP_DIR" to temp.absolutePath,
                "HOME" to "/root",
                "PATH" to "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "LANG" to "C.UTF-8",
                "TMPDIR" to "/tmp",
                "TZ" to timezone,
            )
            guestEnvironment.forEach { (key, value) ->
                require(key.matches(Regex("[A-Za-z_][A-Za-z0-9_]*")) && key !in RESERVED_ENV) {
                    "Environment guest tidak diizinkan: $key"
                }
                require(!value.contains('\u0000') && !value.contains('\n') && !value.contains('\r')) {
                    "Nilai environment guest tidak valid"
                }
                environment[key] = value
            }
            return environment
        }

        internal fun buildArguments(
            runner: File,
            proot: File,
            rootfs: File,
            command: List<String>,
            binds: List<BindMount>,
            deviceBinds: List<String>,
            allowNetwork: Boolean,
            timeoutSeconds: Int,
            maxFileMb: Long,
        ): List<String> = buildList {
            add(runner.absolutePath)
            if (timeoutSeconds > 0) addAll(listOf("--timeout", timeoutSeconds.toString()))
            addAll(listOf("--net", if (allowNetwork) "on" else "off"))
            addAll(listOf("--max-procs", "256", "--max-file-mb", maxFileMb.toString(), "--"))
            add(proot.absolutePath)
            addAll(listOf("--kill-on-exit", "--link2symlink", "-0", "-r", rootfs.absolutePath))
            deviceBinds.forEach { addAll(listOf("-b", it)) }
            addAll(listOf("-b", "/proc", "-b", "/sys"))
            binds.forEach { bind ->
                add("-b")
                add("${bind.host.canonicalPath}:${bind.guestPath}")
            }
            addAll(listOf("-w", "/root"))
            // PRoot needs these host-only variables, but guest programs must not inherit them.
            addAll(listOf("/usr/bin/env", "-u", "PROOT_LOADER", "-u", "PROOT_TMP_DIR", "-u", "LD_LIBRARY_PATH", "-u", "LD_PRELOAD"))
            addAll(command)
        }
    }
}
