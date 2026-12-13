"""Files that only their owner may use, on Windows.

On a Mac "only the owner" is an owner and a mode. Windows has an owner and a list
of who may do what. The rule for that list is a plain function at the top, so that
it is tested on every machine. What asks Windows for a file's owner and list, and
what makes a file with a list, is further down and runs only there.

The broker's client key is read with this, and `lab_exchange.py init-client`
makes it with this.
"""

import ctypes
import os
from dataclasses import dataclass

# Windows' own names for the operating system itself and for the Administrators group.
SYSTEM = "S-1-5-18"
ADMINISTRATORS = "S-1-5-32-544"


@dataclass(frozen=True)
class Access:
    """What Windows says about who may use one file or folder.

    `owner` and the names in `entries` are security identifiers as Windows writes
    them ("S-1-5-..."). `listed` is false when the file has no access list at all,
    which lets everyone in. `inherits` is true when the file takes entries from the
    folder above it. Each entry is (kind, who, came from above), where kind is
    "allow", "deny" or anything else Windows has.
    """
    owner: str
    listed: bool
    inherits: bool
    entries: tuple


def private_to(access, user):
    """Whether only `user`, the system and administrators may use what `access` describes.

    An administrator can take any file, as root can on a Mac, so those two are
    allowed; nobody else is, whatever the entry lets them do.
    """
    if access.owner != user:
        return False
    if not access.listed or access.inherits:
        return False
    for kind, who, from_above in access.entries:
        if from_above:
            return False
        if kind == "deny":
            # An entry that only takes access away lets nobody in.
            continue
        if kind != "allow" or who not in (user, SYSTEM, ADMINISTRATORS):
            return False
    return True


# --- from here on, Windows only ---

NOT_PRIVATE = "Expected an owner-only lab key directory"

_GENERIC_READ, _GENERIC_WRITE = 0x80000000, 0x40000000
_READ_CONTROL, _FILE_READ_ATTRIBUTES = 0x00020000, 0x0080
_SHARE_READ, _SHARE_WRITE = 1, 2
_CREATE_NEW, _OPEN_EXISTING = 1, 3
_ATTRIBUTE_DIRECTORY, _ATTRIBUTE_NORMAL, _ATTRIBUTE_LINK = 0x10, 0x80, 0x400
# Open a folder; and open a link itself, not what it points at.
_BACKUP_SEMANTICS, _OPEN_LINK_ITSELF = 0x02000000, 0x00200000
_OWNER, _LIST = 1, 4
_LIST_NOT_INHERITED = 0x1000
_ENTRY_FROM_ABOVE = 0x10
_KINDS = {0: "allow", 1: "deny"}


class _FileInformation(ctypes.Structure):
    # Three times of two 32-bit halves each: written as halves, so that nothing is padded.
    _fields_ = [("attributes", ctypes.c_uint32), ("times", ctypes.c_uint32 * 6),
                ("volume", ctypes.c_uint32), ("size_high", ctypes.c_uint32), ("size_low", ctypes.c_uint32),
                ("links", ctypes.c_uint32), ("index_high", ctypes.c_uint32), ("index_low", ctypes.c_uint32)]


class _ListSize(ctypes.Structure):
    _fields_ = [("entries", ctypes.c_uint32), ("used", ctypes.c_uint32), ("free", ctypes.c_uint32)]


class _EntryHeader(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint8), ("flags", ctypes.c_uint8), ("size", ctypes.c_uint16)]


class _SecurityAttributes(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("descriptor", ctypes.c_void_p), ("inherit", ctypes.c_int32)]


_LIBRARIES = None


