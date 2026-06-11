import os
import subprocess
from pathlib import Path

SYSTEMD_SERVICE_NAME = "file-index.service"
SYSTEMD_USER_DIR = Path.home() / ".config" / "systemd" / "user"

SERVICE_TEMPLATE = """\
[Unit]
Description=File Indexing System — rich metadata indexer & daemon
After=network.target

[Service]
Type=simple
ExecStart={python} -m file_ind_sys.daemon --paths {paths}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
"""

FUSE_MOUNT_SERVICE_TEMPLATE = """\
[Unit]
Description=File Indexing System — FUSE mount
After=network.target file-index.service
BindsTo=file-index.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart={python} -m file_ind_sys.fuse_fs --mount {mount_point}
ExecStop=fusermount -u {mount_point}
StandardOutput=journal

[Install]
WantedBy=default.target
"""


def ensure_service_dir():
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)


def install_systemd_service(index_paths: list[str] | None = None):
    ensure_service_dir()
    paths = index_paths or [os.path.expanduser("~")]
    paths_str = " ".join(paths)

    python = subprocess.check_output(["which", "python3"], text=True).strip()
    service_content = SERVICE_TEMPLATE.format(python=python, paths=paths_str)

    svc_path = SYSTEMD_USER_DIR / SYSTEMD_SERVICE_NAME
    svc_path.write_text(service_content)
    print(f"[SERVICE] Created: {svc_path}")

    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    print("[SERVICE] Daemon reloaded")
    print(f"\n  Start: systemctl --user start {SYSTEMD_SERVICE_NAME}")
    print(f"  Enable: systemctl --user enable {SYSTEMD_SERVICE_NAME}")
    print(f"  Status: systemctl --user status {SYSTEMD_SERVICE_NAME}")
    print(f"  Logs: journalctl --user -u {SYSTEMD_SERVICE_NAME} -f")


def uninstall_systemd_service():
    svc_path = SYSTEMD_USER_DIR / SYSTEMD_SERVICE_NAME
    if svc_path.exists():
        subprocess.run(["systemctl", "--user", "stop", SYSTEMD_SERVICE_NAME], check=False)
        subprocess.run(["systemctl", "--user", "disable", SYSTEMD_SERVICE_NAME], check=False)
        svc_path.unlink()
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        print(f"[SERVICE] Removed: {svc_path}")
    else:
        print("[SERVICE] No service file found")


def install_fuse_mount_service(mount_point: str | None = None):
    ensure_service_dir()
    mount = mount_point or os.path.expanduser("~/file-index")

    python = subprocess.check_output(["which", "python3"], text=True).strip()
    mount_content = FUSE_MOUNT_SERVICE_TEMPLATE.format(python=python, mount_point=mount)

    svc_path = SYSTEMD_USER_DIR / "file-index-mount.service"
    svc_path.write_text(mount_content)
    print(f"[SERVICE] Created: {svc_path}")

    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)


def install_all(paths: list[str] | None = None, mount_point: str | None = None):
    install_systemd_service(paths)
    install_fuse_mount_service(mount_point)
    print("\n[SERVICE] Run the following to start:")
    print(f"  systemctl --user start {SYSTEMD_SERVICE_NAME}")
    print(f"  systemctl --user start file-index-mount.service")


def remove_all():
    uninstall_systemd_service()
    mount_svc = SYSTEMD_USER_DIR / "file-index-mount.service"
    if mount_svc.exists():
        subprocess.run(["systemctl", "--user", "stop", "file-index-mount.service"], check=False)
        subprocess.run(["systemctl", "--user", "disable", "file-index-mount.service"], check=False)
        mount_svc.unlink()
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        print(f"[SERVICE] Removed: {mount_svc}")
