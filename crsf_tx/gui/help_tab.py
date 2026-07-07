"""help_tab — in-app reference explaining every option, action, and acronym.

Static rich text in a QTextBrowser (scrolls natively, supports anchors).
NoFocus so it can never steal flight keys.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTextBrowser

_HELP_HTML = """
<h2>What this app does</h2>
<p>crsf_sender turns your laptop into an RC transmitter: keyboard or gamepad
input is converted into CRSF channel frames and streamed over USB serial to an
ESP32 ExpressLRS TX module, which radios them to the drone. Optionally, a
separate ffplay window shows live video from a camera or the drone's stream.</p>

<h2>Quick start</h2>
<ol>
<li>Plug in the ESP32 TX module, pick its <b>Port</b> (⟳ rescans).</li>
<li><b>Baud</b> 115200 works for most modules.</li>
<li>Pick a <b>Mode</b> (usually Keyboard) and optionally a <b>Viewer</b> source.</li>
<li>Click <b>Connect</b>. Wait for the handshake; watch the status bar.</li>
<li>On the Flight tab, arm with <b>2</b> only when the link shows ok
    (arming is blocked while the link is dead — see Pre-arm gate below).</li>
<li><b>W/S</b> ramp throttle, arrows are roll/pitch, <b>A/D</b> yaw,
    <b>1</b> disarms (and drops throttle to minimum), <b>Esc</b> quits.</li>
</ol>

<h2>Toolbar (top ribbon)</h2>
<table border="0" cellpadding="4">
<tr><td><b>Port</b></td><td>Serial port of the ESP32 TX module. ⟳ rescans.</td></tr>
<tr><td><b>Baud</b></td><td>Serial speed. 115200 default; must match the module.</td></tr>
<tr><td><b>Mode</b></td><td>
  <b>Keyboard</b> — fly with the keys bound in Keyboard Map (only while the
  Flight tab is showing and the window has focus).<br>
  <b>Gamepad</b> — fly with a controller per Gamepad Map (Mode 2 default:
  left stick throttle/yaw, right stick roll/pitch).<br>
  <b>Auto-sweep test</b> — hands-free hardware check: roll oscillates,
  throttle ramps up/down, AUX1 toggles. Never use with props on.<br>
  <b>Handshake only</b> — streams safe channels at 5&nbsp;Hz forever. Useful
  for binding the receiver or debugging the radio link.</td></tr>
