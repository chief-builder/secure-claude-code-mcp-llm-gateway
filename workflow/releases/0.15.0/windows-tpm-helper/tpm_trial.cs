// The TPM trial: what Windows' TPM-backed key store does with a P-256 signing key,
// and whether a program can tell a locked screen. It makes throwaway keys whose
// names start with "secure-claude-lab-trial-" and deletes them. It prints no key.
// Written for the C# compiler that ships with Windows (csc.exe, .NET Framework 4.x).

using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

static class TpmTrial
{
    // The TPM-backed store. CI, which has no TPM, names Windows' software store instead,
    // only to show that this program runs to its end.
    static string Store = "Microsoft Platform Crypto Provider";
    const string Prefix = "secure-claude-lab-trial-";

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptGetProperty(SafeNCryptHandle handle, string property, byte[] output,
                                        int size, out int written, int flags);

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptEnumKeys(SafeNCryptProviderHandle provider, string scope, out IntPtr keyName,
                                     ref IntPtr state, int flags);

    [DllImport("ncrypt.dll")]
    static extern int NCryptFreeBuffer(IntPtr buffer);

    [DllImport("wtsapi32.dll", SetLastError = true)]
    static extern bool WTSQuerySessionInformationW(IntPtr server, int session, int infoClass,
                                                   out IntPtr buffer, out int bytes);

    [DllImport("wtsapi32.dll")]
    static extern void WTSFreeMemory(IntPtr memory);

    [DllImport("user32.dll", SetLastError = true)]
    static extern IntPtr OpenInputDesktop(int flags, bool inherit, int access);

    [DllImport("user32.dll", SetLastError = true)]
    static extern bool CloseDesktop(IntPtr desktop);

    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool GetUserObjectInformationW(IntPtr handle, int index, byte[] info, int length,
                                                 out int needed);

    static void Say(string label, object value)
    {
        Console.WriteLine(label + ": " + value);
        Console.Out.Flush();
    }

    static string Problem(Exception error)
    {
        return error.GetType().Name + " 0x" + error.HResult.ToString("X8") + " " + error.Message.Trim();
    }

    static CngKey Make(string name, bool setExportPolicy)
    {
        CngKeyCreationParameters parameters = new CngKeyCreationParameters();
        parameters.Provider = new CngProvider(Store);
        parameters.KeyUsage = CngKeyUsages.Signing;
        parameters.KeyCreationOptions = CngKeyCreationOptions.None;
        if (setExportPolicy) parameters.ExportPolicy = CngExportPolicies.None;
        return CngKey.Create(CngAlgorithm.ECDsaP256, name, parameters);
    }

    // Tries with the export policy set to "none" first, then without setting it.
    static CngKey TryMake(string kind, string name)
    {
        foreach (bool setExportPolicy in new bool[] { true, false })
        {
            string label = kind + " key, export policy " + (setExportPolicy ? "set to none" : "left alone");
            try
            {
                CngKey key = Make(name, setExportPolicy);
                Say(label, "made");
                return key;
            }
            catch (Exception error)
            {
                Say(label, "refused: " + Problem(error));
            }
        }
        return null;
    }

    static byte[] Sign(CngKey key, byte[] message)
    {
        using (ECDsaCng signer = new ECDsaCng(key))
        {
            signer.HashAlgorithm = CngAlgorithm.Sha256;
            return signer.SignData(message);
        }
    }