def _windows():
    """Windows' own libraries, with every call's argument and result types said."""
    global _LIBRARIES
    if _LIBRARIES is None:
        void, u32, text = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_wchar_p
        pointer = ctypes.POINTER
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        for library, name, result, arguments in (
            (kernel, "CreateFileW", void, [text, u32, u32, void, u32, u32, void]),
            (kernel, "CreateDirectoryW", ctypes.c_int32, [text, void]),
            (kernel, "CloseHandle", ctypes.c_int32, [void]),
            (kernel, "GetFileInformationByHandle", ctypes.c_int32, [void, pointer(_FileInformation)]),
            (kernel, "GetFinalPathNameByHandleW", u32, [void, text, u32, u32]),
            (kernel, "GetCurrentProcess", void, []),
            (kernel, "LocalFree", void, [void]),
            (advapi, "OpenProcessToken", ctypes.c_int32, [void, u32, pointer(void)]),
            (advapi, "GetTokenInformation", ctypes.c_int32, [void, u32, void, u32, pointer(u32)]),
            (advapi, "ConvertSidToStringSidW", ctypes.c_int32, [void, pointer(text)]),
            (advapi, "GetSecurityInfo", u32, [void, u32, u32, pointer(void), void, pointer(void), void,
                                              pointer(void)]),
            (advapi, "GetSecurityDescriptorControl", ctypes.c_int32, [void, pointer(ctypes.c_uint16), pointer(u32)]),
            (advapi, "GetAclInformation", ctypes.c_int32, [void, pointer(_ListSize), u32, u32]),
            (advapi, "GetAce", ctypes.c_int32, [void, u32, pointer(void)]),
            (advapi, "ConvertStringSecurityDescriptorToSecurityDescriptorW", ctypes.c_int32,
             [text, u32, pointer(void), void]),
        ):
            function = getattr(library, name)
            function.restype, function.argtypes = result, arguments
        _LIBRARIES = kernel, advapi
    return _LIBRARIES


def _failed():
    return ctypes.WinError(ctypes.get_last_error())


def _name(sid):
    """A security identifier as Windows writes it."""
    kernel, advapi = _windows()
    written = ctypes.c_wchar_p()
    if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(written)):
        raise _failed()
    try:
        return written.value
    finally:
        kernel.LocalFree(ctypes.cast(written, ctypes.c_void_p))


def current_user():
    """The signed-in user this program runs as, as Windows names them."""
    kernel, advapi = _windows()
    token = ctypes.c_void_p()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise _failed()
    try:
        size = ctypes.c_uint32()
        advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 1, buffer, size, ctypes.byref(size)):
            raise _failed()
        # The answer starts with a pointer to the user's identifier.
        return _name(ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0])
    finally:
        kernel.CloseHandle(token)


def _open(path, folder):
    """Open what is at `path` itself, and say what it is. The caller closes the handle."""
    kernel, _ = _windows()
    if folder:
        # Not shared for deleting: the folder cannot be renamed or removed while it is held.
        handle = kernel.CreateFileW(str(path), _FILE_READ_ATTRIBUTES | _READ_CONTROL, _SHARE_READ | _SHARE_WRITE,
                                    None, _OPEN_EXISTING, _BACKUP_SEMANTICS | _OPEN_LINK_ITSELF, None)
    else:
        handle = kernel.CreateFileW(str(path), _GENERIC_READ, _SHARE_READ, None, _OPEN_EXISTING,
                                    _OPEN_LINK_ITSELF, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise _failed()
    try:
        information = _FileInformation()
        if not kernel.GetFileInformationByHandle(handle, ctypes.byref(information)):
            raise _failed()
        return handle, information
    except BaseException:
        kernel.CloseHandle(handle)
        raise


def _where(handle):
    """The full name Windows itself gives an open file or folder."""
    kernel, _ = _windows()
    buffer = ctypes.create_unicode_buffer(32768)
    length = kernel.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 0)
    if not 0 < length < len(buffer):
        raise _failed()
    return buffer.value


def describe(handle):
    """The owner and access list of an open file or folder, asked of the handle and not of a name."""
    kernel, advapi = _windows()
    owner, entries_list, descriptor = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    error = advapi.GetSecurityInfo(handle, 1, _OWNER | _LIST, ctypes.byref(owner), None,
                                   ctypes.byref(entries_list), None, ctypes.byref(descriptor))
    if error:
        raise ctypes.WinError(error)
    try:
        control, revision = ctypes.c_uint16(), ctypes.c_uint32()
        if not advapi.GetSecurityDescriptorControl(descriptor, ctypes.byref(control), ctypes.byref(revision)):
            raise _failed()
        entries = []
        if entries_list.value:
            size = _ListSize()
            if not advapi.GetAclInformation(entries_list, ctypes.byref(size), ctypes.sizeof(size), 2):
                raise _failed()
            for index in range(size.entries):
                entry = ctypes.c_void_p()
                if not advapi.GetAce(entries_list, index, ctypes.byref(entry)):
                    raise _failed()
                header = _EntryHeader.from_address(entry.value)
                kind = _KINDS.get(header.kind, f"kind {header.kind}")
                # In the two kinds the rule knows, the name follows the header and four bytes of rights.
                who = _name(entry.value + 8) if header.kind in _KINDS else ""
                entries.append((kind, who, bool(header.flags & _ENTRY_FROM_ABOVE)))
        return Access(owner=_name(owner), listed=bool(entries_list.value),
                      inherits=not control.value & _LIST_NOT_INHERITED, entries=tuple(entries))
    finally:
        kernel.LocalFree(descriptor)


