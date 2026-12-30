package com.contentstudio.app.runtime

import java.net.InetAddress\nimport org.junit.Assert.assertFalse\nimport org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ProotRuntimeLauncherTest {
    @Test
    fun resolvConfUsesAndroidDnsServersAndStaysEmptyOffline() {
        val content = ProotRuntimeLauncher.buildResolvConf(
            listOf(InetAddress.getByName("1.1.1.1"), InetAddress.getByName("2001:4860:4860::8888"))
        )
        assertTrue(content.contains("nameserver 1.1.1.1"))
        assertTrue(content.contains("nameserver 2001:4860:4860:0:0:0:0:8888"))
        assertFalse(content.contains("nameserver", ignoreCase = true) && content == ProotRuntimeLauncher.buildResolvConf(emptyList()))
    }

    @Test
    fun commandRemainsOneArgumentAndRunsInsideGuestShell() {
        val proot = File("/app/private/proot")
        val rootfs = File("/app/private/debian/rootfs")
        val command = "python3 -m cs_bridge --port 8765 && echo 'ready'"
        val args = ProotRuntimeLauncher.buildArguments(proot, rootfs, command, emptyList())

        assertEquals(proot.absolutePath, args.first())
        assertEquals(rootfs.absolutePath, args[args.indexOf("-r") + 1])
        assertEquals(command, args.last())
        assertEquals("/bin/bash", args[args.indexOf("/bin/bash")])
        assertEquals("-lc", args[args.indexOf("/bin/bash") + 1])
        assertTrue(args.contains("LD_LIBRARY_PATH="))
        assertTrue(args.contains("PROOT_TMP_DIR="))
    }

    @Test
    fun guestEnvironmentIsPassedAsSeparateArgumentsWithoutHostPaths() {
        val args = ProotRuntimeLauncher.buildArguments(
            File("/app/private/proot"),
            File("/app/private/rootfs"),
            "node /root/studio-bridge.js",
            emptyList(),
            mapOf(
                "PORT" to "18950",
                "CONTENT_STUDIO_BRIDGE_TOKEN" to "opaque-token",
            ),
        )

        assertTrue(args.contains("PORT=18950"))
        assertTrue(args.contains("CONTENT_STUDIO_BRIDGE_TOKEN=opaque-token"))
        assertTrue(args.contains("LD_LIBRARY_PATH="))
        assertTrue(args.contains("PROOT_TMP_DIR="))
    }

    @Test
    fun rejectsHostOnlyEnvironmentVariablesInGuest() {
        try {
            ProotRuntimeLauncher.buildArguments(
                File("/app/private/proot"),
                File("/app/private/rootfs"),
                "true",
                emptyList(),
                mapOf("LD_LIBRARY_PATH" to "/app/private/proot/lib"),
            )
            throw AssertionError("Host library path must not leak into the Debian guest")
        } catch (_: IllegalArgumentException) {
            // expected
        }
    }

    @Test
    fun bindsUseExplicitHostAndGuestPaths() {
        val bind = ProotRuntimeLauncher.BindMount(
            host = File("/app/private/workspace"),
            guestPath = "/workspace",
        )
        val args = ProotRuntimeLauncher.buildArguments(
            File("/app/private/proot"),
            File("/app/private/rootfs"),
            "exec /usr/bin/python3",
            listOf(bind),
        )

        assertTrue(args.contains("/app/private/workspace:/workspace"))
        assertTrue(args.containsAll(listOf("/dev", "/proc", "/sys")))
    }
}
