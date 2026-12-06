#!/usr/bin/env python3

import argparse
import base64
import concurrent.futures as Futures
import hashlib
import importlib
import ipaddress
import json
import os
import platform
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime

if sys.version_info < (3, 6):
    sys.stderr.write("Origenie needs Python 3.6+ (you have %s)\n" % ".".join(map(str, sys.version_info[:3])))
    sys.exit(1)

try:
    import ssl
    HaveSslModule = True
except Exception:
    ssl = None
    HaveSslModule = False
try:
    import gzip
except Exception:
    gzip = None
try:
    import zlib
except Exception:
    zlib = None

__version__ = "1.0.0"
Version = __version__

Banner = r"""
 ▒█████   ██▀███   ██▓  ▄████ ▓█████  ███▄    █  ██▓▓█████
▒██▒  ██▒▓██ ▒ ██▒▓██▒ ██▒ ▀█▒▓█   ▀  ██ ▀█   █ ▓██▒▓█   ▀
▒██░  ██▒▓██ ░▄█ ▒▒██▒▒██░▄▄▄░▒███   ▓██  ▀█ ██▒▒██▒▒███
▒██   ██░▒██▀▀█▄  ░██░░▓█  ██▓▒▓█  ▄ ▓██▒  ▐▌██▒░██░▒▓█  ▄
░ ████▓▒░░██▓ ▒██▒░██░░▒▓███▀▒░▒████▒▒██░   ▓██░░██░░▒████▒
░ ▒░▒░▒░ ░ ▒▓ ░▒▓░░▓   ░▒   ▒ ░░ ▒░ ░░ ▒░   ▒ ▒ ░▓  ░░ ▒░ ░
  ░ ▒ ▒░   ░▒ ░ ▒░ ▒ ░  ░   ░  ░ ░  ░░ ░░   ░ ▒░ ▒ ░ ░ ░  ░
░ ░ ░ ▒    ░░   ░  ▒ ░░ ░   ░    ░      ░   ░ ░  ▒ ░   ░
    ░ ░     ░      ░        ░    ░  ░         ░  ░     ░  ░
"""

AsciiBanner = r"""
  ___  ____  ___ ____ _____ _   _ ___ _____
 / _ \|  _ \|_ _/ ___| ____| \ | |_ _| ____|
| | | | |_) || | |  _|  _| |  \| || ||  _|
| |_| |  _ < | | |_| | |___| |\  || || |___
 \___/|_| \_\___\____|_____|_| \_|___|_____|
"""


class Cfg:
    Color = True
    Ascii = False
    Verbose = 1
    Timeout = 7
    Threads = 40
    MaxCandidates = 80
    HttpBackend = "urllib"
    Agent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


class Pal:
    Reset = "\033[0m"
    Bold = "\033[1m"
    Dim = "\033[2m"
    Ital = "\033[3m"
    Red = "\033[38;5;203m"
    Green = "\033[38;5;84m"
    Yellow = "\033[38;5;221m"
    Blue = "\033[38;5;75m"
    Cyan = "\033[38;5;87m"
    Mag = "\033[38;5;177m"
    Pink = "\033[38;5;211m"
    Orange = "\033[38;5;215m"
    Grey = "\033[38;5;245m"
    White = "\033[38;5;255m"
    GradLine = ["\033[38;5;51m", "\033[38;5;45m", "\033[38;5;39m",
                "\033[38;5;75m", "\033[38;5;69m", "\033[38;5;105m",
                "\033[38;5;141m", "\033[38;5;177m", "\033[38;5;213m"]


IoLock = threading.Lock()


def IsAscii(S):
    try:
        S.encode("ascii")
        return True
    except Exception:
        return False


def Glyph(U, A):
    return A if Cfg.Ascii else U


def SubRun(Cmd, Timeout=30, Text=False, Input=None):
    Kw = {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "timeout": Timeout}
    if Text:
        Kw["universal_newlines"] = True
    if Input is not None:
        Kw["input"] = Input
    return subprocess.run(Cmd, **Kw)


def ReconfigureStdio():
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
        return
    except Exception:
        pass
    try:
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass


def EnableAnsi():
    if os.name != "nt":
        return
    try:
        import ctypes
        K = ctypes.windll.kernel32
        H = K.GetStdHandle(-11)
        Mode = ctypes.c_uint32()
        if K.GetConsoleMode(H, ctypes.byref(Mode)):
            K.SetConsoleMode(H, Mode.value | 0x0004)
    except Exception:
        pass


def WritableDir(Path):
    try:
        os.makedirs(Path, exist_ok=True)
        T = os.path.join(Path, ".wtest")
        with open(T, "w") as F:
            F.write("x")
        os.remove(T)
        return True
    except Exception:
        return False


def CacheDir():
    Sys = platform.system()
    if Sys == "Windows":
        Base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        P = os.path.join(Base, "origenie", "Cache")
    elif Sys == "Darwin":
        P = os.path.join(os.path.expanduser("~"), "Library", "Caches", "origenie")
    else:
        Base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
        P = os.path.join(Base, "origenie")
    if WritableDir(P):
        return P
    return os.path.join(tempfile.gettempdir(), "origenie-cache")


def Paint(Text, Code):
    if not Cfg.Color:
        return Text
    return f"{Code}{Text}{Pal.Reset}"


def Stamp():
    return Paint(datetime.now().strftime("%H:%M:%S"), Pal.Grey)


def Emit(Tag, TagColor, Msg, Level=1):
    if Cfg.Verbose < Level:
        return
    Bracket = Paint("[", Pal.Grey) + Paint(Tag, TagColor) + Paint("]", Pal.Grey)
    with IoLock:
        sys.stdout.write(f" {Stamp()} {Bracket} {Msg}\n")
        sys.stdout.flush()


def Info(Msg, Level=1):
    Emit("*", Pal.Blue, Msg, Level)


def Good(Msg, Level=1):
    Emit("+", Pal.Green, Paint(Msg, Pal.Green), Level)


def Hit(Msg, Level=1):
    if Cfg.Verbose < Level:
        return
    Flag = Paint("HIT", Pal.Bold + Pal.Green)
    Bracket = Paint("[", Pal.Grey) + Flag + Paint("]", Pal.Grey)
    with IoLock:
        sys.stdout.write(f" {Stamp()} {Bracket} {Paint(Msg, Pal.White)}\n")
        sys.stdout.flush()


def Warn(Msg, Level=1):
    Emit("!", Pal.Yellow, Paint(Msg, Pal.Yellow), Level)


def Fail(Msg, Level=1):
    Emit("x", Pal.Red, Paint(Msg, Pal.Red), Level)


def Step(Msg, Level=1):
    Emit(">", Pal.Mag, Paint(Msg, Pal.Mag + Pal.Bold), Level)


def Sub(Msg, Level=2):
    if Cfg.Verbose < Level:
        return
    Branch = "-" if Cfg.Ascii else "└─"
    with IoLock:
        sys.stdout.write(f"          {Paint(Branch, Pal.Grey)} {Paint(Msg, Pal.Grey)}\n")
        sys.stdout.flush()


def ShowBanner():
    if Cfg.Verbose < 1:
        return
    Src = AsciiBanner if Cfg.Ascii else Banner
    Lines = Src.split("\n")
    Out = []
    Idx = 0
    for Ln in Lines:
        if Ln.strip() == "":
            Out.append(Ln)
            continue
        Color = Pal.GradLine[Idx % len(Pal.GradLine)] if Cfg.Color else ""
        Reset = Pal.Reset if Cfg.Color else ""
        Out.append(f"{Color}{Ln}{Reset}")
        Idx += 1
    print("\n".join(Out))
    Tag = Paint("Origin IP Recon", Pal.Grey + Pal.Ital)
    Ver = Paint(f"v{Version}", Pal.Cyan)
    Dot = Glyph("·", "-")
    print(f"      {Ver}  {Tag}  {Paint(Dot, Pal.Grey)} {Paint('Zero Dpendency ' + Dot + ' Open Source ' + Dot + ' By JF', Pal.Grey)}\n")


def Hdr(Title):
    if Cfg.Verbose < 1:
        return
    if Cfg.Ascii:
        Bar = "-" * (len(Title) + 6)
        print()
        print(Paint(f"+{Bar}+", Pal.Blue))
        print(Paint("|", Pal.Blue) + Paint(f"   {Title}   ", Pal.Bold + Pal.Cyan) + Paint("|", Pal.Blue))
        print(Paint(f"+{Bar}+", Pal.Blue))
        return
    Bar = "━" * (len(Title) + 6)
    print()
    print(Paint(f"┏{Bar}┓", Pal.Blue))
    print(Paint("┃", Pal.Blue) + Paint(f"   {Title}   ", Pal.Bold + Pal.Cyan) + Paint("┃", Pal.Blue))
    print(Paint(f"┗{Bar}┛", Pal.Blue))


def Bar(Pct, Width=22):
    Filled = int(round(Pct / 100 * Width))
    if Pct >= 70:
        Col = Pal.Green
    elif Pct >= 45:
        Col = Pal.Yellow
    else:
        Col = Pal.Orange
    Full, Empty = Glyph("█", "#"), Glyph("░", "-")
    return Paint(Full * Filled, Col) + Paint(Empty * (Width - Filled), Pal.Grey)


class Spin:
    Frames = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
    AsciiFrames = "|/-\\"

    def __init__(self, Label):
        self.Label = Label
        self.Run = False
        self.Th = None

    def __enter__(self):
        if Cfg.Verbose < 1 or not sys.stdout.isatty():
            Info(self.Label)
            return self
        self.Run = True
        self.Th = threading.Thread(target=self.Loop, daemon=True)
        self.Th.start()
        return self

    def Loop(self):
        I = 0
        Frames = self.AsciiFrames if Cfg.Ascii else self.Frames
        while self.Run:
            Fr = Paint(Frames[I % len(Frames)], Pal.Cyan)
            with IoLock:
                sys.stdout.write(f"\r {Stamp()} {Fr} {Paint(self.Label, Pal.Grey)}   ")
                sys.stdout.flush()
            I += 1
            time.sleep(0.08)

    def __exit__(self, *A):
        if self.Run:
            self.Run = False
            self.Th.join(timeout=0.3)
            with IoLock:
                sys.stdout.write("\r" + " " * (len(self.Label) + 32) + "\r")
                sys.stdout.flush()


# Interrupt
class Ctl:
    Stop = threading.Event()


class ScanAbort(Exception):
    def __init__(self, Save, Report=None):
        super().__init__("scan aborted")
        self.Save = Save
        self.Report = Report


def InterruptMenu(Label):
    print()
    Warn(f"paused during: {Label}")
    if not sys.stdin.isatty():
        return "s"
    print(f"   {Paint('c', Pal.Cyan)}  continue scan        {Paint('k', Pal.Cyan)}  skip this phase")
    print(f"   {Paint('s', Pal.Cyan)}  save partial & quit  {Paint('q', Pal.Cyan)}  quit without saving")
    try:
        return Prompt("choice", Default="s", Choices=["c", "k", "s", "q"])
    except KeyboardInterrupt:
        print()
        return "q"


def Phase(Label, Fn):
    while True:
        try:
            return Fn()
        except KeyboardInterrupt:
            Ctl.Stop.set()
            Act = InterruptMenu(Label)
            if Act == "c":
                Ctl.Stop.clear()
                Info(f"resuming {Label}")
                continue
            if Act == "k":
                Ctl.Stop.clear()
                Warn(f"skipped {Label}")
                return None
            raise ScanAbort(Save=(Act == "s"))


def RunPool(Fn, Items, Workers, OnResult=None):
    Out = []
    Items = list(Items)
    if not Items:
        return Out
    Ex = Futures.ThreadPoolExecutor(max_workers=max(1, min(Workers, len(Items))))
    try:
        FutMap = {Ex.submit(Fn, It): It for It in Items}
        for F in Futures.as_completed(FutMap):
            if Ctl.Stop.is_set():
                break
            It = FutMap[F]
            try:
                R = F.result()
            except Exception:
                R = None
            Out.append((It, R))
            if OnResult:
                OnResult(It, R)
    except KeyboardInterrupt:
        Ctl.Stop.set()
        raise
    finally:
        try:
            Ex.shutdown(wait=False, cancel_futures=True)
        except TypeError:
            Ex.shutdown(wait=False)
    return Out


# Hashing
def Murmur3(Data, Seed=0):
    C1 = 0xcc9e2d51
    C2 = 0x1b873593
    Length = len(Data)
    H1 = Seed
    Rounded = Length & 0xfffffffc
    for I in range(0, Rounded, 4):
        K1 = (Data[I] & 0xff) | ((Data[I + 1] & 0xff) << 8) | ((Data[I + 2] & 0xff) << 16) | (Data[I + 3] << 24)
        K1 = (K1 * C1) & 0xffffffff
        K1 = ((K1 << 15) | (K1 >> 17)) & 0xffffffff
        K1 = (K1 * C2) & 0xffffffff
        H1 ^= K1
        H1 = ((H1 << 13) | (H1 >> 19)) & 0xffffffff
        H1 = (H1 * 5 + 0xe6546b64) & 0xffffffff
    K1 = 0
    Tail = Length & 0x03
    if Tail == 3:
        K1 = (Data[Rounded + 2] & 0xff) << 16
    if Tail >= 2:
        K1 |= (Data[Rounded + 1] & 0xff) << 8
    if Tail >= 1:
        K1 |= (Data[Rounded] & 0xff)
        K1 = (K1 * C1) & 0xffffffff
        K1 = ((K1 << 15) | (K1 >> 17)) & 0xffffffff
        K1 = (K1 * C2) & 0xffffffff
        H1 ^= K1
    H1 ^= Length
    H1 ^= (H1 >> 16)
    H1 = (H1 * 0x85ebca6b) & 0xffffffff
    H1 ^= (H1 >> 13)
    H1 = (H1 * 0xc2b2ae35) & 0xffffffff
    H1 ^= (H1 >> 16)
    if H1 >= 0x80000000:
        H1 -= 0x100000000
    return H1


def FaviconHash(Raw):
    if not Raw:
        return None
    return Murmur3(base64.encodebytes(Raw))


# CDN Ranges
CdnRanges = {
    "Cloudflare": [],
    "Akamai": ["23.32.0.0/11", "23.192.0.0/11", "104.64.0.0/10", "184.24.0.0/13", "2.16.0.0/13"],
    "Fastly": ["151.101.0.0/16", "199.232.0.0/16", "23.235.32.0/20", "140.248.64.0/18"],
    "CloudFront": ["13.32.0.0/15", "13.224.0.0/14", "52.84.0.0/15", "54.182.0.0/16", "54.192.0.0/16", "99.84.0.0/16", "205.251.192.0/19"],
    "Incapsula": ["199.83.128.0/21", "198.143.32.0/19", "149.126.72.0/21", "45.60.0.0/16", "45.64.64.0/22"],
    "Sucuri": ["192.88.134.0/23", "185.93.228.0/22", "66.248.200.0/22", "208.109.0.0/22"],
    "StackPath": ["151.139.0.0/16", "205.185.208.0/20"],
    "Google": ["34.64.0.0/10", "35.184.0.0/13", "130.211.0.0/22", "35.190.0.0/17"],
    "Azure": ["13.64.0.0/11", "20.33.0.0/16", "20.36.0.0/14", "40.64.0.0/10"],
}

CdnNets = {}


def LoadCdnRanges():
    Live = []
    for Url in ("https://www.cloudflare.com/ips-v4", "https://www.cloudflare.com/ips-v6"):
        try:
            Body = HttpGet(Url, Timeout=8, Retries=2)
            if Body:
                Live += [L.strip() for L in Body.decode("utf-8", "ignore").splitlines() if L.strip()]
        except Exception:
            pass
    if not Live:
        Live = ["173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22",
                "141.101.64.0/18", "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20",
                "197.234.240.0/22", "198.41.128.0/17", "162.158.0.0/15", "104.16.0.0/13",
                "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22"]
    CdnRanges["Cloudflare"] = Live
    for Name, Cidrs in CdnRanges.items():
        for Cidr in Cidrs:
            try:
                CdnNets.setdefault(Name, []).append(ipaddress.ip_network(Cidr, strict=False))
            except Exception:
                pass


def CdnOwner(Ip):
    try:
        Addr = ipaddress.ip_address(Ip)
    except Exception:
        return None
    for Name, Nets in CdnNets.items():
        for Net in Nets:
            if Addr.version == Net.version and Addr in Net:
                return Name
    return None


def IsRoutable(Ip):
    try:
        Addr = ipaddress.ip_address(Ip)
    except Exception:
        return False
    return not (Addr.is_private or Addr.is_loopback or Addr.is_reserved or Addr.is_multicast or Addr.is_unspecified or Addr.is_link_local)


def CurlFetch(Url, Timeout, Insecure, HostHeader=None):
    for Cmd in (["curl", "-fsSL", "--max-time", str(Timeout), "--retry", "1", "-A", Cfg.Agent],
                ["wget", "-qO-", "--timeout", str(Timeout), "--tries", "1", "-U", Cfg.Agent]):
        if not shutil.which(Cmd[0]):
            continue
        Cmd = list(Cmd)
        if Cmd[0] == "curl":
            if Insecure:
                Cmd.append("-k")
            if HostHeader:
                Cmd += ["-H", f"Host: {HostHeader}"]
            Cmd.append(Url)
        else:
            if Insecure:
                Cmd.append("--no-check-certificate")
            if HostHeader:
                Cmd += ["--header", f"Host: {HostHeader}"]
            Cmd.append(Url)
        try:
            R = SubRun(Cmd, Timeout=Timeout + 10)
            if R.returncode == 0 and R.stdout:
                return R.stdout
        except Exception:
            continue
    return None


def HttpSimple(Url, Timeout=None, HostHeader=None):
    Timeout = Timeout or Cfg.Timeout
    if Cfg.HttpBackend in ("curl", "wget"):
        Body = CurlFetch(Url, Timeout, True, HostHeader)
        if Body is not None:
            return Body
    if HaveSslModule or Url.startswith("http://"):
        try:
            Req = urllib.request.Request(Url, headers={"User-Agent": Cfg.Agent, "Accept": "*/*", "Accept-Encoding": "identity"})
            if HostHeader:
                Req.add_header("Host", HostHeader)
            if HaveSslModule:
                Ctx = ssl.create_default_context()
                Ctx.check_hostname = False
                Ctx.verify_mode = ssl.CERT_NONE
                with urllib.request.urlopen(Req, timeout=Timeout, context=Ctx) as Resp:
                    return Resp.read()
            with urllib.request.urlopen(Req, timeout=Timeout) as Resp:
                return Resp.read()
        except Exception:
            pass
    Body = CurlFetch(Url, Timeout, True, HostHeader)
    if Body is not None:
        return Body
    raise IOError(f"fetch failed: {Url}")


def HttpGet(Url, Timeout=15, Retries=2, Verify=True):
    if Cfg.HttpBackend in ("curl", "wget"):
        Body = CurlFetch(Url, Timeout, not Verify)
        if Body is not None:
            return Body
    Last = None
    for Attempt in range(max(1, Retries)):
        try:
            Req = urllib.request.Request(Url, headers={"User-Agent": Cfg.Agent, "Accept": "*/*",
                                                       "Accept-Encoding": "gzip, deflate, identity"})
            if HaveSslModule:
                Ctx = ssl.create_default_context()
                if not Verify:
                    Ctx.check_hostname = False
                    Ctx.verify_mode = ssl.CERT_NONE
                Resp = urllib.request.urlopen(Req, timeout=Timeout, context=Ctx)
            else:
                Resp = urllib.request.urlopen(Req, timeout=Timeout)
            with Resp:
                Data = Resp.read()
                Enc = (Resp.headers.get("Content-Encoding") or "").lower()
                if "gzip" in Enc and gzip:
                    Data = gzip.decompress(Data)
                elif "deflate" in Enc and zlib:
                    try:
                        Data = zlib.decompress(Data)
                    except Exception:
                        Data = zlib.decompress(Data, -zlib.MAX_WBITS)
                return Data
        except Exception as E:
            Last = E
            time.sleep(0.5 * (Attempt + 1))
    Body = CurlFetch(Url, Timeout, not Verify)
    if Body is not None:
        return Body
    if Last:
        raise Last
    return None