def read_private(directory, name, limit):
    """The bytes of `directory/name`, if both are private to the signed-in user; else ValueError.

    Each is opened once, as itself and not as what a link points at. Its owner and
    list are asked of the open handle, and the bytes are read through that handle,
    so nothing can be put in its place between the check and the read.
    """
    kernel, _ = _windows()
    user = current_user()
    try:
        folder, information = _open(directory, folder=True)
    except OSError:
        raise ValueError(NOT_PRIVATE) from None
    try:
        if (information.attributes & _ATTRIBUTE_LINK or not information.attributes & _ATTRIBUTE_DIRECTORY
                or not private_to(describe(folder), user)):
            raise ValueError(NOT_PRIVATE)
        try:
            file, information = _open(os.path.join(directory, name), folder=False)
        except OSError:
            raise ValueError("Expected an owner-only lab assertion key") from None
        try:
            if (information.attributes & (_ATTRIBUTE_LINK | _ATTRIBUTE_DIRECTORY) or information.links != 1
                    or not private_to(describe(file), user)
                    # The file that was opened is the one in the folder that was checked.
                    or os.path.normcase(_where(file)) != os.path.normcase(os.path.join(_where(folder), name))):
                raise ValueError("Expected an owner-only lab assertion key")
        except BaseException:
            kernel.CloseHandle(file)
            raise
        import msvcrt
        # From here the file object owns the handle.
        with os.fdopen(msvcrt.open_osfhandle(file, os.O_RDONLY), "rb") as opened:
            return opened.read(limit)
    finally:
        kernel.CloseHandle(folder)


def _private_list(user, folder):
    """A security description: owned by `user`, nothing taken from above, three entries."""
    kernel, advapi = _windows()
    # In a folder, what is made inside it later takes the same three entries.
    passed_on = "OICI" if folder else ""
    written = (f"O:{user}D:P(A;{passed_on};FA;;;{user})(A;{passed_on};FA;;;SY)(A;{passed_on};FA;;;BA)")
    descriptor = ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(written, 1, ctypes.byref(descriptor), None):
        raise _failed()
    return descriptor


def make_private_folder(path):
    """Make a folder that is private from the moment it exists. Fails if something is there."""
    kernel, _ = _windows()
    descriptor = _private_list(current_user(), folder=True)
    try:
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor.value, 0)
        if not kernel.CreateDirectoryW(str(path), ctypes.byref(attributes)):
            raise _failed()
    finally:
        kernel.LocalFree(descriptor)
    return path


def create_private_file(path):
    """Make a new file, private from the moment it exists, and return it open for writing bytes.

    Fails if anything is at `path` already, a link included.
    """
    kernel, _ = _windows()
    descriptor = _private_list(current_user(), folder=False)
    try:
        attributes = _SecurityAttributes(ctypes.sizeof(_SecurityAttributes), descriptor.value, 0)
        handle = kernel.CreateFileW(str(path), _GENERIC_WRITE, 0, ctypes.byref(attributes), _CREATE_NEW,
                                    _ATTRIBUTE_NORMAL | _OPEN_LINK_ITSELF, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise _failed()
    finally:
        kernel.LocalFree(descriptor)
    import msvcrt
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_WRONLY), "wb")


def is_private(path, folder):
    """Whether what is at `path` is private to the signed-in user. For checks and tests."""
    kernel, _ = _windows()
    handle, information = _open(path, folder)
    try:
        return (not information.attributes & _ATTRIBUTE_LINK
                and bool(information.attributes & _ATTRIBUTE_DIRECTORY) == folder
                and private_to(describe(handle), current_user()))
    finally:
        kernel.CloseHandle(handle)
