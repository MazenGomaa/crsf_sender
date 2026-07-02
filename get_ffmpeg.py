"""Download a minimal ffmpeg+ffplay build for the current platform.

Puts ffmpeg.exe and ffplay.exe (Windows) or ffmpeg and ffplay (Linux)
in the project root so find_ffmpeg()/find_ffplay() pick them up automatically.

Usage:  python get_ffmpeg.py
"""

import io
import os
import sys
import stat
import zipfile
import tarfile
import urllib.request

WINDOWS_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-win64-gpl.zip"
)
LINUX_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-linux64-gpl.tar.xz"
)

ROOT = os.path.dirname(os.path.abspath(__file__))

_BINS_WIN = ("ffmpeg.exe", "ffplay.exe")
_BINS_LINUX = ("ffmpeg", "ffplay")


def download(url):
    print(f"Downloading {url} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "crsf_sender/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    print(f"  Downloaded {len(data) / 1_048_576:.1f} MB")
    return data


def extract_windows(data):
    extracted = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for target in _BINS_WIN:
            for name in zf.namelist():
                if name.endswith(f"/bin/{target}"):
                    print(f"  Extracting {name} ...")
                    dest = os.path.join(ROOT, target)
                    with zf.open(name) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                    extracted.append(dest)
                    break
            else:
                print(f"  WARNING: {target} not found in archive.")
    if not extracted:
        sys.exit("ERROR: no binaries found inside the archive.")
    return extracted


def extract_linux(data):
    extracted = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:xz") as tf:
        for target in _BINS_LINUX:
            for member in tf.getmembers():
                if member.name.endswith(f"/bin/{target}"):
                    print(f"  Extracting {member.name} ...")
                    dest = os.path.join(ROOT, target)
                    with tf.extractfile(member) as src:
                        with open(dest, "wb") as dst:
                            dst.write(src.read())
                    os.chmod(dest, os.stat(dest).st_mode | stat.S_IEXEC)
                    extracted.append(dest)
                    break
            else:
                print(f"  WARNING: {target} not found in archive.")
    if not extracted:
        sys.exit("ERROR: no binaries found inside the archive.")
    return extracted


def main():
    if sys.platform == "win32":
        data = download(WINDOWS_URL)
        paths = extract_windows(data)
    else:
        data = download(LINUX_URL)
        paths = extract_linux(data)
    print(f"\nDone. Extracted to: {ROOT}")
    for p in paths:
        print(f"  {os.path.basename(p)}")
    print("The viewer will find them automatically.")


if __name__ == "__main__":
    main()
