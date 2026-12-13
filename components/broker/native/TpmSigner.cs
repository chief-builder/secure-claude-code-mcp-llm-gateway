// The signing helper for Windows: one session's DPoP key, held in the machine's
// Trusted Platform Module. It speaks the line protocol of SecureSigner.swift.
// Written for the C# compiler that ships with Windows (csc.exe, .NET Framework 4.x).

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

sealed class Rejected : Exception { }

static class TpmSigner
{
    // Every address the signer signs for, and whether its proof carries a token's hash.
    // For other addresses the list is replaced at build time: see build_signer.py.
    static readonly Dictionary<string, bool> Endpoints = new Dictionary<string, bool> {
        { "https://127.0.0.1:8080/realms/claude-security-lab/protocol/openid-connect/token", false },
        { "https://127.0.0.1:8081/token", false },
        { "https://127.0.0.1:8082/v1/messages", true },
        { "https://127.0.0.1:8083/mcp", true }
    };

    // The key store that keeps its keys in the TPM. No other store is ever used.
    const string Store = "Microsoft Platform Crypto Provider";
    // A key's name: this, the helper's process number, "-", and when the helper started.
    const string Prefix = "secure-claude-lab-session-";
    const string SecretProperty = "SmartCardPin";
    const int Silent = 0x40;

    delegate bool ConsoleHandler(int signal);

    [DllImport("kernel32.dll")]
    static extern bool SetConsoleCtrlHandler(ConsoleHandler handler, bool add);

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptOpenStorageProvider(out SafeNCryptProviderHandle provider, string name, int flags);

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptGetProperty(SafeNCryptHandle handle, string property, byte[] output,
                                        int size, out int written, int flags);

    [DllImport("ncrypt.dll", CharSet = CharSet.Unicode)]
    static extern int NCryptEnumKeys(SafeNCryptProviderHandle provider, string scope, out IntPtr keyName,
                                     ref IntPtr state, int flags);

    [DllImport("ncrypt.dll")]
    static extern int NCryptFreeBuffer(IntPtr buffer);

    [DllImport("ncrypt.dll")]
    static extern int NCryptSignHash(SafeNCryptKeyHandle key, IntPtr padding, byte[] hash, int hashSize,
                                     byte[] signature, int signatureSize, out int written, int flags);

    [DllImport("wtsapi32.dll")]
    static extern bool WTSQuerySessionInformationW(IntPtr server, int session, int infoClass,
                                                   out IntPtr buffer, out int bytes);

    [DllImport("wtsapi32.dll")]
    static extern void WTSFreeMemory(IntPtr memory);

    static readonly object Gate = new object();
    static ConsoleHandler handler;
    static CngKey key;
    static ECDsaCng check;
    static SortedDictionary<string, object> jwk;

    static string B64(byte[] data)
    {
        return Convert.ToBase64String(data).Replace('+', '-').Replace('/', '_').TrimEnd('=');
    }

    static byte[] Random(int count)
    {
        byte[] data = new byte[count];
        using (RandomNumberGenerator generator = RandomNumberGenerator.Create()) generator.GetBytes(data);
        return data;
    }

    // The session is this user's, active and not locked. The numbers are read by their
    // place in Windows' answer: its level, the session's state and its lock flag.
    // Anything that is not a clear "unlocked" counts as locked.
    static bool Unlocked()
    {
        IntPtr buffer;
        int bytes;
        if (!WTSQuerySessionInformationW(IntPtr.Zero, -1, 25, out buffer, out bytes)) return false;
        try
        {
            return bytes >= 20 && Marshal.ReadInt32(buffer, 0) == 1 && Marshal.ReadInt32(buffer, 12) == 0
                && Marshal.ReadInt32(buffer, 16) == 1;
        }
        finally { WTSFreeMemory(buffer); }
    }

    // ---- JSON, in the one form the broker writes ----

    static void WriteString(StringBuilder output, string text)
    {
        output.Append('"');
        foreach (char c in text)
        {
            if (c == '"') output.Append("\\\"");
            else if (c == '\\') output.Append("\\\\");
            else if (c == '\n') output.Append("\\n");
            else if (c == '\r') output.Append("\\r");
            else if (c == '\t') output.Append("\\t");
            else if (c == '\b') output.Append("\\b");
            else if (c == '\f') output.Append("\\f");
            else if (c < ' ') output.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
            else output.Append(c);
        }
        output.Append('"');
    }

