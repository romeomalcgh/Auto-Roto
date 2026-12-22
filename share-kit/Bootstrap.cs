using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using Microsoft.Win32;

internal static class Setup {
    const string PythonVersion = "3.14.11";
    const string PythonSha256 = "6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae";
    const string PythonUrl = "https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe";
    static string Quote(string s) {
        if (s.IndexOf('"') >= 0 || s.IndexOf('\n') >= 0 || s.IndexOf('\r') >= 0)
            throw new ArgumentException("Unsupported quote or newline in a path.");
        int n = 0;
        for (int i = s.Length - 1; i >= 0 && s[i] == '\\'; i--) n++;
        return "\"" + s + new string('\\', n) + "\"";
    }
    static int Run(string app, string args) {
        using (var p = Process.Start(new ProcessStartInfo(app,args) { UseShellExecute=false })) {
            p.WaitForExit(); return p.ExitCode;
        }
    }
    static bool IsSupported(string path) {
        if (String.IsNullOrWhiteSpace(path) || !File.Exists(path) || path.IndexOf("\\WindowsApps\\", StringComparison.OrdinalIgnoreCase) >= 0) return false;
        try {
            var psi = new ProcessStartInfo(path,"-I -c \"import sys,sysconfig,tkinter; tkinter.Tcl().eval('info patchlevel'); assert sys.version_info[:2]==(3,14) and sysconfig.get_platform()=='win-amd64' and not sysconfig.get_config_var('Py_GIL_DISABLED')\"") {
                UseShellExecute=false, RedirectStandardOutput=true, RedirectStandardError=true
            };
            using (var p = Process.Start(psi)) { if (!p.WaitForExit(5000)) { p.Kill(); return false; } return p.ExitCode==0; }
        } catch { return false; }
    }
    static IEnumerable<string> Candidates(string managed) {
        yield return Path.Combine(managed,"python.exe");
        foreach (var hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine }) {
            string candidate=null;
            using (var root=RegistryKey.OpenBaseKey(hive,RegistryView.Registry64))
            using (var key=root.OpenSubKey(@"Software\Python\PythonCore\3.14\InstallPath")) {
                if (key!=null) {
                    candidate=key.GetValue("ExecutablePath") as string;
                    if (String.IsNullOrWhiteSpace(candidate)) {
                        string dir=key.GetValue("") as string;
                        if (!String.IsNullOrWhiteSpace(dir)) candidate=Path.Combine(dir,"python.exe");
                    }
                }
            }
            if (candidate!=null) yield return candidate;
        }
        foreach (var dir in (Environment.GetEnvironmentVariable("PATH") ?? "").Split(';')) {
            if (String.IsNullOrWhiteSpace(dir)) continue;
            string candidate=null;
            try { candidate=Path.Combine(dir.Trim('"'),"python.exe"); } catch (ArgumentException) {}
            if (candidate!=null) yield return candidate;
        }
    }
    static string FileSha256(string path) {
        using (var f=File.OpenRead(path)) using(var hash=SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    static void CheckWindows() {
        if (!Environment.Is64BitOperatingSystem || !String.Equals(Environment.GetEnvironmentVariable("PROCESSOR_ARCHITECTURE"),"AMD64",StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("This setup requires Windows x64 on an Intel or AMD PC.");
        if (Process.GetProcessesByName("Resolve").Length>0)
            throw new InvalidOperationException("Save and close DaVinci Resolve first; setup does not close it.");
    }
    static int Main(string[] args) {
        if (args.Length==1 && args[0]=="--version") {Console.WriteLine("AutoRoto Setup 1.2; Python fallback "+PythonVersion); return 0;}
        try {
            string mode=args.Length==0 ? "" : args[0];
            if (args.Length>1 || (mode!="" && mode!="--cpu" && mode!="--cuda"))
                throw new ArgumentException("Usage: Setup AutoRoto.exe [--cpu | --cuda]");
            CheckWindows();
            string bundle=AppDomain.CurrentDomain.BaseDirectory;
            string script=Path.Combine(bundle,"install.py");
            foreach (string relative in new[] {"install.py","model_check.py","requirements-pypi.txt","launch_resolve.py","README.txt","payload\\worker.py","payload\\engine.py","payload\\AutoRoto One-Click.setting","payload\\AutoRotoOneClick.ofx.bundle\\Contents\\Win64\\AutoRotoOneClick.ofx"})
                if (!File.Exists(Path.Combine(bundle,relative))) throw new FileNotFoundException("Missing package file: "+relative+". Extract the whole ZIP first.");
            string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"AutoRoto");
            var drive=new DriveInfo(Path.GetPathRoot(root));
            if (drive.AvailableFreeSpace<8L*1024*1024*1024)
                throw new InvalidOperationException("Keep at least 8 GB free on "+drive.Name+" before continuing.");
            Console.WriteLine("AutoRoto for DaVinci Resolve (Windows x64 / CPU or NVIDIA CUDA 13)");
            Console.WriteLine("First setup can download several GB from Python.org, PyPI, PyTorch, Hugging Face, and optionally Gyan FFmpeg.");
            Console.WriteLine("Needs 8 GB free disk space and internet. NVIDIA mode needs a recent driver; CPU mode needs no CUDA.");
            Console.WriteLine("Installs only for your account. No videos, project changes, or restart are performed.");
            Console.Write("Install or repair AutoRoto? [y/N] ");
            var yes=Console.ReadLine() ?? "";
            if (!yes.Equals("y",StringComparison.OrdinalIgnoreCase) && !yes.Equals("yes",StringComparison.OrdinalIgnoreCase)) return 0;
            string managed=Path.Combine(root,"runtime","Python314");
            string python=null;
            foreach(string candidate in Candidates(managed)) if (IsSupported(candidate)) { python=candidate; break; }
            if (python==null) {
                Console.WriteLine("[1/5] Downloading official Python "+PythonVersion+" (~32 MB)...");
                string downloadDir=Path.Combine(root,"downloads"); Directory.CreateDirectory(downloadDir);
                string installer=Path.Combine(downloadDir,"python-"+PythonVersion+"-amd64.exe");
                if (!File.Exists(installer) || FileSha256(installer)!=PythonSha256) {
                    string tmp=installer+"."+Guid.NewGuid().ToString("N")+".download";
                    ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
                    try {
                        using(var wc=new WebClient()) wc.DownloadFile(PythonUrl,tmp);
                        if (FileSha256(tmp)!=PythonSha256) throw new InvalidOperationException("Python download did not match the official checksum.");
                        if (File.Exists(installer)) File.Replace(tmp,installer,null); else File.Move(tmp,installer);
                    } finally { if (File.Exists(tmp)) File.Delete(tmp); }
                }
                Directory.CreateDirectory(Path.GetDirectoryName(managed));
                Console.WriteLine("Installing Python privately for AutoRoto...");
                int rc=Run(installer,"/passive InstallAllUsers=0 TargetDir="+Quote(managed)+" PrependPath=0 Include_launcher=0 InstallLauncherAllUsers=0 Include_pip=1 Include_doc=0 Include_test=0 Include_dev=0 Include_tcltk=1 Shortcuts=0 AssociateFiles=0");
                if (rc!=0 && rc!=3010) throw new InvalidOperationException("Python setup failed (exit "+rc+"). Re-run setup or install official Python 3.14 x64 for your account.");
                python=Path.Combine(managed,"python.exe");
                if (!IsSupported(python)) throw new InvalidOperationException("Managed Python was not found or is not standard Python 3.14 x64 with Tcl/Tk.");
            } else Console.WriteLine("[1/5] Standard Python 3.14 x64 found.");
            int code=Run(python,"-I "+Quote(script)+(mode=="" ? "" : " "+mode));
            if (code!=0) throw new InvalidOperationException("Runtime setup stopped (exit "+code+"). See the earlier error and retry.");
            return 0;
        } catch(Exception e) {
            Console.Error.WriteLine("AutoRoto setup stopped: "+e.Message);
            return 1;
        } finally {
            if (!Console.IsInputRedirected) { Console.WriteLine("Press Enter to close setup."); Console.ReadLine(); }
        }
    }
}

