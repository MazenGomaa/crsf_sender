"""
viewer — pygame-based stream display + ffmpeg pipe + telemetry overlay.

Replaces OpenCV display from the original project. Supports four tiers:
  Tier 1: Video stream + telemetry overlay
  Tier 2: Video stream only
  Tier 3: Telemetry-only compact window
  Tier 4: (headless — handled by modes.py, not this module)

All pygame interaction for display is contained here. The GamepadPoller
in gamepad.py manages its own pygame.joystick/display init separately.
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
from .crsf_protocol import crsf_to_us


# ---------------------------------------------------------------------------
# Helpers ported from the original project video subpackage
# ---------------------------------------------------------------------------

def find_ffmpeg():
    """Locate the ffmpeg binary on PATH, with Windows fallbacks."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    if sys.platform == "win32":
        for pattern in (r"D:\drone\*\*\bin\ffmpeg.exe",
                        r"C:\ffmpeg*\bin\ffmpeg.exe",
                        r"C:\Program Files\ffmpeg*\bin\ffmpeg.exe"):
            hits = glob.glob(pattern)
            if hits:
                return hits[0]
    return None


def parse_stream_port(url):
    """Extract the port number from a stream URL like udp://@0.0.0.0:5600."""
    try:
        return int(url.rsplit(":", 1)[-1].split("/")[0].split("?")[0])
    except (ValueError, IndexError):
        return 5600


def classify_source(source):
    """Classify a video source into a kind string.
      None       -> 'telemetry_only'
      int        -> 'camera'
      'udp://...' + OPENHD_ENABLED -> 'openhd'
      any other str -> 'generic'
    """
    if source is None:
        return "telemetry_only"
    if not isinstance(source, str):
        return "camera"
    if source.lower().startswith("udp://") and config.OPENHD_ENABLED:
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
# Pipe reader (background thread, reads ffmpeg stdout -> pygame Surface)
# ---------------------------------------------------------------------------