# DNS Backend
HaveDns = False
try:
    import dns.resolver
    import dns.zone
    import dns.query
    HaveDns = True
except Exception:
    HaveDns = False

HaveDig = shutil.which("dig") is not None
HaveSsl = shutil.which("openssl") is not None


def PyResolvers():
    Out = []
    try:
        with open("/etc/resolv.conf") as F:
            for Ln in F:
                if Ln.strip().startswith("nameserver"):
                    Out.append(Ln.split()[1])
    except Exception:
        pass
    for R in ("1.1.1.1", "8.8.8.8"):
        if R not in Out:
            Out.append(R)
    return Out[:3]


def DnsNameEncode(Name):
    Out = b""
    for L in Name.rstrip(".").split("."):
        B = L.encode("idna") if not IsAscii(L) else L.encode()
        Out += bytes([len(B)]) + B
    return Out + b"\x00"


def DnsNameParse(Msg, Pos):
    Labels = []
    Jumped = False
    End = Pos
    while True:
        L = Msg[Pos]
        if L == 0:
            Pos += 1
            if not Jumped:
                End = Pos
            break
        if L & 0xC0 == 0xC0:
            Ptr = struct.unpack("!H", Msg[Pos:Pos + 2])[0] & 0x3FFF
            if not Jumped:
                End = Pos + 2
            Jumped = True
            Pos = Ptr
            continue
        Pos += 1
        Labels.append(Msg[Pos:Pos + L].decode("ascii", "ignore"))
        Pos += L
    return ".".join(Labels), End


DnsTypes = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "MX": 15, "TXT": 16, "AAAA": 28, "SRV": 33, "CAA": 257}


def PyDnsQuery(Name, RType, Timeout=5):
    Q = DnsTypes.get(RType.upper())
    if not Q:
        return []
    Tid = random.randint(0, 65535)
    Pkt = struct.pack("!HHHHHH", Tid, 0x0100, 1, 0, 0, 0) + DnsNameEncode(Name) + struct.pack("!HH", Q, 1)
    for R in PyResolvers():
        Data = None
        try:
            S = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            S.settimeout(Timeout)
            S.sendto(Pkt, (R, 53))
            Data, _ = S.recvfrom(4096)
            S.close()
        except Exception:
            Data = None
        if not Data or (Data[2] & 0x02):
            try:
                S = socket.create_connection((R, 53), timeout=Timeout)
                S.sendall(struct.pack("!H", len(Pkt)) + Pkt)
                Ln = struct.unpack("!H", S.recv(2))[0]
                Data = b""
                while len(Data) < Ln:
                    Chunk = S.recv(Ln - len(Data))
                    if not Chunk:
                        break
                    Data += Chunk
                S.close()
            except Exception:
                continue
        if not Data or len(Data) < 12:
            continue
        Ancount = struct.unpack("!H", Data[6:8])[0]
        Pos = 12
        _, Pos = DnsNameParse(Data, Pos)
        Pos += 4
        Out = []
        for _ in range(Ancount):
            _, Pos = DnsNameParse(Data, Pos)
            T, C, Ttl, Rdlen = struct.unpack("!HHIH", Data[Pos:Pos + 10])
            Pos += 10
            Rd = Data[Pos:Pos + Rdlen]
            RdataEnd = Pos + Rdlen
            try:
                if T == 1:
                    Out.append(socket.inet_ntop(socket.AF_INET, Rd))
                elif T == 28:
                    Out.append(socket.inet_ntop(socket.AF_INET6, Rd))
                elif T in (2, 5):
                    Out.append(DnsNameParse(Data, Pos)[0] + ".")
                elif T == 15:
                    Pref = struct.unpack("!H", Rd[:2])[0]
                    Out.append(f"{Pref} {DnsNameParse(Data, Pos + 2)[0]}.")
                elif T == 16:
                    Txt = b""; P = 0
                    while P < len(Rd):
                        Ln = Rd[P]; P += 1
                        Txt += Rd[P:P + Ln]; P += Ln
                    Out.append(Txt.decode("utf-8", "ignore"))
                elif T == 6:
                    Mn, P2 = DnsNameParse(Data, Pos)
                    Rn, P3 = DnsNameParse(Data, P2)
                    Ser, Ref, Ret, Exp, Min = struct.unpack("!IIIII", Data[P3:P3 + 20])
                    Out.append(f"{Mn}. {Rn}. {Ser} {Ref} {Ret} {Exp} {Min}")
                elif T == 257:
                    Flags = Rd[0]; Tl = Rd[1]
                    Out.append(f'{Flags} {Rd[2:2 + Tl].decode()} "{Rd[2 + Tl:].decode("utf-8", "ignore")}"')
                elif T == 33:
                    Pr, W, Pt = struct.unpack("!HHH", Rd[:6])
                    Out.append(f"{Pr} {W} {Pt} {DnsNameParse(Data, Pos + 6)[0]}.")
            except Exception:
                pass
            Pos = RdataEnd
        if Out:
            return Out
    return []


def DigQuery(Name, RType):
    if not HaveDig:
        return []
    try:
        Out = SubRun(["dig", "+short", "+time=3", "+tries=1", Name, RType], Timeout=Cfg.Timeout + 3, Text=True)
        return [L.strip() for L in Out.stdout.splitlines() if L.strip()]
    except Exception:
        return []


def DnsQuery(Name, RType):
    if HaveDns:
        try:
            Ans = dns.resolver.resolve(Name, RType, lifetime=Cfg.Timeout)
            Vals = []
            for R in Ans:
                if RType == "TXT" and hasattr(R, "strings"):
                    Vals.append(b"".join(R.strings).decode("utf-8", "ignore"))
                else:
                    Vals.append(R.to_text().strip('"'))
            return Vals
        except Exception:
            pass
    Raw = DigQuery(Name, RType)
    if RType == "TXT":
        Raw = [R.strip('"').replace('" "', '') for R in Raw]
    if Raw:
        return Raw
    Py = PyDnsQuery(Name, RType, Timeout=Cfg.Timeout)
    if Py:
        return Py
    if RType in ("A", "AAAA"):
        Fam = socket.AF_INET if RType == "A" else socket.AF_INET6
        try:
            return sorted({It[4][0].split("%")[0] for It in socket.getaddrinfo(Name, None, Fam)})
        except Exception:
            return []
    return []


def ResolveHost(Host):
    if Ctl.Stop.is_set():
        return []
    Ips = []
    for RType in ("A", "AAAA"):
        for V in DnsQuery(Host, RType):
            V = V.rstrip(".").split("%")[0]
            try:
                ipaddress.ip_address(V)
                Ips.append(V)
            except Exception:
                pass
    if not Ips:
        for Fam in (socket.AF_INET, socket.AF_INET6):
            try:
                for It in socket.getaddrinfo(Host, None, Fam):
                    Ips.append(It[4][0].split("%")[0])
            except Exception:
                pass
    return sorted(set(Ips))


def ReverseDns(Ip):
    try:
        return socket.gethostbyaddr(Ip)[0]
    except Exception:
        return None

def ReverseIpLookup(Ip):
    Domains = set()
    try:
        Ver = ipaddress.ip_address(Ip).version
    except Exception:
        Ver = 4
    try:
        Text = HttpSimple(f"https://api.hackertarget.com/reverseiplookup/?q={Ip}", Timeout=12).decode("utf-8", "ignore")
        Low = Text.lower()
        if "error" not in Low and "api count exceeded" not in Low and "no records" not in Low and "invalid" not in Low:
            for Ln in Text.splitlines():
                H = CleanName(Ln.strip())
                if H and ValidHost(H):
                    Domains.add(H)
    except Exception:
        pass
    try:
        Kind = "IPv4" if Ver == 4 else "IPv6"
        Data = json.loads(HttpSimple(f"https://otx.alienvault.com/api/v1/indicators/{Kind}/{Ip}/passive_dns", Timeout=15).decode("utf-8", "ignore"))
        for Row in Data.get("passive_dns", []):
            H = CleanName(Row.get("hostname", ""))
            if H and ValidHost(H):
                Domains.add(H)
    except Exception:
        pass
    try:
        Html = HttpSimple(f"https://rapiddns.io/sameip/{Ip}?full=1", Timeout=15).decode("utf-8", "ignore")
        for M in re.findall(r"<td>\s*([a-z0-9_.\-]+\.[a-z]{2,})\s*</td>", Html, re.I):
            H = CleanName(M)
            if H and ValidHost(H):
                Domains.add(H)
    except Exception:
        pass
    try:
        Data = json.loads(HttpSimple(f"https://urlscan.io/api/v1/search/?q=page.ip:{Ip}&size=50", Timeout=15).decode("utf-8", "ignore"))
        for Row in Data.get("results", []):
            H = CleanName(Row.get("page", {}).get("domain", ""))
            if H and ValidHost(H):
                Domains.add(H)
    except Exception:
        pass
    return sorted(Domains)[:200]


def ServiceLabel(Real=None, Rev="", AsnOrg=""):
    Bits = []
    H = (Real or {}).get("Headers", {}) or {}
    Srv = (H.get("server") or "").strip()
    Pow = (H.get("x-powered-by") or "").strip()
    if Srv:
        Bits.append(Srv)
    if Pow and Pow.lower() not in Srv.lower():
        Bits.append(Pow)
    Hay = (Srv + " " + Pow + " " + ((Real or {}).get("Title") or "")).lower()
    for Tok, Label in (("plesk", "Plesk"), ("cpanel", "cPanel"), ("whm", "WHM"), ("webmin", "Webmin"),
                       ("directadmin", "DirectAdmin"), ("litespeed", "LiteSpeed"), ("openresty", "OpenResty"),
                       ("gunicorn", "Gunicorn"), ("cloudflare", "Cloudflare"), ("amazons3", "S3"), ("awselb", "AWS ELB")):
        if Tok in Hay and Label not in Bits:
            Bits.append(Label)
    R = (Rev or "").lower()
    for Suff, Label in (("linodeusercontent.com", "Linode"), ("vultrusercontent.com", "Vultr"),
                        ("compute.amazonaws.com", "AWS EC2"), ("cloudfront.net", "CloudFront"),
                        ("1e100.net", "Google"), ("googleusercontent.com", "Google Cloud"),
                        ("azurewebsites.net", "Azure"), ("cloudapp.azure.com", "Azure"),
                        ("your-server.de", "Hetzner"), ("hetzner.de", "Hetzner"),
                        ("ovh.net", "OVH"), ("contaboserver.net", "Contabo"), ("digitalocean.com", "DigitalOcean")):
        if Suff in R and Label not in Bits:
            Bits.append(Label)
    return ", ".join(Bits[:4])


def IpAssociations(Ip, Real=None, Rev="", AsnOrg=""):
    Domains = set(ReverseIpLookup(Ip))
    try:
        for San in ((Real or {}).get("Cert") or {}).get("Sans", []):
            H = CleanName(San)
            if H and ValidHost(H):
                Domains.add(H)
    except Exception:
        pass
    return {"Domains": sorted(Domains)[:200], "Service": ServiceLabel(Real, Rev, AsnOrg), "Ptr": Rev}

def AsnLookup(Ip):
    try:
        Addr = ipaddress.ip_address(Ip)
    except Exception:
        return None
    if Addr.version == 4:
        Rev = ".".join(reversed(Ip.split("."))) + ".origin.asn.cymru.com"
    else:
        Rev = ".".join(reversed(Addr.exploded.replace(":", ""))) + ".origin6.asn.cymru.com"
    Txt = DnsQuery(Rev, "TXT")
    if not Txt:
        return None
    Parts = [P.strip() for P in Txt[0].split("|")]
    if len(Parts) < 3:
        return None
    Asn = Parts[0].split()[0]
    Name = ""
    NameTxt = DnsQuery(f"AS{Asn}.asn.cymru.com", "TXT")
    if NameTxt:
        NParts = NameTxt[0].split("|")
        if NParts:
            Name = NParts[-1].strip()
    return {"Asn": Asn, "Prefix": Parts[1], "Cc": Parts[2], "Org": Name}


# Optional deps bootstrap (enhancements only)
def IsTermux():
    return bool(os.environ.get("TERMUX_VERSION")) or "com.termux" in os.environ.get("PREFIX", "")


def LinuxDistro():
    Id, Like = "", ""
    try:
        with open("/etc/os-release") as F:
            for Ln in F:
                if Ln.startswith("ID="):
                    Id = Ln.split("=", 1)[1].strip().strip('"').lower()
                elif Ln.startswith("ID_LIKE="):
                    Like = Ln.split("=", 1)[1].strip().strip('"').lower()
    except Exception:
        pass
    return Id, Like


def PrivPrefix():
    if os.name == "nt" or platform.system() == "Darwin" or IsTermux():
        return []
    try:
        if os.geteuid() == 0:
            return []
    except AttributeError:
        pass
    if shutil.which("sudo"):
        return ["sudo"]
    if shutil.which("doas"):
        return ["doas"]
    return None


def SystemPkgSpec():
    if IsTermux():
        return (["pkg", "install", "-y"], "dnsutils", "openssl")
    Sys = platform.system()
    if Sys == "Darwin":
        return (["brew", "install"], "bind", "openssl") if shutil.which("brew") else None
    if Sys == "FreeBSD":
        return (["pkg", "install", "-y"], "bind-tools", "openssl")
    if Sys == "Windows":
        if shutil.which("choco"):
            return (["choco", "install", "-y"], None, "openssl")
        if shutil.which("scoop"):
            return (["scoop", "install"], None, "openssl")
        if shutil.which("winget"):
            return (["winget", "install", "--silent"], None, "ShiningLight.OpenSSL")
        return None
    if Sys != "Linux":
        return None
    Id, Like = LinuxDistro()
    Both = Id + " " + Like
    if any(W in Both for W in ("debian", "ubuntu", "kali", "mint", "pop", "raspbian", "zorin", "elementary")):
        return (["apt-get", "install", "-y"], "dnsutils", "openssl")
    if any(W in Both for W in ("fedora", "rhel", "centos", "rocky", "almalinux", "ol", "amzn")):
        Mgr = "dnf" if shutil.which("dnf") else "yum"
        return ([Mgr, "install", "-y"], "bind-utils", "openssl")
    if any(W in Both for W in ("arch", "manjaro", "endeavouros", "garuda", "artix")):
        return (["pacman", "-S", "--noconfirm"], "bind", "openssl")
    if "suse" in Both:
        return (["zypper", "--non-interactive", "install"], "bind-utils", "openssl")
    if "alpine" in Both:
        return (["apk", "add"], "bind-tools", "openssl")
    if "void" in Both:
        return (["xbps-install", "-y"], "bind-utils", "openssl")
    if "gentoo" in Both:
        return (["emerge", "--noreplace"], "net-dns/bind-tools", "dev-libs/openssl")
    for Mgr in ("apt-get", "dnf", "yum", "pacman", "apk", "zypper", "xbps-install"):
        if shutil.which(Mgr):
            if Mgr == "pacman":
                return (["pacman", "-S", "--noconfirm"], "bind", "openssl")
            if Mgr == "apk":
                return (["apk", "add"], "bind-tools", "openssl")
            if Mgr == "zypper":
                return (["zypper", "--non-interactive", "install"], "bind-utils", "openssl")
            if Mgr == "xbps-install":
                return (["xbps-install", "-y"], "bind-utils", "openssl")
            return ([Mgr, "install", "-y"], "dnsutils" if Mgr == "apt-get" else "bind-utils", "openssl")
    return None


def RefreshBackends():
    global HaveDns, HaveDig, HaveSsl, dns
    try:
        dns = importlib.import_module("dns")
        importlib.import_module("dns.resolver")
        importlib.import_module("dns.zone")
        importlib.import_module("dns.query")
        HaveDns = True
    except Exception:
        HaveDns = False
    HaveDig = shutil.which("dig") is not None
    HaveSsl = shutil.which("openssl") is not None


def DepsMissing():
    Miss = []
    if not HaveDns and not HaveDig:
        Miss.append("dns")
    if not HaveSsl:
        Miss.append("openssl")
    return Miss


def PipInstallDnspython():
    try:
        R = SubRun([sys.executable, "-m", "pip", "--version"], Timeout=20)
        if R.returncode != 0:
            raise Exception("no pip")
    except Exception:
        try:
            SubRun([sys.executable, "-m", "ensurepip", "--upgrade"], Timeout=90)
        except Exception:
            return False
    Base = [sys.executable, "-m", "pip", "install"]
    for Cmd in (Base + ["--user", "dnspython"],
                Base + ["--user", "--break-system-packages", "dnspython"],
                Base + ["dnspython"]):
        try:
            R = SubRun(Cmd, Timeout=240, Text=True)
            if R.returncode == 0:
                return True
        except Exception:
            continue
    return False


def RunSysInstall(Pkgs):
    Spec = SystemPkgSpec()
    if not Spec:
        Info("no supported package manager found - optional tools left as-is")
        return False
    Argv, DigPkg, SslPkg = Spec
    Want = []
    if "dns" in Pkgs and DigPkg:
        Want.append(DigPkg)
    if "openssl" in Pkgs and SslPkg:
        Want.append(SslPkg)
    if not Want:
        return True
    Priv = PrivPrefix()
    if Priv is None:
        Info(f"system install needs root - optional: {' '.join(Argv + Want)}")
        return False
    Cmd = Priv + Argv + Want
    Info(f"running: {Paint(' '.join(Cmd), Pal.Grey)}")
    try:
        return subprocess.run(Cmd, timeout=900).returncode == 0
    except Exception as E:
        Fail(f"system install failed: {E}")
        return False


def OfferDeps(Auto=False):
    Miss = DepsMissing()
    if not Miss:
        return
    Names = {"dns": "dnspython / dig (faster DNS + AXFR)", "openssl": "openssl (richer cert parsing)"}
    print()
    Info("optional enhancements available: " + ", ".join(Names[M] for M in Miss))
    print(Paint("    not required - Origenie has a built-in DNS resolver and cert parser.", Pal.Grey))
    if not Auto:
        if not sys.stdin.isatty():
            return
        try:
            Want = Prompt("install these optional extras now? (auto-detects your OS)", Default="n", Choices=["y", "n"])
        except KeyboardInterrupt:
            return
        if Want != "y":
            return
    if "dns" in Miss:
        with Spin("installing dnspython via pip"):
            Ok = PipInstallDnspython()
        RefreshBackends()
        if Ok and HaveDns:
            Good("dnspython installed")
    Still = DepsMissing()
    if Still:
        with Spin("installing system packages (may prompt for sudo)"):
            RunSysInstall(Still)
        RefreshBackends()


# Self-doctor
def DetectHttpBackend():
    if HaveSslModule:
        try:
            Ctx = ssl.create_default_context()
            with urllib.request.urlopen("https://example.com", timeout=6, context=Ctx) as R:
                R.read(64)
            return "urllib"
        except Exception:
            pass
    for Tool in ("curl", "wget"):
        if shutil.which(Tool):
            return Tool
    return "none"


