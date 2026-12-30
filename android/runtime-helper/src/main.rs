use anyhow::{bail, Context, Result};
use flate2::read::GzDecoder;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::env;
use std::fs;
use std::io::Read;
use std::path::{Component, Path, PathBuf};
use tar::{Archive, EntryType};
use tempfile::Builder;

const MAX_ARCHIVE_BYTES: u64 = 512 * 1024 * 1024;
const MAX_UNPACKED_BYTES: u64 = 1_000_000_000;
const MAX_SINGLE_FILE_BYTES: u64 = 512 * 1024 * 1024;
const MAX_ENTRIES: u64 = 200_000;

fn sha256_file(path: &Path) -> Result<String> {
    let metadata = fs::symlink_metadata(path)
        .with_context(|| format!("inspect archive {}", path.display()))?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        bail!("rootfs archive must be a regular, non-symlink file");
    }
    if metadata.len() > MAX_ARCHIVE_BYTES {
        bail!("rootfs archive exceeds {} bytes", MAX_ARCHIVE_BYTES);
    }
    let mut file = fs::File::open(path)
        .with_context(|| format!("open archive {}", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buffer = [0_u8; 128 * 1024];
    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 {
            break;
        }
        hasher.update(&buffer[..count]);
    }
    Ok(format!("{:x}", hasher.finalize()))
}

fn ensure_relative_archive_path(path: &Path) -> Result<()> {
    if path.is_absolute() {
        bail!("archive contains an absolute path: {}", path.display());
    }
    for component in path.components() {
        match component {
            Component::Normal(_) | Component::CurDir => {}
            Component::ParentDir | Component::RootDir | Component::Prefix(_) => {
                bail!("archive path escapes rootfs: {}", path.display());
            }
        }
    }
    Ok(())
}

fn ensure_link_target_inside_root(entry_path: &Path, target: &Path, hard_link: bool) -> Result<()> {
    if hard_link && target.is_absolute() {
        bail!("archive hard link uses an absolute target: {}", target.display());
    }
    let mut depth = if hard_link || target.is_absolute() {
        0_i64
    } else {
        entry_path.parent().unwrap_or_else(|| Path::new(""))
            .components()
            .filter(|component| matches!(component, Component::Normal(_)))
            .count() as i64
    };
    for component in target.components() {
        match component {
            Component::Prefix(_) => bail!("archive link target has a platform prefix"),
            Component::RootDir => {
                if hard_link {
                    bail!("archive hard link target is absolute");
                }
                depth = 0;
            }
            Component::CurDir => {}
            Component::Normal(_) => depth += 1,
            Component::ParentDir => {
                if depth == 0 {
                    bail!("archive link target escapes rootfs: {}", target.display());
                }
                depth -= 1;
            }
        }
    }
    Ok(())
}

fn extract_limited<R: Read>(
    archive: &mut Archive<R>,
    root: &Path,
    max_entries: u64,
    max_bytes: u64,
) -> Result<(u64, u64)> {
    archive.set_preserve_ownerships(false);
    archive.set_preserve_permissions(false);
    let mut seen = HashSet::<PathBuf>::new();
    let mut entries_seen = 0_u64;
    let mut bytes_seen = 0_u64;

    for item in archive.entries().context("read rootfs tar entries")? {
        let mut entry = item.context("read rootfs tar entry")?;
        entries_seen = entries_seen.saturating_add(1);
        if entries_seen > max_entries {
            bail!("rootfs archive exceeds the {} entry limit", max_entries);
        }

        let path = entry.path().context("read rootfs entry path")?.into_owned();
        ensure_relative_archive_path(&path)?;
        if !seen.insert(path.clone()) {
            bail!("rootfs archive contains duplicate path: {}", path.display());
        }

        let kind: EntryType = entry.header().entry_type();
        let size = entry.header().size().context("read rootfs entry size")?;
        if size > MAX_SINGLE_FILE_BYTES {
            bail!("rootfs entry exceeds the per-file size limit: {}", path.display());
        }
        bytes_seen = bytes_seen.saturating_add(size);
        if bytes_seen > max_bytes {
            bail!("rootfs archive expands beyond the {} byte limit", max_bytes);
        }

        if kind.is_symlink() || kind.is_hard_link() {
            if let Some(target) = entry.link_name().context("read rootfs link target")? {
                ensure_link_target_inside_root(&path, target.as_ref(), kind.is_hard_link())?;
            } else {
                bail!("rootfs link has no target: {}", path.display());
            }
        }

        // Android supplies minimal /dev nodes through PRoot binds; never create
        // archive-provided device nodes, FIFOs, sockets, or unknown entry types.
        if !(kind.is_file() || kind.is_dir() || kind.is_symlink() || kind.is_hard_link()) {
            continue;
        }
        let unpacked = entry.unpack_in(root)
            .with_context(|| format!("extract rootfs entry {}", path.display()))?;
        if !unpacked {
            bail!("tar library rejected an unsafe rootfs path: {}", path.display());
        }
    }
    Ok((entries_seen, bytes_seen))
}

