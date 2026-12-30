package com.contentstudio.app.runtime

import java.io.File

/**
 * Resolves a workspace-relative file without allowing traversal, sibling-prefix
 * confusion, or symlink redirection. Uses java.io.File APIs for minSdk 24.
 */
internal fun resolveWorkspaceFilePath(
    workspaceRoot: File,
    relativePath: String,
    requireExistingFile: Boolean = true,
): File {
    require(relativePath.isNotBlank()) { "Path file workspace kosong" }
    require(!File(relativePath).isAbsolute) { "Path absolut tidak diizinkan" }

    val segments = relativePath.split(Regex("[/\\\\]"))
    require(segments.isNotEmpty() && segments.all { segment ->
        segment.isNotBlank() && segment != "." && segment != ".." && !segment.contains(':')
    }) { "Path traversal atau format path tidak diizinkan" }

    val root = workspaceRoot.canonicalFile
    val lexical = File(root, segments.joinToString(File.separator)).absoluteFile
    val canonical = lexical.canonicalFile
    val rootPrefix = root.path.trimEnd(File.separatorChar) + File.separator

    require(canonical.path.startsWith(rootPrefix)) {
        "Akses file di luar workspace dilarang"
    }
    require(canonical.path == lexical.path) {
        "Akses melalui symbolic link workspace ditolak"
    }
    if (requireExistingFile) {
        require(canonical.isFile) { "File tidak ditemukan" }
    }
    return canonical
}
