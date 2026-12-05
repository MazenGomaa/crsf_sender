"""
viewer — ffplay-based video display + OpenHD registration.

Launches ffplay as a subprocess for hardware-accelerated video rendering.
Telemetry output goes to the terminal via the headless loop in modes.py.
"""

import os
import sys
import glob
import shutil
import time
import socket
import threading
import subprocess
import tempfile

from . import config


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _project_root():
    """Return the project root directory (where crsf_tx/ lives)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_ffmpeg():
    """Locate the ffmpeg binary: project root first, then PATH, then Windows fallbacks."""
    root = _project_root()
    local = os.path.join(root, "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    if os.path.isfile(local):
        return local
    bin_dir = os.path.join(root, "bin")
    if os.path.isdir(bin_dir):
        local_bin = os.path.join(bin_dir, "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
        if os.path.isfile(local_bin):
            return local_bin
    found = shutil.which("ffmpeg")
    if found:
        return found
    if sys.platform == "win32":
        for pattern in (r"C:\ffmpeg*\bin\ffmpeg.exe",
                        r"C:\Program Files\ffmpeg*\bin\ffmpeg.exe"):
            hits = glob.glob(pattern)
            if hits:
                return hits[0]
    return None


def find_ffplay():
    """Locate ffplay next to ffmpeg, then PATH, then project root fallbacks."""
    ffmpeg = find_ffmpeg()
    if ffmpeg:
        d = os.path.dirname(ffmpeg)
        name = "ffplay.exe" if sys.platform == "win32" else "ffplay"
        sibling = os.path.join(d, name)
        if os.path.isfile(sibling):
            return sibling
    found = shutil.which("ffplay")
    if found:
        return found
    root = _project_root()
    local = os.path.join(root, "ffplay.exe" if sys.platform == "win32" else "ffplay")
    if os.path.isfile(local):
        return local
    return None


def scan_cameras():
    """Scan for USB video devices using ffmpeg (dshow on Windows, v4l2 on Linux)."""
    ffmpeg_path = find_ffmpeg()
    if not ffmpeg_path:
        return []
    if sys.platform == "win32":
        try:
            result = subprocess.run(
                [ffmpeg_path, "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, text=True, timeout=10, errors="ignore",
            )
            devices = []
            for line in result.stderr.splitlines():
                if "(video)" in line and '"' in line:
                    name = line.split('"')[1]
                    if not name.startswith("@device"):
                        devices.append(name)
            return devices
        except Exception:
            return []
    else:
        return sorted(glob.glob("/dev/video*"))


def parse_stream_port(url):
    """Extract the port number from a stream URL like udp://@0.0.0.0:5600."""
    try:
        return int(url.rsplit(":", 1)[-1].split("/")[0].split("?")[0])
    except (ValueError, IndexError):
        return 5600


def classify_source(source):
    """Classify a video source into a kind string.
      None          -> 'telemetry_only'
      int           -> 'camera'
      'cam:...'     -> 'camera'
      'udp://...' + OPENHD_ENABLED -> 'openhd'
      any other str -> 'generic'
    """
    if source is None:
        return "telemetry_only"
    if isinstance(source, int):
        return "camera"
    if isinstance(source, str) and source.startswith("cam:"):
        return "camera"
    if isinstance(source, str) and source.lower().startswith("udp://") and config.OPENHD_ENABLED:
        return "openhd"
    return "generic"


# ---------------------------------------------------------------------------
# OpenHD ground-station registration (ported from the original project video/openhd.py)
# ---------------------------------------------------------------------------

def detect_ground_ip():
    """Auto-detect the OpenHD ground-station IP from the WiFi default gateway."""
    try:
        if sys.platform == "win32":
            output = subprocess.check_output("ipconfig", text=True, errors="ignore")
            for line in output.splitlines():
                stripped = line.strip()
                if "Default Gateway" in stripped and ":" in stripped:
                    ip = stripped.split(":")[-1].strip()
                    if ip:
                        return ip
        else:
            output = subprocess.check_output(["ip", "route", "show", "default"], text=True)
            for line in output.splitlines():
                if "default via" in line:
                    return line.split("via")[1].strip().split()[0]
    except Exception:
        pass
    return None


