# Origenie

```
 ▒█████   ██▀███   ██▓  ▄████ ▓█████  ███▄    █  ██▓▓█████
▒██▒  ██▒▓██ ▒ ██▒▓██▒ ██▒ ▀█▒▓█   ▀  ██ ▀█   █ ▓██▒▓█   ▀
▒██░  ██▒▓██ ░▄█ ▒▒██▒▒██░▄▄▄░▒███   ▓██  ▀█ ██▒▒██▒▒███
▒██   ██░▒██▀▀█▄  ░██░░▓█  ██▓▒▓█  ▄ ▓██▒  ▐▌██▒░██░▒▓█  ▄
░ ████▓▒░░██▓ ▒██▒░██░░▒▓███▀▒░▒████▒▒██░   ▓██░░██░░▒████▒
```

Origin IP & attack surface recon for your own reasons lol. Finds the real server hiding
behind Cloudflare/Akamai/Fastly/etc and surfaces anything leaky that gives you
an initial foothold. Pure Python 3 standard library, **does not require any API keys, no paid
services, nothing to pip install.**

## Install

```
git clone https://github.com/whoisjf/Origenie/ 
cd Origenie
chmod +x origenie.py
./origenie.py example.com or python3 origenie.py
```

Optional, so you can call it from anywhere.

```
sudo ln -s "$(pwd)/origenie.py" /usr/local/bin/origenie
origenie example.com or origenie
```

Zero required dependencies. If `dnspython` happens to be installed, it gets used
for DNS/AXFR automatically, otherwise `dig` is used, otherwise plain sockets.

## Three ways to run it

Run with **no arguments** and you get a menu, pick how you want to run it:

```
   1  Scan   - type a target (or a file) and go
   2  Wizard       - guided, every option step by step
   3  Parameters   - show CLI flags / usage for scripting
   4  Quit
```

- **Scan** — asks for a target (or a file of targets), a depth, and whether
  to save a report. That's it.
- **Wizard** — walks through every option (mode, brute force, neighbour sweep, threads,
  timeout, verbosity). It asks about the report up front.
- **Parameters** — the classic CLI flags below, for scripting/automation.

## Scanning many domains at once

Point `-l` at a file with one target per line (or just type that file's path in
the quick scan/wizard, it auto detects a file and switches to batch).

```
origenie -l scope.txt
```

Each target gets its own `<host>.txt` + `<host>.json` report in the output folder,
plus `_summary.txt` / `_summary.json` and an on screen aggregate table. If you
don't pass `-o`, it auto creates a timestamped `origenie-reports-*` folder.

## Usage

```
origenie <target> [options]

  <target>              domain, url, or ip (https://example.com, example.com, 203.0.113.9)

  -l, --list FILE       batch mode: one target per line
  -m, --mode MODE       full   everything (default)
                        quick  skip subdomain brute force
                        subs   subdomain recon + leak check only
                        origin IP only intel (ptr/asn/cert/ports/headers)
  -w, --wordlist FILE   custom subdomain wordlist (default: built-in ~170)
  -o, --output PATH     JSON report (file for one target, dir for batch)
  -t, --threads N       concurrency (default 40)
      --timeout N       per-request seconds (default 7)
      --neighbors       sweep the /24 of confirmed origins for sibling hosts
  -v, -vv               louder output
  -q, --quiet           shut it up
      --no-color        plain text
      --no-brute        skip the brute-force stage
      --wizard          interactive guided mode
```

### Examples

```
origenie target.com                      # full run
origenie https://target.com -o out.json  # full run + JSON report
origenie target.com --neighbors          # also sweep the origin's /24
origenie target.com -m subs              # just map subdomains + leaks
origenie 203.0.113.9 -m origin           # reverse-recon a single IP
origenie -l scope.txt -m full -o reports # batch, one JSON per target + table
origenie --wizard                        # answer prompts instead of flags
```

### Batch mode

Feed a file of targets, and it runs each one, writes `<host>.json` per target
plus a `_summary.json`, and prints an aggregate table at the end:

```
  TARGET                         CDN   SUBS  VERDICT    ORIGIN
  ──────────────────────────────────────────────────────────
  nmap.org                       no    41    CONFIRMED  50.116.1.184
  example.com                    yes   6     -          -
```

## Notes
```
- Don't be stupid.
```
