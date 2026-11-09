"""Sanitized traceback structure only; no exception text or local values."""
from pathlib import Path

def error_frames(error):
    frames = []
    trace = error.__traceback__
    while trace:
        frames.append({
            'file': Path(trace.tb_frame.f_code.co_filename).name,
            'function': trace.tb_frame.f_code.co_name,
            'line': trace.tb_lineno,
        })
        trace = trace.tb_next
    return frames
