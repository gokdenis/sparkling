// Native askpass program. Only a matching host verification prompt can succeed.
using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

class Fingerprint {
    static int Main(string[] args) {
        string prompt = String.Join(" ", args);
        Match fp = Regex.Match(prompt, @"fingerprint is:? (SHA256:[A-Za-z0-9+/]{43})(?=[.\s]|$)");
        if (!fp.Success || !prompt.Contains("continue connecting")) return 1;
        string value = fp.Groups[1].Value;
        if (value == Environment.GetEnvironmentVariable("SPARK_APPROVED")) {
            Console.WriteLine(value);
        } else {
            File.WriteAllText(Environment.GetEnvironmentVariable("SPARK_CHALLENGE"), value, Encoding.ASCII);
            Console.WriteLine("no");
        }
        return 0;
    }
}
