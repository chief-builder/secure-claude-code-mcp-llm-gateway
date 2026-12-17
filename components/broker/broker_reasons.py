"""Why the broker stopped, in fixed words.

`broker.py` marks an error with the stage it came from, and `reason` chooses a phrase by
that stage and the error's type. Nothing is taken from an error's text, a file, an option
or a server, so none of them can reach the screen.
"""

import errno
import ssl
import webbrowser
from contextlib import contextmanager

import httpx
import jwt

from gateway import Failure
from login import BrowserUnavailable, IssuerMismatch, LoginTimedOut
from oidc import LoginError, LoginUnavailable, SignerFailed

# The stages that talk to one server, and the server's name.
SERVERS = {
    "keycloak_ca": "Keycloak",
    "sign_in": "Keycloak",
    "authority": "the authorization server",
    "gateway": "the model gateway",
    "mcp_gateway": "the MCP gateway",
}
SERVER_REASONS = {
    "ca_file": "the certificate authority file given for {} is missing or is not a certificate.",
    "not_https": "{} did not answer as an HTTPS server. Is another program on its port?",
    "silent": "{} gave no answer. Is it running?",
    "expired": "the certificate of {} has expired. Lab certificates last seven days: make new ones.",
    "early": "the certificate of {} is not valid yet. Check this computer's clock.",
    "untrusted": "the certificate of {} is not one the given authority file vouches for, or is for another address.",
    "error": "{} answered with an error.",
}
REASONS = {
    "helper": "the signing helper did not start, or gave no usable key. Run it by itself to see what it says.",
    "claude_missing": "Claude Code was not found: `claude` is not on the PATH, or --claude names no program.",
    "key": ("the client key was refused. Its folder or file is missing, is not yours alone, is a link, is inside "
            "the repository, or holds no RSA key of 2048 bits or more. Make a new one with `init-client`."),
    "issuer": "Keycloak's settings or keys are not what the lab expects.",
    "port": "the port for the browser's answer to the sign-in is in use.",
    "browser": "the browser could not be opened for the sign-in.",
    "late": "the sign-in was not finished within five minutes.",
    "denied": "the sign-in was refused, or Keycloak's reply failed a check.",
    "signer": "the signing helper did not sign.",
    "signer_stopped": ("the signing helper stopped, or gave an answer the broker cannot use. It stops when the "
                       "screen locks. Start the broker again for a new session."),
    "tokens": "the authorization server refused the token exchange, or the token it gave failed a check.",
    "trust": "the authorization server's keys could not be fetched, or are not what the lab expects.",
    "set_up": "the private folder for the session could not be made.",
    "listener": "the broker's local listener did not start, or stopped during the session.",
    "ended": "the session's tokens had expired before Claude Code was started.",
    "claude_start": "Claude Code could not be started.",
    "claude_late": "Claude Code did not finish its prompt in time.",
    "clear_up": "clearing up after the session did not finish.",
}
# For an error the broker does not expect: what it was doing.
DOING = {
    "keycloak_ca": "while reading an authority file",
    "sign_in": "during the sign-in",
    "authority": "during the token exchange",
    "tokens": "while checking the tokens",
    "gateway": "while asking the model gateway",
    "mcp_gateway": "while asking the MCP gateway",
    "set_up": "while setting up the session",
    "listener": "while starting the local listener",
    "claude_start": "while starting Claude Code",
    "session": "during the session",
    "clear_up": "while clearing up after the session",
    None: "between two stages",
}
UNEXPECTED = "the broker met an error it does not expect, {}."

# The kinds of error the broker's own checks and calls raise.
EXPECTED = (httpx.HTTPError, jwt.PyJWTError, Failure, LoginError, OSError, ValueError, TypeError, KeyError,
            AttributeError)
# What reading an authority file can fail with. A connection fails with none of these.
FILE_ERRORS = (errno.ENOENT, errno.EISDIR, errno.EACCES, errno.EPERM, errno.ENOTDIR, errno.ELOOP, errno.ENAMETOOLONG)
# OpenSSL's numbers for a certificate that is not valid yet and for one that has expired.
NOT_YET_VALID, EXPIRED = 9, 10
# The person has already been told, in a line with advice of its own.
ADVISED = "advised"