def SelfCheck(Fix=False):
    Health = {}
    Health["python"] = ".".join(map(str, sys.version_info[:3]))
    Health["os"] = platform.system() + " " + (platform.release() or "")
    Health["ssl_module"] = HaveSslModule
    Backend = DetectHttpBackend()
    Cfg.HttpBackend = Backend if Backend != "none" else "urllib"
    Health["http_backend"] = Backend
    try:
        Ok = bool(PyDnsQuery("example.com", "A", Timeout=4))
    except Exception:
        Ok = False
    if not Ok:
        try:
            Ok = bool(socket.getaddrinfo("example.com", None))
        except Exception:
            Ok = False
    Health["dns"] = Ok
    Health["cache_writable"] = WritableDir(CacheDir())
    Health["curl"] = bool(shutil.which("curl"))
    Health["wget"] = bool(shutil.which("wget"))
    Health["dnspython"] = HaveDns
    Health["dig"] = HaveDig
    Health["openssl"] = HaveSsl
    if Fix:
        if not Health["cache_writable"]:
            Health["cache_writable"] = WritableDir(os.path.join(tempfile.gettempdir(), "origenie-cache"))
    return Health


def Doctor(Fix=False):
    Hdr("SELF-DOCTOR")
    H = SelfCheck(Fix=Fix)
    Rows = [
        ("python", H["python"], True),
        ("os", H["os"], True),
        ("ssl module", "yes" if H["ssl_module"] else "no (curl fallback)", H["ssl_module"] or H["curl"] or H["wget"]),
        ("http backend", H["http_backend"], H["http_backend"] != "none"),
        ("dns resolution", "ok" if H["dns"] else "FAILED", H["dns"]),
        ("cache writable", "yes" if H["cache_writable"] else "no", H["cache_writable"]),
        ("curl / wget", f"{H['curl']} / {H['wget']}", True),
        ("dnspython / dig", f"{H['dnspython']} / {H['dig']}", True),
        ("openssl", "yes" if H["openssl"] else "no (built-in DER parser)", True),
    ]
    for Name, Val, Ok in Rows:
        Mark = Good if Ok else Warn
        Mark(f"{Name.ljust(16)} {Val}")
    if H["http_backend"] == "none":
        Warn("no working HTTPS path - install curl or fix Python ssl to reach passive sources")
    if not H["dns"]:
        Warn("DNS resolution failed - check network / resolver access")
    if H["http_backend"] != "none" and H["dns"]:
        Good("core capabilities healthy - ready to scan")
    return H


# Scope guard
PslMirrors = [
    "https://cdn.jsdelivr.net/gh/publicsuffix/list@master/public_suffix_list.dat",
    "https://raw.githubusercontent.com/publicsuffix/list/master/public_suffix_list.dat",
    "https://publicsuffix.org/list/public_suffix_list.dat",
]
PslMaxAge = 7 * 86400
PslNormal = set()
PslException = set()
PslSource = "none"
PslError = ""
PslFrom = ""
PslAllowFetch = True
PslUpgraded = False


def PslCachePath():
    return os.path.join(CacheDir(), "public_suffix_list.dat")


def LocalPslCandidates():
    Here = os.path.dirname(os.path.abspath(__file__))
    Home = os.path.expanduser("~")
    return [os.path.join(Here, "public_suffix_list.dat"),
            os.path.join(os.getcwd(), "public_suffix_list.dat"),
            os.path.join(Home, "public_suffix_list.dat"),
            PslCachePath()]


def ParsePsl(Text):
    Normal, Exc = set(), set()
    for Ln in Text.splitlines():
        Ln = Ln.strip()
        if not Ln or Ln.startswith("//"):
            continue
        Rule = Ln.lower()
        IsExc = Rule.startswith("!")
        if IsExc:
            Rule = Rule[1:]
        Parts = []
        try:
            for L in Rule.split("."):
                Parts.append(L if (L == "*" or IsAscii(L)) else L.encode("idna").decode("ascii"))
        except Exception:
            continue
        (Exc if IsExc else Normal).add(".".join(Parts))
    return Normal, Exc


def LooksLikePsl(Text):
    if not Text or len(Text) < 5000:
        return False
    Low = Text.lower()
    return "\ncom\n" in Low and "co.uk" in Low and ("begin icann domains" in Low or "publicsuffix" in Low)


def AcceptPsl(Text):
    N, E = ParsePsl(Text)
    if len(N) > 500 or LooksLikePsl(Text):
        return N, E
    return None, None


def WriteCache(Text):
    try:
        Path = PslCachePath()
        os.makedirs(os.path.dirname(Path), exist_ok=True)
        Tmp = Path + ".tmp"
        with open(Tmp, "w", encoding="utf-8") as F:
            F.write(Text)
        os.replace(Tmp, Path)
    except Exception:
        pass


def LoadPsl(AllowFetch=True, LocalPath=None, Refresh=False, Budget=45):
    global PslNormal, PslException, PslSource, PslError, PslFrom
    PslError = ""
    PslFrom = ""
    Paths = ([os.path.abspath(os.path.expanduser(LocalPath))] if LocalPath else []) + LocalPslCandidates()
    for P in Paths:
        if P and os.path.isfile(P):
            try:
                Text = open(P, encoding="utf-8", errors="ignore").read()
                N, E = AcceptPsl(Text)
                if N:
                    PslNormal, PslException = N, E
                    PslSource = "local"
                    PslFrom = P
                    if P != PslCachePath():
                        WriteCache(Text)
                    return True
                PslError = f"local {P}: not a valid PSL"
            except Exception as Ex:
                PslError = f"local {P}: {Ex}"
    if LocalPath:
        Warn(f"--psl file not usable: {PslError or LocalPath}")
    Cache = PslCachePath()
    if os.path.isfile(Cache) and not Refresh and (time.time() - os.path.getmtime(Cache) < PslMaxAge):
        try:
            N, E = AcceptPsl(open(Cache, encoding="utf-8", errors="ignore").read())
            if N:
                PslNormal, PslException = N, E
                PslSource = "cache"
                PslFrom = Cache
                return True
        except Exception as Ex:
            PslError = f"cache: {Ex}"
    if AllowFetch:
        Start = time.time()
        for Url in PslMirrors:
            if time.time() - Start > Budget:
                PslError = "fetch budget exhausted"
                break
            try:
                Text = HttpGet(Url, Timeout=15, Retries=2).decode("utf-8", "ignore")
                N, E = AcceptPsl(Text)
                if N and LooksLikePsl(Text):
                    PslNormal, PslException = N, E
                    PslSource = "live"
                    PslFrom = Url
                    WriteCache(Text)
                    return True
                PslError = f"{Url}: not a valid PSL"
            except Exception as Ex:
                PslError = f"{Url}: {Ex}"
                continue
    if os.path.isfile(Cache):
        try:
            N, E = AcceptPsl(open(Cache, encoding="utf-8", errors="ignore").read())
            if N:
                PslNormal, PslException = N, E
                PslSource = "cache(stale)"
                PslFrom = Cache
                return True
        except Exception as Ex:
            PslError = f"stale cache: {Ex}"
    PslSource = "builtin"
    return False


def TryUpgradePsl():
    global PslUpgraded
    if PslUpgraded or PslSource not in ("none", "builtin") or not PslAllowFetch:
        return
    PslUpgraded = True
    LoadPsl(AllowFetch=True, Budget=15)


def PslSuffixLen(Host):
    Labels = Host.split(".")
    N = len(Labels)
    Best = 0
    ExcLen = 0
    for I in range(N):
        Tail = ".".join(Labels[I:])
        L = N - I
        if Tail in PslException:
            ExcLen = max(ExcLen, L)
        if Tail in PslNormal:
            Best = max(Best, L)
        if I + 1 < N and ("*." + ".".join(Labels[I + 1:])) in PslNormal:
            Best = max(Best, L)
    if ExcLen:
        return ExcLen - 1
    return Best if Best else 1


def PslRegistrable(Host):
    Ps = PslSuffixLen(Host)
    Labels = Host.split(".")
    if len(Labels) <= Ps:
        return None
    return ".".join(Labels[-(Ps + 1):])


BuiltinSuffixes = set("""
co.uk org.uk me.uk ac.uk gov.uk net.uk sch.uk ltd.uk plc.uk
com.au net.au org.au edu.au gov.au id.au asn.au
co.nz net.nz org.nz ac.nz govt.nz school.nz
co.jp ne.jp or.jp ac.jp go.jp ed.jp gr.jp lg.jp ad.jp
co.kr or.kr re.kr pe.kr go.kr ac.kr mil.kr hs.kr ms.kr es.kr sc.kr kg.kr
com.cn net.cn org.cn edu.cn gov.cn ac.cn
com.hk com.tw com.sg com.my com.pk com.bd com.np com.lk com.ph com.sa com.eg com.tr
com.br com.mx com.ar com.co com.pe com.ve com.ec com.uy com.py com.bo com.do com.gt
com.pa com.ng com.ua com.ru com.pl com.gr com.pt com.es com.il com.ir com.iq com.jo
com.lb com.sy com.ye com.om com.qa com.bh com.kw com.cy com.mt com.ge com.az com.kz
com.af com.mm com.kh com.bn com.mv com.bt com.ly com.tn com.dz com.gh com.na
net.pk org.pk edu.pk gov.pk ac.pk web.pk biz.pk fam.pk
co.in net.in org.in ac.in edu.in nic.in res.in gen.in firm.in ind.in mil.in
co.id net.id or.id ac.id go.id sch.id web.id mil.id desa.id ponpes.id
co.th ac.th go.th net.th or.th in.th
co.za net.za org.za ac.za edu.za gov.za school.za law.za
co.ke ac.ke go.ke or.ke ne.ke sc.ke me.ke
co.tz ac.tz go.tz or.tz co.ug ac.ug go.ug or.ug sc.ug
co.zw ac.zw org.zw co.bw ac.bw org.bw co.mz ac.mz co.zm ac.zm
co.ma net.ma org.ma ac.ma gov.ma
co.il net.il org.il ac.il gov.il k12.il muni.il idf.il
com.ro org.ro nom.ro nom.es org.es gob.es edu.es
ab.ca bc.ca mb.ca nb.ca nf.ca nl.ca ns.ca nt.ca nu.ca on.ca pe.ca qc.ca sk.ca yk.ca
blogspot.com wordpress.com github.io gitlab.io herokuapp.com appspot.com cloudfront.net
azurewebsites.net web.app firebaseapp.com pages.dev workers.dev vercel.app netlify.app
onrender.com fly.dev wixsite.com weebly.com myshopify.com 000webhostapp.com readthedocs.io
""".split())
for S in "al ak az ar ca co ct de dc fl ga hi id il in ia ks ky la me md ma mi mn ms mo mt ne nv nh nj nm ny nc nd oh ok or pa ri sc sd tn tx ut vt va wa wv wi wy".split():
    BuiltinSuffixes.add(S + ".us")
    for Q in ("k12", "cc", "lib"):
        BuiltinSuffixes.add(Q + "." + S + ".us")
CcSecondLabels = set("co com net org edu gov ac go gob ne or ad assn sch school k12 mil nom info biz web firm gen ind res per idv ltd plc me hs ms es sc kg re pe gr lg ed asn id name fam eun sci med pub bel av dr art mus law muni idf nic desa gub tur int govt cri health iwi".split())


def CleanName(Name):
    Name = str(Name).strip().strip(".").lower()
    if Name.startswith("*."):
        Name = Name[2:]
    return Name


def InScope(Name, Root):
    Name = CleanName(Name)
    Root = CleanName(Root)
    return Name == Root or Name.endswith("." + Root)


def FallbackRegistrable(Host):
    Host = CleanName(Host)
    Labels = Host.split(".")
    if len(Labels) < 2:
        return None
    Best = None
    for Suff in BuiltinSuffixes:
        if Host == Suff or Host.endswith("." + Suff):
            if Best is None or Suff.count(".") > Best.count("."):
                Best = Suff
    if Best:
        Need = Best.count(".") + 2
        return ".".join(Labels[-Need:]) if len(Labels) >= Need else None
    Tld = Labels[-1]
    if len(Tld) == 2 and len(Labels) >= 3 and Labels[-2] in CcSecondLabels:
        return ".".join(Labels[-3:])
    if len(Tld) == 2 and len(Labels) == 2 and Labels[0] in CcSecondLabels:
        return None
    return ".".join(Labels[-2:])


def RegistrableDomain(Host):
    Host = CleanName(Host)
    if PslSource not in ("none", "builtin"):
        return PslRegistrable(Host)
    return FallbackRegistrable(Host)


def IsPublicSuffix(Host):
    return RegistrableDomain(Host) is None


def ZoneApex(Host):
    Labels = CleanName(Host).split(".")
    for I in range(len(Labels) - 1):
        Cand = ".".join(Labels[I:])
        if DnsQuery(Cand, "SOA"):
            return Cand
    return None


def NormalizeTarget(Raw):
    Raw = Raw.strip()
    Scheme = "https"
    Port = None
    if "://" in Raw:
        Parsed = urllib.parse.urlsplit(Raw)
        if Parsed.scheme not in ("http", "https"):
            raise ValueError("only http/https urls are supported")
        Scheme = Parsed.scheme
        Host = Parsed.hostname or ""
        Port = Parsed.port
    else:
        Host = Raw
        if Host.startswith("["):
            M = re.match(r"\[([^\]]+)\](?::(\d+))?$", Host)
            if not M:
                raise ValueError("bad bracketed ipv6 target")
            Host = M.group(1)
            if M.group(2):
                Port = int(M.group(2))
        elif Host.count(":") == 1:
            H, _, P = Host.partition(":")
            if P.isdigit():
                Host, Port = H, int(P)
        Host = re.split(r"[/?#]", Host)[0]
    Host = Host.strip(".").lower()
    try:
        Host = Host.encode("idna").decode("ascii")
    except Exception:
        pass
    if Port is not None and not (1 <= Port <= 65535):
        raise ValueError("port out of range")
    Kind = "domain"
    try:
        ipaddress.ip_address(Host)
        Kind = "ip"
    except Exception:
        Kind = "domain"
    return {"Host": Host, "Kind": Kind, "Scheme": Scheme, "Port": Port}


def ValidHost(Host):
    if not Host or len(Host) > 253:
        return False
    Labels = Host.split(".")
    if len(Labels) < 2:
        return False
    for L in Labels:
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", L):
            return False
    return bool(re.fullmatch(r"[a-z][a-z0-9-]{1,62}", Labels[-1]))


def ParseTarget(Raw):
    try:
        Tgt = NormalizeTarget(Raw)
    except Exception as E:
        return None, f"could not parse that ({E}) - try a domain, url or ip"
    if Tgt["Kind"] == "ip":
        return Tgt, None
    if not ValidHost(Tgt["Host"]):
        return None, "that is not a valid Domain/URL/IP - Try something like example.com"
    if IsPublicSuffix(Tgt["Host"]):
        return None, f"'{Tgt['Host']}' is a public suffix, not a site - enter a full domain like example.{Tgt['Host']}"
    return Tgt, None


# HTTP/Certs
def ExtractTitle(Body):
    if not Body:
        return ""
    M = re.search(rb"<title[^>]*>(.*?)</title>", Body, re.I | re.S)
    if not M:
        return ""
    Txt = re.sub(rb"\s+", b" ", M.group(1)).strip()
    return Txt.decode("utf-8", "ignore")[:160]


def BodyPrint(Body):
    if not Body:
        return None, 0
    Norm = re.sub(rb"\s+", b" ", Body.lower())
    Norm = re.sub(rb"<!--.*?-->", b"", Norm, flags=re.S)
    Norm = re.sub(rb"(csrf|nonce|token|_wpnonce)[^\"'> ]{4,}", b"", Norm)
    return hashlib.sha256(Norm).hexdigest(), len(Body)


def DecodeChunked(Body):
    Out = b""
    Pos = 0
    while True:
        Nl = Body.find(b"\r\n", Pos)
        if Nl == -1:
            return Body
        try:
            Size = int(Body[Pos:Nl].split(b";")[0].strip(), 16)
        except Exception:
            return Body
        if Size == 0:
            break
        Start = Nl + 2
        Out += Body[Start:Start + Size]
        Pos = Start + Size + 2
        if Pos > len(Body):
            return Body
    return Out


def RawFetch(Ip, HostHeader, UseTls, Path="/", Port=None, Timeout=None, Method="GET", Data=None, ExtraHeaders=None):
    Timeout = Timeout or Cfg.Timeout
    Port = Port or (443 if UseTls else 80)
    Result = {"Ok": False, "Status": 0, "Headers": {}, "Body": b"", "Title": "",
              "Location": "", "Cert": None, "Err": None, "Cookies": {}, "SetCookies": []}
    if Ctl.Stop.is_set():
        Result["Err"] = "stopped"
        return Result
    try:
        Sock = socket.create_connection((Ip, Port), timeout=Timeout)
    except Exception as E:
        Result["Err"] = str(E)
        return Result
    Sock.settimeout(Timeout)
    try:
        if UseTls:
            if not HaveSslModule:
                raise IOError("ssl module unavailable")
            Ctx = ssl.create_default_context()
            Ctx.check_hostname = False
            Ctx.verify_mode = ssl.CERT_NONE
            try:
                Ctx.set_alpn_protocols(["http/1.1"])
            except Exception:
                pass
            Sni = HostHeader
            try:
                ipaddress.ip_address(HostHeader)
                Sni = None
            except Exception:
                pass
            Sock = Ctx.wrap_socket(Sock, server_hostname=Sni)
            try:
                Der = Sock.getpeercert(binary_form=True)
                if Der:
                    Result["Cert"] = ParseCert(Der)
            except Exception:
                pass
        Body = Data.encode() if isinstance(Data, str) else (Data or b"")
        Req = (f"{Method} {Path} HTTP/1.0\r\nHost: {HostHeader}\r\n"
               f"User-Agent: {Cfg.Agent}\r\nAccept: */*\r\n"
               f"Accept-Encoding: identity\r\nConnection: close\r\n")
        if Body:
            Req += f"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: {len(Body)}\r\n"
        for K, V in (ExtraHeaders or {}).items():
            Req += f"{K}: {V}\r\n"
        Req += "\r\n"
        Sock.sendall(Req.encode() + Body)
        Buf = b""
        while True:
            try:
                Chunk = Sock.recv(65536)
            except socket.timeout:
                break
            if not Chunk:
                break
            Buf += Chunk
            if len(Buf) > 1500000:
                break
    except Exception as E:
        Result["Err"] = str(E)
        try:
            Sock.close()
        except Exception:
            pass
        return Result
    try:
        Sock.close()
    except Exception:
        pass
    Sep = Buf.find(b"\r\n\r\n")
    if Sep == -1:
        Sep = Buf.find(b"\n\n")
        HeadBlob, Body = (Buf[:Sep], Buf[Sep + 2:]) if Sep != -1 else (Buf, b"")
    else:
        HeadBlob, Body = Buf[:Sep], Buf[Sep + 4:]
    HeadLines = HeadBlob.decode("iso-8859-1", "ignore").split("\r\n")
    if not HeadLines:
        return Result
    M = re.search(r"\s(\d{3})\s", HeadLines[0] + " ")
    if M:
        Result["Status"] = int(M.group(1))
    for Ln in HeadLines[1:]:
        if ":" in Ln:
            K, _, V = Ln.partition(":")
            Key = K.strip().lower()
            Result["Headers"][Key] = V.strip()
            if Key == "set-cookie":
                Result["SetCookies"].append(V.strip())
    Result["Cookies"] = ParseCookies(Result["SetCookies"])
    if "chunked" in Result["Headers"].get("transfer-encoding", "").lower():
        Body = DecodeChunked(Body)
    Result["Location"] = Result["Headers"].get("location", "")
    Result["Body"] = Body
    Result["Title"] = ExtractTitle(Body)
    Result["Ok"] = True
    return Result