fn validate_guest_root(root: &Path) -> Result<()> {
    let metadata = fs::symlink_metadata(root)?;
    if metadata.file_type().is_symlink() || !metadata.is_dir() {
        bail!("rootfs root must be a real directory");
    }
    let canonical_root = root.canonicalize()?;
    for required in ["bin/sh", "etc/os-release", "usr", "var/lib/dpkg/status"] {
        let path = root.join(required);
        if !path.exists() {
            bail!("rootfs is incomplete: missing {}", required);
        }
        let canonical = path.canonicalize()
            .with_context(|| format!("resolve required rootfs path {}", required))?;
        if !canonical.starts_with(&canonical_root) {
            bail!("rootfs path escapes staging directory: {}", required);
        }
    }
    if !root.join("usr").is_dir() {
        bail!("rootfs is incomplete: usr is not a directory");
    }
    let release = fs::read_to_string(root.join("etc/os-release"))?;
    if !release.lines().any(|line| line.trim() == "ID=debian") {
        bail!("rootfs identity is not Debian");
    }
    let documentation = root.join("usr/share/doc");
    let has_copyright_notice = if documentation.is_dir() {
        fs::read_dir(&documentation)?.filter_map(std::result::Result::ok).any(|entry| {
            entry.path().join("copyright").is_file()
        })
    } else {
        false
    };
    if !has_copyright_notice {
        bail!("rootfs is missing Debian package copyright/licence notices");
    }
    Ok(())
}

fn canonical_destination(destination: &Path) -> Result<PathBuf> {
    let name = destination.file_name().context("destination must have a file name")?;
    let parent = destination.parent()
        .filter(|parent| !parent.as_os_str().is_empty())
        .unwrap_or_else(|| Path::new("."));
    fs::create_dir_all(parent)?;
    let canonical_parent = parent.canonicalize()
        .context("resolve destination parent directory")?;
    Ok(canonical_parent.join(name))
}

fn existing_real_directory(path: &Path, label: &str) -> Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(metadata) => {
            if metadata.file_type().is_symlink() || !metadata.is_dir() {
                bail!("{} must be a real directory, not a file or symlink", label);
            }
            Ok(true)
        }
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(false),
        Err(error) => Err(error).with_context(|| format!("inspect {}", label)),
    }
}

fn backup_path(destination: &Path) -> Result<PathBuf> {
    let parent = destination.parent().context("destination must have a parent directory")?;
    let name = destination.file_name().context("destination must have a file name")?;
    Ok(parent.join(format!(".{}.previous", name.to_string_lossy())))
}

fn failed_path(destination: &Path) -> Result<PathBuf> {
    let parent = destination.parent().context("destination must have a parent directory")?;
    let name = destination.file_name().context("destination must have a file name")?;
    Ok(parent.join(format!(".{}.failed", name.to_string_lossy())))
}

fn sync_parent(path: &Path) {
    if let Some(parent) = path.parent() {
        if let Ok(directory) = fs::File::open(parent) {
            let _ = directory.sync_all();
        }
    }
}

fn rollback(destination: &Path) -> Result<()> {
    let destination = canonical_destination(destination)?;
    let has_active = existing_real_directory(&destination, "active runtime")?;
    let backup = backup_path(&destination)?;
    if !existing_real_directory(&backup, "previous runtime backup")? {
        bail!("no retained runtime backup found at {}", backup.display());
    }
    validate_guest_root(&backup)?;

    // A process/device crash can occur after the old runtime is renamed to
    // .previous but before the staged rootfs is renamed into place. Recover
    // that exact state by restoring the backup directly into the empty slot.
    if !has_active {
        fs::rename(&backup, &destination)
            .context("restore previous runtime after interrupted activation")?;
        sync_parent(&destination);
        return Ok(());
    }

    let failed = failed_path(&destination)?;
    if fs::symlink_metadata(&failed).is_ok() {
        bail!("failed-runtime path already exists; refusing to overwrite it");
    }

    fs::rename(&destination, &failed).context("move failed active runtime aside")?;
    if let Err(error) = fs::rename(&backup, &destination) {
        if let Err(restore_error) = fs::rename(&failed, &destination) {
            bail!("restore previous runtime failed ({error}); restoring active runtime also failed ({restore_error})");
        }
        return Err(error).context("restore previous runtime; failed active runtime moved back");
    }
    sync_parent(&destination);
    if let Err(error) = fs::remove_dir_all(&failed) {
        eprintln!("warning: restored previous runtime but could not remove failed runtime {}: {}", failed.display(), error);
    }
    Ok(())
}