    // Members in order, no spaces. A value is text, a whole number, true or false, or an object.
    static void Write(StringBuilder output, object value)
    {
        string text = value as string;
        if (text != null) { WriteString(output, text); return; }
        if (value is bool) { output.Append((bool)value ? "true" : "false"); return; }
        if (value is long) { output.Append(((long)value).ToString(CultureInfo.InvariantCulture)); return; }
        output.Append('{');
        bool first = true;
        foreach (KeyValuePair<string, object> member in (SortedDictionary<string, object>)value)
        {
            if (!first) output.Append(',');
            first = false;
            WriteString(output, member.Key);
            output.Append(':');
            Write(output, member.Value);
        }
        output.Append('}');
    }

    static byte[] Json(SortedDictionary<string, object> value)
    {
        StringBuilder output = new StringBuilder();
        Write(output, value);
        return new UTF8Encoding(false, true).GetBytes(output.ToString());
    }

    static SortedDictionary<string, object> Members()
    {
        return new SortedDictionary<string, object>(StringComparer.Ordinal);
    }

    static string ReadString(string text, ref int at)
    {
        if (at >= text.Length || text[at] != '"') throw new Rejected();
        at++;
        StringBuilder value = new StringBuilder();
        while (true)
        {
            if (at >= text.Length) throw new Rejected();
            char c = text[at++];
            if (c == '"') return value.ToString();
            if (c < ' ') throw new Rejected();
            if (c != '\\') { value.Append(c); continue; }
            if (at >= text.Length) throw new Rejected();
            char escape = text[at++];
            if (escape == '"' || escape == '\\' || escape == '/') value.Append(escape);
            else if (escape == 'n') value.Append('\n');
            else if (escape == 'r') value.Append('\r');
            else if (escape == 't') value.Append('\t');
            else if (escape == 'b') value.Append('\b');
            else if (escape == 'f') value.Append('\f');
            else if (escape == 'u')
            {
                int code;
                if (at + 4 > text.Length || !int.TryParse(text.Substring(at, 4), NumberStyles.AllowHexSpecifier,
                                                          CultureInfo.InvariantCulture, out code))
                    throw new Rejected();
                value.Append((char)code);
                at += 4;
            }
            else throw new Rejected();
        }
    }

    // A request is one object whose members are all text, each name once. A line is taken
    // only if writing it again gives the same bytes, so it has one spelling.
    static SortedDictionary<string, object> ReadRequest(byte[] line)
    {
        string text = new UTF8Encoding(false, true).GetString(line);
        SortedDictionary<string, object> request = Members();
        int at = 0;
        if (text.Length < 2 || text[at++] != '{') throw new Rejected();
        if (text[at] == '}') at++;
        else
        {
            while (true)
            {
                string name = ReadString(text, ref at);
                if (request.ContainsKey(name) || at >= text.Length || text[at++] != ':') throw new Rejected();
                request.Add(name, ReadString(text, ref at));
                if (at >= text.Length) throw new Rejected();
                char next = text[at++];
                if (next == '}') break;
                if (next != ',') throw new Rejected();
            }
        }
        if (at != text.Length) throw new Rejected();
        byte[] again = Json(request);
        if (again.Length != line.Length) throw new Rejected();
        for (int i = 0; i < line.Length; i++) if (again[i] != line[i]) throw new Rejected();
        return request;
    }

    // ---- the key ----

    static bool Running(int process, long started)
    {
        try
        {
            using (Process other = Process.GetProcessById(process))
                return other.StartTime.ToFileTimeUtc() == started;
        }
        catch (ArgumentException) { return false; }
        catch (InvalidOperationException) { return false; }
        // A process that cannot be asked may be a helper: its key is left alone.
        catch (Exception) { return true; }
    }

    // Deletes keys left by helpers that were stopped by force. A key whose helper is still
    // running, in another window, is not touched. Nothing here can stop the helper starting.
    static void DeleteLeftKeys()
    {
        try
        {
            List<string> names = new List<string>();
            SafeNCryptProviderHandle provider;
            if (NCryptOpenStorageProvider(out provider, Store, 0) != 0) return;
            using (provider)
            {
                IntPtr state = IntPtr.Zero, entry;
                while (NCryptEnumKeys(provider, null, out entry, ref state, 0) == 0)
                {
                    string name = Marshal.PtrToStringUni(Marshal.ReadIntPtr(entry, 0));
                    NCryptFreeBuffer(entry);
                    if (name != null && name.StartsWith(Prefix, StringComparison.Ordinal)) names.Add(name);
                }
                if (state != IntPtr.Zero) NCryptFreeBuffer(state);
            }
            foreach (string name in names)
            {
                string[] parts = name.Substring(Prefix.Length).Split('-');
                int process;
                long started;
                if (parts.Length != 2
                    || !int.TryParse(parts[0], NumberStyles.None, CultureInfo.InvariantCulture, out process)
                    || !long.TryParse(parts[1], NumberStyles.None, CultureInfo.InvariantCulture, out started)
                    || Running(process, started)) continue;
                try { CngKey.Open(name, new CngProvider(Store), CngKeyOpenOptions.Silent).Delete(); }
                catch (Exception) { }
            }
        }
        catch (Exception) { }
    }

