package com.contentstudio.app.runtime

import java.io.File
import java.net.InetAddress
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MikaSandboxLauncherTest {
    @Test
    fun supervisedArgumentsKeepRunnerAndProotBoundariesExplicit() {
        val runner = File("/app/lib/libmikarun.so")
        val proot = File("/app/lib/libproot.so")
        val rootfs = File("/app/no_backup/debian-runtime/rootfs")
        val home = File("/app/files/home")
        val args = MikaSandboxLauncher.buildArguments(
            runner = runner,
            proot = proot,
            rootfs = rootfs,
            command = listOf("/usr/bin/node", "/root/studio-bridge.js"),
            binds = listOf(MikaSandboxLauncher.BindMount(home, "/root")),
            deviceBinds = listOf("/dev/null", "/dev/urandom"),
            allowNetwork = true,
            timeoutSeconds = 0,
            maxFileMb = 2048,
        )

        assertEquals(runner.absolutePath, args.first())
        assertTrue(args.containsAll(listOf("--net", "on", "--max-procs", "256", "--max-file-mb", "2048")))
        assertFalse(args.contains("--timeout"))
        assertTrue(args.contains("--"))
        assertTrue(args.contains(proot.absolutePath))
        assertTrue(args.containsAll(listOf("--kill-on-exit", "--link2symlink", "-0", "-r", rootfs.absolutePath)))
        assertTrue(args.contains("/app/files/home:/root"))
        assertTrue(args.containsAll(listOf("/usr/bin/env", "-u", "PROOT_LOADER", "-u", "PROOT_TMP_DIR", "-u", "LD_LIBRARY_PATH", "-u", "LD_PRELOAD")))
        assertTrue(args.takeLast(2) == listOf("/usr/bin/node", "/root/studio-bridge.js"))
    }

    @Test
    fun networkOffAndTimeoutArePassedToMikarun() {
        val args = MikaSandboxLauncher.buildArguments(
            File("/app/lib/libmikarun.so"),
            File("/app/lib/libproot.so"),
            File("/app/rootfs"),
            listOf("/bin/true"),
            emptyList(),
            emptyList(),
            allowNetwork = false,
            timeoutSeconds = 30,
            maxFileMb = 512,
        )
        assertTrue(args.take(8).containsAll(listOf("--timeout", "30", "--net", "off")))
        assertTrue(args.containsAll(listOf("--max-file-mb", "512")))
    }

    @Test
    fun environmentUsesMikaLoaderContractAndRejectsHostOverrides() {
        val environment = MikaSandboxLauncher.buildEnvironment(
            File("/app/lib/libproot_loader.so"),
            File("/app/private/tmp"),
            mapOf("PORT" to "18950", "CONTENT_STUDIO_BRIDGE_TOKEN" to "opaque-token"),
            timezone = "Asia/Jakarta",
        )
        assertEquals("/app/lib/libproot_loader.so", environment["PROOT_LOADER"])
        assertEquals("/app/private/tmp", environment["PROOT_TMP_DIR"])
        assertEquals("/root", environment["HOME"])
        assertEquals("Asia/Jakarta", environment["TZ"])
        assertEquals("18950", environment["PORT"])
        assertFalse(environment.containsKey("LD_LIBRARY_PATH"))

        listOf(
            mapOf("PROOT_LOADER" to "/tmp/evil"),
            mapOf("LD_PRELOAD" to "/tmp/evil.so"),
            mapOf("BAD-NAME" to "value"),
            mapOf("BAD_VALUE" to "first\nsecond"),
        ).forEach { invalid ->
            try {
                MikaSandboxLauncher.buildEnvironment(
                    File("/app/lib/libproot_loader.so"),
                    File("/app/private/tmp"),
                    invalid,
                )
                throw AssertionError("Invalid environment must be rejected")
            } catch (_: IllegalArgumentException) {
                // expected
            }
        }
    }

    @Test
    fun guestBindPathRejectsTraversalAndHostDeviceOverrides() {
        assertTrue(MikaSandboxLauncher.isSafeGuestBindPath("/root"))
        assertFalse(MikaSandboxLauncher.isSafeGuestBindPath("/etc/resolv.conf"))
        assertTrue(MikaSandboxLauncher.isSafeGuestBindPath("/workspace/assets"))
        listOf("/", "/root/../etc", "/dev", "/dev/null", "/proc", "/sys", "/root//tmp", "/root:bad").forEach {
            assertFalse("Should reject $it", MikaSandboxLauncher.isSafeGuestBindPath(it))
        }
    }

    @Test
    fun resolverFiltersInvalidAddressesAndCapsServers() {
        val content = MikaSandboxLauncher.buildResolvConf(
            listOf(
                InetAddress.getByName("1.1.1.1"),
                InetAddress.getByName("224.0.0.1"),
                InetAddress.getByName("169.254.1.1"),
                InetAddress.getByName("8.8.8.8"),
                InetAddress.getByName("9.9.9.9"),
                InetAddress.getByName("8.8.4.4"),
            )
        )
        val nameservers = content.lineSequence().filter { it.startsWith("nameserver ") }.toList()
        assertEquals(3, nameservers.size)
        assertTrue(nameservers.contains("nameserver 1.1.1.1"))
        assertFalse(nameservers.any { it.contains("224.0.0.1") || it.contains("169.254.1.1") })
    }
}
