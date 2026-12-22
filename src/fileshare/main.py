import hmac
import logging
import os
import posixpath
import socket
import sys
import threading
import paramiko

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("sftp_server")


class ReadOnlySFTPHandle(paramiko.SFTPHandle):
    """
    A read-only SFTP handle that allows reading files but denies any write operations.
    """
    def __init__(self, path: str, flags: int = 0):
        super().__init__(flags)
        self.path = path
        self.readfile = open(path, "rb")
        self._lock = threading.Lock()

    def read(self, offset: int, length: int) -> bytes:
        with self._lock:
            self.readfile.seek(offset)
            return self.readfile.read(length)

    def stat(self):
        try:
            return paramiko.SFTPAttributes.from_stat(os.fstat(self.readfile.fileno()))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)

    def close(self):
        with self._lock:
            if not self.readfile.closed:
                self.readfile.close()
        return paramiko.SFTP_OK


class ReadOnlySFTPServer(paramiko.SFTPServerInterface):
    """
    A read-only SFTP server interface that restricts clients to read-only access within a specified root directory.
    """
    def __init__(self, server, root_dir: str):
        super().__init__(server)
        self.root_dir = os.path.realpath(root_dir)

    def _resolve_path(self, sftp_path: str) -> str | None:
        # Normalize POSIX SFTP path and prevent directory traversal or symlink escapes
        clean = posixpath.normpath("/" + sftp_path.lstrip("/")).lstrip("/")
        target = os.path.realpath(os.path.join(self.root_dir, clean))
        if os.path.commonpath([self.root_dir, target]) != self.root_dir:
            return None
        return target

    def list_folder(self, path: str):
        real_path = self._resolve_path(path)
        if real_path is None:
            return paramiko.SFTP_PERMISSION_DENIED
        if not os.path.isdir(real_path):
            return paramiko.SFTP_NO_SUCH_FILE

        entries = []
        try:
            for name in os.listdir(real_path):
                full_path = os.path.join(real_path, name)
                real_entry = os.path.realpath(full_path)
                # Skip symlinks that point outside root_dir
                if os.path.commonpath([self.root_dir, real_entry]) != self.root_dir:
                    continue
                attr = paramiko.SFTPAttributes.from_stat(os.stat(real_entry))
                attr.filename = name
                entries.append(attr)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)

        return entries

    def stat(self, path: str):
        real_path = self._resolve_path(path)
        if real_path is None:
            return paramiko.SFTP_PERMISSION_DENIED
        try:
            return paramiko.SFTPAttributes.from_stat(os.stat(real_path))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)

    def lstat(self, path: str):
        return self.stat(path)

    def open(self, path: str, flags: int, attr):
        # Enforce read-only access
        write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC
        if flags & write_flags:
            return paramiko.SFTP_PERMISSION_DENIED

        real_path = self._resolve_path(path)
        if real_path is None:
            return paramiko.SFTP_PERMISSION_DENIED
        if not os.path.isfile(real_path):
            return paramiko.SFTP_NO_SUCH_FILE

        try:
            return ReadOnlySFTPHandle(real_path, flags)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)


class EnvAuthSSHServer(paramiko.ServerInterface):
    def __init__(self, expected_user: str, expected_password: str):
        self.expected_user = expected_user
        self.expected_password = expected_password

    def get_allowed_auths(self, username: str) -> str:
        return "password"

    def check_auth_password(self, username: str, password: str) -> int:
        user_ok = hmac.compare_digest(username, self.expected_user)
        pass_ok = hmac.compare_digest(password, self.expected_password)
        if user_ok and pass_ok:
            logger.info("Authenticated user '%s'", username)
            return paramiko.AUTH_SUCCESSFUL
        logger.warning("Failed login attempt for user '%s'", username)
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind: str, chanid: int) -> int:
        if kind == "session":
            return paramiko.OPEN_SUCCEEDED
        return paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED


def load_or_create_host_key(key_path: str) -> paramiko.RSAKey:
    if os.path.exists(key_path):
        return paramiko.RSAKey(filename=key_path)
    key = paramiko.RSAKey.generate(2048)
    key.write_private_key_file(key_path)
    logger.info("Generated new SSH host key at %s", key_path)
    return key


def scan_folder(root_dir: str) -> list[str]:
    files = []
    for dirpath, _, filenames in os.walk(root_dir):
        for name in filenames:
            rel = os.path.relpath(os.path.join(dirpath, name), root_dir)
            files.append(rel)
    return files


def handle_client(
    conn: socket.socket,
    addr: tuple[str, int],
    host_key: paramiko.PKey,
    username: str,
    password: str,
    share_dir: str,
):
    logger.info("Incoming connection from %s:%d", addr[0], addr[1])
    transport = paramiko.Transport(conn)
    transport.add_server_key(host_key)
    transport.set_subsystem_handler(
        "sftp", paramiko.SFTPServer, ReadOnlySFTPServer, share_dir
    )

    server = EnvAuthSSHServer(username, password)
    try:
        transport.start_server(server=server)
        channel = transport.accept(timeout=30)
        if channel is None:
            logger.info("No channel opened by %s:%d", addr[0], addr[1])
            return
        transport.join()
    except Exception as exc:
        logger.error("Connection error from %s:%d: %s", addr[0], addr[1], exc)
    finally:
        transport.close()
        logger.info("Closed connection from %s:%d", addr[0], addr[1])


def main():
    """
    Main entry point for the SFTP server.
    Reads configuration from environment variables and starts the server.

    Environment variables:
    - SFTP_USER: Username for authentication (required)
    - SFTP_PASS: Password for authentication (required)
    - SFTP_DIR: Directory to share (default: ./files)
    - SFTP_HOST: Host to bind the server (default: 0.0.0.0)
    - SFTP_PORT: Port to bind the server (default: 2222)
    - SFTP_HOST_KEY: Path to the SSH host key (default: host_rsa.key)
    """
    username = os.environ.get("SFTP_USER")
    password = os.environ.get("SFTP_PASS")
    shared_files = os.environ.get("SFTP_DIR", "./files")

    host = os.environ.get("SFTP_HOST", "0.0.0.0")
    port = int(os.environ.get("SFTP_PORT", "2222"))
    key_path = os.environ.get("SFTP_HOST_KEY", "host_rsa.key")


    if not username or not password:
        logger.error("SFTP_USER and SFTP_PASS environment variables must be set.")
        sys.exit(1)

    share_dir = os.path.realpath(shared_files)

    os.makedirs(share_dir, exist_ok=True)
    discovered = scan_folder(share_dir)
    logger.info("Scanning '%s': found %d file(s)", share_dir, len(discovered))
    for f in discovered:
        logger.info("  - %s", f)

    host_key = load_or_create_host_key(key_path)

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    sock.listen(100)
    logger.info("SFTP server listening on %s:%d", host, port)

    try:
        while True:
            conn, addr = sock.accept()
            t = threading.Thread(
                target=handle_client,
                args=(conn, addr, host_key, username, password, share_dir),
                daemon=True,
            )
            t.start()
    except KeyboardInterrupt:
        logger.info("Shutting down SFTP server.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()