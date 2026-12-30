package com.contentstudio.app.runtime

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class ProotRuntimeLauncherTest {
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

        val bindIndex = args.indexOf("-b", startIndex = args.indexOf("-b") + 1)
        assertTrue(bindIndex >= 0)
        assertEquals("/app/private/workspace:/workspace", args[bindIndex + 1])
        assertTrue(args.containsAll(listOf("/dev", "/proc", "/sys")))
    }
}
