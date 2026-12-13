// What another program running as the same user can do with a signing helper's key.
// The tests of the Windows helper build this and run it:
//   tpm_probe.exe STORE list          the names of the lab's session keys in the store
//   tpm_probe.exe STORE sign NAME     open the key by name, with no secret, and try to sign
//   tpm_probe.exe STORE delete NAME   open the key by name and try to delete it
// It shows no window and prints one line per answer.

using System;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using Microsoft.Win32.SafeHandles;

static class TpmProbe
{
    const string Prefix = "secure-claude-lab-session-";
    const int Silent = 0x40;

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptOpenStorageProvider(out SafeNCryptProviderHandle provider, string name, int flags);

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptEnumKeys(SafeNCryptProviderHandle provider, string scope, out IntPtr keyName,
                                     ref IntPtr state, int flags);

    [DllImport("ncrypt.dll")]
    static extern int NCryptFreeBuffer(IntPtr buffer);

    [DllImport("ncrypt.dll")]
    static extern int NCryptSignHash(SafeNCryptKeyHandle key, IntPtr padding, byte[] hash, int hashSize,
                                     byte[] signature, int signatureSize, out int written, int flags);

    static int Main(string[] arguments)
    {
        string store = arguments[0], command = arguments[1];
        try
        {
            if (command == "list")
            {
                SafeNCryptProviderHandle provider;
                int opened = NCryptOpenStorageProvider(out provider, store, 0);
                if (opened != 0) { Console.WriteLine("refused 0x" + opened.ToString("X8")); return 1; }
                using (provider)
                {
                    IntPtr state = IntPtr.Zero, entry;
                    while (NCryptEnumKeys(provider, null, out entry, ref state, 0) == 0)
                    {
                        string name = Marshal.PtrToStringUni(Marshal.ReadIntPtr(entry, 0));
                        NCryptFreeBuffer(entry);
                        if (name != null && name.StartsWith(Prefix, StringComparison.Ordinal)) Console.WriteLine(name);
                    }
                    if (state != IntPtr.Zero) NCryptFreeBuffer(state);
                }
                return 0;
            }
            using (CngKey key = CngKey.Open(arguments[2], new CngProvider(store), CngKeyOpenOptions.Silent))
            {
                if (command == "delete")
                {
                    key.Delete();
                    Console.WriteLine("deleted");
                    return 0;
                }
                byte[] signature = new byte[64];
                int written;
                int status;
                using (SafeNCryptKeyHandle handle = key.Handle)
                    status = NCryptSignHash(handle, IntPtr.Zero, new byte[32], 32, signature, 64, out written, Silent);
                Console.WriteLine(status == 0 ? "signed" : "refused 0x" + status.ToString("X8"));
                return 0;
            }
        }
        catch (Exception error)
        {
            Console.WriteLine("refused 0x" + error.HResult.ToString("X8"));
            return 0;
        }
    }
}
