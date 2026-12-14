"""Voiceover, captions, and soundtrack for the SupplyChainIQ demo video.

The script follows `marketting.md`. Each sentence is synthesized on its own
with the macOS `say` command, so its exact start and end times are known.
Those times drive the captions and cue the animation.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
TTS_DIR = BUILD / "tts"
TIMING = BUILD / "timing.json"
AUDIO = BUILD / "audio.wav"

SR = 44100
VOICE = "Samantha"
BASE_RATE = 172
MAX_RATE = 205
TOTAL = 180.0

# Each line is (caption text, spoken text). The spoken text only differs where
# the voice needs help with a name or an abbreviation.
SCENES = [
    dict(name="Decision", start=0, dur=18, lead=0.7, tail=1.3, max_gap=0.8, lines=[
        ("A shipping delay is easy to see after the fact.", None),
        ("The harder question is where to investigate and what to do next.", None),
        ("SupplyChainIQ is a supply chain control tower project, designed to connect the alert "
         "to the records, the evidence, and the decision.",
         "Supply Chain I Q is a supply chain control tower project, designed to connect the alert "
         "to the records, the evidence, and the decision."),
    ]),
    # The numbers take a while to say, so this voiceover starts just before the cut.
    dict(name="Data", start=18, dur=20, lead=-0.8, tail=0.6, max_gap=0.8, lines=[
        ("The project starts with the DataCo Smart Supply Chain dataset.",
         "The project starts with the Data Co Smart Supply Chain dataset."),
        ("The transaction file contains 180,519 order items across 65,752 distinct orders.", None),
        ("A data dictionary helps interpret the source fields, and website activity offers an "
         "optional signal for future demand analysis.", None),
    ]),
    dict(name="Replay", start=38, dur=30, lead=0.6, tail=1.3, max_gap=1.0, lines=[
        ("We profile the source and define the metrics before building the pipeline.", None),
        ("The replay releases orders and shipping outcomes as separate events, so an order-time "
         "prediction only uses what was available at that point.", None),
        ("Each batch has an ID and checksum.", "Each batch has an I D and checksum."),
        ("Event time drives the simulation, while ingestion time records when the platform "
         "received the data.", None),
        ("A saved checkpoint lets replay resume from the last completed step.", None),
    ]),
    dict(name="Pipeline", start=68, dur=34, lead=0.9, tail=1.4, max_gap=2.2, lines=[
        ("Bronze preserves the source and batch metadata.", None),
        ("Silver standardizes and validates records, removes duplicates, and quarantines invalid "
         "data for review.", None),
        ("Gold publishes reconciled metrics and prepares inputs for analytics and risk scoring.", None),
        ("Airflow is planned to coordinate schedules and retries.", None),
        ("The web app receives published results through the API, with batch health visible in "
         "the Data Operations Center.",
         "The web app receives published results through the A P I, with batch health visible in "
         "the Data Operations Center."),
    ]),
    dict(name="Incident", start=102, dur=43, lead=0.6, tail=4.6, max_gap=3.8, lines=[
        ("In the simulated Standard Class scenario, the share of late records rises from about "
         "39 to 56 percent.", None),
        ("The planned workflow flags the change, helps the team inspect the affected segment, and "
         "ranks open orders for review.", None),
        ("The AI Decision Center brings the supporting metrics into an incident report and "
         "proposes an investigation.",
         "The A I Decision Center brings the supporting metrics into an incident report and "
         "proposes an investigation."),
        ("A manager checks the evidence, makes the decision, and assigns the follow-up.", None),
    ]),
    dict(name="Outcomes", start=145, dur=35, lead=0.8, tail=4.6, max_gap=2.2, lines=[
        ("The goal is a repeatable workflow from historical data to a decision the team can "
         "explain.", None),
        ("Success means reconciling published KPIs with the source, recovering from pipeline "
         "failures without duplicate rows, evaluating risk scores against a simple baseline, "
         "and recording who approved an action.",
         "Success means reconciling published K P eyes with the source, recovering from pipeline "
         "failures without duplicate rows, evaluating risk scores against a simple baseline, "
         "and recording who approved an action."),
        ("As later events arrive, the team can review what changed and decide what to "
         "investigate next.", None),
    ]),
]


# ---------------------------------------------------------------- speech

def _read_wav(path):
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if wf.getnchannels() > 1:
            data = data.reshape(-1, wf.getnchannels()).mean(axis=1)
        if wf.getframerate() != SR:
            raise RuntimeError(f"unexpected sample rate in {path}")
    return data


def _trim(data, pad=0.03):
    loud = np.flatnonzero(np.abs(data) > 0.004)
    if loud.size == 0:
        return data
    a = max(0, loud[0] - int(pad * SR))
    b = min(len(data), loud[-1] + int(pad * SR))
    return data[a:b]


def _speak(text, rate):
    TTS_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{VOICE}|{rate}|{text}".encode()).hexdigest()[:16]
    path = TTS_DIR / f"{key}.wav"
    if not path.exists() or path.stat().st_size < 8192:
        subprocess.run(
            ["say", "-v", VOICE, "-r", str(rate), "--file-format=WAVE",
             f"--data-format=LEI16@{SR}", "-o", str(path), text],
            check=True,
        )
    data = _trim(_read_wav(path))
    if len(data) < SR * 0.3:
        raise RuntimeError(
            "`say` produced no audio. Run this step outside a sandboxed shell."
        )
    return data


def _chunks(text, limit=64):
    """Split a sentence into caption lines, preferring breaks after commas."""
    words = text.split()
    out, cur = [], ""
    for i, word in enumerate(words):
        trial = (cur + " " + word).strip()
        rest = " ".join(words[i:])
        if cur and len(trial) > limit:
            out.append(cur)
            cur = word
        elif cur and cur.endswith(",") and len(cur) >= 34 and len(rest) >= 18:
            out.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        out.append(cur)
    return out


def synthesize():
    """Speak every sentence, lay the clips out inside each scene, and return timing."""
    scenes_out, captions, placed = [], [], []
    for sc in SCENES:
        window = sc["dur"] - sc["lead"] - sc["tail"]
        n = len(sc["lines"])
        rate = BASE_RATE
        while True:
            clips = [_speak(spoken or shown, rate) for shown, spoken in sc["lines"]]
            speech = sum(len(c) for c in clips) / SR
            if speech + 0.28 * (n - 1) <= window or rate >= MAX_RATE:
                break
            rate = min(MAX_RATE, int(rate * (speech + 0.28 * (n - 1)) / window) + 2)
        gap = min(sc["max_gap"], max(0.28, (window - speech) / max(1, n - 1)))
        t = sc["start"] + sc["lead"]
        sentences = []
        for (shown, _), clip in zip(sc["lines"], clips):
            dur = len(clip) / SR
            sentences.append(dict(start=round(t, 3), end=round(t + dur, 3), text=shown))
            placed.append((t, clip))
            parts = _chunks(shown)
            total_chars = sum(len(p) for p in parts)
            ct = t
            for part in parts:
                cd = dur * len(part) / total_chars
                captions.append(dict(start=round(ct, 3), end=round(ct + cd, 3), text=part))
                ct += cd
            t += dur + gap
        end = sentences[-1]["end"]
        if end > sc["start"] + sc["dur"] - 0.3:
            raise RuntimeError(f"narration for scene '{sc['name']}' does not fit its window")
        scenes_out.append(dict(name=sc["name"], start=sc["start"], dur=sc["dur"],
                               rate=rate, sentences=sentences))
    return dict(scenes=scenes_out, captions=captions), placed


# ---------------------------------------------------------------- soundtrack

def _note(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _pad(total, rng):
    """A slow, quiet chord bed. Four chords, nine seconds each, crossfaded."""
    n = int(total * SR)
    t = np.arange(n) / SR
    out = np.zeros((n, 2), dtype=np.float32)
    chords = [
        [45, 52, 60, 64, 71],   # A minor 9
        [41, 48, 57, 64, 67],   # F major 9
        [48, 55, 60, 64, 74],   # C add 9
        [43, 50, 59, 62, 69],   # G add 9
    ]
    span, fade = 9.0, 3.0
    for k in range(int(total / span) + 1):
        start = k * span
        env = np.clip((t - (start - fade)) / fade, 0, 1) * np.clip((start + span - t) / fade, 0, 1)
        env = env * env * (3 - 2 * env)
        if not env.any():
            continue
        for i, midi in enumerate(chords[k % len(chords)]):
            f = _note(midi)
            weight = 1.0 / (1 + 0.55 * i)
            trem = 0.82 + 0.18 * np.sin(2 * np.pi * (0.07 + 0.03 * i) * t + rng.uniform(0, 6.28))
            left = np.sin(2 * np.pi * f * 0.9985 * t) + 0.12 * np.sin(2 * np.pi * 2 * f * t)
            right = np.sin(2 * np.pi * f * 1.0015 * t) + 0.12 * np.sin(2 * np.pi * 2 * f * t)
            out[:, 0] += (weight * env * trem * left).astype(np.float32)
            out[:, 1] += (weight * env * trem * right).astype(np.float32)
    return out / max(1e-6, np.abs(out).max())


def _whoosh(rng, dur=0.95):
    n = int(dur * SR)
    spec = np.fft.rfft(rng.standard_normal(n))
    freqs = np.fft.rfftfreq(n, 1 / SR)
    band = np.exp(-((np.log(np.maximum(freqs, 1) / 900.0)) / 0.9) ** 2)
    sig = np.fft.irfft(spec * band, n)
    env = np.sin(np.linspace(0, np.pi, n)) ** 2
    sig = sig * env
    return (sig / np.abs(sig).max()).astype(np.float32)


def _tick(dur=0.09):
    t = np.arange(int(dur * SR)) / SR
    sig = (np.sin(2 * np.pi * 1320 * t) + 0.5 * np.sin(2 * np.pi * 1980 * t)) * np.exp(-t * 45)
    return (sig / np.abs(sig).max()).astype(np.float32)


def mix(placed, ticks=(), music=True):
    n = int(TOTAL * SR)
    out = np.zeros((n, 2), dtype=np.float32)
    voice = np.zeros(n, dtype=np.float32)
    for start, clip in placed:
        a = int(start * SR)
        b = min(n, a + len(clip))
        voice[a:b] += clip[: b - a]
    voice *= 0.82 / max(1e-6, np.abs(voice).max())
    out += voice[:, None]
    if music:
        rng = np.random.default_rng(7)
        out += 0.055 * _pad(TOTAL, rng)
        swoosh = _whoosh(rng)
        for sc in SCENES[1:]:
            a = int((sc["start"] - 0.75) * SR)
            out[a:a + len(swoosh)] += 0.035 * swoosh[:, None]
        tick = _tick()
        for when in ticks:
            a = int(when * SR)
            if 0 <= a < n - len(tick):
                out[a:a + len(tick)] += 0.05 * tick[:, None]
    ramp = np.ones(n, dtype=np.float32)
    fi, fo = int(0.8 * SR), int(2.5 * SR)
    ramp[:fi] = np.linspace(0, 1, fi)
    ramp[-fo:] = np.linspace(1, 0, fo)
    out *= ramp[:, None]
    out = np.clip(out, -0.98, 0.98)
    AUDIO.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(AUDIO), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((out * 32767).astype("<i2").tobytes())


# ---------------------------------------------------------------- captions

def _stamp(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(timing, path):
    blocks = []
    for i, cap in enumerate(timing["captions"], 1):
        blocks.append(f"{i}\n{_stamp(cap['start'])} --> {_stamp(cap['end'])}\n{cap['text']}\n")
    Path(path).write_text("\n".join(blocks), encoding="utf-8")


def load_timing():
    if TIMING.exists():
        return json.loads(TIMING.read_text())
    return None


def build(ticks=(), music=True):
    timing, placed = synthesize()
    BUILD.mkdir(parents=True, exist_ok=True)
    TIMING.write_text(json.dumps(timing, indent=1))
    mix(placed, ticks=ticks, music=music)
    return timing
