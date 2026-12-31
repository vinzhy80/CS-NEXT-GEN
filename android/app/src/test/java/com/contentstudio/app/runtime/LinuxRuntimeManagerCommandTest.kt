package com.contentstudio.app.runtime

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class LinuxRuntimeManagerCommandTest {
    @Test
    fun ytDlpInstallCommandPinsUpstreamVersionAndChecksum() {
        val command = LinuxRuntimeManager.buildYtDlpInstallCommand(
            "/data/user/0/com.contentstudio/files/usr",
        )

        assertTrue(command.contains("https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp"))
        assertTrue(command.contains("64dc23fcd1838b1c085d20b4e60c63add7d8847f93348f58f28dc91ddf9a07cf"))
        assertTrue(command.contains("sha256sum --check --status"))
        assertTrue(command.contains("curl --fail --location --retry 3"))
        assertTrue(command.contains("chmod 0755"))
        assertTrue(command.contains("mv -f"))
        assertTrue(command.contains("trap 'rm -f \"$tmp\"' EXIT"))
    }

    @Test
    fun ytDlpInstallCommandRejectsRelativeAndControlCharacterPrefixes() {
        for (prefix in listOf("relative/usr", "/data/user/0/app/files/usr\nmalicious")) {
            try {
                LinuxRuntimeManager.buildYtDlpInstallCommand(prefix)
                fail("Expected invalid prefix to be rejected: $prefix")
            } catch (_: IllegalArgumentException) {
                // Expected: shell command paths must be absolute and single-line.
            }
        }
    }
}