fn finalize(destination: &Path) -> Result<()> {
    let destination = canonical_destination(destination)?;
    if !existing_real_directory(&destination, "active runtime")? {
        bail!("active runtime does not exist at {}", destination.display());
    }
    validate_guest_root(&destination)?;
    let backup = backup_path(&destination)?;
    if existing_real_directory(&backup, "previous runtime backup")? {
        fs::remove_dir_all(&backup).context("remove previous runtime after health check")?;
    } else if fs::symlink_metadata(&backup).is_ok() {
        bail!("previous runtime backup is not a real directory");
    }
    let failed = failed_path(&destination)?;
    if existing_real_directory(&failed, "failed runtime")? {
        fs::remove_dir_all(&failed).context("remove failed runtime after health check")?;
    } else if fs::symlink_metadata(&failed).is_ok() {
        bail!("failed runtime path is not a real directory");
    }
    sync_parent(&destination);
    Ok(())
}

fn install(archive_path: &Path, expected_sha: &str, destination: &Path) -> Result<PathBuf> {
    if expected_sha.len() != 64 || !expected_sha.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        bail!("expected SHA-256 must be exactly 64 hexadecimal characters");
    }
    let actual_sha = sha256_file(archive_path)?;
    if !actual_sha.eq_ignore_ascii_case(expected_sha) {
        bail!("rootfs SHA-256 mismatch: expected {}, got {}", expected_sha, actual_sha);
    }

    let destination = canonical_destination(destination)?;
    existing_real_directory(&destination, "destination runtime")?;
    let backup = backup_path(&destination)?;
    if fs::symlink_metadata(&backup).is_ok() {
        bail!("stale runtime backup exists; refusing to overwrite it");
    }
    let failed = failed_path(&destination)?;
    if fs::symlink_metadata(&failed).is_ok() {
        bail!("failed-runtime path exists; finalize or inspect it before installing");
    }

    let parent = destination.parent().context("destination must have a parent directory")?;
    let staging = Builder::new().prefix(".cs-rootfs-stage-").tempdir_in(parent)?;
    let root = staging.path().join("rootfs");
    fs::create_dir(&root)?;

    let input = fs::File::open(archive_path)?;
    let decoder = GzDecoder::new(input);
    let mut archive = Archive::new(decoder);
    let (entries, bytes) = extract_limited(&mut archive, &root, MAX_ENTRIES, MAX_UNPACKED_BYTES)?;
    validate_guest_root(&root)?;

    let had_previous = existing_real_directory(&destination, "destination runtime")?;
    if had_previous {
        fs::rename(&destination, &backup).context("stage previous runtime for rollback")?;
    }
    if let Err(error) = fs::rename(&root, &destination) {
        if had_previous {
            if let Err(restore_error) = fs::rename(&backup, &destination) {
                bail!("activate new Debian rootfs failed ({error}); restoring previous runtime also failed ({restore_error})");
            }
        }
        return Err(error).context("activate verified Debian rootfs; previous runtime restored when possible");
    }
    sync_parent(&destination);
    eprintln!("rootfs extracted: {} entries, {} bytes", entries, bytes);
    if had_previous {
        eprintln!("previous runtime retained at {}", backup.display());
    }
    staging.close().ok();
    Ok(destination)
}

fn run() -> Result<()> {
    let args: Vec<String> = env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("install") if args.len() == 5 => {
            let destination = install(Path::new(&args[2]), &args[3], Path::new(&args[4]))?;
            println!("ROOTFS_INSTALL_OK {}", destination.display());
            Ok(())
        }
        Some("rollback") if args.len() == 3 => {
            let destination = Path::new(&args[2]);
            rollback(destination)?;
            println!("ROOTFS_ROLLBACK_OK {}", destination.display());
            Ok(())
        }
        Some("finalize") if args.len() == 3 => {
            let destination = Path::new(&args[2]);
            finalize(destination)?;
            println!("ROOTFS_FINALIZE_OK {}", destination.display());
            Ok(())
        }
        Some("validate") if args.len() == 3 => {
            let destination = Path::new(&args[2]);
            validate_guest_root(destination)?;
            println!("ROOTFS_VALIDATE_OK {}", destination.display());
            Ok(())
        }
        _ => bail!("usage: cs-runtime install <rootfs.tar.gz> <expected-sha256> <destination> | rollback <destination> | finalize <destination> | validate <destination>"),
    }
}

