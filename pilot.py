"""ctypes binding for libpilot.so (the ARM assembly).

The field order below MUST match the .equ offsets at the top of libpilot.s
and the state table in the ICD. Every field is a 32-bit signed int.
"""
import ctypes
import os

FIELDS = [
    "mode", "phase", "timer_ms",
    "cur_l", "cur_r", "tgt_l", "tgt_r",
    "cm", "h0", "h1", "h2", "hidx",
    # tuning values
    "target_cm", "obs_cm", "cruise", "turn", "step",
    "t_turn", "t_side", "t_pass",
    "kp", "min_spd", "max_fwd", "max_rev", "lost_cm", "dead_cm", "stop_cm",
    "room_cm", "t_first", "side",
]

MODE_NAMES = {0: "FOLLOW", 1: "MANUAL", 2: "OBSTACLE"}


class PilotState(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int32) for name in FIELDS]


assert ctypes.sizeof(PilotState) == 120, "struct must be 120 bytes"


def load(path=None):
    """Load libpilot.so and declare every function's argument types."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libpilot.so")
    lib = ctypes.CDLL(path)
    st = ctypes.POINTER(PilotState)
    i = ctypes.c_int
    signatures = {
        "echo_to_cm":    ([i], i),
        "clamp":         ([i, i, i], i),
        "ramp":          ([i, i, i], i),
        "median3":       ([i, i, i], i),
        "follow_speed":  ([st, i], i),
        "apply_cmd":     ([st, i], None),
        "obstacle_step": ([st, i, i], None),
        "choose_side":   ([st, i, i], None),
        "pilot_init":    ([st], None),
        "pilot_step":    ([st, i, i, i], i),
    }
    for name, (args, result) in signatures.items():
        fn = getattr(lib, name)
        fn.argtypes = args
        fn.restype = result
    return lib
