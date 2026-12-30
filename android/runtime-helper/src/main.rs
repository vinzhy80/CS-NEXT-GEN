use anyhow::{bail, Context, Result};
use flate2::read::GzDecoder;
use sha2::{Digest, Sha256};
use std::env;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use tar::Archive;
use tempfile::Builder;

fn sha256_file(path: &Path) -> Result<String> {
    let mut file = fs::File::open(path).with_context(|| format!("open archive {}", path.display()))?;
    let mut hasher = Sha256::new();
    let mut buffer = [0_u8; 128 * 1024];
    loop {
        let count = file.read(&mut buffer)?;
        if count == 0 { break; }
        hasher.update(&buffer[..count]);
    }
    Ok(format!("{:x}", hasher.finalize()))
}

fn validate_guest_root(root: &Path) -> Result<()> {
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
    let release = fs::read_to_string(root.join("etc/os-release"))?;
    if !release.contains("ID=debian") {
        bail!("rootfs identity is not Debian");
    }
    Ok(())
}

fn backup_path(destination: &Path) -> Result<PathBuf> {
    let parent = destination.parent().context("destination must have a parent directory")?;
    let name = destination.file_name().context("destination must have a file name")?;
    Ok(parent.join(format!(".{}.previous", name.to_string_lossy())))
}

fn rollback(destination: &Path) -> Result<()> {
    let backup = backup_path(destination)?;
    if destination.exists() {
        bail!("destination already exists; refusing to replace an active runtime during rollback");
    }
    if !backup.is_dir() {
        bail!("no retained runtime backup found at {}", backup.display());
    }
    fs::rename(&backup, destination).context("restore previous runtime")?;
    Ok(())
}

fn install(archive_path: &Path, expected_sha: &str, destination: &Path) -> Result<PathBuf> {
    if expected_sha.len() != 64 || !expected_sha.bytes().all(|b| b.is_ascii_hexdigit()) {
        bail!("expected SHA-256 must be exactly 64 hexadecimal characters");
    }
    let actual_sha = sha256_file(archive_path)?;
    if !actual_sha.eq_ignore_ascii_case(expected_sha) {
        bail!("rootfs SHA-256 mismatch: expected {}, got {}", expected_sha, actual_sha);
    }

    let parent = destination.parent().context("destination must have a parent directory")?;
    fs::create_dir_all(parent)?;
    if destination.exists() && !destination.is_dir() {
        bail!("destination exists and is not a directory");
    }

    let staging = Builder::new().prefix(".cs-rootfs-stage-").tempdir_in(parent)?;
    let root = staging.path().join("rootfs");
    fs::create_dir(&root)?;

    let input = fs::File::open(archive_path)?;
    let decoder = GzDecoder::new(input);
    let mut tar = Archive::new(decoder);
    tar.set_preserve_ownerships(false);
    tar.set_preserve_permissions(false);
    tar.unpack(&root).context("safe tar extraction failed")?;
    validate_guest_root(&root)?;

    let backup = backup_path(destination)?;
    if backup.exists() {
        bail!("stale runtime backup exists; refusing to overwrite it");
    }
    let had_previous = destination.exists();
    if had_previous {
        fs::rename(destination, &backup).context("stage previous runtime for rollback")?;
    }
    if let Err(error) = fs::rename(&root, destination) {
        if had_previous {
            let _ = fs::rename(&backup, destination);
        }
        return Err(error).context("activate verified Debian rootfs; previous runtime restored when possible");
    }
    // Keep the previous runtime as a rollback point. The caller owns cleanup
    // only after a later health check and explicit migration acceptance.
    if had_previous {
        eprintln!("Previous runtime retained at {}", backup.display());
    }
    staging.close().ok();
    Ok(destination.to_path_buf())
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
        _ => bail!("usage: cs-runtime install <rootfs.tar.gz> <expected-sha256> <destination> | rollback <destination>"),
    }
}

fn main() {
    if let Err(error) = run() {
        eprintln!("ROOTFS_INSTALL_FAILED: {:#}", error);
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rollback_restores_retained_runtime_without_overwriting_destination() {
        let temp = tempfile::tempdir().unwrap();
        let destination = temp.path().join("debian");
        let backup = backup_path(&destination).unwrap();
        fs::create_dir(&backup).unwrap();
        fs::write(backup.join("marker"), b"previous").unwrap();
        rollback(&destination).unwrap();
        assert_eq!(fs::read(destination.join("marker")).unwrap(), b"previous");
        assert!(rollback(&destination).is_err());
    }

    #[test]
    fn rejects_tar_path_traversal_before_activation() {
        use flate2::write::GzEncoder;
        use flate2::Compression;
        use tar::{Builder, Header};

        let temp = tempfile::tempdir().unwrap();
        let archive_path = temp.path().join("malicious.tar.gz");
        let encoder = GzEncoder::new(fs::File::create(&archive_path).unwrap(), Compression::default());
        let mut builder = Builder::new(encoder);
        let mut header = Header::new_gnu();
        header.set_size(3);
        header.set_mode(0o644);
        header.set_cksum();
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
    fn rejects_invalid_digest_shape() {
        assert!(install(Path::new("missing"), "bad", Path::new("/tmp/cs-rootfs-test")).is_err());
    }

    #[test]
    fn validates_debian_rootfs_markers() {
        let temp = tempfile::tempdir().unwrap();
        fs::create_dir_all(temp.path().join("bin")).unwrap();
        fs::create_dir_all(temp.path().join("etc")).unwrap();
        fs::create_dir_all(temp.path().join("usr")).unwrap();
        fs::create_dir_all(temp.path().join("var/lib/dpkg")).unwrap();
        fs::write(temp.path().join("bin/sh"), b"").unwrap();
        fs::write(temp.path().join("etc/os-release"), "ID=debian\n").unwrap();
        fs::write(temp.path().join("var/lib/dpkg/status"), b"").unwrap();
        assert!(validate_guest_root(temp.path()).is_ok());
    }

    #[test]
    fn rejects_non_debian_rootfs() {
        let temp = tempfile::tempdir().unwrap();
        fs::create_dir_all(temp.path().join("bin")).unwrap();
        fs::create_dir_all(temp.path().join("etc")).unwrap();
        fs::create_dir_all(temp.path().join("usr")).unwrap();
        fs::create_dir_all(temp.path().join("var/lib/dpkg")).unwrap();
        fs::write(temp.path().join("bin/sh"), b"").unwrap();
        fs::write(temp.path().join("etc/os-release"), "ID=alpine\n").unwrap();
        fs::write(temp.path().join("var/lib/dpkg/status"), b"").unwrap();
        assert!(validate_guest_root(temp.path()).is_err());
    }
}
