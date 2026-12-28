"""Local time, local filesystem paths and owner-only storage for the collector."""
from functools import lru_cache
import ntpath
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import stat
import sys

WINDOWS = sys.platform == "win32"


@lru_cache(maxsize=1)
def _windows_zone():
    # The Windows CRT can apply today's DST rule to older dates. Use the
    # system's IANA zone and tzdata to look up the offset at each instant.
    from tzlocal import get_localzone
    try:
        return get_localzone()
    except (KeyError, OSError, ValueError):
        # A custom Windows zone may have no IANA mapping. Keep the native
        # system clock available instead of stopping both collectors.
        return None


def local_time(instant):
    return instant.astimezone(_windows_zone()) if WINDOWS else instant.astimezone()


def windows_log_name(raw):
    """Normalize a local extended drive path without touching a network share."""
    name = str(raw).replace("/", "\\")
    if name.startswith("\\\\?\\"):
        name = name[4:]
        if len(name) < 3 or name[1:3] != ":\\":
            return None
    if name.startswith("\\") or "\0" in name:
        return None
    path = PureWindowsPath(name)
    if path.drive and not (path.is_absolute() and path.drive[0].isalpha()):
        return None
    parts = path.parts[1:] if path.drive else path.parts
    if any(":" in p or p.endswith((" ", ".")) or
           (ntpath.isreserved(p) if hasattr(ntpath, "isreserved") else PureWindowsPath(p).is_reserved())
           for p in parts):
        return None
    return name


def disk_path(path, *, always=False):
    """Use Win32 extended paths for deep trees even without the registry opt-in."""
    if WINDOWS and path.is_absolute() and not path.drive.startswith("\\"):
        if always or len(str(path)) >= 230:
            return Path("\\\\?\\" + str(path))
    return path


def codex_root(root=None):
    raw = root or os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    # Normalize the extended prefix before comparing with paths in SQLite.
    if WINDOWS:
        raw = windows_log_name(raw)
        if not raw:
            raise ValueError("A local Codex directory is required")
    return disk_path(Path(raw).expanduser().absolute()).resolve()


def is_link(path):
    """On Windows a junction may report is_symlink() == False."""
    if not WINDOWS:
        return path.is_symlink()
    try:
        return bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except FileNotFoundError:
        return False


def file_id(info):
    # On recent Python versions st_ctime no longer denotes creation time.
    if WINDOWS:
        return (info.st_dev, info.st_ino, getattr(info, "st_birthtime_ns", info.st_ctime_ns))
    return info.st_ino


def database(path, *, readonly=True):
    path = disk_path(path.absolute())
    if is_link(path) or not path.is_file():
        raise OSError("Local database unavailable")
    # as_uri escapes UTF-8, spaces, '?' and '#' while preserving drive letters.
    # SQLite understands Windows drive URIs, not Win32 device namespace URIs.
    if WINDOWS:
        native = windows_log_name(path)
        if not native:
            raise OSError("Expected a local database path")
        path = Path(native)
    uri = path.as_uri() + ("?mode=ro" if readonly else "?mode=rw")
    if WINDOWS and len(str(path)) >= 240:
        uri += "&vfs=win32-longpath"
    if readonly:
        return sqlite3.connect(uri, uri=True, timeout=1)
    return sqlite3.connect(uri, uri=True, timeout=.35, isolation_level=None)


@lru_cache(maxsize=1)
def _user_sid():
    import win32api
    import win32con
    import win32security as security
    token = security.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    try:
        sid = security.GetTokenInformation(token, security.TokenUser)[0]
        return security.ConvertSidToStringSid(sid)
    finally:
        token.Close()


def _windows_private(path, create):
    """Create with a protected DACL, never change permissions on existing data."""
    import pywintypes
    import win32file
    import win32security as security
    try:
        sid = _user_sid()
        if create:
            attrs = pywintypes.SECURITY_ATTRIBUTES()
            attrs.SECURITY_DESCRIPTOR = security.ConvertStringSecurityDescriptorToSecurityDescriptor(
                f"O:{sid}D:P(A;OICI;FA;;;{sid})", 1)
            try:
                win32file.CreateDirectory(str(path), attrs)
            except pywintypes.error as exc:
                if exc.winerror != 183:  # ERROR_ALREADY_EXISTS
                    raise
        if is_link(path):
            raise PermissionError("Redirected cache path")
        flags = security.DACL_SECURITY_INFORMATION | security.OWNER_SECURITY_INFORMATION
        desc = security.GetNamedSecurityInfo(str(path), security.SE_FILE_OBJECT, flags)
        acl = desc.GetSecurityDescriptorDacl()
        # Elevated Windows processes can create child files owned by the
        # local Administrators group. The ACL must still grant only this SID.
        owner = security.ConvertSidToStringSid(desc.GetSecurityDescriptorOwner())
        if (acl is None or acl.GetAceCount() != 1 or owner not in (sid, "S-1-5-32-544")):
            raise PermissionError("Private Windows ACL required")
        entry = acl.GetAce(0)
        inherit = 0x03  # OBJECT_INHERIT_ACE and CONTAINER_INHERIT_ACE
        if (entry[0][0] != security.ACCESS_ALLOWED_ACE_TYPE or
                (create and entry[0][1] & inherit != inherit) or
                security.ConvertSidToStringSid(entry[-1]) != sid):
            raise PermissionError("Private Windows ACL required")
    except pywintypes.error as exc:
        raise PermissionError("Could not verify private Windows storage") from exc


def ensure_private_directory(path):
    path = Path(path)
    if WINDOWS:
        path.parent.mkdir(parents=True, exist_ok=True)
        _windows_private(path, create=True)
        if not path.is_dir():
            raise PermissionError("Private directory required")
        return
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Private directory required")


def check_private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PermissionError("Private file required")
    if WINDOWS:
        _windows_private(path, create=False)
    elif info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise PermissionError("Private file required")