fn main() {
    if let Err(error) = run() {
        eprintln!("ROOTFS_OPERATION_FAILED: {:#}", error);
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use flate2::write::GzEncoder;
    use flate2::Compression;
    use tar::{Builder as TarBuilder, Header};

    fn make_root(root: &Path, marker: &str) {
        fs::create_dir_all(root.join("bin")).unwrap();
        fs::create_dir_all(root.join("etc")).unwrap();
        fs::create_dir_all(root.join("usr/share/doc/cs-runtime")).unwrap();
        fs::create_dir_all(root.join("var/lib/dpkg")).unwrap();
        fs::write(root.join("usr/share/doc/cs-runtime/copyright"), b"MIT").unwrap();
        fs::write(root.join("bin/sh"), b"shell").unwrap();
        fs::write(root.join("etc/os-release"), "ID=debian\n").unwrap();
        fs::write(root.join("var/lib/dpkg/status"), b"").unwrap();
        fs::write(root.join("marker"), marker.as_bytes()).unwrap();
    }

    fn make_archive(root: &Path, archive_path: &Path) {
        let encoder = GzEncoder::new(fs::File::create(archive_path).unwrap(), Compression::default());
        let mut builder = TarBuilder::new(encoder);
        builder.append_dir_all(".", root).unwrap();
        let encoder = builder.into_inner().unwrap();
        encoder.finish().unwrap();
    }

    #[test]
    fn rollback_restores_previous_runtime_after_new_runtime_activated() {
        let temp = tempfile::tempdir().unwrap();
        let destination = temp.path().join("debian");
        let backup = backup_path(&destination).unwrap();
        make_root(&destination, "current-failed");
        make_root(&backup, "previous-good");
        rollback(&destination).unwrap();
        assert_eq!(fs::read(destination.join("marker")).unwrap(), b"previous-good");
        assert!(!backup.exists());
        assert!(!failed_path(&destination).unwrap().exists());
    }

    #[test]
    fn rollback_recovers_when_activation_was_interrupted_before_new_rootfs_rename() {
        let temp = tempfile::tempdir().unwrap();
        let destination = temp.path().join("debian");
        let backup = backup_path(&destination).unwrap();
        make_root(&backup, "previous-good");

        rollback(&destination).unwrap();

        assert_eq!(fs::read(destination.join("marker")).unwrap(), b"previous-good");
        assert!(!backup.exists());
    }

    #[test]
    fn rollback_refuses_symlink_backup() {
        let temp = tempfile::tempdir().unwrap();
        let destination = temp.path().join("debian");
        let backup = backup_path(&destination).unwrap();
        let target = temp.path().join("outside");
        make_root(&destination, "current");
        make_root(&target, "outside");
        #[cfg(unix)]
        std::os::unix::fs::symlink(&target, &backup).unwrap();
        #[cfg(unix)]
        assert!(rollback(&destination).is_err());
    }

    #[test]
    fn finalize_removes_previous_runtime_only_after_validating_active_root() {
        let temp = tempfile::tempdir().unwrap();
        let destination = temp.path().join("debian");
        let backup = backup_path(&destination).unwrap();
        make_root(&destination, "new-good");
        make_root(&backup, "previous");
        finalize(&destination).unwrap();
        assert!(!backup.exists());
        assert_eq!(fs::read(destination.join("marker")).unwrap(), b"new-good");
    }

    #[test]
    fn install_preserves_previous_until_finalize() {
        let temp = tempfile::tempdir().unwrap();
        let source = temp.path().join("source");
        let destination = temp.path().join("debian");
        let archive_path = temp.path().join("rootfs.tar.gz");
        make_root(&source, "new");
        make_root(&destination, "old");
        make_archive(&source, &archive_path);
        let digest = sha256_file(&archive_path).unwrap();
        install(&archive_path, &digest, &destination).unwrap();
        assert_eq!(fs::read(destination.join("marker")).unwrap(), b"new");
        assert_eq!(fs::read(backup_path(&destination).unwrap().join("marker")).unwrap(), b"old");
        finalize(&destination).unwrap();
        assert!(!backup_path(&destination).unwrap().exists());
    }

    #[test]
    fn rejects_tar_path_traversal_before_activation() {
        let temp = tempfile::tempdir().unwrap();
        let archive_path = temp.path().join("malicious.tar.gz");
        let encoder = GzEncoder::new(fs::File::create(&archive_path).unwrap(), Compression::default());
        let mut builder = TarBuilder::new(encoder);
        let mut header = Header::new_gnu();
        header.set_size(3);
        header.set_mode(0o644);
        header.as_mut_bytes()[..13].copy_from_slice(b"../escape.txt");
        header.set_cksum();
        builder.append(&header, &b"bad"[..]).unwrap();
        let encoder = builder.into_inner().unwrap();
        encoder.finish().unwrap();

        let digest = sha256_file(&archive_path).unwrap();
        let destination = temp.path().join("runtime");
        assert!(install(&archive_path, &digest, &destination).is_err());
        assert!(!temp.path().join("escape.txt").exists());
        assert!(!destination.exists());
    }

    #[test]
    fn rejects_entry_count_and_unpacked_byte_limits() {
        let temp = tempfile::tempdir().unwrap();
        let source = temp.path().join("source");
        fs::create_dir_all(&source).unwrap();
        fs::write(source.join("one"), b"123").unwrap();
        fs::write(source.join("two"), b"456").unwrap();
        let archive_path = temp.path().join("limits.tar.gz");
        make_archive(&source, &archive_path);

        let decoder = GzDecoder::new(fs::File::open(&archive_path).unwrap());
        let mut archive = Archive::new(decoder);
        let output = temp.path().join("out");
        fs::create_dir(&output).unwrap();
        assert!(extract_limited(&mut archive, &output, 1, MAX_UNPACKED_BYTES).is_err());

        let decoder = GzDecoder::new(fs::File::open(&archive_path).unwrap());
        let mut archive = Archive::new(decoder);
        let output2 = temp.path().join("out2");
        fs::create_dir(&output2).unwrap();
        assert!(extract_limited(&mut archive, &output2, MAX_ENTRIES, 4).is_err());
    }

    #[test]
    fn rejects_invalid_digest_shape() {
        assert!(install(Path::new("missing"), "bad", Path::new("/tmp/cs-rootfs-test")).is_err());
    }

    #[test]
    fn install_preserves_required_executable_mode_bits() {
        let temp = tempfile::tempdir().unwrap();
        let source = temp.path().join("source");
        let destination = temp.path().join("debian");
        let archive_path = temp.path().join("rootfs.tar.gz");
        make_root(&source, "executable-check");

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let shell = source.join("bin/sh");
            let mut permissions = fs::metadata(&shell).unwrap().permissions();
            permissions.set_mode(0o755);
            fs::set_permissions(&shell, permissions).unwrap();
        }

        make_archive(&source, &archive_path);
        let digest = sha256_file(&archive_path).unwrap();
        install(&archive_path, &digest, &destination).unwrap();

        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = fs::metadata(destination.join("bin/sh")).unwrap().permissions().mode();
            assert_ne!(mode & 0o111, 0, "rootfs executable mode bits were lost");
        }
    }

    #[test]
    fn validates_debian_rootfs_markers() {
        let temp = tempfile::tempdir().unwrap();
        make_root(temp.path(), "valid");
        assert!(validate_guest_root(temp.path()).is_ok());
    }

    #[test]
    fn rejects_rootfs_without_package_copyright_notices() {
        let temp = tempfile::tempdir().unwrap();
        let root = temp.path();
        fs::create_dir_all(root.join("bin")).unwrap();
        fs::create_dir_all(root.join("etc")).unwrap();
        fs::create_dir_all(root.join("usr")).unwrap();
        fs::create_dir_all(root.join("var/lib/dpkg")).unwrap();
        fs::write(root.join("bin/sh"), b"shell").unwrap();
        fs::write(root.join("etc/os-release"), "ID=debian\\n").unwrap();
        fs::write(root.join("var/lib/dpkg/status"), b"").unwrap();
        assert!(validate_guest_root(root).is_err());
    }

    #[test]
    fn rejects_non_debian_rootfs() {
        let temp = tempfile::tempdir().unwrap();
        make_root(temp.path(), "invalid");
        fs::write(temp.path().join("etc/os-release"), "ID=alpine\n").unwrap();
        assert!(validate_guest_root(temp.path()).is_err());
    }
}
