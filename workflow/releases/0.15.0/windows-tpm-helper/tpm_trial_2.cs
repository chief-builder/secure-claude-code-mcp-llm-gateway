// The second TPM trial: can a key be made with a secret, so that a program which
// opens the key by its name and does not know the secret cannot sign with it?
// It makes one throwaway key named "secure-claude-lab-trial-key" and deletes it.
// It prints no key and no secret, and asks the TPM to sign without the secret
// once: one refused attempt of the 32 a TPM allows before it makes callers wait.
// Written for the C# compiler that ships with Windows (csc.exe, .NET Framework 4.x).

using System;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

static class TpmTrial2
{
    // The TPM-backed store. CI, which has no TPM, names Windows' software store instead,
    // only to show that this program runs to its end.
    static string Store = "Microsoft Platform Crypto Provider";
    const string Name = "secure-claude-lab-trial-key";
    const string SecretProperty = "SmartCardPin";
    const int Silent = 0x40;

    [DllImport("ncrypt.dll")]
    static extern int NCryptSignHash(SafeNCryptKeyHandle key, IntPtr padding, byte[] hash, int hashSize,
                                     byte[] signature, int signatureSize, out int written, int flags);

    static void Say(string label, object value)
    {
        Console.WriteLine(label + ": " + value);
        Console.Out.Flush();
    }

    static string Problem(Exception error)
    {
        return error.GetType().Name + " 0x" + error.HResult.ToString("X8") + " " + error.Message.Trim();
    }

    static byte[] Text(string secret)
    {
        return Encoding.Unicode.GetBytes(secret + "\0");
    }

    // Signs without letting Windows show a window; says what happened and whether it verifies.
    static string Sign(CngKey key, byte[] publicBlob)
    {
        byte[] message = Encoding.ASCII.GetBytes("header.claims");
        byte[] hash;
        using (SHA256 sha = SHA256.Create()) hash = sha.ComputeHash(message);
        byte[] signature = new byte[64];
        int written;
        Stopwatch watch = Stopwatch.StartNew();
        int status;
        using (SafeNCryptKeyHandle handle = key.Handle)
            status = NCryptSignHash(handle, IntPtr.Zero, hash, hash.Length, signature, signature.Length,
                                    out written, Silent);
        watch.Stop();
        if (status != 0) return "REFUSED, status 0x" + status.ToString("X8") + ", " + watch.ElapsedMilliseconds + " ms";
        using (CngKey software = CngKey.Import(publicBlob, CngKeyBlobFormat.EccPublicBlob))
        using (ECDsaCng check = new ECDsaCng(software))
        {
            check.HashAlgorithm = CngAlgorithm.Sha256;
            return "signed, " + written + " bytes, verifies " + check.VerifyData(message, signature)
                + ", " + watch.ElapsedMilliseconds + " ms";
        }
    }

    static void DeleteLeftover()
    {
        try
        {
            if (CngKey.Exists(Name, new CngProvider(Store)))
            {
                CngKey.Open(Name, new CngProvider(Store)).Delete();
                Say("key left by an earlier run", "deleted");
            }
        }
        catch (Exception e) { Say("looking for a key left by an earlier run", Problem(e)); }
    }

    static int Main(string[] arguments)
    {
        if (arguments.Length >= 1) Store = arguments[0];
        Say("key store", Store);
        DeleteLeftover();

        byte[] random = new byte[32];
        using (RandomNumberGenerator generator = RandomNumberGenerator.Create()) generator.GetBytes(random);
        string secret = BitConverter.ToString(random).Replace("-", "");

        CngKey key = null;
        try
        {
            CngKeyCreationParameters parameters = new CngKeyCreationParameters();
            parameters.Provider = new CngProvider(Store);
            parameters.KeyUsage = CngKeyUsages.Signing;
            parameters.ExportPolicy = CngExportPolicies.None;
            // CI's software store takes no secret; a second argument leaves it out there, to run the rest.
            if (arguments.Length < 2)
                parameters.Parameters.Add(new CngProperty(SecretProperty, Text(secret), CngPropertyOptions.None));
            try
            {
                key = CngKey.Create(CngAlgorithm.ECDsaP256, Name, parameters);
                Say("key made with a secret", "made");
            }
            catch (Exception e)
            {
                Say("key made with a secret", "refused: " + Problem(e));
                return 0;
            }
            byte[] publicBlob = key.Export(CngKeyBlobFormat.EccPublicBlob);

            try { Say("1. the handle that made the key", Sign(key, publicBlob)); }
            catch (Exception e) { Say("1. the handle that made the key", Problem(e)); }

            try
            {
                using (CngKey other = CngKey.Open(Name, new CngProvider(Store), CngKeyOpenOptions.Silent))
                    Say("2. opened by name, no secret (REFUSED is the good answer)", Sign(other, publicBlob));
            }
            catch (Exception e) { Say("2. opened by name, no secret", "refused earlier: " + Problem(e)); }

            try
            {
                using (CngKey other = CngKey.Open(Name, new CngProvider(Store), CngKeyOpenOptions.Silent))
                {
                    other.SetProperty(new CngProperty(SecretProperty, Text(secret), CngPropertyOptions.None));
                    Say("3. opened by name, with the secret (signed is the good answer)", Sign(other, publicBlob));
                }
            }
            catch (Exception e) { Say("3. opened by name, with the secret", Problem(e)); }

            try
            {
                long slowest = 0, total = 0;
                for (int i = 0; i < 10; i++)
                {
                    Stopwatch watch = Stopwatch.StartNew();
                    string result = Sign(key, publicBlob);
                    watch.Stop();
                    if (!result.StartsWith("signed")) { Say("ten signatures", "stopped: " + result); break; }
                    total += watch.ElapsedMilliseconds;
                    slowest = Math.Max(slowest, watch.ElapsedMilliseconds);
                    if (i == 9) Say("ten signatures with the secret, milliseconds", "average " + (total / 10) + ", slowest " + slowest);
                }
            }
            catch (Exception e) { Say("ten signatures", Problem(e)); }
        }
        finally
        {
            if (key != null)
            {
                try { key.Delete(); Say("key deleted", true); }
                catch (Exception e) { Say("key deleted", "failed: " + Problem(e)); }
                try { Say("key still exists (False expected)", CngKey.Exists(Name, new CngProvider(Store))); }
                catch (Exception e) { Say("key still exists", Problem(e)); }
            }
        }
        Say("trial finished", "yes");
        return 0;
    }
}