    static byte[] Sign(byte[] message)
    {
        if (!Unlocked()) throw new Rejected();
        byte[] hash;
        using (SHA256 sha = SHA256.Create()) hash = sha.ComputeHash(message);
        byte[] signature = new byte[64];
        int written;
        // Silent: Windows may show no window. A key that needs one is not this helper's.
        using (SafeNCryptKeyHandle handle = key.Handle)
            if (NCryptSignHash(handle, IntPtr.Zero, hash, hash.Length, signature, signature.Length,
                               out written, Silent) != 0 || written != 64) throw new Rejected();
        if (!check.VerifyData(message, signature)) throw new Rejected();
        return signature;
    }

    static void MakeKey()
    {
        using (Process self = Process.GetCurrentProcess())
        {
            // The secret a signature needs. It stays in this process: a program that opens
            // the key by its name does not have it.
            string secret = BitConverter.ToString(Random(32)).Replace("-", "");
            CngKeyCreationParameters parameters = new CngKeyCreationParameters();
            parameters.Provider = new CngProvider(Store);
            parameters.KeyUsage = CngKeyUsages.Signing;
            parameters.ExportPolicy = CngExportPolicies.None;
            parameters.Parameters.Add(new CngProperty(SecretProperty, Encoding.Unicode.GetBytes(secret + "\0"),
                                                      CngPropertyOptions.None));
            key = CngKey.Create(CngAlgorithm.ECDsaP256, Prefix + self.Id.ToString(CultureInfo.InvariantCulture)
                + "-" + self.StartTime.ToFileTimeUtc().ToString(CultureInfo.InvariantCulture), parameters);
        }
        // The store is the TPM's: only that one names a TPM as its platform.
        if (key.Provider.Provider != Store) throw new Rejected();
        byte[] platform = new byte[2048];
        int length;
        using (SafeNCryptProviderHandle provider = key.ProviderHandle)
            if (NCryptGetProperty(provider, "PCP_PLATFORM_TYPE", platform, platform.Length, out length, 0) != 0
                || !Encoding.Unicode.GetString(platform, 0, length).StartsWith("TPM-Version:", StringComparison.Ordinal))
                throw new Rejected();
        // The private key must not come out in any form.
        foreach (CngKeyBlobFormat form in new CngKeyBlobFormat[] {
            CngKeyBlobFormat.EccPrivateBlob, CngKeyBlobFormat.Pkcs8PrivateBlob,
            CngKeyBlobFormat.GenericPrivateBlob, CngKeyBlobFormat.OpaqueTransportBlob })
        {
            try { key.Export(form); }
            catch (CryptographicException) { continue; }
            throw new Rejected();
        }
        // The public key: eight bytes that say "P-256 public key, 32 bytes", then x and y.
        byte[] blob = key.Export(CngKeyBlobFormat.EccPublicBlob);
        if (blob.Length != 72 || BitConverter.ToInt32(blob, 0) != 0x31534345 || BitConverter.ToInt32(blob, 4) != 32)
            throw new Rejected();
        byte[] x = new byte[32], y = new byte[32];
        Array.Copy(blob, 8, x, 0, 32);
        Array.Copy(blob, 40, y, 0, 32);
        jwk = Members();
        jwk.Add("kty", "EC");
        jwk.Add("crv", "P-256");
        jwk.Add("x", B64(x));
        jwk.Add("y", B64(y));
        check = new ECDsaCng(CngKey.Import(blob, CngKeyBlobFormat.EccPublicBlob));
        check.HashAlgorithm = CngAlgorithm.Sha256;
        Sign(Random(32));
    }

    // ---- requests ----

    static string Text(SortedDictionary<string, object> request, string name)
    {
        object value;
        return request.TryGetValue(name, out value) ? (string)value : null;
    }

