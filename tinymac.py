#!/usr/bin/env python3
"""tinymac.py - keeps a small Mac (8 or 16 GB) usable while it runs a local AI model.

One file, Python 3.9 or newer, standard library only. macOS. No internet, no password.

  tinymac.py status                      memory, swap, disk and the biggest programs, in plain words
  tinymac.py fits MODEL [--context 1.5]  will this model file or folder fit in this Mac's memory?
  tinymac.py trim FOLDER [--over 20] [--keep 5] [--yes]
                                         logs over 20 MB keep only their newest 5 MB
                                         (without --yes it only says what it would do)

Exit code of status and fits: 0 fine, 1 tight or does not fit, 2 it could not look.
"""
import argparse, os, re, shutil, subprocess, sys

GB = 1024 ** 3
MB = 1024 ** 2
WEIGHTS = (".safetensors", ".gguf", ".bin", ".npz")


def tell(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=True).stdout


def parse_vm_stat(text):
    """-> bytes that programs can get right away (free, inactive, speculative and purgeable pages)."""
    page = int(re.search(r"page size of (\d+) bytes", text).group(1))
    pages = {k.strip(): int(v) for k, v in re.findall(r'^"?([A-Za-z \-]+)"?:\s+(\d+)\.', text, re.M)}
    return page * sum(pages.get(k, 0) for k in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"))


def parse_swap(text):
    """-> bytes of swap in use, from `sysctl vm.swapusage`."""
    n, unit = re.search(r"used = ([\d.,]+)([KMG])", text).groups()
    return float(n.replace(",", ".")) * {"K": 1024, "M": MB, "G": GB}[unit]


def parse_ps(text, top=5):
    """-> [(bytes, name)] of the biggest programs, from `ps -axo rss=,comm=`."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)\s+(.+)", line)
        if m:
            name = os.path.basename(m.group(2).strip())
            out[name] = out.get(name, 0) + int(m.group(1)) * 1024
    return sorted(((v, k) for k, v in out.items()), reverse=True)[:top]


def advice(total, available, swap, disk_free):
    """The rules, apart from the measuring, so they can be tested. -> list of warnings."""
    out = []
    if available < max(1 * GB, total * 0.10):
        out.append("Memory is nearly full. Close something before you load a model.")
    if swap > total * 0.5:
        out.append("A lot of memory is parked on the disk (swap). Answers will be slow until you close programs or restart.")
    if disk_free < max(10 * GB, total):
        out.append("The disk is getting full. macOS needs free disk space for swap; when it runs out, programs are stopped.")
    return out


def model_size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs if f.lower().endswith(WEIGHTS))


def verdict(size, total, context=1.5):
    """A rule of thumb: the weights, plus room for the conversation, next to about 3 GB (small Macs) for macOS itself.
    -> (word, bytes needed, bytes there are)"""
    need = size + context * GB
    room = total - max(3 * GB, total * 0.25)
    return ("fits" if need <= room * 0.85 else "tight" if need <= room else "too big"), need, room


def total_memory():
    return int(tell("/usr/sbin/sysctl", "-n", "hw.memsize"))


def cmd_status(a):
    total = total_memory()
    free = parse_vm_stat(tell("/usr/bin/vm_stat"))
    swap = parse_swap(tell("/usr/sbin/sysctl", "vm.swapusage"))
    disk = shutil.disk_usage("/System/Volumes/Data" if os.path.isdir("/System/Volumes/Data") else "/")
    print("Memory  %.1f of %.0f GB can be used right now" % (free / GB, total / GB))
    print("Swap    %.1f GB" % (swap / GB))
    print("Disk    %.0f of %.0f GB free" % (disk.free / GB, disk.total / GB))
    try:
        programs = parse_ps(tell("/bin/ps", "-axo", "rss=,comm="))
    except (OSError, subprocess.SubprocessError):
        programs = []
        print("(not allowed to look at the running programs)")
    if programs:
        print("Biggest programs:")
    for size, name in programs:
        print("  %5.1f GB  %s" % (size / GB, name))
    warnings = advice(total, free, swap, disk.free)
    print("\n".join(warnings) if warnings else "All fine.")
    return 1 if warnings else 0


def cmd_fits(a):
    if not os.path.exists(a.model):
        print("There is no file or folder %s" % a.model)
        return 2
    size = model_size(a.model)
    if not size:
        print("No model files (%s) in there." % ", ".join(WEIGHTS))
        return 2
    total = total_memory()
    word, need, room = verdict(size, total, a.context)
    print("%s: the model is %.1f GB, with %.1f GB for the conversation it needs about %.1f GB. This Mac has about %.1f GB for it (%.0f GB in all)."
          % (word.upper(), size / GB, a.context, need / GB, room / GB, total / GB))
    print("This is an estimate. Load one model at a time, and look at status while it answers.")
    return 0 if word == "fits" else 1


def trim_file(path, keep):
    """Keeps the newest part. The file stays the same file, so a program that adds lines to it can go on."""
    size = os.path.getsize(path)
    with open(path, "rb+") as f:
        f.seek(size - keep)
        tail = f.read()
        tail = tail[tail.find(b"\n") + 1:]
        f.seek(0)
        f.write(b"(older lines were cut)\n" + tail)
        f.truncate()
    return size - os.path.getsize(path)


def find_logs(folder, over):
    for r, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in sorted(files):
            p = os.path.join(r, f)
            if f.endswith((".log", ".err", ".out")) and not os.path.islink(p) and os.path.getsize(p) > over:
                yield p


def cmd_trim(a):
    if not os.path.isdir(a.folder):
        print("There is no folder %s" % a.folder)
        return 2
    if not 0 < a.keep < a.over:
        print("--keep has to be more than 0 and smaller than --over.")
        return 2
    n = 0
    for p in find_logs(a.folder, a.over * MB):
        n += 1
        if a.yes:
            print("cut %.1f MB from %s" % (trim_file(p, int(a.keep * MB)) / MB, p))
        else:
            print("would cut about %.1f MB from %s" % (os.path.getsize(p) / MB - a.keep, p))
    if not n:
        print("No log is over %g MB." % a.over)
    elif not a.yes:
        print("Nothing was changed. Add --yes to do it; the old lines can't be brought back.")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="tinymac.py", description="Keeps a small Mac usable while it runs a local AI model.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="how is this Mac doing?")
    f = sub.add_parser("fits", help="will a model fit in memory?")
    f.add_argument("model")
    f.add_argument("--context", type=float, default=1.5, help="GB to keep for the conversation (1.5)")
    t = sub.add_parser("trim", help="shorten very long logs")
    t.add_argument("folder")
    t.add_argument("--over", type=float, default=20, help="MB (20)")
    t.add_argument("--keep", type=float, default=5, help="MB (5)")
    t.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)
    if a.cmd != "trim" and sys.platform != "darwin":
        print("status and fits only work on a Mac.")
        return 2
    try:
        return {"status": cmd_status, "fits": cmd_fits, "trim": cmd_trim}[a.cmd](a)
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError) as e:      # the last two: an answer we can not read
        print("Could not look: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
