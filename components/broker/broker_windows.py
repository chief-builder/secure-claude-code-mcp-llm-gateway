"""What the broker does differently on Windows.

The rule for a private file is a plain function at the top, so that it is tested on
every machine. What reads a file's owner and access list from Windows is further
down and runs only there.
"""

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