<tr><td><b>Viewer</b></td><td>Video source for the separate ffplay window:
  <b>None</b>, <b>USB camera</b> (picks from detected cameras),
  <b>OpenHD UDP</b> (auto-registers with the ground station so it forwards
  video), <b>IP camera</b> (rtsp:// or http://), <b>Generic UDP</b>
  (plain udp:// stream, no OpenHD), or <b>Custom URL</b>. Closing the video
  window never affects control — use <b>Reopen viewer</b> to bring it back.</td></tr>
<tr><td><b>Connect</b></td><td>Opens the port, resets the ESP32 (if enabled),
  performs the handshake, then starts sending frames. Becomes
  <b>Disconnect</b> while flying.</td></tr>
<tr><td><b>Debug</b></td><td>Shows the log panel — everything the control
  core reports (handshake progress, serial errors, arm-blocked messages).</td></tr>
</table>

<h2>Flight tab</h2>
<p>One row per channel: name, live bar (µs 988–2012, center 1500), current
value, and which keyboard keys / gamepad controls drive it. Colors match
the original project: <span style="color:#e74c3c">Roll</span>,
<span style="color:#2ecc71">Pitch</span>,
<span style="color:#e67e22">Throttle</span>,
<span style="color:#3498db">Yaw</span>,
<span style="color:#9b59b6">AUX</span>.</p>
<p>Below the bars: telemetry (see glossary) and status — ARMED/DISARMED,
link ok / LINK STALE, and <code>tx=N (rate/s) err=N</code> which counts CRSF
frames sent per second and serial write errors.</p>
<p><b>Keyboard control is active only on this tab.</b> Switching tabs or the
window losing focus clears all held keys and centers the sticks (throttle
holds its value) — the red banner tells you it happened.</p>

<h2>Action types (Keyboard Map / Gamepad buttons)</h2>
<table border="0" cellpadding="4">
<tr><td><b>axis_ramp_center</b></td><td>While held, the channel ramps toward
  the target value; on release it ramps back to center — like progressively
  pushing a real stick and letting it spring back. Default for
  roll/pitch/yaw. Ramp speeds come from the stick-rate settings.</td></tr>
<tr><td><b>axis_ramp</b></td><td>While held, ramps toward the target; on
  release it <i>stays</i> where it got to. Throttle behavior: W ramps up,
  S ramps down, letting go holds the current throttle.</td></tr>
<tr><td><b>axis_hold</b></td><td>While held, the channel jumps instantly to
  the target; on release it jumps back to center. Snappy bang-bang response —
  use only if you really want instant full deflection.</td></tr>
<tr><td><b>set</b></td><td>Tap to set the channel to the value once
  (e.g. 1 = disarm, 2 = arm).</td></tr>
<tr><td><b>toggle</b></td><td>Tap to flip the channel between the two values
  (Value and Toggle 2nd) — whichever is farther from the current value is
  chosen, so repeated taps alternate.</td></tr>
<tr><td><b>center</b></td><td>Tap to snap the channel to 1500&nbsp;µs
  (e.g. Space centers throttle).</td></tr>
<tr><td><b>quit</b></td><td>Closes the app safely (disconnect + safe-shutdown
  frames). Esc by default.</td></tr>
</table>
<p>Fields a given action doesn't use are grayed out. Values are in µs,
988–2012 (see glossary).</p>

<h2>Templates (both map tabs)</h2>
<p><b>Default Mode 2</b> is built in and read-only — editing it shows a hint
to <b>Save as…</b>, which stores your map as a named profile under
<code>keymaps/keyboard/</code> or <code>keymaps/gamepad/</code>. Edits to a
saved profile write to its file immediately. A legacy
<code>keybindings.json</code> / <code>gamepad_mapping.json</code> in the app
folder appears as <b>Custom (legacy)</b>. The selected template applies
immediately (held keys are cleared for safety) and is remembered.</p>
<p><b>Add keymap</b> adds a row — click the key cell and press any key to
capture it. On the Gamepad tab, <b>Add keymap (detect)</b> asks you to move
an axis or press a button and identifies it. Gamepad map changes take effect
on the <i>next</i> connect.</p>

<h2>Gamepad axes</h2>
<table border="0" cellpadding="4">
<tr><td><b>proportional</b></td><td>Stick position maps directly to channel
  deflection (roll/pitch/yaw sticks).</td></tr>
<tr><td><b>ramp</b></td><td>Stick position sets the <i>rate of change</i> —
  push up to increase, pull down to decrease, center to hold. Throttle
  behavior for Mode&nbsp;2 left stick Y.</td></tr>
<tr><td><b>Invert</b></td><td>Flips the axis direction (many sticks report
  up as negative).</td></tr>
<tr><td><b>Deadzone</b></td><td>Stick movement below this fraction (0–0.99)
  is treated as zero, with rescaling so there's no jump at the edge.
  Compensates for sticks that don't rest exactly at center.</td></tr>
</table>

<h2>Settings tab</h2>
<table border="0" cellpadding="4">
<tr><td><b>Throttle ramp</b></td><td>How fast throttle moves while W/S is
  held, in CRSF units/second (default 1500). Higher = more aggressive.</td></tr>
<tr><td><b>Stick ramp up / down</b></td><td>How fast axis_ramp_center
  channels deflect while held / return to center on release
  (default 3000/3000).</td></tr>
<tr><td><b>Max stick deflection</b></td><td>Cap on how far a held key can
  deflect a stick from center, in CRSF units (default 700, max 819 = full
  throw). Acts like a rate limit.</td></tr>
<tr><td><b>Gamepad deadzone</b></td><td>Same value as the Gamepad Map tab —
  the two stay in sync.</td></tr>
<tr><td><b>Require healthy link to arm</b></td><td>The pre-arm gate (below).
  Disable only for bench tests without a receiver.</td></tr>
<tr><td><b>Stuck-stick watchdog</b></td><td>If a key-release event is ever
  lost, any axis held longer than this many seconds is auto-centered
  (default 3.0). Re-press for a longer deliberate hold.</td></tr>
<tr><td><b>Link stale timeout</b></td><td>Seconds without a received CRSF
  frame before the link counts as stale (default 1.0). Feeds the status
  display and the pre-arm gate.</td></tr>
<tr><td><b>Reset ESP32 on connect</b></td><td>Pulses DTR/RTS to reboot the
  module cleanly when connecting. Disable if your board lacks the auto-reset
  circuit.</td></tr>
<tr><td><b>Fallback TX rate</b></td><td>Frames/second to send if the module
  never announces its own rate during handshake (default 250&nbsp;Hz).</td></tr>
<tr><td><b>Video settings</b></td><td>Master viewer switch, default stream
  URL, OpenHD registration and ground IP (blank = auto-detect from the WiFi
  gateway), and the viewer window size.</td></tr>
</table>
<p>Changes apply immediately and persist to <code>settings.json</code>.
<b>Reset to defaults</b> restores one group.</p>

<h2>Safety systems (always on)</h2>
<ul>
<li><b>Pre-arm gate</b> — arming is refused unless a CRSF frame arrived
  recently AND the module completed its handshake. Disarming is always
  allowed.</li>
<li><b>Disarm drops throttle</b> — any disarm also forces CH3 to minimum
  (988&nbsp;µs).</li>
<li><b>Focus-loss failsafe</b> — alt-tab away, click another window, or
  switch tabs: held keys clear and sticks center. Throttle keeps its value
  so the drone doesn't fall.</li>
<li><b>Stuck-stick watchdog</b> — see Settings above.</li>
<li><b>Safe shutdown</b> — every quit path sends disarm + throttle-low
  frames before closing the port.</li>
</ul>

<h2>Glossary</h2>
<table border="0" cellpadding="4">
<tr><td><b>CRSF</b></td><td>Crossfire — the serial RC protocol (by TBS) used
  between this app, the TX module, and the flight controller. 16 channels
  per frame plus telemetry coming back.</td></tr>
<tr><td><b>ExpressLRS / ELRS</b></td><td>Open-source radio link firmware
  running on the ESP32 TX module and the drone's receiver.</td></tr>
<tr><td><b>ESP32</b></td><td>The microcontroller board acting as the radio
  transmitter, connected over USB serial.</td></tr>
<tr><td><b>CH / AUX</b></td><td>Channel. CH1–4 are the sticks (Roll, Pitch,
  Throttle, Yaw); CH5+ are auxiliary channels — AUX1 (CH5) is Arm here,
  the rest switch flight modes, beepers, etc. per your flight controller
  configuration.</td></tr>
<tr><td><b>µs</b></td><td>Microseconds — the classic RC pulse-width scale:
  988 = minimum, 1500 = center, 2012 = maximum. Internally converted to
  CRSF's 11-bit range (172–1811).</td></tr>
<tr><td><b>RSSI</b></td><td>Received Signal Strength Indicator, in dBm.
  Negative; closer to 0 is stronger (-50 great, -100 near failsafe).</td></tr>
<tr><td><b>LQ</b></td><td>Link Quality — percentage of radio packets
  arriving. 100% = perfect; sustained drops mean range/interference
  trouble.</td></tr>
<tr><td><b>SNR</b></td><td>Signal-to-Noise Ratio in dB — how far the signal
  sits above the noise floor. Higher is better; negative means the link is
  digging signal out of noise.</td></tr>
<tr><td><b>Bat</b></td><td>Drone battery voltage (and % if reported) from
  telemetry.</td></tr>
<tr><td><b>Mode 2</b></td><td>The standard stick layout: left stick =
  throttle/yaw, right stick = roll/pitch.</td></tr>
<tr><td><b>OpenHD</b></td><td>Open-source digital HD video link. The app
  registers with the ground station over TCP so it forwards the video
  stream here (UDP/RTP, default port 5600).</td></tr>
<tr><td><b>UDP / RTSP</b></td><td>Network stream transports — UDP for
  push-style streams (OpenHD), RTSP/HTTP for IP cameras.</td></tr>
<tr><td><b>ffmpeg / ffplay</b></td><td>The video tools used for the viewer
  window — hardware-accelerated, separate from this window. Get them with
  <code>python get_ffmpeg.py</code>.</td></tr>
<tr><td><b>Handshake / RADIO_ID</b></td><td>On connect, the app streams safe
  channels and listens for the module's RADIO_ID message announcing its
  preferred packet rate; if none arrives, the fallback TX rate is used.</td></tr>
<tr><td><b>Failsafe</b></td><td>What the drone's flight controller does when
  the radio link is lost — configure it there (typically drop/land). This
  app's own failsafes are listed above.</td></tr>
</table>

<h2>Files</h2>
<p><code>settings.json</code> — your settings and last-used selections.<br>
<code>keymaps/keyboard/*.json</code>, <code>keymaps/gamepad/*.json</code> —
saved templates.<br>
All live next to the app (repo root in development).</p>
"""


class HelpTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setFocusPolicy(Qt.NoFocus)
        browser.setHtml(_HELP_HTML)
        layout.addWidget(browser)
        self._browser = browser
