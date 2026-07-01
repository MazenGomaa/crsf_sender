"""
channel_state — the shared, thread-safe RC channel state.

ChannelState is the single source of truth for the 16 CRSF channel values. The
control loop, the keyboard handlers, and the display all read/write it through a
lock, so it's safe to share across threads.

Design note (D1): the throttle-ramp integrator state used to live in a module-
level global dict. It now lives INSIDE ChannelState, because that fractional-
accumulator IS part of the channel state — keeping it here removes hidden global
state and makes the whole control state self-contained and testable.
"""

import threading

from .crsf_protocol import CRSF_MIN, CRSF_MID, CRSF_MAX, us_to_crsf
from . import config


class ChannelState:
    """Thread-safe holder for 16 CRSF channel values plus the set of currently
    held keys and the per-channel ramp accumulators."""

    def __init__(self):
        self.lock = threading.Lock()
        self.ch = [CRSF_MID] * 16
        for ch_1based, us in config.STARTUP_VALUES_US.items():
            self.ch[ch_1based - 1] = us_to_crsf(us)
        # key_name -> (action_tuple, t_pressed_monotonic)
        self.held = {}
        # channel(1-based) -> fractional CRSF units carried between ramp ticks
        self._ramp_accum = {}

    # ----- channel value access (all 1-based channel numbers) -----
    def snapshot(self):
        """Return a copy of all 16 channel values (safe to read without the lock)."""
        with self.lock:
            return list(self.ch)

    def set_us(self, ch_1based, us):
        with self.lock:
            self.ch[ch_1based - 1] = us_to_crsf(us)

    def set_crsf(self, ch_1based, val):
        with self.lock:
            self.ch[ch_1based - 1] = max(CRSF_MIN, min(CRSF_MAX, int(val)))

    def get_crsf(self, ch_1based):
        with self.lock:
            return self.ch[ch_1based - 1]

    # ----- ramp accumulator (used by the throttle ramp in control.apply_held) -----
    def ramp_step(self, ch_1based, units_float):
        """Add a fractional number of CRSF units to channel `ch_1based`'s ramp
        accumulator and return the whole-unit step to apply this tick, carrying
        the fraction forward. Keeps ramping smooth despite integer channel values."""
        with self.lock:
            raw = self._ramp_accum.get(ch_1based, 0.0) + units_float
            step = int(raw)
            self._ramp_accum[ch_1based] = raw - step
            return step

    # ----- held-key tracking (for keyboard mode) -----
    def add_held(self, key, action):
        import time
        with self.lock:
            self.held[key] = (action, time.monotonic())

    def remove_held(self, key):
        with self.lock:
            self.held.pop(key, None)

    def held_actions(self):
        """Return a list of (action, t_pressed) for all currently held keys."""
        with self.lock:
            return list(self.held.values())

    def drop_held_by_action(self, target_action):
        """Force-release any held key whose action matches target_action.
        Used by the stuck-stick watchdog."""
        with self.lock:
            for k, (act, _t) in list(self.held.items()):
                if act is target_action:
                    self.held.pop(k, None)
