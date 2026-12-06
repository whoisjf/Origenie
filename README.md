<div align="center">

```
 ▒█████   ██▀███   ██▓  ▄████ ▓█████  ███▄    █  ██▓▓█████
▒██▒  ██▒▓██ ▒ ██▒▓██▒ ██▒ ▀█▒▓█   ▀  ██ ▀█   █ ▓██▒▓█   ▀
▒██░  ██▒▓██ ░▄█ ▒▒██▒▒██░▄▄▄░▒███   ▓██  ▀█ ██▒▒██▒▒███
▒██   ██░▒██▀▀█▄  ░██░░▓█  ██▓▒▓█  ▄ ▓██▒  ▐▌██▒░██░▒▓█  ▄
░ ████▓▒░░██▓ ▒██▒░██░░▒▓███▀▒░▒████▒▒██░   ▓██░░██░░▒████▒
░ ▒░▒░▒░ ░ ▒▓ ░▒▓░░▓   ░▒   ▒ ░░ ▒░ ░░ ▒░   ▒ ▒ ░▓  ░░ ▒░ ░
  ░ ▒ ▒░   ░▒ ░ ▒░ ▒ ░  ░   ░  ░ ░  ░░ ░░   ░ ▒░ ▒ ░ ░ ░  ░
░ ░ ░ ▒    ░░   ░  ▒ ░░ ░   ░    ░      ░   ░ ░  ▒ ░   ░
    ░ ░     ░      ░        ░    ░  ░         ░  ░     ░  ░
```

# Origenie

**Origin IP and attack surface recon. Zero dependencies. No API keys.**