    // Thirty-two hexadecimal digits in five groups, and nothing else.
    static bool IsUuid(string id)
    {
        if (id == null || id.Length != 36) return false;
        for (int i = 0; i < 36; i++)
        {
            char c = id[i];
            bool dash = i == 8 || i == 13 || i == 18 || i == 23;
            if (dash ? c != '-' : !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')))
                return false;
        }
        return true;
    }

    static SortedDictionary<string, object> Reply(SortedDictionary<string, object> request)
    {
        string id = Text(request, "id"), operation = Text(request, "op");
        if (!Unlocked() || !IsUuid(id) || operation == null) throw new Rejected();
        SortedDictionary<string, object> reply = Members();
        reply.Add("id", id);
        if (operation == "public")
        {
            if (request.Count != 2) throw new Rejected();
            reply.Add("jwk", jwk);
            return reply;
        }
        if (operation == "addresses")
        {
            // What this build signs for, so the broker can tell a build made for other addresses.
            if (request.Count != 2) throw new Rejected();
            SortedDictionary<string, object> addresses = Members();
            foreach (KeyValuePair<string, bool> entry in Endpoints) addresses.Add(entry.Key, entry.Value);
            reply.Add("addresses", addresses);
            return reply;
        }
        string endpoint = Text(request, "endpoint"), nonce = Text(request, "nonce"), token = Text(request, "token");
        bool takesToken;
        if (operation != "proof" || endpoint == null || !Endpoints.TryGetValue(endpoint, out takesToken))
            throw new Rejected();
        foreach (string name in request.Keys)
            if (name != "id" && name != "op" && name != "endpoint" && name != "nonce" && name != "token")
                throw new Rejected();
        SortedDictionary<string, object> claims = Members();
        claims.Add("htm", "POST");
        claims.Add("htu", endpoint);
        claims.Add("iat", (long)(DateTime.UtcNow - new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds);
        claims.Add("jti", B64(Random(24)));
        if (nonce != null)
        {
            if (nonce.Length == 0 || nonce.Length > 256) throw new Rejected();
            foreach (char c in nonce) if (c < 33 || c > 126) throw new Rejected();
            claims.Add("nonce", nonce);
        }
        if (takesToken)
        {
            if (token == null || token.Length == 0 || token.Length > 16384) throw new Rejected();
            foreach (char c in token) if (c >= 128) throw new Rejected();
            using (SHA256 sha = SHA256.Create()) claims.Add("ath", B64(sha.ComputeHash(Encoding.ASCII.GetBytes(token))));
        }
        else if (token != null) throw new Rejected();
        SortedDictionary<string, object> header = Members();
        header.Add("typ", "dpop+jwt");
        header.Add("alg", "ES256");
        header.Add("jwk", jwk);
        string input = B64(Json(header)) + "." + B64(Json(claims));
        reply.Add("proof", input + "." + B64(Sign(Encoding.ASCII.GetBytes(input))));
        return reply;
    }

    // ---- the helper's life ----

    // Every way the helper ends by itself passes here, so that the key is deleted first.
    static void End(int code, string message)
    {
        lock (Gate)
        {
            if (key != null)
            {
                try { key.Delete(); } catch (Exception) { }
                key = null;
            }
            if (message != null)
            {
                try { Console.Error.WriteLine(message); } catch (Exception) { }
            }
            Environment.Exit(code);
        }
    }

    // Ctrl+C reaches every program in the window. The broker handles it and ends this
    // helper's input; the helper itself ignores it. Ctrl+Break, a closed window, a
    // sign-out and a shutdown are requests to stop, and give a few seconds, which is
    // enough to delete the key. Nothing is printed: nothing failed.
    static bool OnConsole(int signal)
    {
        if (signal == 0) return true;
        End(1, null);
        return false;
    }

    static void Watch()
    {
        while (true)
        {
            Thread.Sleep(250);
            if (!Unlocked()) End(1, "secure_signer_session_locked");
        }
    }

    static void Serve()
    {
        Stream input = new BufferedStream(Console.OpenStandardInput(), 4096);
        Stream output = Console.OpenStandardOutput();
        MemoryStream line = new MemoryStream();
        while (true)
        {
            int next = input.ReadByte();
            if (next < 0) return;
            if (next == 10)
            {
                if (line.Length == 0) throw new Rejected();
                byte[] reply = Json(Reply(ReadRequest(line.ToArray())));
                output.Write(reply, 0, reply.Length);
                output.WriteByte(10);
                output.Flush();
                line.SetLength(0);
            }
            else
            {
                if (line.Length >= 24576) throw new Rejected();
                line.WriteByte((byte)next);
            }
        }
    }

    static int Main()
    {
        try
        {
            handler = new ConsoleHandler(OnConsole);
            SetConsoleCtrlHandler(handler, true);
            if (!Unlocked()) throw new Rejected();
            DeleteLeftKeys();
            MakeKey();
            Thread watcher = new Thread(Watch);
            watcher.IsBackground = true;
            watcher.Start();
            Serve();
            End(0, null);
        }
        catch (Exception)
        {
            End(1, "secure_signer_unavailable");
        }
        return 1;
    }
}