def DerTLV(Data, Pos):
    Tag = Data[Pos]; Pos += 1
    L = Data[Pos]; Pos += 1
    if L & 0x80:
        N = L & 0x7F
        L = int.from_bytes(Data[Pos:Pos + N], "big"); Pos += N
    return Tag, Pos, Data[Pos:Pos + L], Pos + L


def DerKids(Blob):
    Out = []; Pos = 0
    while Pos < len(Blob):
        Tag, Start, Val, Pos = DerTLV(Blob, Pos)
        Out.append((Tag, Val))
    return Out


def FmtAsn1Time(Raw):
    try:
        S = Raw.decode("ascii")
        if S.endswith("Z"):
            S = S[:-1]
        if len(S) == 12:
            YY = int(S[0:2]); YY += 2000 if YY < 50 else 1900
            Rest = S[2:]
        elif len(S) == 14:
            YY = int(S[0:4]); Rest = S[4:]
        else:
            return Raw.decode("ascii", "ignore")
        Mo, Dy, Hh, Mm, Ss = Rest[0:2], Rest[2:4], Rest[4:6], Rest[6:8], Rest[8:10]
        Mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(Mo) - 1]
        return f"{Mon} {int(Dy)} {Hh}:{Mm}:{Ss} {YY} GMT"
    except Exception:
        return Raw.decode("ascii", "ignore")


def ParseCertDer(Der):
    Out = {"Sans": [], "Cn": "", "Issuer": "", "NotAfter": ""}
    try:
        _, _, Cert, _ = DerTLV(Der, 0)
        Kids = DerKids(Cert)
        Fields = DerKids(Kids[0][1])
        I = 1 if Fields and Fields[0][0] == 0xA0 else 0
        Issuer = Fields[I + 2][1]; Validity = Fields[I + 3][1]; Subject = Fields[I + 4][1]

        def NameCnO(Name):
            Cn = ""; O = ""
            for _, Rdn in DerKids(Name):
                for _, Atv in DerKids(Rdn):
                    Kv = DerKids(Atv)
                    if len(Kv) >= 2:
                        Raw = Kv[0][1]
                        Val = Kv[1][1].decode("utf-8", "ignore")
                        if Raw == b"\x55\x04\x03":
                            Cn = Val
                        elif Raw == b"\x55\x04\x0a":
                            O = Val
            return Cn, O

        Out["Cn"] = NameCnO(Subject)[0]
        ICn, IO = NameCnO(Issuer)
        Out["Issuer"] = IO or ICn
        Vk = DerKids(Validity)
        if len(Vk) >= 2:
            Out["NotAfter"] = FmtAsn1Time(Vk[1][1])
        for Tag, Val in Fields:
            if Tag == 0xA3:
                ExtSeq = DerKids(Val)[0][1]
                for _, Ext in DerKids(ExtSeq):
                    Ek = DerKids(Ext)
                    if Ek and Ek[0][1] == b"\x55\x1d\x11":
                        Octet = Ek[-1][1]
                        _, _, Gn, _ = DerTLV(Octet, 0)
                        for GTag, GVal in DerKids(Gn):
                            if GTag == 0x82:
                                Out["Sans"].append(GVal.decode("ascii", "ignore"))
    except Exception:
        pass
    Out["Sans"] = sorted(set(Out["Sans"]))
    return Out


def ParseCert(Der):
    Info = {"Sans": [], "Cn": "", "Issuer": "", "NotAfter": "",
            "Sha256": hashlib.sha256(Der).hexdigest()}
    if HaveSsl:
        try:
            Out = SubRun(["openssl", "x509", "-inform", "DER", "-noout",
                          "-subject", "-issuer", "-enddate", "-ext", "subjectAltName"], Timeout=6, Input=Der)
            Text = Out.stdout.decode("utf-8", "ignore")
            for Ln in Text.splitlines():
                Ln = Ln.strip()
                if Ln.startswith("subject="):
                    Cn = re.search(r"CN\s*=\s*([^,/\n]+)", Ln)
                    if Cn:
                        Info["Cn"] = Cn.group(1).strip()
                elif Ln.startswith("issuer="):
                    Iss = re.search(r"(?:O|CN)\s*=\s*([^,/\n]+)", Ln)
                    if Iss:
                        Info["Issuer"] = Iss.group(1).strip()
                elif Ln.startswith("notAfter="):
                    Info["NotAfter"] = Ln.split("=", 1)[1].strip()
                elif "DNS:" in Ln:
                    Info["Sans"] += re.findall(r"DNS:([^,\s]+)", Ln)
        except Exception:
            pass
    if not Info["Sans"] and not Info["Cn"]:
        Py = ParseCertDer(Der)
        for K in ("Sans", "Cn", "Issuer", "NotAfter"):
            if Py.get(K):
                Info[K] = Py[K]
    Info["Sans"] = sorted(set(Info["Sans"]))
    return Info


# Passive sources
def GetCrtSh(Root):
    Subs = set()
    try:
        Body = HttpSimple(f"https://crt.sh/?q=%25.{Root}&output=json", Timeout=25)
        Data = json.loads(Body.decode("utf-8", "ignore"))
        for Row in Data:
            for Field in ("name_value", "common_name"):
                for Name in str(Row.get(Field, "")).split("\n"):
                    Name = CleanName(Name)
                    if InScope(Name, Root) and "@" not in Name:
                        Subs.add(Name)
    except Exception as E:
        Sub(f"crt.sh unreachable: {E}", 2)
    return Subs


def GetWayback(Root):
    Subs = set()
    try:
        Url = f"https://web.archive.org/cdx/search/cdx?url=*.{Root}/*&output=json&fl=original&collapse=urlkey&limit=8000"
        Data = json.loads(HttpSimple(Url, Timeout=25).decode("utf-8", "ignore"))
        for Row in Data[1:]:
            M = re.search(r"https?://([^/:]+)", Row[0])
            if M:
                H = CleanName(M.group(1).split("@")[-1])
                if InScope(H, Root):
                    Subs.add(H)
    except Exception as E:
        Sub(f"wayback unreachable: {E}", 2)
    return Subs


def GetHackerTarget(Root):
    Subs = set()
    try:
        Text = HttpSimple(f"https://api.hackertarget.com/hostsearch/?q={Root}", Timeout=15).decode("utf-8", "ignore")
        if "API count exceeded" in Text or "error" in Text.lower():
            return Subs
        for Ln in Text.splitlines():
            H = CleanName(Ln.split(",")[0])
            if InScope(H, Root):
                Subs.add(H)
    except Exception:
        pass
    return Subs


def GetOtx(Root):
    Subs = set()
    try:
        Body = HttpSimple(f"https://otx.alienvault.com/api/v1/indicators/domain/{Root}/passive_dns", Timeout=20)
        Data = json.loads(Body.decode("utf-8", "ignore"))
        for Row in Data.get("passive_dns", []):
            H = CleanName(Row.get("hostname", ""))
            if InScope(H, Root):
                Subs.add(H)
    except Exception:
        pass
    return Subs


def GetCertSpotter(Root):
    Subs = set()
    try:
        Url = (f"https://api.certspotter.com/v1/issuances?domain={Root}"
               f"&include_subdomains=true&expand=dns_names")
        Data = json.loads(HttpSimple(Url, Timeout=20).decode("utf-8", "ignore"))
        for Cert in Data:
            for Name in Cert.get("dns_names", []):
                Name = CleanName(Name)
                if InScope(Name, Root):
                    Subs.add(Name)
    except Exception as E:
        Sub(f"certspotter unreachable: {E}", 2)
    return Subs


def GetRapidDns(Root):
    Subs = set()
    try:
        Html = HttpSimple(f"https://rapiddns.io/subdomain/{Root}?full=1", Timeout=20).decode("utf-8", "ignore")
        for M in re.findall(r"<td>([a-z0-9_.\-]+\." + re.escape(Root) + r")</td>", Html, re.I):
            if InScope(M, Root):
                Subs.add(CleanName(M))
    except Exception:
        pass
    return Subs


def GetUrlscan(Root, OnlyHost=None):
    Subs = set()
    Ips = set()
    try:
        Url = f"https://urlscan.io/api/v1/search/?q=page.domain:{Root}&size=100"
        Data = json.loads(HttpSimple(Url, Timeout=20).decode("utf-8", "ignore"))
        for Row in Data.get("results", []):
            Host = CleanName(Row.get("page", {}).get("domain", ""))
            if not Host:
                continue
            if OnlyHost:
                if Host != CleanName(OnlyHost):
                    continue
            elif not InScope(Host, Root):
                continue
            Subs.add(Host)
            Ip = str(Row.get("page", {}).get("ip", "")).strip()
            if Ip and IsRoutable(Ip) and not CdnOwner(Ip):
                Ips.add(Ip)
    except Exception as E:
        Sub(f"urlscan unreachable: {E}", 2)
    return Subs, Ips


def WildcardIps(Root):
    Marked = set()
    for _ in range(2):
        Rand = "og" + str(random.randint(10 ** 8, 10 ** 9)) + "zzz"
        for I in ResolveHost(f"{Rand}.{Root}"):
            Marked.add(I)
    return Marked


def ParsePassivePaths(Scheme, Host, Root):
    Hosts = set()
    for PathName in ("robots.txt", "sitemap.xml", ".well-known/security.txt"):
        try:
            Text = HttpSimple(f"{Scheme}://{Host}/{PathName}", Timeout=8).decode("utf-8", "ignore")
            for M in re.findall(r"https?://([a-z0-9.\-]+)", Text, re.I):
                H = CleanName(M)
                if InScope(H, Root):
                    Hosts.add(H)
        except Exception:
            pass
    return Hosts


DefaultWords = """www mail ftp smtp pop imap webmail ns1 ns2 dns cpanel whm autodiscover
autoconfig admin administrator dev development staging stage test testing qa uat demo
beta alpha preview sandbox api api-dev api-staging apis app apps mobile m web portal
secure vpn remote gateway proxy direct direct-connect origin origins origin-www home
backend internal intranet corp office exchange owa git gitlab svn jenkins ci cd build
deploy jira confluence wiki docs status monitor monitoring grafana kibana prometheus
nagios zabbix cacti db database mysql postgres mssql mongo redis elastic search solr
cdn static assets img images media video download downloads files upload uploads store
shop cart checkout pay payment billing crm erp hr help support helpdesk ticket tickets
blog news forum community account accounts login signin signup register auth sso oauth
id identity ldap radius smtp2 mx mx1 mx2 relay mailgate email newsletter list lists
old new legacy archive backup bak temp tmp public private host server srv node cluster
k8s kube docker registry harbor nexus artifactory vault consul nomad terraform ansible
phpmyadmin pma adminer webdisk cpcalc ssh sftp telnet rdp citrix vnc panel dashboard
metrics logs log syslog splunk graylog sentry apm trace jaeger"""


def BruteSubs(Root, Words, Wildcard, Done, Subs):
    Wildcard = Wildcard or set()
    Todo = [W for W in Words if f"{W}.{Root}" not in Done]

    def Worker(Word):
        if Ctl.Stop.is_set():
            return None
        Name = f"{Word}.{Root}"
        return Name, ResolveHost(Name)

    def OnRes(Word, R):
        if R is None:
            return
        Name, Ips = R
        Done.add(Name)
        if not Ips:
            return
        if Wildcard and set(Ips).issubset(Wildcard):
            Sub(f"brute  {Name} -> wildcard, ignored", 2)
            return
        Subs.setdefault(Name, Ips)
        if any(not CdnOwner(I) for I in Ips):
            Hit(f"brute  {Paint(Name, Pal.White)} -> {Paint(', '.join(Ips), Pal.Cyan)}", 1)
        else:
            Sub(f"brute  {Name} -> {', '.join(Ips)} (cdn)", 2)

    RunPool(Worker, Todo, Cfg.Threads, OnRes)
    return Subs


MailSaas = ("google.com", "googlemail.com", "outlook.com", "protection.outlook.com",
            "pphosted.com", "mimecast.com", "sendgrid.net", "amazonses.com", "mailgun.org",
            "zoho.com", "yandex.net", "mxrecord.io", "secureserver.net", "messagingengine.com")


def IsMailSaas(Host):
    Host = Host.rstrip(".").lower()
    return any(Host.endswith(P) for P in MailSaas)


def ExpandSpf(Domain, Seen=None, Depth=0, Own=None, Count=None):
    if Seen is None:
        Seen = set()
    if Own is None:
        Own = set()
    if Count is None:
        Count = [0]
    if Depth > 8 or Domain in Seen or Ctl.Stop.is_set():
        return Own, Count[0]
    Seen.add(Domain)
    for Txt in DnsQuery(Domain, "TXT"):
        if "v=spf1" not in Txt.lower():
            continue
        for Tok in Txt.split():
            Low = Tok.lower()
            if Low.startswith("ip4:") or Low.startswith("ip6:"):
                try:
                    N = ipaddress.ip_network(Tok.split(":", 1)[1], strict=False)
                    Members = [str(N.network_address)] if N.num_addresses > 256 else [str(H) for H in N.hosts()]
                    Count[0] += len(Members)
                    if Depth == 0:
                        Own.update(Members)
                except Exception:
                    pass
            elif Low.startswith("include:") or Low.startswith("redirect="):
                Nxt = Tok.split(":", 1)[1] if ":" in Tok else Tok.split("=", 1)[1]
                if IsMailSaas(Nxt):
                    Count[0] += 1
                else:
                    ExpandSpf(Nxt, Seen, Depth + 1, Own, Count)
            elif Low in ("a", "mx") or Low.startswith(("a:", "mx:", "a/", "mx/")):
                HostPart = Tok.split(":", 1)[1].split("/")[0] if ":" in Tok else Domain
                Targets = [M.split()[-1].rstrip(".") for M in DnsQuery(HostPart, "MX")] if Low.startswith("mx") else [HostPart]
                for H in Targets:
                    for I in ResolveHost(H):
                        Count[0] += 1
                        if Depth == 0 and not IsMailSaas(H):
                            Own.add(I)
    return Own, Count[0]


def ZoneTransfer(Root):
    Dumped = {}
    Nss = [N.rstrip(".") for N in DnsQuery(Root, "NS")]
    for Ns in Nss:
        if Ctl.Stop.is_set():
            break
        for NsIp in ResolveHost(Ns)[:1]:
            if HaveDns:
                try:
                    Z = dns.zone.from_xfr(dns.query.xfr(NsIp, Root, lifetime=8))
                    for Name in Z.nodes.keys():
                        Full = f"{Name}.{Root}".replace("@.", "").rstrip(".")
                        if InScope(Full, Root):
                            Dumped[Full] = Ns
                except Exception:
                    continue
            elif HaveDig:
                try:
                    Out = SubRun(["dig", "AXFR", Root, f"@{NsIp}", "+time=6"], Timeout=14, Text=True)
                    if "Transfer failed" in Out.stdout or "failed" in Out.stderr:
                        continue
                    for Ln in Out.stdout.splitlines():
                        if Ln and not Ln.startswith(";") and "\t" in Ln:
                            Name = CleanName(Ln.split()[0])
                            if InScope(Name, Root):
                                Dumped[Name] = Ns
                except Exception:
                    continue
            if Dumped:
                Good(f"ZONE TRANSFER OPEN on {Ns} -> {len(Dumped)} records leaked", 1)
    return Dumped


def FetchAssets(Scheme, Host):
    Assets = {}
    Fav = None
    try:
        Raw = HttpSimple(f"{Scheme}://{Host}/favicon.ico", Timeout=8)
        if Raw:
            Fav = {"Mmh3": FaviconHash(Raw), "Sha256": hashlib.sha256(Raw).hexdigest(), "Size": len(Raw)}
    except Exception:
        pass
    try:
        Text = HttpSimple(f"{Scheme}://{Host}/", Timeout=10).decode("utf-8", "ignore")
        Links = []
        for Tag in re.findall(r"<link\b[^>]*>", Text, re.I):
            if re.search(r"rel=[\"']?[^\"'>]*\b(?:icon|apple-touch-icon)\b", Tag, re.I):
                M = re.search(r"href=[\"']([^\"']+)", Tag, re.I)
                if M:
                    Links.append(M.group(1))
        Scripts = re.findall(r"<script[^>]+src=[\"']([^\"']+\.js(?:\?[^\"']*)?)", Text, re.I)
        Styles = re.findall(r"<link[^>]+href=[\"']([^\"']+\.css(?:\?[^\"']*)?)", Text, re.I)
        Cands = (Links + Scripts[:3] + Styles[:3])[:6]
        for Href in Cands:
            if Href.startswith("//"):
                AUrl = f"{Scheme}:{Href}"
            elif Href.startswith("http"):
                AUrl = Href
            elif Href.startswith("/"):
                AUrl = f"{Scheme}://{Host}{Href}"
            else:
                AUrl = f"{Scheme}://{Host}/{Href}"
            if (urllib.parse.urlsplit(AUrl).hostname or "") != Host:
                continue
            PathOnly = "/" + AUrl.split("/", 3)[-1] if AUrl.count("/") >= 3 else "/"
            try:
                Raw = HttpSimple(AUrl, Timeout=8)
                if Raw and len(Raw) > 32:
                    Assets[PathOnly] = {"Sha256": hashlib.sha256(Raw).hexdigest(), "Size": len(Raw)}
            except Exception:
                pass
    except Exception:
        pass
    return Fav, Assets


def EmptyBase():
    return {"Title": "", "BodyHash": None, "BodyLen": 0, "Server": "",
            "Favicon": None, "Assets": {}, "Cert": None, "Status": 0}


def BuildBaseline(Tgt):
    Host = Tgt["Host"]
    Scheme = Tgt["Scheme"]
    Base = EmptyBase()
    Ips = ResolveHost(Host)
    FrontIp = next((I for I in Ips if CdnOwner(I)), Ips[0] if Ips else None)
    if FrontIp:
        R = RawFetch(FrontIp, Host, Scheme == "https", Port=Tgt.get("Port"))
        if R["Ok"]:
            Base["Title"] = R["Title"]
            Base["BodyHash"], Base["BodyLen"] = BodyPrint(R["Body"])
            Base["Server"] = R["Headers"].get("server", "")
            Base["Cert"] = R["Cert"]
            Base["Status"] = R["Status"]
    Fav, Assets = FetchAssets(Scheme, Host)
    Base["Favicon"] = Fav
    Base["Assets"] = Assets
    return Base