    static void Examine(string kind, CngKey key)
    {
        try { Say(kind + " key is ephemeral", key.IsEphemeral); } catch (Exception e) { Say(kind + " key is ephemeral", Problem(e)); }
        try { Say(kind + " key has a name", key.KeyName != null); } catch (Exception e) { Say(kind + " key has a name", Problem(e)); }
        try { Say(kind + " key store", key.Provider.Provider); } catch (Exception e) { Say(kind + " key store", Problem(e)); }
        try { Say(kind + " key size", key.KeySize); } catch (Exception e) { Say(kind + " key size", Problem(e)); }
        try { Say(kind + " key usage", key.KeyUsage); } catch (Exception e) { Say(kind + " key usage", Problem(e)); }
        try { Say(kind + " key export policy", key.ExportPolicy); } catch (Exception e) { Say(kind + " key export policy", Problem(e)); }
        try { Say(kind + " key is a machine key", key.IsMachineKey); } catch (Exception e) { Say(kind + " key is a machine key", Problem(e)); }

        try
        {
            byte[] output = new byte[2048];
            int written;
            using (SafeNCryptProviderHandle provider = key.ProviderHandle)
            {
                int status = NCryptGetProperty(provider, "PCP_PLATFORM_TYPE", output, output.Length, out written, 0);
                Say("store says its platform is", status == 0
                    ? Encoding.Unicode.GetString(output, 0, written).TrimEnd('\0')
                    : "no answer, status 0x" + status.ToString("X8"));
            }
        }
        catch (Exception e) { Say("store says its platform is", Problem(e)); }

        CngKeyBlobFormat[] privateForms = new CngKeyBlobFormat[] {
            CngKeyBlobFormat.EccPrivateBlob, CngKeyBlobFormat.Pkcs8PrivateBlob,
            CngKeyBlobFormat.GenericPrivateBlob, CngKeyBlobFormat.OpaqueTransportBlob };
        foreach (CngKeyBlobFormat form in privateForms)
        {
            try
            {
                byte[] blob = key.Export(form);
                Say(kind + " private key export as " + form.Format, "ALLOWED, " + blob.Length + " bytes");
            }
            catch (Exception e) { Say(kind + " private key export as " + form.Format, "refused: " + Problem(e)); }
        }

        try
        {
            byte[] message = Encoding.ASCII.GetBytes("header.claims");
            byte[] publicBlob = key.Export(CngKeyBlobFormat.EccPublicBlob);
            Say(kind + " public key bytes (72 expected)", publicBlob.Length);
            byte[] signature = Sign(key, message);
            Say(kind + " signature bytes (64 expected)", signature.Length);
            using (CngKey software = CngKey.Import(publicBlob, CngKeyBlobFormat.EccPublicBlob))
            using (ECDsaCng check = new ECDsaCng(software))
            {
                check.HashAlgorithm = CngAlgorithm.Sha256;
                Say(kind + " signature verifies outside the store", check.VerifyData(message, signature));
                signature[10] ^= 1;
                Say(kind + " changed signature verifies (False expected)", check.VerifyData(message, signature));
            }
            long slowest = 0, total = 0;
            for (int i = 0; i < 10; i++)
            {
                Stopwatch watch = Stopwatch.StartNew();
                Sign(key, message);
                watch.Stop();
                total += watch.ElapsedMilliseconds;
                slowest = Math.Max(slowest, watch.ElapsedMilliseconds);
            }
            Say(kind + " ten signatures, milliseconds", "average " + (total / 10) + ", slowest " + slowest);
        }
        catch (Exception e) { Say(kind + " sign and verify", "failed: " + Problem(e)); }
    }

    // Counts the user's keys in the store, and those this trial named. Prints no name.
    static void Count(string when, SafeNCryptProviderHandle provider)
    {
        try
        {
            int all = 0, ours = 0, status;
            IntPtr state = IntPtr.Zero, entry;
            while ((status = NCryptEnumKeys(provider, null, out entry, ref state, 0)) == 0)
            {
                string name = Marshal.PtrToStringUni(Marshal.ReadIntPtr(entry, 0));
                all++;
                if (name != null && name.StartsWith(Prefix, StringComparison.Ordinal)) ours++;
                NCryptFreeBuffer(entry);
            }
            if (state != IntPtr.Zero) NCryptFreeBuffer(state);
            Say("keys in the store " + when, all + " in all, " + ours + " of this trial (last status 0x"
                + status.ToString("X8") + ", 0x8009002A means the list ended)");
        }
        catch (Exception e) { Say("keys in the store " + when, Problem(e)); }
    }