def mark(error, name):
    """Note the stage an error came from. The first mark, made nearest to it, stays."""
    if not hasattr(error, "broker_stage"):
        error.broker_stage = name
    return error


class Stage:
    def __init__(self, name):
        self.name = name
        self.first = None

    def enter(self, name, error=None):
        """Go on to the next stage. `error` is one already on its way out: it belongs to this one.

        It stays the reason if the next stage, the clearing-up, fails as well.
        """
        if isinstance(error, Exception):
            self.first = mark(error, self.name)
        self.name = name


@contextmanager
def stage(name):
    here = Stage(name)
    try:
        yield here
    except Exception as error:
        mark(error, here.name)
        if here.first is not None:
            error.broker_first = here.first
        raise


def beneath(error, kind):
    """The error of this kind that `error` is or was raised from, or None."""
    while error is not None and not isinstance(error, kind):
        error = error.__cause__ or error.__context__
    return error


def server_reason(error):
    """What went wrong between the broker and a server, or None if it was something else."""
    if isinstance(error, ssl.SSLError):
        if getattr(error, "library", None) in ("X509", "PEM"):
            return "ca_file"
    elif isinstance(error, OSError) and error.errno in FILE_ERRORS:
        return "ca_file"
    if not isinstance(error, (httpx.HTTPError, LoginUnavailable, IssuerMismatch, OSError)):
        return None
    if beneath(error, httpx.HTTPStatusError) is not None:
        return "error"
    certificate = beneath(error, ssl.SSLCertVerificationError)
    if certificate is not None:
        return {EXPIRED: "expired", NOT_YET_VALID: "early"}.get(certificate.verify_code, "untrusted")
    if beneath(error, httpx.ConnectError) is not None and beneath(error, ssl.SSLError) is not None:
        # Something is there and speaks no TLS. Later on, the same error is a connection that was lost.
        return "not_https"
    return "silent"


def sign_in_reason(error):
    """Why a sign-in failed, or None if it was the connection to Keycloak."""
    for kind, name in ((SignerFailed, "signer"), (LoginTimedOut, "late"),
                       ((BrowserUnavailable, webbrowser.Error), "browser")):
        if isinstance(error, kind):
            return name
    # Windows answers EACCES for a port another program holds for itself.
    if isinstance(error, OSError) and error.errno in (errno.EADDRINUSE, errno.EACCES):
        return "port"
    if isinstance(error, IssuerMismatch) and beneath(error, httpx.HTTPStatusError) is None:
        return "issuer"
    if isinstance(error, LoginError) and not isinstance(error, (LoginUnavailable, IssuerMismatch)):
        return "denied"
    return None


def reason(error):
    """The phrase for an error that stopped the broker, or None when advice was already printed."""
    error = getattr(error, "broker_first", error)
    at = getattr(error, "broker_stage", None)
    if at == ADVISED:
        return None
    if at in ("helper", "key"):
        # Nothing but the helper or the key is looked at in these, so any error is about it.
        return REASONS[at]
    if at == "sign_in":
        found = sign_in_reason(error)
        if found is not None:
            return REASONS[found]
    if at == "authority" and isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500:
        return REASONS["tokens"]
    if at in SERVERS:
        found = server_reason(error)
        if found is not None:
            return SERVER_REASONS[found].format(SERVERS[at])
        if at == "authority" and isinstance(error, EXPECTED):
            return REASONS["tokens"]
    if at == "tokens" and isinstance(error, Failure) and error.event == "trust_unavailable":
        return REASONS["trust"]
    if at == "session" and isinstance(error, TimeoutError):
        return REASONS["claude_late"]
    if at in REASONS and isinstance(error, EXPECTED):
        return REASONS[at]
    return UNEXPECTED.format(DOING.get(at, DOING[None]))