[![Python](https://img.shields.io/badge/Python-3.6%2B-3776AB?style=flat-square&logo=python&logoColor=white)](#)
[![Platform](https://img.shields.io/badge/Platform-Windows%20|%20macOS%20|%20Linux%20|%20Termux%20|%20FreeBSD-4C8EDA?style=flat-square)](#)
[![Dependencies](https://img.shields.io/badge/Required%20deps-0-2EA44F?style=flat-square)](#)
[![API keys](https://img.shields.io/badge/API%20keys-none-2EA44F?style=flat-square)](#)

It finds the real server hiding behind Cloudflare, Akamai, Fastly, Imperva and similar,
maps the attack surface, and flags anything leaky, using only the Python standard library.

[Quick start](#quick-start) | [Usage](#usage) | [Scope guard](#scope-guard) | [WAF detection](#waf--edge-detection) | [Self-doctor](#self-doctor) | [Reports](#reports)

</div>

---

## Quick start

```bash
git clone https://github.com/whoisjf/Origenie.git
cd Origenie
chmod +x origenie.py

./origenie.py example.com        # or: python3 origenie.py example.com
./origenie.py                    # no args, interactive menu
./origenie.py --doctor --fix     # check and repair this device
```

Optional, call it from anywhere:

```bash
sudo ln -s "$(pwd)/origenie.py" /usr/local/bin/origenie
origenie example.com
```

> **Windows:** `python origenie.py example.com`
> **Termux:** `python origenie.py example.com`
> No `chmod` or `sudo` needed on either.

## Usage

Three ways to run it:

| Way | What it does |
|---|---|
| **Menu** (`origenie`) | Pick Scan, Wizard, Parameters, Doctor, or Quit |
| **Wizard** (`--wizard`) | Guided prompts for every option |
| **CLI** (`origenie <target> [flags]`) | Scriptable, one-liners |

```text
   1  Scan        - type a target (or a file) and go
   2  Wizard      - guided, every option step by step
   3  Parameters  - show CLI flags and usage for scripting
   4  Doctor      - self-diagnose this device
   5  Quit
```

### Modes

| Mode | Description |
|---|---|
| `full` | Everything (default) |
| `quick` | Skip subdomain brute-force |
| `subs` | Subdomain recon and leak check only |
| `origin` | IP-only intel (PTR, ASN, cert, ports, headers) |

### Flags

| Flag | Description |
|---|---|
| `<target>` | Domain, URL, or IP (`https://example.com`, `example.com`, `203.0.113.9`) |
| `-l, --list FILE` | Batch mode, one target per line |
| `-m, --mode MODE` | `full`, `quick`, `subs`, or `origin` |
| `-w, --wordlist FILE` | Custom subdomain wordlist (built-in ~170) |
| `-o, --output PATH` | `.txt` for readable, `.json` for machine (dir for batch) |
| `-t, --threads N` | Concurrency (default `40`) |
| `--timeout N` | Per-request seconds (default `7`) |
| `-v, -vv` / `-q` | Louder or quiet |
| `--no-color` / `--ascii` | Plain text or ASCII-only (CI, old terminals) |
| `--no-brute` | Skip brute-force stage |
| `--no-subs` | Skip subdomain enumeration entirely |
| `--no-waf-probe` | Passive WAF detection only (no active probes) |
| `--neighbors` | Sweep the `/24` of confirmed origins (authorized ranges only) |
| `--host-only` | Recon only the exact host entered |
| `--root DOMAIN` | Force the scope root (overrides auto-detection) |
| `--psl FILE` | Use a local `public_suffix_list.dat` |
| `--no-psl-fetch` / `--refresh-psl` | Never fetch PSL, or force re-fetch |
| `--install-deps` / `--no-install-deps` | Auto-install, or never prompt for optional extras |
| `--doctor` / `--fix` | Self-diagnose, or attempt repairs |
| `--wizard` | Interactive guided mode |
| `--version` | Print version |

### Examples

```bash
origenie target.com                        # full run
origenie https://target.com -o out.json    # full run plus JSON report
origenie target.com --neighbors            # also sweep the origin's /24
origenie target.com -m subs                # just map subdomains and leaks
origenie 203.0.113.9 -m origin             # reverse-recon a single IP
origenie -l scope.txt -m full -o reports   # batch plus aggregate table
origenie www.example.com --host-only       # do not touch the parent domain
origenie example.com --no-waf-probe        # passive only
origenie --ascii example.com               # CI or dumb terminal
origenie --wizard                          # answer prompts instead of flags
```

## Scope guard

Old recon tools guess the root domain by chopping the last two labels, so
`kinnaird.edu.pk` becomes `edu.pk` and you end up scanning half the country.
Origenie does not:

1. Loads the **real Public Suffix List** (~10.5k rules): live, 7-day cache, stale cache, local file, then compact builtin.
2. Auto-discovers `public_suffix_list.dat` beside the script, in the current directory, or in `~/`.
3. Computes the true registrable domain (wildcards, exceptions, private suffixes like `github.io`).
4. **Strict `InScope()` filtering on every collected name.** CT logs, passive DNS, urlscan, AXFR, cert SANs. Nothing outside the root survives.
5. Cross-checks with a DNS **SOA zone-apex walk**, and lets you override with `--root` or `--host-only`.

```text
scope     *.kinnaird.edu.pk (locked)  via local
```

## WAF / edge detection

Not just "is the IP in a Cloudflare range." Origenie layers:

- **Signature DB.** Around 34 vendors (Cloudflare, AWS WAF/ALB/CloudFront, Akamai, Imperva, F5, FortiWeb, Barracuda, Sucuri, Fastly, ModSecurity, DataDome, HUMAN/PerimeterX, Reblaze, Radware, Azure FD, Bunny/KeyCDN/CacheFly/G-Core/Edgecast/Aliyun/Tencent/NSFOCUS and more): headers, cookies, `Server`/`Via`, body markers.
- **Behavioral probing.** Benign attack-shaped requests (SQLi, XSS, traversal, cmdi, union, scanner UA, POST). A status flip, block page, or TCP reset on malicious-shaped traffic while benign works equals WAF, even with zero signatures.
- **Challenge typing.** js-challenge, captcha, rate-limit, wait/anti-ddos.
- **Origin-aware verdicts.** Tells apart CDN proxy, WAF block page, and origin that happens to run ModSecurity.

```text
[+] WAF/edge detected: Cloudflare  95%  kinds=cdn,waf
    - challenge type: js-challenge
```

## Self-doctor

Origenie checks itself before scanning and picks whatever works on your box:

```bash
origenie --doctor          # health report
origenie --doctor --fix    # attempt repairs
```

| Capability | Fallback chain |
|---|---|
| **HTTP** | `urllib` then `curl -k` then `wget` |
| **DNS** | `dnspython` then `dig` then built-in resolver (UDP then TCP) then system |
| **Certs** | `openssl` then built-in DER parser (SAN/CN/issuer/expiry) |
| **Cache** | OS cache dir then temp dir |
| **Terminal** | ANSI then ASCII auto-fallback (`--ascii`), `NO_COLOR` respected |

Optional extras (`dnspython`, `dig`, `openssl`, `curl`) are enhancements, never requirements.
If missing, Origenie offers an OS-aware install (`apt/dnf/pacman/zypper/apk/pkg/brew/choco/scoop/winget`, `pip --user`).

## Batch mode

Point `-l` at a file (or type a file path in the menu; it auto-detects):

```bash
origenie -l scope.txt -o reports
```

Each target gets `<host>.txt` plus `<host>.json`, plus `_summary.txt` / `_summary.json` and an on-screen table:

```text
  TARGET                         CDN   SUBS  VERDICT    ORIGIN
  ---------------------------------------------------------
  nmap.org                       no    41    CONFIRMED  50.116.1.184
  example.com                    yes   6     -          -
```

No `-o`? It auto-creates a timestamped `origenie-reports-*` folder.

## Reports

- **`.txt`** for readable output: scope root/source/zone-apex, origin verdicts and reasons, DNS records, subdomains, WAF findings, AXFR/cert/port findings, partial-run flag.
- **`.json`** for machine output, same structure, for piping into other tooling.

Verdicts: `CONFIRMED`, `LIKELY`, `POSSIBLE`, `WEAK`, `CDN-EDGE`, `WAF-EDGE`, `DEAD`, `PENDING`.

## Interrupt and resume

`Ctrl+C` does not kill the run. It pauses and asks:

```text
   c  continue scan        k  skip this phase
   s  save partial & quit  q  quit without saving
```

Resume picks up where it left off. Partial reports keep everything gathered so far.

## How it finds the origin

```text
passive sources --> candidate IPs --> baseline fingerprint --> score --> verdict
 CT / CertSpotter      urlscan leaks     title / favicon mmh3    title+favicon
 Wayback / OTX         subdomains        assets / TLS SANs       +cert+assets
 HackerTarget          SPF / MX                                  -catch-all
 RapidDNS / robots     A / AAAA                                  -CDN/WAF edge
```

Deep probe on hits: PTR, ASN (Team Cymru, IPv4+IPv6), 13 common ports, security-header audit.

## Requirements

- **Python 3.6+** with the standard library only.
- Optional, auto-detected: `curl`/`wget`, `dnspython`/`dig`, `openssl`.
- A `public_suffix_list.dat` is fetched once and cached; you can also drop it beside the script for fully-offline use.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `public suffix list: builtin` | Run once online to cache, or drop `public_suffix_list.dat` beside the script or in `~/`, or `--psl PATH` |
| Empty DNS or subdomain sections | Usually broken Python TLS; Origenie auto-falls back to `curl`; run `--doctor` |
| Weird glyphs or boxes | `--ascii` (auto-enabled on dumb terminals) |
| Anything else | `origenie --doctor --fix` |

## Responsible use

Only scan assets you own or are explicitly authorized to test.
The `/24` neighbour sweep and active WAF probes can touch third-party infrastructure. Keep them opt-in and in-scope.

> Do not be stupid.

---

<div align="center">

**Built by JF.** 
[github.com/whoisjf/Origenie](https://github.com/whoisjf/Origenie)

</div>