# WAF/Edge engine
WafSigs = [
 ("Cloudflare","waf/cdn",[("cf-ray",None),("cf-cache-status",None),("cf-mitigated",None)],["__cf_bm","cf_clearance","__cfduid"],["cloudflare"],["cloudflare","attention required","ray id","error 1020"],95),
 ("AWS CloudFront","cdn",[("x-amz-cf-id",None),("x-amz-cf-pop",None)],[],["cloudfront"],["cloudfront"],90),
 ("AWS WAF/ALB","waf/lb",[("x-amzn-waf-action",None),("x-amzn-requestid",None),("x-amz-apigw-id",None)],["AWSALB","AWSALBCORS","AWSELB"],["awselb"],["aws waf"],80),
 ("Akamai","waf/cdn",[("x-akamai-transformed",None),("x-akamai-request-id",None),("akamai-grn",None),("x-akamai-edgescape",None)],["ak_bmsc","bm_sv","bm_sz","_abck"],["akamaighost","akamai"],["akamai","bot manager"],90),
 ("Imperva/Incapsula","waf",[("x-iinfo",None),("x-cdn","incapsula"),("x-imperva-",None)],["incap_ses","visid_incap","nlbi_"],["incapsula"],["incapsula","imperva"],92),
 ("Sucuri","waf",[("x-sucuri-id",None),("x-sucuri-cache",None)],["sucuri_cloudproxy_uuid"],["sucuri"],["sucuri","cloudproxy"],92),
 ("F5 BIG-IP/ASM","waf/lb",[("x-bigip-",None),("x-f5-",None),("x-wa-info",None)],["BIGipServer","TS","F5_"],["bigip","big-ip"],["the requested url was rejected","your support id is","big-ip","f5 networks"],85),
 ("Fortinet FortiWeb","waf",[("x-ftw-",None),("x-fortinet-",None)],["FortiWeb","FORTIWAFSID"],["fortiweb","fortigate"],["fortiweb","fortigate"],88),
 ("Barracuda","waf",[("x-barracuda-",None)],["barra_counter_session"],["barracuda"],["barracuda"],85),
 ("Fastly","cdn",[("x-fastly-",None),("x-served-by","cache-"),("fastly-restarts",None)],[],["fastly"],["fastly"],85),
 ("Signal Sciences/NGWAF","waf",[("x-sigsci-",None),("x-signal-sciences-",None)],[],[],["signal sciences"],85),
 ("Citrix NetScaler","waf/lb",[("x-citrix-",None),("ns-cache",None)],["citrix_ns_id","NSC_"],["netscaler"],["netscaler","citrix"],82),
 ("ModSecurity/CRS","waf",[("x-mod-security",None),("x-owasp-",None)],["MOD_SECURITY","Mod_Security"],["modsecurity","mod_security","noyb"],["mod_security","modsecurity","owasp crs"],80),
 ("NAXSI","waf",[("x-naxsi-",None)],[],["naxsi"],["naxsi"],82),
 ("Wallarm","waf",[("x-wallarm-",None)],["wallarm"],["wallarm"],["wallarm"],85),
 ("DataDome","waf",[("x-datadome",None),("x-dd-b",None)],["datadome","dd_"],["datadome"],["datadome"],88),
 ("HUMAN/PerimeterX","waf",[("x-px-",None),("x-human-",None)],["_px","_pxhd","_pxvid","pxcts"],["perimeterx"],["perimeterx","human security","px-captcha"],88),
 ("Reblaze","waf",[("x-reblaze-",None),("x-rbz-",None)],["rbzid","rbzsessionid"],["reblaze"],["reblaze"],85),
 ("StackPath","waf/cdn",[("x-stackpath-",None),("x-sp-",None)],["spclient","__sp"],["stackpath","maxcdn"],["stackpath"],82),
 ("Radware","waf",[("x-radware-",None),("x-appwall-",None)],[],["radware"],["radware","appwall"],82),
 ("Azure Front Door/WAF","waf/cdn",[("x-azure-ref",None),("x-fd-",None),("x-msedge-ref",None)],["ASLBSA","ASLBSACORS"],["microsoft-iis","azure"],["azure front door"],80),
 ("Google Cloud Armor","cloud",[],[],["gws"],["google cloud armor"],50),
 ("BunnyCDN","cdn",[("x-bunny-",None),("cdn-pullzone",None)],[],["bunnycdn"],["bunnycdn"],85),
 ("KeyCDN","cdn",[("x-keycdn-",None),("x-edge-location",None)],[],["keycdn"],["keycdn"],82),
 ("CacheFly","cdn",[("x-cachefly-",None)],[],["cachefly"],["cachefly"],82),
 ("G-Core","cdn",[("x-gcore-",None)],[],["g-core"],["g-core"],80),
 ("Edgecast/Verizon","cdn",[("x-ec-",None),("x-edgecast-",None)],[],["edgecast","ecs"],["edgecast"],80),
 ("CDNetworks/Wangsu","cdn",[("x-cncc-",None),("x-wangsu-",None)],[],["chinanetcenter","wangsu"],["cdnetworks","wangsu"],78),
 ("ArvanCloud","cdn/waf",[("x-arvan-",None)],[],["arvancloud"],["arvancloud"],80),
 ("Alibaba/Aliyun WAF","waf/cdn",[("x-aliyun-",None)],[],["aliyun","alibaba"],["aliyun","yundun"],78),
 ("Tencent WAF","waf",[("x-tencent-",None),("x-waf-",None)],[],["tencent"],["tencent"],75),
 ("NSFOCUS","waf",[("x-nsfocus-",None)],[],["nsfocus"],["nsfocus"],82),
 ("Knownsec Safe3/Yundun","waf",[("x-safe3-",None),("x-yundun-",None)],[],["safe3","yundun"],["safe3","yundun"],80),
 ("SonicWall/Sophos/WatchGuard","waf",[("x-sonicwall-",None),("x-sophos-",None)],[],["sonicwall","sophos","watchguard"],["sonicwall","sophos","watchguard"],75),
]

BlockStatuses = {400, 403, 406, 429, 501, 503, 999}
BlockPhrases = ["you have been blocked", "access denied", "request blocked", "blocked by", "attention required",
                "not acceptable", "request rejected", "malicious", "attack detected", "intrusion", "forbidden by",
                "security firewall", "web application firewall", "has blocked", "unauthorized request"]
ChallengePhrases = ["checking your browser", "verify you are human", "are you a robot", "captcha", "please wait",
                    "enable javascript", "ddos protection", "challenge", "just a moment", "human verification"]
ChallengeCookies = ["__cf_bm", "cf_clearance", "incap_ses", "visid_incap", "_abck", "bm_sv", "ak_bmsc", "datadome",
                    "_px", "_pxhd", "rbzid", "sucuri_cloudproxy_uuid", "fortiweb", "bigipserver", "ts0", "nsc_",
                    "citrix_ns_id", "awsalb", "human_", "__sp"]
ResetHints = ["connection reset", "reset by peer", "remote end closed", "timed out", "timeout", "broken pipe", "aborted"]

WafProbes = [
    ("sqli", "/?id=1%27%20OR%20%271%27%3D%271", "GET", None, None),
    ("xss", "/?q=%3Cscript%3Ealert(1)%3C%2Fscript%3E", "GET", None, None),
    ("traversal", "/?f=..%2F..%2F..%2F..%2Fetc%2Fpasswd", "GET", None, None),
    ("cmdi", "/?c=%3Bcat%20%2Fetc%2Fpasswd", "GET", None, None),
    ("union", "/?id=1%20UNION%20SELECT%201%2C2%2C3--", "GET", None, None),
    ("scanner-ua", "/", "GET", None, {"User-Agent": "sqlmap/1.5#dev (http://sqlmap.org)"}),
    ("sqli-post", "/", "POST", "id=1%27%20OR%20%271%27%3D%271&Submit=Submit", None),
]


def ParseCookies(SetCookies):
    Jar = {}
    for Sc in SetCookies or []:
        Name = Sc.split("=", 1)[0].strip()
        if Name:
            Jar[Name.lower()] = Sc
    return Jar


def EdgeSig(Headers, Cookies, Body, Status):
    H = {str(K).lower(): str(V).lower() for K, V in (Headers or {}).items()}
    Srv = H.get("server", "")
    Via = H.get("via", "")
    Text = Body.decode("utf-8", "ignore").lower() if isinstance(Body, (bytes, bytearray)) else str(Body or "").lower()
    CookieNames = [C.lower() for C in (Cookies or {})]
    Hits = []
    for Name, Kind, Hdrs, Cks, Srvs, Bodys, Conf in WafSigs:
        Why = []
        Score = 0
        for Key, Sub in Hdrs:
            if Sub is None:
                Matched = any(K == Key or (Key.endswith("-") and K.startswith(Key)) for K in H)
            else:
                Matched = any((K == Key or (Key.endswith("-") and K.startswith(Key))) and Sub in V for K, V in H.items())
            if Matched:
                Score += 40
                Why.append(f"header {Key}")
        for P in Cks:
            if any(C.startswith(P.lower()) for C in CookieNames):
                Score += 35
                Why.append(f"cookie {P}*")
                break
        for T in Srvs:
            if T in Srv or T in Via:
                Score += 30
                Why.append(f"server/via {T}")
                break
        for B in Bodys:
            if B in Text:
                Score += 20
                Why.append(f"body '{B}'")
                break
        if Score:
            Hits.append({"Name": Name, "Kind": Kind, "Conf": min(Conf, 40 + Score), "Why": Why[:4]})
    Hits.sort(key=lambda X: X["Conf"], reverse=True)
    return Hits


def BlockPageScore(Status, Headers, Body, Title="", Cookies=None):
    H = {str(K).lower(): str(V).lower() for K, V in (Headers or {}).items()}
    Text = Body.decode("utf-8", "ignore").lower() if isinstance(Body, (bytes, bytearray)) else str(Body or "").lower()
    T = (Title or "").lower()
    Score = 0
    Why = []
    if Status in BlockStatuses:
        Score += 25 if Status in (403, 406, 999) else 15
        Why.append(f"status {Status}")
    if any(P in Text for P in BlockPhrases):
        Score += 30
        Why.append("block phrase")
    if any(P in Text or P in T for P in ChallengePhrases):
        Score += 25
        Why.append("challenge phrase")
    if Status in BlockStatuses and 0 < len(Text) < 2500:
        Score += 10
        Why.append("small block body")
    if any(W in T for W in ("blocked", "forbidden", "denied", "attention", "security", "challenge", "captcha", "403", "406")):
        Score += 10
        Why.append("block title")
    Cn = [C.lower() for C in (Cookies or {})]
    if any(any(C.startswith(P) for P in ChallengeCookies) for C in Cn):
        Score += 20
        Why.append("challenge cookie")
    if Status == 429 or "retry-after" in H:
        Why.append("rate-limit")
    return min(Score, 100), Why


def ChallengeType(Headers, Body, Cookies, Status):
    Text = Body.decode("utf-8", "ignore").lower() if isinstance(Body, (bytes, bytearray)) else str(Body or "").lower()
    Cn = " ".join(C.lower() for C in (Cookies or {}))
    if Status == 429:
        return "rate-limit"
    if any(W in Text for W in ("captcha", "g-recaptcha", "hcaptcha", "are you a robot")):
        return "captcha"
    if any(W in Text for W in ("checking your browser", "just a moment", "enable javascript", "challenge-platform", "jschl")) or "__cf_bm" in Cn or "cf_clearance" in Cn:
        return "js-challenge"
    if any(W in Text for W in ("please wait", "ddos protection")):
        return "wait/anti-ddos"
    return None


def DetectEdge(Headers, Body, Cookies, Status, Title=""):
    Hits = EdgeSig(Headers, Cookies, Body, Status)
    Bps, Bwhy = BlockPageScore(Status, Headers, Body, Title, Cookies)
    Names = [H["Name"] for H in Hits]
    Kinds = set()
    for H in Hits:
        Kinds.update(H["Kind"].split("/"))
    Conf = max([H["Conf"] for H in Hits], default=0)
    Generic = False
    if Bps >= 55 and not any("waf" in H["Kind"] for H in Hits):
        Generic = True
        Conf = max(Conf, Bps)
        Kinds.add("waf")
    return {"Names": Names, "Kinds": sorted(Kinds), "Confidence": Conf, "BlockScore": Bps,
            "Generic": Generic, "Evidence": Bwhy, "Challenge": ChallengeType(Headers, Body, Cookies, Status), "Hits": Hits}


def CdnHeaderSig(Headers):
    for H in EdgeSig(Headers, {}, b"", 0):
        if "cdn" in H["Kind"] or "waf" in H["Kind"]:
            return H["Name"]
    return None


def AsnEdgeHint(Org):
    O = (Org or "").lower()
    Table = [("cloudflare", "Cloudflare", "cdn/waf"), ("akamai", "Akamai", "cdn/waf"), ("fastly", "Fastly", "cdn"),
             ("imperva", "Imperva", "waf"), ("incapsula", "Incapsula", "waf"), ("sucuri", "Sucuri", "waf"),
             ("stackpath", "StackPath", "cdn"), ("maxcdn", "StackPath", "cdn"), ("bunny", "BunnyCDN", "cdn"),
             ("keycdn", "KeyCDN", "cdn"), ("cachefly", "CacheFly", "cdn"), ("edgecast", "Edgecast", "cdn"),
             ("verizon", "Edgecast", "cdn"), ("cdnetworks", "CDNetworks", "cdn"), ("chinanetcenter", "Wangsu", "cdn"),
             ("wangsu", "Wangsu", "cdn"), ("arvan", "ArvanCloud", "cdn"), ("g-core", "G-Core", "cdn"),
             ("cloudfront", "AWS CloudFront", "cdn"), ("amazon", "AWS", "cloud"), ("google", "Google Cloud", "cloud"),
             ("microsoft", "Azure", "cloud"), ("azure", "Azure", "cloud"), ("alibaba", "Alibaba", "cloud"),
             ("aliyun", "Aliyun", "cloud"), ("tencent", "Tencent", "cloud"), ("huawei", "Huawei Cloud", "cloud")]
    for Tok, Label, Kind in Table:
        if Tok in O:
            return {"Label": Label, "Kind": Kind}
    return None


def WafProbe(Ip, Host, Scheme, Port=None):
    UseTls = Scheme == "https"
    Base = RawFetch(Ip, Host, UseTls, "/", Port)
    if not Base["Ok"]:
        Alt = RawFetch(Ip, Host, not UseTls, "/", Port)
        if Alt["Ok"]:
            Base = Alt
            UseTls = not UseTls
    if not Base["Ok"]:
        return {"Present": False, "Confidence": 0, "Names": [], "Kinds": [], "Evidence": ["no baseline response"],
                "Blocked": 0, "Probes": 0, "Challenge": None, "Passive": None, "Resets": 0}
    Passive = DetectEdge(Base["Headers"], Base["Body"], Base["Cookies"], Base["Status"], Base.get("Title", ""))
    Blocked = []
    Names = set(Passive["Names"])
    Kinds = set(Passive["Kinds"])
    Challenge = Passive["Challenge"]
    Resets = 0
    for Label, Path, Method, Data, XH in WafProbes:
        if Ctl.Stop.is_set():
            break
        R = RawFetch(Ip, Host, UseTls, Path, Port, Method=Method, Data=Data, ExtraHeaders=XH)
        Bps, _ = BlockPageScore(R["Status"], R["Headers"], R["Body"], R.get("Title", ""), R["Cookies"])
        Edge = DetectEdge(R["Headers"], R["Body"], R["Cookies"], R["Status"], R.get("Title", ""))
        Names.update(Edge["Names"])
        Kinds.update(Edge["Kinds"])
        if Edge["Challenge"]:
            Challenge = Edge["Challenge"]
        StatusFlip = R["Ok"] and R["Status"] in BlockStatuses and Base["Status"] not in BlockStatuses
        BodyBlock = R["Ok"] and Bps >= 60
        Reset = (not R["Ok"]) and any(H in str(R.get("Err", "")).lower() for H in ResetHints)
        if Reset:
            Resets += 1
        if StatusFlip or BodyBlock or Reset:
            Why = "reset" if Reset else (f"status {R['Status']}" if StatusFlip else f"block-page {Bps}")
            Blocked.append(f"{Label}: {Why}")
    Conf = Passive["Confidence"]
    if Blocked:
        Conf = max(Conf, 50 + 12 * len(Blocked) + 8 * Resets)
        Kinds.add("waf")
    elif Resets:
        Conf = max(Conf, 45)
        Kinds.add("waf")
    Present = bool(Blocked) or Passive["Generic"] or (Passive["Confidence"] >= 60 and any("waf" in K for K in Kinds))
    return {"Present": Present, "Confidence": min(Conf, 99), "Names": sorted(Names), "Kinds": sorted(Kinds),
            "Evidence": Blocked + Passive["Evidence"], "Blocked": len(Blocked), "Probes": len(WafProbes),
            "Challenge": Challenge, "Passive": Passive, "Resets": Resets}


def ScoreCandidate(Ip, Host, Scheme, Base, Root):
    if Ctl.Stop.is_set():
        return None
    Score = 0
    Reasons = []
    UseTls = Scheme == "https"
    Real = RawFetch(Ip, Host, UseTls)
    if not Real["Ok"]:
        AltTls = RawFetch(Ip, Host, not UseTls)
        if AltTls["Ok"]:
            Real = AltTls
            UseTls = not UseTls
    if not Real["Ok"]:
        return {"Ip": Ip, "Score": 0, "Verdict": "DEAD", "Reasons": ["no response on 80/443"], "Real": Real}
    Edge = DetectEdge(Real["Headers"], Real["Body"], Real["Cookies"], Real["Status"], Real["Title"])
    if "cdn" in Edge["Kinds"] and Edge["Confidence"] >= 60:
        return {"Ip": Ip, "Score": 0, "Verdict": "CDN-EDGE",
                "Reasons": [f"{', '.join(Edge['Names']) or 'CDN'} edge node ({Edge['Confidence']}%)"],
                "Real": Real, "CatchAll": False, "Tls": UseTls}
    if Real["Status"] in BlockStatuses and Edge["BlockScore"] >= 55 and (Edge["Generic"] or any("waf" in H["Kind"] for H in Edge["Hits"])):
        return {"Ip": Ip, "Score": 0, "Verdict": "WAF-EDGE",
                "Reasons": [f"{', '.join(Edge['Names']) or 'unknown WAF'} block page ({Edge['BlockScore']}%)"],
                "Real": Real, "CatchAll": False, "Tls": UseTls}
    Bogus = f"og{random.randint(10**9, 10**10)}-nope.{Root}"
    Decoy = RawFetch(Ip, Bogus, UseTls)
    CatchAll = False
    if Decoy["Ok"]:
        DecoyHash, _ = BodyPrint(Decoy["Body"])
        RealHash, _ = BodyPrint(Real["Body"])
        if Decoy["Status"] == Real["Status"] and DecoyHash == RealHash and RealHash is not None:
            CatchAll = True
    if Base["Title"] and Real["Title"] and Base["Title"] == Real["Title"]:
        Score += 45
        Reasons.append("title match")
    elif Base["Title"] and Real["Title"] and Base["Title"].lower() in Real["Title"].lower():
        Score += 25
        Reasons.append("title partial")
    if Real["Cert"] and Real["Cert"].get("Sans"):
        for San in Real["Cert"]["Sans"]:
            if San == Host or San == f"*.{Root}" or InScope(San, Root):
                Score += 20
                Reasons.append(f"cert SAN covers target ({San})")
                break
        if Base["Cert"] and Base["Cert"].get("Sha256") and Base["Cert"]["Sha256"] == Real["Cert"]["Sha256"]:
            Score += 10
            Reasons.append("identical cert fingerprint")
    if Base["Favicon"]:
        Cand = RawFetch(Ip, Host, UseTls, Path="/favicon.ico")
        if Cand["Ok"] and Cand["Body"]:
            CMmh = FaviconHash(Cand["Body"])
            if CMmh == Base["Favicon"]["Mmh3"]:
                Score += 35
                Reasons.append(f"favicon mmh3 match ({CMmh})")
            elif hashlib.sha256(Cand["Body"]).hexdigest() == Base["Favicon"]["Sha256"]:
                Score += 35
                Reasons.append("favicon sha256 match")
    AssetHits = 0
    if Score > 0 and Base["Assets"]:
        for Path, Meta in list(Base["Assets"].items())[:6]:
            Cand = RawFetch(Ip, Host, UseTls, Path=Path)
            if Cand["Ok"] and Cand["Body"]:
                if hashlib.sha256(Cand["Body"]).hexdigest() == Meta["Sha256"]:
                    AssetHits += 1
    if AssetHits:
        Score += min(20, AssetHits * 10)
        Reasons.append(f"{AssetHits} static asset(s) match")
    if Base["BodyLen"] and Real["Body"]:
        Ratio = min(len(Real["Body"]), Base["BodyLen"]) / max(len(Real["Body"]), Base["BodyLen"])
        if Ratio > 0.92:
            Score += 10
            Reasons.append("body length match")
    if Real["Status"] in (200, 301, 302, 403):
        Score += 5
    if Edge["Names"] and "cdn" not in Edge["Kinds"]:
        Reasons.append(f"host WAF present: {', '.join(Edge['Names'])}")
    if CatchAll:
        Score = int(Score * 0.35)
        Reasons.append("CATCH-ALL vhost (answers bogus Host) - downgraded")
    Score = min(Score, 100)
    if Score >= 70 and not CatchAll:
        Verdict = "CONFIRMED"
    elif Score >= 45:
        Verdict = "LIKELY"
    elif Score >= 20:
        Verdict = "POSSIBLE"
    else:
        Verdict = "WEAK"
    return {"Ip": Ip, "Score": Score, "Verdict": Verdict, "Reasons": Reasons,
            "Real": Real, "CatchAll": CatchAll, "Tls": UseTls}