class OpenHDLink:
    """Holds a TCP telemetry connection to an OpenHD ground station so it
    forwards the video stream here. Auto-reconnects with exponential backoff."""

    def __init__(self, ground_ip, port=5760):
        self.ground_ip = ground_ip
        self.port = port
        self._stop = threading.Event()
        self._connected = threading.Event()
        self._thread = None

    @property
    def connected(self):
        return self._connected.is_set()

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True, name="OpenHDLink")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def wait_connected(self, timeout=10.0):
        return self._connected.wait(timeout)

    def _run(self):
        backoff = 1.0
        while not self._stop.is_set():
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(5.0)
                sock.connect((self.ground_ip, self.port))
                sock.settimeout(1.0)
                self._connected.set()
                backoff = 1.0
                print(f"[OpenHD] Connected to {self.ground_ip}:{self.port} — video forwarding active.")
                while not self._stop.is_set():
                    try:
                        data = sock.recv(1024)
                        if not data:
                            break
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                self._connected.clear()
                if not self._stop.is_set():
                    print("[OpenHD] Connection lost, reconnecting...")
            except (ConnectionRefusedError, OSError, socket.timeout):
                self._connected.clear()
                if not self._stop.is_set():
                    print(f"[OpenHD] Cannot reach {self.ground_ip}:{self.port} — retrying in {backoff:.0f}s")
            finally:
                if sock:
                    try:
                        sock.close()
                    except Exception:
                        pass
            if not self._stop.is_set():
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 10.0)


# ---------------------------------------------------------------------------
# StreamViewer — launches ffplay subprocess
# ---------------------------------------------------------------------------

