package com.contentstudio.app.runtime

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.system.Os
import android.system.OsConstants
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.Inet6Address
import java.net.InetAddress
import java.security.MessageDigest

/**
 * Isolated Android/Bionic PRoot launcher for the app-managed Debian rootfs.
 * It is not yet wired into LinuxRuntimeManager: Bridge migration and target
 * device acceptance must pass before the active runtime can be switched.
 */
internal class ProotRuntimeLauncher(context: Context) {
    private val appContext = context.applicationContext
    private val connectivityManager = appContext.getSystemService(ConnectivityManager::class.java)
    private val dnsConfigFile = File(appContext.noBackupFilesDir, "runtime-tools/proot/resolv.conf")
    private val dnsLock = Any()
    @Volatile private var networkCallbackRegistered = false

    private val networkCallback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            connectivityManager?.getLinkProperties(network)?.let { writeResolvConf(it.dnsServers) }
        }

        override fun onLinkPropertiesChanged(network: Network, linkProperties: LinkProperties) {
            writeResolvConf(linkProperties.dnsServers)
        }

        override fun onLost(network: Network) {
            // A replacement default network may already be active by the time
            // this callback arrives. Resolve DNS from the current default
            // network instead of briefly forcing the guest offline.
            val active = connectivityManager?.activeNetwork
            val dns = active?.let { connectivityManager?.getLinkProperties(it)?.dnsServers }.orEmpty()
            writeResolvConf(dns)
        }
    }

    data class BindMount(val host: File, val guestPath: String)

    data class RuntimeFiles(
        val proot: File,
        val libraryDirectory: File,
        val tempDirectory: File,
        val resolvConf: File,
    )

    fun prepareRuntime(): RuntimeFiles {
        verifyBundledAssets()
        val tools = File(appContext.noBackupFilesDir, "runtime-tools/proot")
        val bin = File(tools, "bin")
        val libraries = File(tools, "lib")
        val temp = File(tools, "tmp")
        listOf(bin, libraries, temp).forEach {
            if (!it.exists() && !it.mkdirs()) error("Tidak dapat menyiapkan direktori PRoot privat")
        }

        val proot = File(bin, "proot")
        copyAssetAtomically(PROOT_ASSET, proot, executable = true)
        val resolvConf = prepareResolvConf()

        libraries.listFiles().orEmpty().forEach { old ->
            if (!old.delete()) error("Tidak dapat membersihkan library PRoot lama")
        }
        val libraryAssets = appContext.assets.list(PROOT_LIBRARY_ASSET_DIR).orEmpty()
        require(libraryAssets.any { it.startsWith("libtalloc.so") }) {
            "Library libtalloc untuk PRoot tidak ditemukan"
        }
        require(libraryAssets.any { it.startsWith("libandroid-shmem.so") }) {
            "Library libandroid-shmem untuk PRoot tidak ditemukan"
        }
        libraryAssets.filter { it.endsWith(".so") || ".so." in it }.forEach { name ->
            copyAssetAtomically("$PROOT_LIBRARY_ASSET_DIR/$name", File(libraries, name), executable = false)
        }

        check(proot.isFile && proot.canExecute()) { "Binary PRoot tidak siap" }
        registerNetworkCallback()
        return RuntimeFiles(proot, libraries, temp, resolvConf)
    }

    fun start(
        rootfs: File,
        guestCommand: String,
        binds: List<BindMount> = emptyList(),
        guestEnvironment: Map<String, String> = emptyMap(),
        logFile: File? = null,
    ): Process {
        require(guestCommand.isNotBlank()) { "Perintah guest tidak boleh kosong" }
        val guestRoot = requirePrivateRootfs(rootfs)
        val runtime = prepareRuntime()
        require(binds.none { it.guestPath == "/etc/resolv.conf" }) {
            "DNS guest dikelola otomatis oleh runtime Android"
        }
        val normalizedBinds = (binds + BindMount(runtime.resolvConf, "/etc/resolv.conf")).map(::validateBind)
        val arguments = buildArguments(
            runtime.proot,
            guestRoot,
            guestCommand,
            normalizedBinds,
            guestEnvironment,
        )

        val builder = ProcessBuilder(arguments)
            .directory(runtime.tempDirectory)
            .redirectErrorStream(true)
        if (logFile != null) {
            logFile.parentFile?.let { parent ->
                if (!parent.exists() && !parent.mkdirs()) error("Tidak dapat membuat direktori log PRoot")
            }
            builder.redirectOutput(logFile)
        }
        val process = builder
        process.environment()["LD_LIBRARY_PATH"] = runtime.libraryDirectory.absolutePath
        process.environment()["PROOT_TMP_DIR"] = runtime.tempDirectory.absolutePath
        return process.start()
    }

    private fun verifyBundledAssets() {
        val manifestText = appContext.assets.open("$PROOT_ASSET_ROOT/manifest.json")
            .bufferedReader()
            .use { it.readText() }
        val manifest = JSONObject(manifestText)
        require(manifest.optString("system_linker") == "/system/bin/linker64")
        require(manifest.optString("runpath") == "\$ORIGIN/../lib")
        require(manifest.has("termux_app_dependency") && !manifest.optBoolean("termux_app_dependency")) {
            "PRoot APK asset masih bergantung pada Termux"
        }

        val checksumLines = appContext.assets.open("$PROOT_ASSET_ROOT/SHA256SUMS")
            .bufferedReader()
            .useLines { it.filter(String::isNotBlank).toList() }
        require(checksumLines.isNotEmpty()) { "Manifest checksum PRoot kosong" }

        checksumLines.forEach { line ->
            val separator = line.indexOf("  ")
            require(separator == 64) { "Format checksum PRoot tidak valid" }
            val expected = line.substring(0, separator)
            val relativePath = line.substring(separator + 2)
            require(expected.matches(Regex("[A-Fa-f0-9]{64}"))) {
                "Digest aset PRoot tidak valid"
            }
            require(relativePath.isNotBlank() && !relativePath.startsWith("/") &&
                relativePath.split('/').none { it == "." || it == ".." }) {
                "Path aset PRoot tidak valid"
            }

            val digest = MessageDigest.getInstance("SHA-256")
            appContext.assets.open("$PROOT_ASSET_ROOT/$relativePath").use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    digest.update(buffer, 0, count)
                }
            }
            val actual = digest.digest().joinToString("") { "%02x".format(it) }
            check(actual.equals(expected, ignoreCase = true)) {
                "Checksum aset PRoot tidak cocok: $relativePath"
            }
        }
    }

    private fun prepareResolvConf(): File {
        writeResolvConf(currentDnsServers())
        check(dnsConfigFile.isFile) { "Tidak dapat menyiapkan DNS resolver privat" }
        return dnsConfigFile
    }

    private fun currentDnsServers(): List<InetAddress> {
        val network = connectivityManager?.activeNetwork ?: return emptyList()
        return connectivityManager?.getLinkProperties(network)?.dnsServers.orEmpty()
    }

    private fun registerNetworkCallback() {
        if (networkCallbackRegistered) return
        val manager = connectivityManager ?: return
        synchronized(dnsLock) {
            if (networkCallbackRegistered) return
            try {
                manager.registerDefaultNetworkCallback(networkCallback)
                networkCallbackRegistered = true
            } catch (_: SecurityException) {
                // The initial resolver file remains usable; the app manifest
                // declares ACCESS_NETWORK_STATE for normal operation.
            } catch (_: RuntimeException) {
                // Keep PRoot startable offline; a later start refreshes DNS.
            }
        }
    }

    private fun writeResolvConf(dnsServers: List<InetAddress>) {
        val content = buildResolvConf(dnsServers)
        synchronized(dnsLock) {
            val parent = dnsConfigFile.parentFile ?: return
            if (!parent.exists() && !parent.mkdirs()) return
            val temporary = File(parent, dnsConfigFile.name + ".tmp")
            try {
                FileOutputStream(temporary).use { output ->
                    output.write(content.toByteArray(Charsets.UTF_8))
                    output.fd.sync()
                }
                Os.chmod(
                    temporary.absolutePath,
                    OsConstants.S_IRUSR or OsConstants.S_IWUSR or OsConstants.S_IRGRP or OsConstants.S_IROTH,
                )
                Os.rename(temporary.absolutePath, dnsConfigFile.absolutePath)
            } catch (_: Exception) {
                temporary.delete()
            }
        }
    }

    private fun requirePrivateRootfs(rootfs: File): File {
        val canonical = rootfs.canonicalFile
        val expected = File(appContext.noBackupFilesDir, "debian-runtime/rootfs").canonicalFile
        require(canonical == expected) { "Rootfs harus berada di direktori Debian privat aplikasi" }
        require(canonical.isDirectory && File(canonical, "etc/os-release").isFile) {
            "Rootfs Debian belum terpasang atau tidak valid"
        }
        return canonical
    }

    private fun validateBind(bind: BindMount): BindMount {
        val host = bind.host.canonicalFile
        val allowed = listOf(
            appContext.noBackupFilesDir.canonicalFile,
            appContext.filesDir.canonicalFile,
            appContext.cacheDir.canonicalFile,
        )
        require(allowed.any { root ->
            host.path == root.path ||
                host.path.startsWith(root.path.trimEnd(File.separatorChar) + File.separator)
        }) { "Bind mount hanya boleh berasal dari penyimpanan privat aplikasi" }
        require(host.exists()) { "Sumber bind mount tidak ditemukan" }
        require(bind.guestPath.startsWith("/") &&
            bind.guestPath.split('/').none { it == "." || it == ".." } &&
            !bind.guestPath.contains(':') && !bind.guestPath.contains('\n')) {
            "Target bind mount guest tidak valid"
        }
        return BindMount(host, bind.guestPath)
    }

    private fun copyAssetAtomically(assetPath: String, target: File, executable: Boolean) {
        val temporary = File(target.parentFile, target.name + ".tmp")
        try {
            appContext.assets.open(assetPath).use { input ->
                FileOutputStream(temporary).use { output ->
                    input.copyTo(output)
                    output.fd.sync()
                }
            }
            Os.chmod(
                temporary.absolutePath,
                if (executable) {
                    OsConstants.S_IRUSR or OsConstants.S_IWUSR or OsConstants.S_IXUSR
                } else {
                    OsConstants.S_IRUSR or OsConstants.S_IWUSR
                },
            )
            Os.rename(temporary.absolutePath, target.absolutePath)
        } catch (error: Exception) {
            temporary.delete()
            throw IllegalStateException("Tidak dapat menyiapkan aset PRoot: $assetPath", error)
        }
    }

    internal companion object {
        internal fun buildResolvConf(dnsServers: List<InetAddress>): String {
            val addresses = dnsServers.asSequence()
                .filterNot { it.isAnyLocalAddress || it.isMulticastAddress || (it is Inet6Address && it.isLinkLocalAddress) }
                .mapNotNull { it.hostAddress?.substringBefore('%')?.takeIf(String::isNotBlank) }
                .distinct()
                .take(3)
                .toList()
            return buildString {
                append("# Managed by CS-NEXT-GEN from the Android active network.\n")
                addresses.forEach { append("nameserver ").append(it).append('\n') }
                if (addresses.isNotEmpty()) append("options timeout:2 attempts:2\n")
            }
        }

        const val PROOT_ASSET_ROOT = "runtime/proot"
        const val PROOT_ASSET = "$PROOT_ASSET_ROOT/bin/proot"
        const val PROOT_LIBRARY_ASSET_DIR = "$PROOT_ASSET_ROOT/lib"

        fun buildArguments(
            proot: File,
            rootfs: File,
            command: String,
            binds: List<BindMount>,
            guestEnvironment: Map<String, String> = emptyMap(),
        ): List<String> {
            require(command.isNotBlank())
            val args = mutableListOf(
                proot.absolutePath,
                "--link2symlink",
                "--kill-on-exit",
                "-0",
                "-r", rootfs.absolutePath,
                "-b", "/dev",
                "-b", "/proc",
                "-b", "/sys",
            )
            binds.forEach { bind ->
                args += "-b"
                args += "${bind.host.absolutePath}:${bind.guestPath}"
            }
            args += listOf("-w", "/root", "/usr/bin/env")
            val environment = linkedMapOf(
                "HOME" to "/root",
                "PATH" to "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
                "TMPDIR" to "/tmp",
                "LANG" to "C.UTF-8",
                "TERM" to "xterm-256color",
                // Host PRoot needs Android/Bionic libraries, but Debian guest
                // processes must use their own glibc search paths.
                "LD_LIBRARY_PATH" to "",
                "PROOT_TMP_DIR" to "",
            )
            guestEnvironment.forEach { (key, value) ->
                require(key.matches(Regex("[A-Za-z_][A-Za-z0-9_]*"))) {
                    "Nama environment guest tidak valid"
                }
                require(!value.contains('\u0000') && !value.contains('\n') && !value.contains('\r')) {
                    "Nilai environment guest tidak valid"
                }
                require(key != "LD_LIBRARY_PATH" && key != "PROOT_TMP_DIR") {
                    "Environment host PRoot tidak boleh diteruskan ke guest"
                }
                environment[key] = value
            }
            environment.toSortedMap().forEach { (key, value) -> args += "$key=$value" }
            args += listOf("/bin/bash", "-lc", command)
            return args
        }
    }
}