OriginPorts = [80, 443, 8080, 8443, 8000, 8888, 2052, 2082, 2083, 2086, 2087, 2095, 2096]


def PortProbe(Ip):
    def Check(Port):
        if Ctl.Stop.is_set():
            return None
        try:
            S = socket.create_connection((Ip, Port), timeout=3)
            Banner = ""
            try:
                S.settimeout(2)
                S.sendall(b"HEAD / HTTP/1.0\r\n\r\n")
                Banner = S.recv(256).decode("iso-8859-1", "ignore").split("\r\n")[0]
            except Exception:
                pass
            S.close()
            return Port, Banner
        except Exception:
            return None
    return [R for _, R in RunPool(Check, OriginPorts, len(OriginPorts)) if R]


SecHeaders = ["strict-transport-security", "content-security-policy", "x-frame-options",
              "x-content-type-options", "referrer-policy", "permissions-policy"]


def HeaderAudit(Headers):
    Missing = [H for H in SecHeaders if H not in Headers]
    Leaky = {}
    for K in ("server", "x-powered-by", "x-aspnet-version", "x-generator", "via", "x-backend-server", "x-served-by"):
        if K in Headers:
            Leaky[K] = Headers[K]
    return Missing, Leaky


def GatherDns(Domain):
    Hdr("DNS & MAIL INTELLIGENCE")
    Records = {}
    for RType in ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA", "SRV"):
        if Ctl.Stop.is_set():
            break
        Vals = DnsQuery(Domain, RType)
        if Vals:
            Records[RType] = Vals
            Shown = ", ".join(Vals[:6]) + (" ..." if len(Vals) > 6 else "")
            Info(f"{Paint(RType.ljust(5), Pal.Mag)} {Shown}")
    MailIps = set()
    for Mx in Records.get("MX", []):
        Host = Mx.split()[-1].rstrip(".")
        if IsMailSaas(Host):
            Sub(f"mx {Host} -> managed mail SaaS, skipped as origin candidate", 2)
            continue
        for I in ResolveHost(Host):
            if IsRoutable(I) and not CdnOwner(I):
                MailIps.add(I)
                Hit(f"mail host {Paint(Host, Pal.White)} -> {Paint(I, Pal.Cyan)} (self-hosted, origin-adjacent)", 1)
    SpfIps, SpfTotal = ExpandSpf(Domain)
    Clean = {I for I in SpfIps if IsRoutable(I) and not CdnOwner(I)}
    if SpfTotal:
        Info(f"SPF expands to {Paint(str(SpfTotal), Pal.Cyan)} authorized sender(s); {Paint(str(len(Clean)), Pal.Green)} look like the domain's own infra")
        for I in list(Clean)[:10]:
            Sub(f"spf own ip -> {I}", 2)
    return Records, MailIps, Clean


def CollectPassive(Root):
    with Spin("querying CT logs"):
        Crt = GetCrtSh(Root) | GetCertSpotter(Root)
    Info(f"certificate transparency returned {Paint(str(len(Crt)), Pal.Cyan)} names")
    with Spin("pulling passive DNS (WB/OTX/HT/Rapiddns)"):
        Passive = GetWayback(Root) | GetOtx(Root) | GetHackerTarget(Root) | GetRapidDns(Root)
    Info(f"passive DNS returned {Paint(str(len(Passive)), Pal.Cyan)} names")
    with Spin("mining urlscan.io for hostnames + raw origin IPs"):
        UScanSubs, UScanIps = GetUrlscan(Root)
    if UScanSubs or UScanIps:
        Info(f"urlscan returned {Paint(str(len(UScanSubs)), Pal.Cyan)} names, {Paint(str(len(UScanIps)), Pal.Green)} non-CDN IP(s) to validate")
    Show = sorted(UScanIps)
    for I in Show[:12]:
        Info(f"urlscan candidate IP {Paint(I, Pal.Cyan)} (a scan resolved here - will validate)")
    if len(Show) > 12:
        Sub(f"... {len(Show) - 12} more candidate IP(s) queued", 1)
    with Spin("scraping Robots/Sitemap/Security.txt for hostnames"):
        Scraped = ParsePassivePaths("https", Root, Root)
    if Scraped:
        Info(f"page assets referenced {Paint(str(len(Scraped)), Pal.Cyan)} hostnames")
    with Spin("checking for wildcard DNS"):
        Wildcard = WildcardIps(Root)
    if Wildcard:
        Warn(f"wildcard DNS detected ({', '.join(list(Wildcard)[:3])}) - brute hits on these are ignored")
    Pool = {N for N in (Crt | Passive | UScanSubs | Scraped) if InScope(N, Root)}
    Pool.add(Root)
    return Pool, UScanIps, Wildcard


def NeighborScan(Ip, Host, Scheme, Base, Skip, Root):
    try:
        Net = ipaddress.ip_network(Ip + "/24", strict=False)
    except Exception:
        return []
    Port = 443 if Scheme == "https" else 80
    Hosts = [str(H) for H in Net.hosts() if str(H) not in Skip]

    def Alive(Cand):
        if Ctl.Stop.is_set():
            return None
        try:
            S = socket.create_connection((Cand, Port), timeout=2)
            S.close()
            return Cand
        except Exception:
            return None

    Live = [R for _, R in RunPool(Alive, Hosts, Cfg.Threads) if R][:60]
    Info(f"{Net} -> {Paint(str(len(Live)), Pal.Cyan)} host(s) with :{Port} open, validating vhost")
    Hits = []

    def Val(Cand):
        return ScoreCandidate(Cand, Host, Scheme, Base, Root)

    def OnRes(Cand, Sc):
        if Sc and Sc["Verdict"] in ("CONFIRMED", "LIKELY"):
            Hit(f"neighbour {Paint(Sc['Ip'], Pal.White)} {Paint(Sc['Verdict'], Pal.Bold + Pal.Green)} {Bar(Sc['Score'])} {Sc['Score']}%", 1)
            Hits.append(Sc)

    RunPool(Val, Live, min(Cfg.Threads, 20), OnRes)
    return Hits


def RunRecon(RawTarget, Mode, Words, OutPath=None, DoBrute=True, Neighbors=False, Root=None, Scope="domain", DoSubs=True, DoWafProbe=True):
    Ctl.Stop.clear()
    TryUpgradePsl()
    Tgt = NormalizeTarget(RawTarget)
    Host = Tgt["Host"]
    Hdr("TARGET")
    Info(f"input     {Paint(RawTarget, Pal.White)}")
    Info(f"host      {Paint(Host, Pal.White)}")
    Info(f"type      {Paint(Tgt['Kind'], Pal.Cyan)}")
    Report = {"Target": Tgt, "Mode": Mode, "StartedAt": datetime.now().isoformat(),
              "Dns": {}, "Subdomains": {}, "Candidates": [], "Findings": [], "Partial": False}
    if Tgt["Kind"] == "ip":
        return ReconIp(Tgt, Report, OutPath)
    Auto = RegistrableDomain(Host)
    if not Root or not InScope(Host, Root):
        Root = Auto or Host
    Source = "manual" if (Auto and Root != Auto) else PslSource
    Report["Scope"] = {"Root": Root, "Breadth": Scope, "Source": Source,
                       "SubdomainRecon": DoSubs and Scope == "domain"}
    if Scope == "host":
        Info(f"scope     {Paint(Host, Pal.Green)} (this host only)")
    else:
        Info(f"scope     {Paint('*.' + Root, Pal.Green)} (locked)  {Paint('via ' + Source, Pal.Grey)}")
    if Source in ("none", "builtin"):
        Warn("offline suffix fallback in use - verify the scope root, or pass --root / --psl")
    if sys.stdin.isatty():
        Sub("tip: Ctrl+C pauses the scan - resume, skip, or save partial results", 1)

    State = {"Front": [], "Mail": set(), "Spf": set(), "Subs": Report["Subdomains"],
             "Urlscan": set(), "Pool": set(), "Wildcard": set(), "Done": set(),
             "BruteDone": set(), "Base": None, "Scored": [], "ValDone": set(), "DeepDone": set(), "Waf": None}
    Candidates = []
    Seen = set()

    def Push(I):
        if I in Seen:
            return
        if IsRoutable(I) and not CdnOwner(I):
            Seen.add(I)
            Candidates.append(I)

    def RebuildCandidates():
        Sc = sorted(State["Scored"], key=lambda X: X["Score"], reverse=True)
        Rows = [{"Ip": S["Ip"], "Score": S["Score"], "Verdict": S["Verdict"], "Reasons": S["Reasons"]} for S in Sc]
        Rows += [{"Ip": I, "Score": 0, "Verdict": "PENDING", "Reasons": []} for I in Candidates if I not in State["ValDone"]]
        Report["Candidates"] = Rows

    def PhaseEdge():
        Hdr("EDGE/CDN POSTURE")
        Front = ResolveHost(Host)
        State["Front"] = Front
        for I in Front:
            Owner = CdnOwner(I)
            Asn = AsnLookup(I)
            OwnerTxt = Paint(Owner, Pal.Yellow) if Owner else Paint("direct (no known cdn)", Pal.Green)
            AsnTxt = f" {Paint('AS' + Asn['Asn'] + ' ' + Asn['Org'], Pal.Grey)}" if Asn else ""
            Info(f"{Paint(I.ljust(16), Pal.Cyan)} {OwnerTxt}{AsnTxt}")
            if Asn and not Owner:
                Hint = AsnEdgeHint(Asn["Org"])
                if Hint:
                    Sub(f"asn hint: {Hint['Label']} ({Hint['Kind']}) - annotation only, not excluded", 2)
        Behind = any(CdnOwner(I) for I in Front)
        Report["BehindCdn"] = Behind
        if Behind:
            Warn(f"{Host} is fronted by a CDN/WAF - origin IP is hidden, hunting for the real one")
        else:
            Good(f"{Host} does not resolve to a known CDN - the A record may already be origin")
        Apex = ZoneApex(Host)
        Report["Scope"]["ZoneApex"] = Apex
        if Apex and Apex != Root:
            Sub(f"dns zone apex: {Apex} (delegated subzone; scope stays at {Root})", 1)

    def PhaseWaf():
        Hdr("WAF/EDGE DETECTION")
        Front = State["Front"] or ResolveHost(Host)
        Ip = next((I for I in Front if CdnOwner(I)), Front[0] if Front else None)
        if not Ip:
            Info("no front IP to assess")
            return
        UseTls = Tgt["Scheme"] == "https"
        R = RawFetch(Ip, Host, UseTls, "/", Tgt.get("Port"))
        if not R["Ok"]:
            R = RawFetch(Ip, Host, not UseTls, "/", Tgt.get("Port"))
        Passive = DetectEdge(R["Headers"], R["Body"], R["Cookies"], R["Status"], R["Title"]) if R["Ok"] else None
        if DoWafProbe:
            Sub("active differential probing (benign attack-shaped requests) - authorized targets only", 1)
            Res = WafProbe(Ip, Host, Tgt["Scheme"], Tgt.get("Port"))
        else:
            Res = {"Present": bool(Passive and (Passive["Generic"] or Passive["Confidence"] >= 60)),
                   "Confidence": Passive["Confidence"] if Passive else 0,
                   "Names": Passive["Names"] if Passive else [], "Kinds": Passive["Kinds"] if Passive else [],
                   "Evidence": Passive["Evidence"] if Passive else [], "Blocked": 0, "Probes": 0,
                   "Challenge": Passive["Challenge"] if Passive else None, "Passive": Passive, "Resets": 0}
        State["Waf"] = Res
        Report["Findings"].append({"Type": "waf", "Ip": Ip, "Present": Res["Present"],
                                   "Names": Res["Names"], "Kinds": Res["Kinds"], "Confidence": Res["Confidence"],
                                   "Challenge": Res["Challenge"], "Blocked": Res["Blocked"],
                                   "Probes": Res["Probes"], "Evidence": Res["Evidence"][:10]})
        if Res["Present"]:
            Names = ", ".join(Res["Names"]) or "unknown/generic WAF"
            Good(f"WAF/edge detected: {Paint(Names, Pal.Yellow)}  {Res['Confidence']}%  kinds={','.join(Res['Kinds']) or '?'}")
            if Res["Challenge"]:
                Sub(f"challenge type: {Res['Challenge']}", 1)
            if Res["Blocked"]:
                Sub(f"behavioral: {Res['Blocked']}/{Res['Probes']} probes blocked/reset", 1)
            for E in Res["Evidence"][:5]:
                Sub(f"evidence: {E}", 2)
        else:
            Info("no WAF/edge fingerprint or blocking behavior observed on the front")

    def PhaseDns():
        Dns, Mail, Spf = GatherDns(Host)
        Report["Dns"] = Dns
        State["Mail"] = Mail
        State["Spf"] = Spf

    def PhaseCollect():
        Hdr("SUBDOMAIN RECON")
        Pool, UIps, Wildcard = CollectPassive(Root)
        State["Pool"] |= Pool
        State["Urlscan"] |= UIps
        State["Wildcard"] = Wildcard

    def PhaseResolve():
        Todo = sorted(N for N in State["Pool"] if N not in State["Done"])
        if not Todo:
            return
        Step(f"resolving {len(Todo)} discovered names")

        def Work(N):
            if Ctl.Stop.is_set():
                return None
            return N, ResolveHost(N)

        def OnRes(N, R):
            if R is None:
                return
            Name, Ips = R
            State["Done"].add(Name)
            if not Ips:
                return
            if State["Wildcard"] and set(Ips).issubset(State["Wildcard"]) and Name != Root:
                return
            State["Subs"][Name] = Ips
            if any(not CdnOwner(I) and IsRoutable(I) for I in Ips):
                Hit(f"{Paint(Name, Pal.White)} -> {Paint(', '.join(Ips), Pal.Cyan)} {Paint('[edge/non-cdn]', Pal.Green)}", 1)
            else:
                Sub(f"{Name} -> {', '.join(Ips)}", 2)

        RunPool(Work, Todo, Cfg.Threads, OnRes)

    def PhaseBrute():
        Step(f"brute-forcing {len(Words)} common subdomains")
        BruteSubs(Root, Words, State["Wildcard"], State["BruteDone"], State["Subs"])

    def PhaseAxfr():
        Hdr("ZONE TRANSFER CHECK")
        Axfr = ZoneTransfer(Root)
        if Axfr:
            Report["Findings"].append({"Type": "zone_transfer", "Records": len(Axfr)})
            for K in list(Axfr)[:20]:
                if Ctl.Stop.is_set():
                    break
                for I in ResolveHost(K):
                    State["Subs"].setdefault(K, []).append(I)
        else:
            Info("no AXFR leak (nameservers refused transfer)")

    def PhaseUrlscanOnly():
        with Spin("mining urlscan.io for raw origin IP leaks"):
            _, UIps = GetUrlscan(Root, OnlyHost=Host if (Scope == "host" or not DoSubs) else None)
        State["Urlscan"] |= UIps
        for I in sorted(UIps):
            Info(f"urlscan candidate IP {Paint(I, Pal.Cyan)} (a scan resolved here - will validate)")

    def GatherCandidates():
        for I in State["Front"]:
            Push(I)
        for I in sorted(State["Urlscan"]):
            Push(I)
        for I in sorted(State["Spf"]):
            Push(I)
        for I in sorted(State["Mail"]):
            Push(I)
        for Ips in State["Subs"].values():
            for I in Ips:
                Push(I)
        if len(Candidates) > Cfg.MaxCandidates:
            Warn(f"{len(Candidates)} candidates gathered - validating the top {Cfg.MaxCandidates} (apex first)")
            del Candidates[Cfg.MaxCandidates:]
        RebuildCandidates()

    def DriftCheck():
        if Source in ("none", "builtin"):
            Kids = {N[:-(len(Root) + 1)].split(".")[-1] for N in State["Subs"] if N != Root and InScope(N, Root)}
            if len(Kids) > 150:
                Warn(f"{len(Kids)} distinct direct children under {Root} - this may be a registry suffix, not one org; verify or set --root")

    def PhaseBaseline():
        with Spin("fingerprinting baseline (Title/Favi/Assets/Cert)"):
            State["Base"] = BuildBaseline(Tgt)
        Base = State["Base"]
        FavTxt = f"mmh3={Base['Favicon']['Mmh3']}" if Base["Favicon"] else "none"
        Info(f"baseline title: {Paint(Base['Title'][:60] or '(empty)', Pal.White)}")
        Info(f"baseline favicon: {Paint(FavTxt, Pal.Cyan)}  assets:{len(Base['Assets'])}")

    def PhaseValidate():
        Hdr("ORIGIN VALIDATION")
        if not Candidates:
            Warn("no non-CDN candidate IPs surfaced - try full mode or a bigger wordlist")
            return
        Todo = [I for I in Candidates if I not in State["ValDone"]]
        if not Todo:
            return
        Info(f"validating {Paint(str(len(Todo)), Pal.Cyan)} candidate IP(s) against baseline")
        Base = State["Base"] or EmptyBase()

        def Work(I):
            return ScoreCandidate(I, Host, Tgt["Scheme"], Base, Root)

        def OnRes(I, Sc):
            if Sc is None:
                return
            State["ValDone"].add(I)
            State["Scored"].append(Sc)
            if Sc["Verdict"] in ("CONFIRMED", "LIKELY"):
                Hit(f"{Paint(I.ljust(16), Pal.White)} {Paint(Sc['Verdict'], Pal.Bold + Pal.Green)} {Bar(Sc['Score'])} {Sc['Score']}%  {Paint('· '.join(Sc['Reasons'][:3]), Pal.Grey)}", 1)
            elif Sc["Verdict"] == "POSSIBLE":
                Info(f"{Paint(I.ljust(16), Pal.Cyan)} {Paint('POSSIBLE', Pal.Yellow)} {Bar(Sc['Score'])} {Sc['Score']}%  {Paint('· '.join(Sc['Reasons'][:2]), Pal.Grey)}")
            elif Sc["Verdict"] in ("CDN-EDGE", "WAF-EDGE"):
                Info(f"{Paint(I.ljust(16), Pal.Grey)} {Paint(Sc['Verdict'], Pal.Yellow)} {Paint(Sc['Reasons'][0], Pal.Grey)}")
            else:
                Sub(f"{I.ljust(16)} {Sc['Verdict']} {Sc['Score']}%", 2)
            RebuildCandidates()

        RunPool(Work, Todo, min(Cfg.Threads, 20), OnRes)
        RebuildCandidates()

    def PhaseDeep():
        Winners = [S for S in State["Scored"] if S["Verdict"] in ("CONFIRMED", "LIKELY")]
        if not Winners:
            return
        Hdr("DEEP PROBE ON ORIGIN HITS")
        for S in sorted(Winners, key=lambda X: X["Score"], reverse=True)[:5]:
            if Ctl.Stop.is_set():
                break
            Ip = S["Ip"]
            if Ip in State["DeepDone"]:
                continue
            Rev = ReverseDns(Ip)
            Asn = AsnLookup(Ip)
            Good(f"{Ip}  {S['Verdict']} ({S['Score']}%)")
            if Rev:
                Sub(f"ptr   {Rev}", 1)
            if Asn:
                Sub(f"asn   AS{Asn['Asn']} {Asn['Org']} [{Asn['Cc']}] {Asn['Prefix']}", 1)
            Assoc = IpAssociations(Ip, S["Real"], Rev, (Asn or {}).get("Org", ""))
            if Assoc["Service"]:
                Sub(f"service  {Assoc['Service']}", 1)
            if Assoc["Domains"]:
                Sub(f"domains on IP ({len(Assoc['Domains'])}): {', '.join(Assoc['Domains'][:8])}", 1)
                if len(Assoc["Domains"]) > 8:
                    Sub(f"... +{len(Assoc['Domains']) - 8} more in report", 1)
            Ports = PortProbe(Ip)
            if Ports:
                PortTxt = ", ".join(f"{P}" + (f"({B[:24]})" if B else "") for P, B in Ports)
                Sub(f"ports {PortTxt}", 1)
            Missing, Leaky = HeaderAudit(S["Real"]["Headers"])
            if Leaky:
                Sub(f"leaky headers: {', '.join(f'{K}={V}' for K, V in Leaky.items())}", 1)
            if Missing:
                Sub(f"missing sec headers: {', '.join(Missing)}", 2)
            State["DeepDone"].add(Ip)
            Report["Findings"].append({"Type": "origin", "Ip": Ip, "Verdict": S["Verdict"],
                                       "Score": S["Score"], "Ptr": Rev, "Asn": Asn,
                                       "OpenPorts": [P for P, _ in Ports], "LeakyHeaders": Leaky,
                                       "Service": Assoc["Service"], "AssociatedDomains": Assoc["Domains"]})

    def PhaseNeighbors():
        Winners = [S for S in State["Scored"] if S["Verdict"] in ("CONFIRMED", "LIKELY") and ":" not in S["Ip"]]
        if not Winners:
            return
        Hdr("NEIGHBOUR SWEEP (/24 of confirmed origins)")
        Warn("neighbouring IPs may belong to unrelated third parties - authorized ranges only")
        Already = set(Seen)
        NewHits = []
        Base = State["Base"] or EmptyBase()
        for S in Winners[:3]:
            if Ctl.Stop.is_set():
                break
            Found = NeighborScan(S["Ip"], Host, Tgt["Scheme"], Base, Already, Root)
            for F in Found:
                Already.add(F["Ip"])
                NewHits.append(F)
        if NewHits:
            State["Scored"] += NewHits
            RebuildCandidates()
            Good(f"neighbour sweep found {len(NewHits)} additional origin host(s)")
        else:
            Info("neighbour sweep found no additional vhosts")

    WantSubs = DoSubs and Scope == "domain" and Mode in ("full", "quick", "subs")
    try:
        Phase("edge / cdn posture", PhaseEdge)
        Phase("waf / edge detection", PhaseWaf)
        Phase("dns & mail intelligence", PhaseDns)
        if WantSubs:
            Phase("passive subdomain collection", PhaseCollect)
            Phase("resolving discovered names", PhaseResolve)
            if DoBrute and Words:
                Phase("subdomain brute force", PhaseBrute)
            Phase("zone transfer check", PhaseAxfr)
            Edge = {K: V for K, V in State["Subs"].items() if any(not CdnOwner(I) and IsRoutable(I) for I in V)}
            Good(f"{len(State['Subs'])} live subdomains, {len(Edge)} expose at least one non-CDN IP")
            DriftCheck()
        else:
            Phase("urlscan origin mining", PhaseUrlscanOnly)
        GatherCandidates()
        if Mode == "subs":
            Report["FinishedAt"] = datetime.now().isoformat()
            Summary(Report, Candidates, [])
            if OutPath:
                SaveReport(Report, OutPath)
            return Report
        Phase("baseline fingerprint", PhaseBaseline)
        Phase("origin validation", PhaseValidate)
        Phase("deep probe", PhaseDeep)
        if Neighbors:
            Phase("neighbour sweep", PhaseNeighbors)
    except ScanAbort as E:
        E.Report = Report
        Report["Partial"] = True
        Report["FinishedAt"] = datetime.now().isoformat()
        if E.Save:
            Summary(Report, Candidates, Report["Candidates"])
            Path = OutPath
            if not Path and sys.stdin.isatty():
                try:
                    Path = Prompt("save partial report as", Default="partial-report.txt")
                except KeyboardInterrupt:
                    Path = None
            if Path:
                SaveReport(Report, Path)
        raise
    Report["FinishedAt"] = datetime.now().isoformat()
    Summary(Report, Candidates, State["Scored"])
    if OutPath:
        SaveReport(Report, OutPath)
    return Report