class _PipeReader:
    """Reads raw RGB24 frames from an ffmpeg pipe, converts to pygame Surfaces,
    keeps only the latest."""

    def __init__(self, cmd, width, height):
        self._w = width
        self._h = height
        self._frame_size = width * height * 3
        self._proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, bufsize=0,
        )
        self._lock = threading.Lock()
        self._latest = None
        self._alive = True
        self._reader = threading.Thread(target=self._read_loop, daemon=True, name="PipeReader")
        self._reader.start()

    def _read_loop(self):
        import pygame
        stdout = self._proc.stdout
        fs = self._frame_size
        w, h = self._w, self._h
        buf = bytearray()
        while self._alive and self._proc.poll() is None:
            chunk = stdout.read(fs - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
            if len(buf) < fs:
                continue
            surface = pygame.image.frombuffer(bytes(buf), (w, h), "RGB")
            buf = bytearray()
            with self._lock:
                self._latest = surface

        self._alive = False

    @property
    def alive(self):
        return self._alive and self._proc.poll() is None

    def read_latest(self):
        with self._lock:
            return self._latest

    def stop(self):
        self._alive = False
        try:
            self._proc.terminate()
            self._proc.wait(timeout=3)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# StreamViewer
# ---------------------------------------------------------------------------

class StreamViewer:
    """Pygame-based video + telemetry display. Main-thread run_display() loop."""

    def __init__(self, state, monitor, stop_event, source=None, telemetry_on=True):
        self._state = state
        self._monitor = monitor
        self._stop = stop_event
        self._source = source
        self._telemetry_on = telemetry_on
        self._kind = classify_source(source)
        self._pipe_reader = None
        self._camera = None
        self._openhd_link = None
        self._screen = None
        self._font = None

    def start(self):
        """Open pygame window and start any background reader threads."""
        import pygame
        pygame.display.init()
        pygame.font.init()

        if self._kind == "telemetry_only":
            w, h = config.TELEMETRY_ONLY_WIDTH, config.TELEMETRY_ONLY_HEIGHT
            self._screen = pygame.display.set_mode((w, h))
            pygame.display.set_caption("crsf_sender — Telemetry")
        else:
            w = config.STREAM_DISPLAY_WIDTH
            h = config.STREAM_DISPLAY_HEIGHT
            self._screen = pygame.display.set_mode((w, h))
            pygame.display.set_caption("crsf_sender — Stream Viewer")

        self._font = pygame.font.SysFont("consolas", 14)

        if self._kind == "camera":
            self._start_camera()
        elif self._kind == "openhd":
            self._start_openhd()
        elif self._kind == "generic":
            self._start_generic()

    def _start_camera(self):
        """Open a USB camera via pygame.camera."""
        import pygame.camera
        pygame.camera.init()
        cameras = pygame.camera.list_cameras()
        if not cameras:
            print("[Viewer] WARNING: no cameras detected by pygame.camera.")
            return
        idx = self._source if isinstance(self._source, int) else 0
        cam_name = cameras[min(idx, len(cameras) - 1)]
        w = config.CAPTURE_WIDTH or config.STREAM_DISPLAY_WIDTH
        h = config.CAPTURE_HEIGHT or config.STREAM_DISPLAY_HEIGHT
        self._camera = pygame.camera.Camera(cam_name, (w, h))
        self._camera.start()
        print(f"[Viewer] Camera opened: {cam_name}")

    def _start_openhd(self):
        """Start OpenHD registration + ffmpeg pipe."""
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

        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            print("[Viewer] ERROR: ffmpeg not found on PATH.")
            return

        port = parse_stream_port(self._source)
        sdp_path = os.path.join(tempfile.gettempdir(), "crsf_sender_stream.sdp")
        with open(sdp_path, "w") as f:
            f.write("c=IN IP4 0.0.0.0\n")
            f.write(f"m=video {port} RTP/AVP 96\n")
            f.write("a=rtpmap:96 H264/90000\n")

        w, h = self._pipe_size()
        cmd = self._ffmpeg_base(ffmpeg) + [
            "-protocol_whitelist", "file,udp,rtp",
            "-i", sdp_path,
        ] + self._ffmpeg_output(w, h)
        print(f"[Viewer] Reading OpenHD stream via ffmpeg ({w}x{h})...")
        self._pipe_reader = _PipeReader(cmd, w, h)

    def _start_generic(self):
        """Start ffmpeg pipe for a generic network stream."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            print("[Viewer] ERROR: ffmpeg not found on PATH.")
            return

        w, h = self._pipe_size()
        cmd = self._ffmpeg_base(ffmpeg) + [
            "-protocol_whitelist", "file,crypto,data,rtp,udp,tcp,tls,http,https,rtsp",
            "-rtsp_transport", "tcp",
            "-i", self._source,
        ] + self._ffmpeg_output(w, h)
        print(f"[Viewer] Reading network stream via ffmpeg ({w}x{h}): {self._source}")
        self._pipe_reader = _PipeReader(cmd, w, h)

    def _pipe_size(self):
        return (config.CAPTURE_WIDTH or config.STREAM_DISPLAY_WIDTH,
                config.CAPTURE_HEIGHT or config.STREAM_DISPLAY_HEIGHT)

    @staticmethod
    def _ffmpeg_base(ffmpeg):
        return [
            ffmpeg, "-hide_banner", "-loglevel", "warning",
            "-fflags", "nobuffer+discardcorrupt+flush_packets",
            "-flags", "low_delay",
            "-avioflags", "direct",
            "-probesize", "500000", "-analyzeduration", "1000000",
        ]

    @staticmethod
    def _ffmpeg_output(w, h):
        return [
            "-an",
            "-vf", f"scale={w}:{h}:flags=fast_bilinear",
            "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-flush_packets", "1",
            "pipe:1",
        ]

    def run_display(self):
        """Main-thread display loop. Blocks until stop_event is set."""
        import pygame

        if self._kind == "telemetry_only":
            fps = config.TELEMETRY_ONLY_FPS
        else:
            fps = config.DISPLAY_FPS

        period = 1.0 / max(1, fps)
        next_draw = time.monotonic()

        while not self._stop.is_set():
            now = time.monotonic()
            if now < next_draw:
                self._stop.wait(min(next_draw - now, 0.003))
                continue
            next_draw = now + period

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._stop.set()
                    return
                if event.type == pygame.KEYDOWN and event.key == pygame.K_q:
                    self._stop.set()
                    return

            self._screen.fill((0, 0, 0))

            if self._kind != "telemetry_only":
                self._draw_video_frame()

            if self._telemetry_on:
                self._draw_telemetry()

            pygame.display.flip()

    def _draw_video_frame(self):
        """Blit the latest video frame onto the screen."""
        surface = None
        if self._camera is not None:
            try:
                if self._camera.query_image():
                    surface = self._camera.get_image()
            except Exception:
                pass
        elif self._pipe_reader is not None:
            surface = self._pipe_reader.read_latest()

        if surface is not None:
            import pygame
            sw, sh = self._screen.get_size()
            fw, fh = surface.get_size()
            if (fw, fh) != (sw, sh):
                surface = pygame.transform.scale(surface, (sw, sh))
            self._screen.blit(surface, (0, 0))

    def _draw_telemetry(self):
        """Render telemetry text onto the screen."""
        import pygame
        sw, sh = self._screen.get_size()
        snap = self._state.snapshot()
        vals = [crsf_to_us(snap[i]) for i in range(8)]

        armed = (self._state.get_crsf(config.ARM_CHANNEL) == config.ARM_CRSF)
        link_ok = self._monitor.is_link_alive(config.LINK_STALE_TIMEOUT_S)
        arm_tag = "ARM" if armed else "DIS"
        link_tag = "LINK:ok" if link_ok else "LINK:STALE"

        line1 = (f"R:{vals[0]:4d} P:{vals[1]:4d} T:{vals[2]:4d} Y:{vals[3]:4d}  "
                 f"{arm_tag}  {link_tag}")
        line2 = f"A1:{vals[4]:4d} A2:{vals[5]:4d} A3:{vals[6]:4d} A4:{vals[7]:4d}"

        lines = [line1, line2]

        telem = self._monitor.get_telemetry()
        if telem.get("rssi_1") is not None:
            lq = telem.get("link_quality", 0)
            snr = telem.get("snr", 0)
            lines.append(
                f"RSSI:{telem['rssi_1']}dBm LQ:{lq}% SNR:{snr}dB"
            )

        if telem.get("battery_voltage") is not None:
            bat_str = f"Bat:{telem['battery_voltage']:.1f}V"
            if telem.get("battery_current") is not None:
                bat_str += f" {telem['battery_current']:.1f}A"
            if telem.get("battery_remaining") is not None:
                bat_str += f" {telem['battery_remaining']}%"
            parts = [bat_str]
            if telem.get("gps_lat") is not None:
                parts.append(
                    f"GPS:{telem['gps_lat']:.1f},{telem['gps_lon']:.1f} "
                    f"{telem['gps_alt']:.0f}m {telem['gps_sats']}sat"
                )
            if telem.get("flight_mode") is not None:
                parts.append(telem["flight_mode"])
            lines.append("  ".join(parts))

        line_h = 18
        total_h = line_h * len(lines) + 4
        if self._kind != "telemetry_only":
            bg = pygame.Surface((sw, total_h), pygame.SRCALPHA)
            bg.fill((0, 0, 0, 180))
            self._screen.blit(bg, (0, sh - total_h))
            y = sh - total_h + 2
        else:
            y = 10

        green = (0, 255, 0)
        for line in lines:
            text_surface = self._font.render(line, True, green)
            self._screen.blit(text_surface, (8, y))
            y += line_h

    def stop(self):
        """Tear down all resources."""
        if self._camera is not None:
            try:
                self._camera.stop()
            except Exception:
                pass
        if self._pipe_reader is not None:
            self._pipe_reader.stop()
        if self._openhd_link is not None:
            self._openhd_link.stop()
        try:
            import pygame
            pygame.display.quit()
            pygame.font.quit()
        except Exception:
            pass
