"""Windows native current-user DPAPI token storage; compatible with PowerShell SecureString."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import tempfile

class StorageError(Exception):
    pass

def protect_token(token):
    if os.name != 'nt':
        raise StorageError('Windows DPAPI is required.')
    if not isinstance(token, str) or not token or any(c.isspace() for c in token):
        raise StorageError('Invalid token input.')
    class BLOB(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]
    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    crypt32.CryptProtectData.argtypes = [ctypes.POINTER(BLOB), wintypes.LPCWSTR,
        ctypes.POINTER(BLOB), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(BLOB)]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    # ConvertFrom-SecureString uses a DPAPI blob of UTF-16LE text, encoded as hex.
    raw = bytearray(token.encode('utf-16-le'))
    buffer = (ctypes.c_ubyte * len(raw)).from_buffer(raw)
    incoming = BLOB(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = BLOB()
    try:
        # UI forbidden, current-user scope. Never set CRYPTPROTECT_LOCAL_MACHINE.
        if not crypt32.CryptProtectData(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
            raise StorageError('Windows DPAPI encryption failed; token was not saved.')
        return ctypes.string_at(outgoing.pbData, outgoing.cbData).hex()
    finally:
        ctypes.memset(ctypes.addressof(buffer), 0, len(raw))
        if outgoing.pbData:
            kernel32.LocalFree(ctypes.cast(outgoing.pbData, ctypes.c_void_p))

def current_user_sid():
    # Only the user SID is returned. No credentials in argv, environment or output.
    code = '[Console]::Write([System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value)'
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', code],
                             capture_output=True, text=True, timeout=20)
    sid = result.stdout.strip()
    if result.returncode or not sid.startswith('S-1-') or any(c not in 'S-0123456789' for c in sid):
        raise StorageError('Could not determine the Windows user for file permissions.')
    return sid

def store_token(token, destination, replace=False):
    destination = Path(destination)
    if destination.exists() and not replace:
        raise StorageError('Credential already exists; replacement not authorized.')
    encrypted = protect_token(token)
    sid = current_user_sid()
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='credential-', suffix='.dpapi', dir=destination.parent)
    os.close(fd)
    temporary = Path(name)
    try:
        # Empty private temp file: set its ACL before writing even the ciphertext.
        result = subprocess.run(['icacls.exe', str(temporary), '/inheritance:r',
            '/grant:r', '*' + sid + ':(F)', '*S-1-5-18:(F)', '/Q'],
            capture_output=True, text=True, timeout=20)
        if result.returncode:
            raise StorageError('Restricted credential file permissions could not be set; token was not saved.')
        temporary.write_text(encrypted, encoding='ascii')
        if replace:
            os.replace(temporary, destination)
        else:
            # Windows rename refuses an existing destination, including a creation race.
            os.rename(temporary, destination)
    except OSError:
        raise StorageError('Encrypted file could not be stored; existing credential was not intentionally removed.') from None
    finally:
        if temporary.exists():
            temporary.unlink()