def ReconIp(Tgt, Report, OutPath):
    Ip = Tgt["Host"]
    Holder = {"R": None}

    def PhaseIntel():
        Hdr("IP INTELLIGENCE")
        Rev = ReverseDns(Ip)
        Asn = AsnLookup(Ip)
        Cdn = CdnOwner(Ip)
        if Rev:
            Hit(f"ptr   {Paint(Rev, Pal.White)}", 1)
        if Asn:
            Info(f"asn   AS{Asn['Asn']} {Paint(Asn['Org'], Pal.Cyan)} [{Asn['Cc']}] {Asn['Prefix']}")
        if Cdn:
            Warn(f"this IP belongs to {Cdn} - it is CDN/edge space, not an origin")
        Hdr("TLS/VHOST LEAK")
        R = RawFetch(Ip, Ip, True, Port=Tgt.get("Port"))
        Holder["R"] = R
        if R["Ok"] and R["Cert"]:
            if R["Cert"].get("Cn"):
                Hit(f"cert CN   {Paint(R['Cert']['Cn'], Pal.White)}", 1)
            for San in R["Cert"].get("Sans", [])[:30]:
                Hit(f"cert SAN  {Paint(San, Pal.Cyan)}", 1)
            Info(f"issuer    {R['Cert'].get('Issuer', '')}  expires {R['Cert'].get('NotAfter', '')}")
            Report["Findings"].append({"Type": "cert", "Cn": R["Cert"].get("Cn"), "Sans": R["Cert"].get("Sans")})

    def PhasePorts():
        Hdr("PORTS & HEADERS")
        Ports = PortProbe(Ip)
        for P, B in Ports:
            Hit(f"port {str(P).ljust(5)} open  {Paint(B[:50], Pal.Grey)}", 1)
        R = Holder["R"]
        if R and R["Ok"]:
            Missing, Leaky = HeaderAudit(R["Headers"])
            for K, V in Leaky.items():
                Info(f"header leak  {Paint(K, Pal.Mag)}: {V}")
            if Missing:
                Sub(f"missing sec headers: {', '.join(Missing)}", 1)
        Report["Findings"].append({"Type": "ports", "Open": [P for P, _ in Ports]})

    try:
        Phase("ip intelligence", PhaseIntel)
        Phase("port probe", PhasePorts)
    except ScanAbort as E:
        E.Report = Report
        Report["Partial"] = True
        Report["FinishedAt"] = datetime.now().isoformat()
        if E.Save:
            Summary(Report, [Ip], [])
            Path = OutPath
            if not Path and sys.stdin.isatty():
                try:
                    Path = Prompt("save partial report as", Default="partial-report.txt")
                except KeyboardInterrupt:
                    Path = None
            if Path:
                SaveReport(Report, Path)
        raise
    Report["FinishedAt"] = datetime.now().isoformat()
    Summary(Report, [Ip], [])
    if OutPath:
        SaveReport(Report, OutPath)
    return Report


def Summary(Report, Candidates, Scored):
    Hdr("SUMMARY")
    if Report.get("Partial"):
        print(Paint("  (partial run - interrupted before completion)", Pal.Yellow))
    Arrow = Glyph("➜", "->")
    Conf = [S for S in Scored if S["Verdict"] == "CONFIRMED"]
    Likely = [S for S in Scored if S["Verdict"] == "LIKELY"]
    Poss = [S for S in Scored if S["Verdict"] == "POSSIBLE"]
    if Conf:
        print(Paint("  ORIGIN IP CONFIRMED:", Pal.Bold + Pal.Green))
        for S in Conf:
            print(f"    {Paint(Arrow, Pal.Green)} {Paint(S['Ip'], Pal.Bold + Pal.White)}  {Bar(S['Score'])} {S['Score']}%  {Paint('· '.join(S['Reasons'][:3]), Pal.Grey)}")
    if Likely:
        print(Paint("  LIKELY ORIGIN:", Pal.Bold + Pal.Yellow))
        for S in Likely:
            print(f"    {Paint(Arrow, Pal.Yellow)} {Paint(S['Ip'], Pal.White)}  {Bar(S['Score'])} {S['Score']}%")
    if Poss:
        print(Paint("  POSSIBLE:", Pal.Orange))
        print("    " + ", ".join(Paint(S["Ip"], Pal.Orange) for S in Poss))
    if not (Conf or Likely or Poss):
        if Candidates:
            print(Paint(f"  no origin confirmed. {len(Candidates)} candidate IP(s) gathered:", Pal.Grey))
            print("    " + ", ".join(Candidates[:30]))
        else:
            print(Paint("  nothing actionable surfaced this run.", Pal.Grey))
    Subs = Report.get("Subdomains", {})
    if Subs:
        print(Paint(f"  subdomains discovered: {len(Subs)}", Pal.Grey))
    Finds = Report.get("Findings", [])
    if Finds:
        print(Paint(f"  findings logged: {len(Finds)}", Pal.Grey))
    Waf = next((F for F in Finds if F.get("Type") == "waf"), None)
    if Waf and Waf.get("Present"):
        print(Paint(f"  WAF/edge: {', '.join(Waf['Names']) or 'unknown'} ({Waf['Confidence']}%)", Pal.Yellow))
    print()


def WriteTextReport(Report, Path):
    Tgt = Report.get("Target", {})
    Scope = Report.get("Scope", {})
    L = []
    L.append("=" * 66)
    L.append("  ORIGENIE RECON REPORT")
    L.append("=" * 66)
    L.append(f"  target        : {Tgt.get('Host', '?')}  ({Tgt.get('Kind', '?')})")
    L.append(f"  scheme        : {Tgt.get('Scheme', '')}")
    L.append(f"  mode          : {Report.get('Mode', '')}")
    if Scope:
        L.append(f"  scope root    : {Scope.get('Root', '')}  ({Scope.get('Breadth', '')}, {Scope.get('Source', '')})")
        if Scope.get("ZoneApex"):
            L.append(f"  dns zone apex : {Scope['ZoneApex']}")
    L.append(f"  generated     : {Report.get('StartedAt', '')}")
    L.append(f"  finished      : {Report.get('FinishedAt', '')}")
    L.append(f"  partial       : {'yes (interrupted)' if Report.get('Partial') else 'no'}")
    if "BehindCdn" in Report:
        L.append(f"  behind CDN    : {'yes' if Report['BehindCdn'] else 'no'}")
    L.append("")
    Cands = Report.get("Candidates", [])
    Conf = [C for C in Cands if C["Verdict"] == "CONFIRMED"]
    Likely = [C for C in Cands if C["Verdict"] == "LIKELY"]
    Poss = [C for C in Cands if C["Verdict"] == "POSSIBLE"]
    Pend = [C for C in Cands if C["Verdict"] == "PENDING"]
    L.append("-" * 66)
    L.append("  ORIGIN IP RESULTS")
    L.append("-" * 66)
    if Conf:
        L.append("  [CONFIRMED]")
        for C in Conf:
            L.append(f"    {C['Ip']}   score {C['Score']}%")
            for R in C.get("Reasons", []):
                L.append(f"       - {R}")
    if Likely:
        L.append("  [LIKELY]")
        for C in Likely:
            L.append(f"    {C['Ip']}   score {C['Score']}%")
            for R in C.get("Reasons", []):
                L.append(f"       - {R}")
    if Poss:
        L.append("  [POSSIBLE]")
        for C in Poss:
            L.append(f"    {C['Ip']}   score {C['Score']}%")
    if Pend:
        L.append("  [NOT YET VALIDATED]")
        L.append("    " + ", ".join(C["Ip"] for C in Pend[:40]))
    if not (Conf or Likely or Poss or Pend):
        L.append("  no origin confirmed.")
    L.append("")
    Dns = Report.get("Dns", {})
    if Dns:
        L.append("-" * 66)
        L.append("  DNS RECORDS")
        L.append("-" * 66)
        for RType, Vals in Dns.items():
            for V in Vals:
                L.append(f"  {RType:6} {V}")
        L.append("")
    Subs = Report.get("Subdomains", {})
    if Subs:
        L.append("-" * 66)
        L.append(f"  SUBDOMAINS ({len(Subs)})")
        L.append("-" * 66)
        for Host in sorted(Subs):
            Ips = Subs[Host]
            Ips = Ips if isinstance(Ips, list) else [Ips]
            L.append(f"  {Host} -> {', '.join(str(I) for I in Ips)}")
        L.append("")
    Finds = Report.get("Findings", [])
    if Finds:
        L.append("-" * 66)
        L.append("  FINDINGS")
        L.append("-" * 66)
        for F in Finds:
            Kind = F.get("Type", "?")
            if Kind == "origin":
                if F.get("Service"):
                    L.append(f"     service : {F['Service']}")
                if F.get("AssociatedDomains"):
                    Doms = F["AssociatedDomains"]
                    L.append(f"     domains on IP ({len(Doms)}): {', '.join(Doms[:20])}")
                    if len(Doms) > 20:
                        L.append(f"       ... +{len(Doms) - 20} more")
                L.append(f"  origin {F.get('Ip')} [{F.get('Verdict')} {F.get('Score')}%]")
                if F.get("Ptr"):
                    L.append(f"     ptr   : {F['Ptr']}")
                if F.get("Asn"):
                    A = F["Asn"]
                    L.append(f"     asn   : AS{A.get('Asn')} {A.get('Org')} [{A.get('Cc')}] {A.get('Prefix')}")
                if F.get("OpenPorts"):
                    L.append(f"     ports : {', '.join(str(P) for P in F['OpenPorts'])}")
                if F.get("LeakyHeaders"):
                    L.append(f"     leaky : {F['LeakyHeaders']}")
            elif Kind == "waf":
                Names = ", ".join(F.get("Names") or []) or "unknown/generic"
                L.append(f"  WAF/edge {'PRESENT' if F.get('Present') else 'not detected'}: {Names}  ({F.get('Confidence')}%)")
                if F.get("Challenge"):
                    L.append(f"     challenge : {F['Challenge']}")
                if F.get("Probes"):
                    L.append(f"     probes    : {F.get('Blocked')}/{F['Probes']} blocked/reset")
                for E in (F.get("Evidence") or [])[:5]:
                    L.append(f"     evidence  : {E}")
            elif Kind == "zone_transfer":
                L.append(f"  AXFR zone transfer leaked {F.get('Records')} records")
            elif Kind == "cert":
                L.append(f"  cert CN {F.get('Cn')}  SANs: {', '.join(F.get('Sans') or [])[:400]}")
            elif Kind == "ports":
                L.append(f"  open ports: {', '.join(str(P) for P in F.get('Open', []))}")
            else:
                L.append(f"  {F}")
        L.append("")
    L.append("=" * 66)
    L.append("  generated by Origenie - authorized testing only")
    L.append("=" * 66)
    with open(Path, "w", encoding="utf-8", errors="replace") as Fh:
        Fh.write("\n".join(L) + "\n")


def SaveReport(Report, Path):
    try:
        if Path.lower().endswith(".json"):
            with open(Path, "w", encoding="utf-8") as F:
                json.dump(Report, F, indent=2, default=str)
        else:
            WriteTextReport(Report, Path)
        Good(f"report written -> {Path}")
    except Exception as E:
        Fail(f"could not write report: {E}")


