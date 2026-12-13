"""What the tests of the Windows signing helper build: a probe, and a variant of the helper.

The probe (`tpm_probe.cs`) does what another program running as the same user could do
with a helper's key. The variant is the helper's own source with four changes, so that
it keeps its key in Windows' software key store. A machine without a TPM, such as CI's,
can then run the helper's reading of requests and its handling of keys. It is built by
the tests and for the tests; the helper a person builds has no such mode.
"""

import os
import subprocess
import sys
from pathlib import Path

TPM_STORE = "Microsoft Platform Crypto Provider"
SOFTWARE_STORE = "Microsoft Software Key Storage Provider"
PREFIX = "secure-claude-lab-session-"

# Each piece of the helper's source that the variant changes, and what it becomes.
CHANGES = [
    # Another store.
    (f'const string Store = "{TPM_STORE}";', f'const string Store = "{SOFTWARE_STORE}";'),
    # No secret: the software store does not take one.
    ('''            parameters.Parameters.Add(new CngProperty(SecretProperty, Encoding.Unicode.GetBytes(secret + "\\0"),
                                                      CngPropertyOptions.None));
''', ""),
    # No question about the TPM: the software store cannot answer it.
    ('''        byte[] platform = new byte[2048];
        int length;
        using (SafeNCryptProviderHandle provider = key.ProviderHandle)
            if (NCryptGetProperty(provider, "PCP_PLATFORM_TYPE", platform, platform.Length, out length, 0) != 0
                || !Encoding.Unicode.GetString(platform, 0, length).StartsWith("TPM-Version:", StringComparison.Ordinal))
                throw new Rejected();
''', ""),
    # The software store hands out a named key in one wrapped form; a TPM refuses that too.
    ("CngKeyBlobFormat.GenericPrivateBlob, CngKeyBlobFormat.OpaqueTransportBlob })",
     "CngKeyBlobFormat.GenericPrivateBlob })"),
]


def compiler():
    return str(Path(os.environ["WINDIR"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe")


def compile_to(source, built):
    subprocess.run([compiler(), "/nologo", f"/out:{built}", str(source)], check=True, timeout=300)
    return Path(built)


def variant_source(source, changes=CHANGES):
    for old, new in changes:
        if source.count(old) != 1:
            raise AssertionError(f"the helper's source no longer has this once: {old!r}")
        source = source.replace(old, new)
    return source


def build_variant(folder, source, changes=CHANGES):
    """Build the helper from `source` with `changes` made to it; return the program's path."""
    copy = Path(folder) / "TpmSignerVariant.cs"
    copy.write_text(variant_source(source, changes), encoding="utf-8")
    return compile_to(copy, Path(folder) / "secure-signer-variant.exe")


def probe(program, store, *arguments):
    """Run the probe; return the lines it printed."""
    done = subprocess.run([str(program), store, *arguments], capture_output=True, text=True, timeout=60)
    return done.stdout.split()


def key_of(program, store, process):
    """The names of the keys in `store` that the helper with this process number made."""
    return [name for name in probe(program, store, "list") if name.startswith(f"{PREFIX}{process}-")]


if __name__ == "__main__":
    # Not used by the tests: prints the variant's source, to read what it is.
    sys.path.insert(0, str(Path(__file__).parents[1] / "native"))
    import build_signer
    print(variant_source(build_signer.source(windows=True)))