class StreamViewer:
    """Launches ffplay for hardware-accelerated video display.

    Cameras use ffmpeg→pipe→ffplay (ffmpeg decodes dshow MJPEG, ffplay
    renders via SDL2). Network streams go straight to ffplay.
    Closing the ffplay window sets the stop_event, triggering shutdown.
    """

    def __init__(self, stop_event, source=None):
        self._stop = stop_event
        self._source = source
        self._kind = classify_source(source)
        self._proc = None
        self._feeder = None
        self._openhd_link = None

    def start(self):
        """Launch ffplay for the configured video source."""
        if self._kind == "telemetry_only":
            return
        ffplay = find_ffplay()
        if not ffplay:
            print("[Viewer] ERROR: ffplay not found. Run: python get_ffmpeg.py")
            return
        if self._kind == "camera":
            self._start_camera(ffplay)
        elif self._kind == "openhd":
            self._start_openhd(ffplay)
        elif self._kind == "generic":
            self._start_generic(ffplay)
        if self._proc is not None:
            threading.Thread(target=self._watch, daemon=True, name="FFplayWatch").start()

    def _watch(self):
        """Wait for ffplay to exit, then signal stop."""
        self._proc.wait()
        if not self._stop.is_set():
            self._stop.set()

    @staticmethod
    def _camera_commands(ffmpeg, ffplay, device, w, h):
        """Build the ffmpeg capture + ffplay display commands for a camera.

        Both ends need low-latency flags: without them ffplay probes and
        buffers the pipe with defaults, which shows up as ~1s of lag. The
        stream format is declared explicitly (-f nut) so probing can be
        near-zero, and setpts=0 renders each frame the moment it arrives."""
        if sys.platform == "win32":
            capture_args = ["-f", "dshow",
                            "-rtbufsize", "16M",
                            "-video_size", f"{w}x{h}",
                            "-framerate", "30",
                            "-i", f"video={device}"]
        else:
            capture_args = ["-f", "v4l2",
                            "-video_size", f"{w}x{h}",
                            "-framerate", "30",
                            "-i", device]

        ffmpeg_cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "warning",
            "-fflags", "nobuffer",
        ] + capture_args + [
            "-c:v", "rawvideo", "-pix_fmt", "yuv420p",
            "-flush_packets", "1",
            "-f", "nut", "pipe:1",
        ]
        ffplay_cmd = [
            ffplay, "-hide_banner", "-loglevel", "warning",
            "-window_title", "crsf_sender",
            "-fflags", "nobuffer", "-flags", "low_delay",
            "-probesize", "32", "-analyzeduration", "0",
            "-vf", "setpts=0",
            "-framedrop", "-f", "nut", "-i", "pipe:0",
        ]
        return ffmpeg_cmd, ffplay_cmd

    def _start_camera(self, ffplay):
        """Camera: ffmpeg captures+decodes dshow/v4l2, pipes NUT to ffplay."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            print("[Viewer] ERROR: ffmpeg not found. Run: python get_ffmpeg.py")
            return

        device = self._source
        if isinstance(device, str) and device.startswith("cam:"):
            device = device[4:]
        w, h = config.STREAM_DISPLAY_WIDTH, config.STREAM_DISPLAY_HEIGHT

        ffmpeg_cmd, ffplay_cmd = self._camera_commands(ffmpeg, ffplay,
                                                       device, w, h)

        print(f"[Viewer] Opening camera via ffmpeg→ffplay ({w}x{h}): {device}")
        self._feeder = subprocess.Popen(
            ffmpeg_cmd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        self._proc = subprocess.Popen(
            ffplay_cmd, stdin=self._feeder.stdout,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._feeder.stdout.close()

    def _start_openhd(self, ffplay):
        ground_ip = config.OPENHD_GROUND_IP or detect_ground_ip()
        if ground_ip:
            print(f"\n[OpenHD] Registering with ground station at {ground_ip}:{config.OPENHD_TELEMETRY_PORT}...")
            self._openhd_link = OpenHDLink(ground_ip, config.OPENHD_TELEMETRY_PORT)
            self._openhd_link.start()
            if self._openhd_link.wait_connected(timeout=10.0):
                print("[OpenHD] Waiting for video forwarding to begin...")
                time.sleep(3.0)
            else:
                print("[OpenHD] WARNING: could not connect — stream may not arrive.")
        else:
            print("\n[OpenHD] WARNING: could not detect ground station IP.")

        port = parse_stream_port(self._source)
        sdp_path = os.path.join(tempfile.gettempdir(), "crsf_sender_stream.sdp")
        with open(sdp_path, "w") as f:
            f.write("c=IN IP4 0.0.0.0\n")
            f.write(f"m=video {port} RTP/AVP 96\n")
            f.write("a=rtpmap:96 H264/90000\n")

        w, h = config.STREAM_DISPLAY_WIDTH, config.STREAM_DISPLAY_HEIGHT
        cmd = [ffplay] + self._base_flags() + self._low_latency_flags() + [
            "-protocol_whitelist", "file,udp,rtp",
            "-i", sdp_path,
            "-x", str(w), "-y", str(h)]
        print(f"[Viewer] Reading OpenHD stream via ffplay ({w}x{h})...")
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)

    def _start_generic(self, ffplay):
        w, h = config.STREAM_DISPLAY_WIDTH, config.STREAM_DISPLAY_HEIGHT
        cmd = [ffplay] + self._base_flags() + self._low_latency_flags() + [
            "-protocol_whitelist", "file,crypto,data,rtp,udp,tcp,tls,http,https,rtsp",
            "-rtsp_transport", "tcp",
            "-i", self._source,
            "-x", str(w), "-y", str(h)]
        print(f"[Viewer] Reading stream via ffplay ({w}x{h}): {self._source}")
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)

    @staticmethod
    def _base_flags():
        return ["-hide_banner", "-loglevel", "error",
                "-window_title", "crsf_sender",
                "-framedrop"]

    @staticmethod
    def _low_latency_flags():
        return ["-fflags", "nobuffer",
                "-flags", "low_delay",
                "-probesize", "500000", "-analyzeduration", "1000000"]

    def stop(self):
        """Terminate ffplay, feeder, and clean up."""
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3)
            except Exception:
                pass
        if self._feeder is not None:
            try:
                self._feeder.terminate()
                self._feeder.wait(timeout=3)
            except Exception:
                pass
        if self._openhd_link is not None:
            self._openhd_link.stop()