# Interactive
def Prompt(Question, Default=None, Choices=None):
    Suffix = ""
    if Choices:
        Suffix = Paint(f" [{'/'.join(Choices)}]", Pal.Grey)
    if Default is not None:
        Suffix += Paint(f" ({Default})", Pal.Grey)
    Caret = Glyph("›", ">")
    while True:
        try:
            Ans = input(f" {Paint('?', Pal.Pink)} {Paint(Question, Pal.White)}{Suffix} {Paint(Caret, Pal.Pink)} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            raise KeyboardInterrupt
        if not Ans and Default is not None:
            return Default
        if Choices and Ans not in Choices:
            Fail(f"pick one of: {', '.join(Choices)}")
            continue
        if Ans:
            return Ans


def PromptInt(Question, Default, Min, Max):
    while True:
        Ans = Prompt(Question, Default=str(Default))
        try:
            Val = int(Ans)
        except ValueError:
            Fail(f"enter a whole number between {Min} and {Max}")
            continue
        if Min <= Val <= Max:
            return Val
        Fail(f"enter a whole number between {Min} and {Max}")


def AskTarget():
    while True:
        Raw = Prompt("Domain/URL/IP (or a file of targets)")
        if os.path.isfile(Raw):
            return Raw, True
        Tgt, Err = ParseTarget(Raw)
        if Tgt:
            return Raw, False
        Pathy = (("/" in Raw or "\\" in Raw) and "://" not in Raw) or Raw.lower().endswith((".txt", ".list", ".lst"))
        if Pathy:
            Fail(f"No such file: {Raw} - and it is not a valid domain either")
        else:
            Fail(Err)
        print(Paint("    Try again, e.g. example.com  |  https://example.com", Pal.Grey))


def ChooseScope(Tgt, Root=None):
    Host = Tgt["Host"]
    Root = Root or RegistrableDomain(Host) or Host
    Scope = "domain"
    if Tgt["Kind"] == "domain" and Host != Root and sys.stdin.isatty():
        Info(f"{Paint(Host, Pal.White)} is a subdomain of {Paint(Root, Pal.Cyan)} {Paint('(via ' + PslSource + ')', Pal.Grey)}")
        if PslSource in ("none", "builtin"):
            Warn("offline suffix fallback - confirm this root is correct (or pass --root)")
        print(f"   {Paint('h', Pal.Cyan)}  this host only       {Paint('- just ' + Host, Pal.Grey)}")
        print(f"   {Paint('d', Pal.Cyan)}  whole domain         {Paint('- ' + Root + ' + its subdomains (nothing else)', Pal.Grey)}")
        Choice = Prompt("recon scope", Default="d", Choices=["h", "d"])
        Scope = "host" if Choice == "h" else "domain"
    return Root, Scope


def AskReport(IsBatch=False):
    Want = Prompt("write the findings to a report file?", Default="y", Choices=["y", "n"])
    if Want != "y":
        return None
    if IsBatch:
        Dir = Prompt("report folder name", Default="origenie-reports")
        print(Paint(f"    -> per-target reports + aggregate land in ./{Dir}/", Pal.Grey))
        return Dir
    return Prompt("report file name (.txt = readable, .json = machine)", Default="report.txt")


def Wizard():
    Hdr("WIZARD MODE")
    print(Paint("  answer the prompts - press enter to accept the (default) in parentheses.", Pal.Grey))
    print(Paint("  tip: enter a file path (one target per line) to scan many at once.\n", Pal.Grey))
    Target, IsBatch = AskTarget()
    if IsBatch:
        Good(f"'{Target}' is a file - batch mode enabled")
    Root = None
    Scope = "domain"
    if not IsBatch:
        Tgt, _ = ParseTarget(Target)
        if Tgt["Kind"] == "domain":
            while True:
                RootIn = Prompt("scope root domain (blank = auto-detect)", Default="")
                if not RootIn:
                    break
                Rt, Err = ParseTarget(RootIn)
                if Err or Rt["Kind"] != "domain":
                    Fail(Err or "scope root must be a domain")
                    continue
                if not InScope(Tgt["Host"], Rt["Host"]):
                    Fail(f"{Tgt['Host']} is not inside {Rt['Host']} - pick a root that contains the target")
                    continue
                Root = Rt["Host"]
                break
            Root, Scope = ChooseScope(Tgt, Root)
    Out = AskReport(IsBatch)
    Mode = Prompt("mode", Default="full", Choices=["full", "quick", "subs", "origin"])
    DoSubs = True
    if Mode in ("full", "quick") and Scope == "domain":
        DoSubs = Prompt("enumerate subdomains?", Default="y", Choices=["y", "n"]) == "y"
        if not DoSubs:
            Mode = "origin"
    Brute = False
    WordPath = ""
    if DoSubs and Mode in ("full", "subs"):
        Brute = Prompt("brute-force common subdomains?", Default="y", Choices=["y", "n"]) == "y"
    if Brute:
        while True:
            WordPath = Prompt("wordlist path (blank = built-in)", Default="")
            if not WordPath or os.path.isfile(WordPath):
                break
            Fail(f"no such file: {WordPath}")
    Neigh = "n"
    if Mode != "subs":
        print(Paint("  note: the /24 sweep touches neighbouring IPs that may belong to unrelated third parties.", Pal.Grey))
        Neigh = Prompt("sweep /24 of confirmed origins? (authorized ranges only)", Default="n", Choices=["y", "n"])
    Cfg.Threads = PromptInt("threads", Cfg.Threads, 1, 200)
    Cfg.Timeout = PromptInt("per-request timeout seconds", Cfg.Timeout, 1, 60)
    Cfg.Verbose = int(Prompt("verbosity 0=quiet 1=normal 2=loud", Default=str(Cfg.Verbose), Choices=["0", "1", "2"]))
    Words = LoadWords(WordPath) if Brute else []
    Neighbors = Neigh == "y"
    print()
    Confirm = Prompt(f"launch recon on {Paint(Target, Pal.Cyan)} ?", Default="y", Choices=["y", "n"])
    if Confirm != "y":
        Fail("aborted by user")
        return
    if IsBatch:
        Targets = LoadTargets(Target)
        if not Targets:
            Fail("list file was empty")
            return
        BatchRun(Targets, Mode, Words, Out, Brute, Neighbors, DoSubs=DoSubs)
    else:
        RunRecon(Target, Mode, Words, Out, DoBrute=Brute, Neighbors=Neighbors, Root=Root, Scope=Scope, DoSubs=DoSubs)


def QuickScan():
    Hdr("SCAN")
    print(Paint("  Point it at a target and go, press enter to accept the (default).\n", Pal.Grey))
    Target, IsBatch = AskTarget()
    if IsBatch:
        Good(f"'{Target}' is a file - scanning every target in it")
        Depth = Prompt("depth", Default="full", Choices=["full", "quick"])
        Subs = Prompt("enumerate subdomains for each target?", Default="y", Choices=["y", "n"]) == "y"
        Out = AskReport(True)
        DoBrute = Depth == "full" and Subs
        Words = LoadWords(None) if DoBrute else []
        Mode = ("full" if Depth == "full" else "quick") if Subs else "origin"
        Targets = LoadTargets(Target)
        if not Targets:
            Fail("list file was empty")
            return
        print()
        BatchRun(Targets, Mode, Words, Out, DoBrute, False, DoSubs=Subs)
        return
    Tgt, _ = ParseTarget(Target)
    Root, Scope = ChooseScope(Tgt)
    Depth = Prompt("depth", Default="full", Choices=["full", "quick"])
    Subs = True
    if Scope == "domain":
        Subs = Prompt(f"enumerate subdomains of {Root}?", Default="y", Choices=["y", "n"]) == "y"
    Out = AskReport(False)
    DoBrute = Depth == "full" and Subs
    Words = LoadWords(None) if DoBrute else []
    Mode = ("full" if Depth == "full" else "quick") if Subs else "origin"
    print()
    RunRecon(Target, Mode, Words, Out, DoBrute=DoBrute, Root=Root, Scope=Scope, DoSubs=Subs)


def Launcher():
    Hdr("HOW DO YOU WANT TO RUN")
    print(f"   {Paint('1', Pal.Cyan)}  {Paint('Scan', Pal.White)}   {Paint('- type a target (or a file) and go', Pal.Grey)}")
    print(f"   {Paint('2', Pal.Cyan)}  {Paint('Wizard', Pal.White)}       {Paint('- guided, every option step by step', Pal.Grey)}")
    print(f"   {Paint('3', Pal.Cyan)}  {Paint('Parameters', Pal.White)}   {Paint('- show CLI flags/usage for scripting', Pal.Grey)}")
    print(f"   {Paint('4', Pal.Cyan)}  {Paint('Doctor', Pal.White)}       {Paint('- self-diagnose this device', Pal.Grey)}")
    print(f"   {Paint('5', Pal.Cyan)}  {Paint('Quit', Pal.White)}")
    print()
    Choice = Prompt("choose", Default="1", Choices=["1", "2", "3", "4", "5"])
    if Choice == "1":
        QuickScan()
    elif Choice == "2":
        Wizard()
    elif Choice == "3":
        BuildParser().print_help()
        print(Paint("\n  run e.g.:  origenie example.com -o report.txt --neighbors", Pal.Grey))
    elif Choice == "4":
        Doctor(Fix=True)


def LoadWords(Path):
    Raw = []
    if Path and os.path.isfile(Path):
        with open(Path) as F:
            Raw = [L.strip() for L in F if L.strip() and not L.startswith("#")]
    else:
        Raw = DefaultWords.split()
    Seen = set()
    Out = []
    for W in Raw:
        W = W.lower()
        if W and W not in Seen:
            Seen.add(W)
            Out.append(W)
    return Out


def LoadTargets(Path):
    Out = []
    Seen = set()
    try:
        with open(Path) as F:
            Lines = [L.strip() for L in F if L.strip() and not L.startswith("#")]
    except Exception as E:
        Fail(f"cannot read list {Path}: {E}")
        return []
    for Raw in Lines:
        Tgt, Err = ParseTarget(Raw)
        if Err:
            Warn(f"skipping invalid target '{Raw}': {Err}")
            continue
        if Raw not in Seen:
            Seen.add(Raw)
            Out.append(Raw)
    return Out


def SafeName(S):
    return re.sub(r"[^a-z0-9._-]", "_", S.lower()) or "target"


def BatchSummary(Agg):
    Hdr("BATCH SUMMARY")
    print(f"  {Paint('TARGET'.ljust(30), Pal.Bold)} {Paint('CDN'.ljust(5), Pal.Bold)} {Paint('SUBS'.ljust(5), Pal.Bold)} {Paint('VERDICT'.ljust(10), Pal.Bold)} {Paint('ORIGIN', Pal.Bold)}")
    print("  " + Paint(Glyph("─", "-") * 74, Pal.Grey))
    for A in Agg:
        Name = A["Target"][:29].ljust(30)
        if A.get("Error"):
            print(f"  {Name} {Paint('ERROR: ' + A['Error'][:40], Pal.Red)}")
            continue
        CdnTxt = "yes" if A["BehindCdn"] else "no"
        V = A["Best"]
        VCol = Pal.Green if V == "CONFIRMED" else (Pal.Yellow if V == "LIKELY" else Pal.Grey)
        Orig = ", ".join(A["Origins"][:2]) if A["Origins"] else "-"
        OrigCol = Pal.White if A["Origins"] else Pal.Grey
        print(f"  {Name} {CdnTxt.ljust(5)} {str(A['Subs']).ljust(5)} {Paint(V.ljust(10), VCol)} {Paint(Orig, OrigCol)}")
    Found = sum(1 for A in Agg if A.get("Origins"))
    print()
    Good(f"{Found}/{len(Agg)} targets yielded a confirmed/likely origin")
    print()


def BatchRun(Targets, Mode, Words, OutDir, DoBrute, Neighbors, DoSubs=True, DoWafProbe=True):
    if not OutDir:
        OutDir = f"origenie-reports-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    try:
        os.makedirs(OutDir, exist_ok=True)
    except Exception as E:
        Fail(f"cannot create output dir {OutDir}: {E}")
        OutDir = None
    Info(f"batch: {Paint(str(len(Targets)), Pal.Cyan)} targets, reports -> {Paint(OutDir or '(none)', Pal.White)}")
    Agg = []
    Total = len(Targets)
    for Idx, T in enumerate(Targets, 1):
        Sep = Glyph("═", "=") * 60
        print()
        print(Paint(Sep, Pal.Mag))
        print(Paint(f"  {Glyph('◈', '*')} TARGET {Idx}/{Total}  ", Pal.Bold + Pal.Pink) + Paint(T, Pal.Bold + Pal.White))
        print(Paint(Sep, Pal.Mag))
        OutBase = os.path.join(OutDir, SafeName(NormalizeTarget(T)["Host"])) if OutDir else None
        OutTxt = OutBase + ".txt" if OutBase else None
        try:
            Rep = RunRecon(T, Mode, Words, OutTxt, DoBrute=DoBrute, Neighbors=Neighbors, DoSubs=DoSubs, DoWafProbe=DoWafProbe)
        except ScanAbort as E:
            Rep = E.Report or {}
            if OutBase:
                SaveReport(Rep, OutBase + ".json")
            Cands = Rep.get("Candidates", [])
            Origins = [C["Ip"] for C in Cands if C["Verdict"] in ("CONFIRMED", "LIKELY")]
            Agg.append({"Target": T, "BehindCdn": Rep.get("BehindCdn"),
                        "Subs": len(Rep.get("Subdomains", {})),
                        "Best": "PARTIAL", "Origins": Origins})
            if Idx < Total and sys.stdin.isatty():
                try:
                    More = Prompt("continue with the remaining targets?", Default="n", Choices=["y", "n"])
                except KeyboardInterrupt:
                    More = "n"
                if More == "y":
                    Ctl.Stop.clear()
                    continue
            break
        except KeyboardInterrupt:
            Fail("interrupted - jumping to aggregate summary")
            break
        except Exception as E:
            Fail(f"{T} failed: {E}")
            Agg.append({"Target": T, "Error": str(E)})
            continue
        if OutBase:
            SaveReport(Rep, OutBase + ".json")
        Cands = Rep.get("Candidates", [])
        Conf = [C["Ip"] for C in Cands if C["Verdict"] == "CONFIRMED"]
        Likely = [C["Ip"] for C in Cands if C["Verdict"] == "LIKELY"]
        Best = "CONFIRMED" if Conf else ("LIKELY" if Likely else "-")
        Agg.append({"Target": T, "BehindCdn": Rep.get("BehindCdn"),
                    "Subs": len(Rep.get("Subdomains", {})), "Best": Best,
                    "Origins": Conf or Likely})
    BatchSummary(Agg)
    if OutDir:
        try:
            with open(os.path.join(OutDir, "_summary.json"), "w", encoding="utf-8") as F:
                json.dump(Agg, F, indent=2, default=str)
            with open(os.path.join(OutDir, "_summary.txt"), "w", encoding="utf-8", errors="replace") as F:
                F.write("ORIGENIE BATCH SUMMARY\n" + "=" * 60 + "\n")
                F.write(f"{'TARGET':30} {'CDN':5} {'SUBS':5} {'VERDICT':10} ORIGIN\n")
                F.write("-" * 72 + "\n")
                for A in Agg:
                    if A.get("Error"):
                        F.write(f"{A['Target'][:29]:30} ERROR: {A['Error'][:40]}\n")
                        continue
                    Orig = ", ".join(A["Origins"][:3]) if A["Origins"] else "-"
                    F.write(f"{A['Target'][:29]:30} {('yes' if A['BehindCdn'] else 'no'):5} {str(A['Subs']):5} {A['Best']:10} {Orig}\n")
            Good(f"aggregate summary -> {os.path.join(OutDir, '_summary.txt')}")
        except Exception as E:
            Fail(f"summary write failed: {E}")


def BuildParser():
    Parser = argparse.ArgumentParser(
        prog="origenie",
        description="Origenie - origin-IP & attack-surface recon (stdlib only, cross-platform, self-healing)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  origenie                       (no args -> friendly menu)\n"
               "  origenie example.com\n"
               "  origenie https://target.com -m full -o report.txt -v\n"
               "  origenie target.com --neighbors\n"
               "  origenie -l domains.txt -m full -o out_dir\n"
               "  origenie 203.0.113.9 -m origin\n"
               "  origenie www.example.com --host-only\n"
               "  origenie example.com --no-subs\n"
               "  origenie example.com --no-waf-probe\n"
               "  origenie --doctor --fix\n"
               "  origenie --ascii example.com\n"
               "  origenie example.com --psl /path/public_suffix_list.dat\n"
               "  origenie --wizard\n")
    Parser.add_argument("target", nargs="?", help="domain, url, or ip")
    Parser.add_argument("-l", "--list", help="file with one target per line (batch mode)")
    Parser.add_argument("-m", "--mode", default="full",
                        choices=["full", "quick", "subs", "origin"],
                        help="full=everything, quick=no brute, subs=subdomain recon, origin=ip-only")
    Parser.add_argument("-w", "--wordlist", help="subdomain wordlist (default: built-in)")
    Parser.add_argument("-o", "--output",
                        help="report path - .txt=readable, .json=machine (dir for batch)")
    Parser.add_argument("-t", "--threads", type=int, default=Cfg.Threads)
    Parser.add_argument("--timeout", type=int, default=Cfg.Timeout)
    Parser.add_argument("-v", "--verbose", action="count", default=1, help="-v loud, -vv louder")
    Parser.add_argument("-q", "--quiet", action="store_true")
    Parser.add_argument("--no-color", action="store_true")
    Parser.add_argument("--ascii", action="store_true", help="ASCII-only output for dumb terminals / CI")
    Parser.add_argument("--no-brute", action="store_true", help="skip subdomain brute force")
    Parser.add_argument("--no-subs", action="store_true", help="skip subdomain enumeration entirely")
    Parser.add_argument("--no-waf-probe", action="store_true", help="passive WAF/edge detection only")
    Parser.add_argument("--install-deps", action="store_true", help="auto-install optional extras without prompting")
    Parser.add_argument("--no-install-deps", action="store_true", help="never prompt to install optional extras")
    Parser.add_argument("--host-only", action="store_true", help="recon only the exact host entered")
    Parser.add_argument("--root", help="force the scope root domain (overrides auto-detection)")
    Parser.add_argument("--psl", help="load a local public_suffix_list.dat instead of fetching")
    Parser.add_argument("--no-psl-fetch", action="store_true", help="never download the PSL; use cache/builtin only")
    Parser.add_argument("--refresh-psl", action="store_true", help="force re-download of the public suffix list")
    Parser.add_argument("--neighbors", action="store_true",
                        help="sweep the /24 of confirmed origins (authorized ranges only)")
    Parser.add_argument("--doctor", action="store_true", help="run self-diagnosis and exit")
    Parser.add_argument("--fix", action="store_true", help="with --doctor, attempt automatic repairs")
    Parser.add_argument("--wizard", action="store_true", help="interactive guided mode")
    Parser.add_argument("--version", action="version", version=f"Origenie {__version__}")
    return Parser


def Main():
    Parser = BuildParser()
    Args = Parser.parse_args()
    ReconfigureStdio()
    EnableAnsi()
    Enc = (getattr(sys.stdout, "encoding", "") or "").lower()
    Cfg.Ascii = Args.ascii or os.environ.get("TERM") == "dumb" or Enc in ("ascii", "ansi_x3.4-1968", "us-ascii")
    Cfg.Color = not Args.no_color and not os.environ.get("NO_COLOR") and (sys.stdout.isatty() or os.environ.get("FORCE_COLOR"))
    Cfg.Threads = max(1, min(200, Args.threads))
    Cfg.Timeout = max(1, min(60, Args.timeout))
    Cfg.Verbose = 0 if Args.quiet else Args.verbose
    ShowBanner()
    try:
        if Args.doctor:
            Doctor(Fix=Args.fix)
            return
        SelfCheck(Fix=True)
        if not Args.no_install_deps:
            OfferDeps(Auto=Args.install_deps)
        with Spin("loading cdn/waf ip intelligence"):
            LoadCdnRanges()
        global PslAllowFetch
        PslAllowFetch = not Args.no_psl_fetch
        with Spin("loading public suffix list (scope guard)"):
            LoadPsl(AllowFetch=PslAllowFetch, LocalPath=Args.psl, Refresh=Args.refresh_psl)
        if PslSource in ("none", "builtin"):
            Msg = f"public suffix list: {PslSource} - offline fallback (compact list + heuristic)"
            if PslError:
                Msg += f"  [{PslError}]"
            if PslAllowFetch:
                Warn(Msg)
                Sub("fix: run once online to cache it, drop public_suffix_list.dat beside the script or in ~/, or use --psl PATH", 1)
            else:
                Info(Msg + " (fetch disabled)")
        else:
            Info(f"public suffix list: {Paint(PslSource, Pal.Cyan)} ({len(PslNormal)} rules, {len(PslException)} exceptions)  {Paint(PslFrom, Pal.Grey)}")
        if HaveDns:
            Sub("dns backend: dnspython", 2)
        elif HaveDig:
            Sub("dns backend: dig", 2)
        else:
            Sub("dns backend: built-in resolver (no deps)", 2)
        if not HaveSsl:
            Sub("cert parser: built-in DER (no openssl)", 2)
        if Args.wizard:
            if not sys.stdin.isatty():
                Fail("wizard needs an interactive terminal")
                return
            Wizard()
            return
        if not Args.target and not Args.list:
            if not sys.stdin.isatty():
                Parser.print_help()
                return
            Launcher()
            return
        Mode = "quick" if (Args.mode == "full" and Args.no_brute) else Args.mode
        DoSubs = not Args.no_subs
        if Mode == "subs" and not DoSubs:
            Warn("--no-subs conflicts with -m subs; keeping subdomain recon")
            DoSubs = True
        DoBrute = not Args.no_brute and DoSubs and Mode in ("full", "subs")
        Words = LoadWords(Args.wordlist) if DoBrute else []
        Scope = "host" if Args.host_only else "domain"
        DoWafProbe = not Args.no_waf_probe
        Root = None
        if Args.root:
            Rt, Err = ParseTarget(Args.root)
            if Err or Rt["Kind"] != "domain":
                Fail(f"--root: {Err or 'must be a domain'}")
                sys.exit(2)
            Root = Rt["Host"]
        if Args.list:
            if Root:
                Warn("--root is ignored in batch mode (each target gets its own scope)")
            Targets = LoadTargets(Args.list)
            if not Targets:
                Fail(f"no valid targets found in {Args.list}")
                return
            BatchRun(Targets, Mode, Words, Args.output, DoBrute, Args.neighbors, DoSubs=DoSubs, DoWafProbe=DoWafProbe)
        else:
            Tgt, Err = ParseTarget(Args.target)
            if Err:
                Fail(Err)
                sys.exit(2)
            if Root and Tgt["Kind"] == "domain" and not InScope(Tgt["Host"], Root):
                Fail(f"--root {Root} does not contain the target {Tgt['Host']}")
                sys.exit(2)
            RunRecon(Args.target, Mode, Words, Args.output, DoBrute=DoBrute,
                     Neighbors=Args.neighbors, Root=Root, Scope=Scope, DoSubs=DoSubs, DoWafProbe=DoWafProbe)
    except ScanAbort:
        Fail("scan aborted by user")
        sys.exit(130)
    except KeyboardInterrupt:
        print()
        Fail("interrupted")
        sys.exit(130)


if __name__ == "__main__":
    Main()