    static string Session()
    {
        IntPtr buffer;
        int bytes;
        if (!WTSQuerySessionInformationW(IntPtr.Zero, -1, 25, out buffer, out bytes))
            return "no answer, error " + Marshal.GetLastWin32Error();
        try
        {
            StringBuilder numbers = new StringBuilder();
            for (int offset = 0; offset < 24 && offset + 4 <= bytes; offset += 4)
                numbers.Append(Marshal.ReadInt32(buffer, offset)).Append(' ');
            return numbers.ToString().Trim();
        }
        finally { WTSFreeMemory(buffer); }
    }

    static string Desktop()
    {
        IntPtr desktop = OpenInputDesktop(0, false, 1);
        if (desktop == IntPtr.Zero) return "none, error " + Marshal.GetLastWin32Error();
        try
        {
            byte[] name = new byte[512];
            int needed;
            if (!GetUserObjectInformationW(desktop, 2, name, name.Length, out needed))
                return "no name, error " + Marshal.GetLastWin32Error();
            return Encoding.Unicode.GetString(name, 0, Math.Max(0, Math.Min(needed, name.Length) - 2));
        }
        finally { CloseDesktop(desktop); }
    }

    static int Main(string[] arguments)
    {
        bool watch = arguments.Length == 0;
        if (arguments.Length == 2) Store = arguments[1];
        Say("key store", Store);
        Say("Windows", Environment.OSVersion.VersionString);
        Say(".NET", Environment.Version);
        Say("64-bit process", Environment.Is64BitProcess);
        Say("session numbers", Session());
        Say("input desktop", Desktop());

        CngKey unnamed = TryMake("unnamed", null);
        if (unnamed != null) Examine("unnamed", unnamed);

        string name = Prefix + "key";
        try
        {
            if (CngKey.Exists(name, new CngProvider(Store)))
            {
                CngKey.Open(name, new CngProvider(Store)).Delete();
                Say("key left by an earlier run", "deleted");
            }
        }
        catch (Exception e) { Say("looking for a key left by an earlier run", Problem(e)); }
        CngKey named = TryMake("named", name);
        SafeNCryptProviderHandle provider = null;
        try
        {
            if (named != null)
            {
                Examine("named", named);
                provider = named.ProviderHandle;
                Count("while the named key exists", provider);
            }
            CngKey working = unnamed != null ? unnamed : named;
            if (watch && working != null)
            {
                Console.WriteLine();
                Console.WriteLine("Now lock the screen (Windows key + L), wait ten seconds, and sign in again.");
                Console.WriteLine("This goes on for 40 seconds.");
                byte[] message = Encoding.ASCII.GetBytes("locked?");
                for (int second = 1; second <= 40; second++)
                {
                    Thread.Sleep(1000);
                    string signed;
                    try { signed = Sign(working, message).Length + " bytes"; }
                    catch (Exception e) { signed = "refused: " + Problem(e); }
                    Say("second " + second, "session numbers " + Session() + " | input desktop " + Desktop()
                        + " | signature " + signed);
                }
            }
        }
        finally
        {
            if (named != null)
            {
                try { named.Delete(); Say("named key deleted", true); }
                catch (Exception e) { Say("named key deleted", "failed: " + Problem(e)); }
                try { Say("named key still exists (False expected)", CngKey.Exists(name, new CngProvider(Store))); }
                catch (Exception e) { Say("named key still exists", Problem(e)); }
                if (provider != null) Count("after the named key was deleted", provider);
            }
            if (unnamed != null) unnamed.Dispose();
        }
        Say("trial finished", unnamed != null || named != null ? "with a key" : "WITHOUT a key: this store made none");
        return 0;
    }
}
