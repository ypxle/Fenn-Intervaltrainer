"""Ear Trainer: intervals and chords by ear (live plugin, standard library only)."""
import array
import json
import os
import random
import sys
import wave

try:
    import winsound
except ImportError:  # not on Windows: runs silently, for testing
    winsound = None

RATE = 44100
NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("FENN_DATA_DIR") or os.path.join(HERE, ".data")
os.makedirs(DATA, exist_ok=True)
SETTINGS = os.path.join(DATA, "settings.json")
WAV = os.path.join(DATA, "question.wav")

# name, semitones above the root, how to recognise it
INTERVALS = [
    ("Minor 2nd", [0, 1], "Very tight and tense, like the start of the Jaws theme."),
    ("Major 2nd", [0, 2], "One step up a scale, like the start of a do-re-mi."),
    ("Minor 3rd", [0, 3], "Soft and a bit sad, the bottom of a minor chord."),
    ("Major 3rd", [0, 4], "Bright and friendly, the bottom of a major chord."),
    ("Perfect 4th", [0, 5], "Open and calling, like the start of a wedding march."),
    ("Tritone", [0, 6], "Restless, it wants to move on. Half an octave."),
    ("Perfect 5th", [0, 7], "Hollow and strong, the sound of a power chord."),
    ("Minor 6th", [0, 8], "Wide and longing, a little dark."),
    ("Major 6th", [0, 9], "Wide, warm and cheerful."),
    ("Minor 7th", [0, 10], "Bluesy, not quite at rest."),
    ("Major 7th", [0, 11], "Sharp and yearning, one step short of the octave."),
    ("Octave", [0, 12], "The same note again, higher."),
]
CHORDS = [
    ("Major", [0, 4, 7], "Bright and settled. Major third below, minor third above."),
    ("Minor", [0, 3, 7], "Sad or serious. Minor third below, major third above."),
    ("Diminished", [0, 3, 6], "Nervous and narrow. Two minor thirds."),
    ("Augmented", [0, 4, 8], "Floating and strange. Two major thirds."),
    ("Dominant 7th", [0, 4, 7, 10], "Major with a minor seventh: pulls toward home."),
    ("Major 7th", [0, 4, 7, 11], "Major with a major seventh: dreamy and soft."),
]
KINDS = {"Intervals": INTERVALS, "Chords": CHORDS}

cfg = {"kind": "Intervals", "volume": 0.6, "right": 0, "asked": 0}
question = None   # (root MIDI note, index into the list)
picked = None     # the answer given to the current question
tile_size = "wide"
accent = os.environ.get("FENN_ACCENT", "#8EC5E8")
cache = {}


def load():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        if saved["kind"] in KINDS:
            cfg["kind"] = saved["kind"]
        cfg["volume"] = max(0.0, min(1.0, float(saved["volume"])))
        cfg["right"], cfg["asked"] = int(saved["right"]), int(saved["asked"])
    except (OSError, ValueError, KeyError, TypeError):
        pass


def save():
    with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    os.replace(SETTINGS + ".tmp", SETTINGS)


def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def note(m):
    """The recording for MIDI note m; notes above B4 are pitched up from an octave below."""
    if m not in cache:
        source = m if m <= 71 else m - 12
        with wave.open(os.path.join(HERE, "samples", "guitar-%d.wav" % source), "rb") as w:
            data = array.array("h", w.readframes(w.getnframes()))
        if sys.byteorder == "big":
            data.byteswap()
        cache[m] = data if m == source else data[::2]
    return cache[m]


def render():
    """One note after the other, then all together."""
    root, index = question
    steps = KINDS[cfg["kind"]][index][1]
    gap = int(RATE * (0.7 if cfg["kind"] == "Intervals" else 0.35))
    together = gap * len(steps) + int(RATE * 0.3)
    out = [0.0] * (together + int(RATE * 1.8))

    def add(start, m, length, gain):
        data = note(m)
        length = min(length, len(data), len(out) - start)
        fade = int(RATE * 0.08)
        for i in range(length):
            out[start + i] += data[i] * gain * min(1.0, (length - i) / fade)

    for i, step in enumerate(steps):
        add(i * gap, root + step, int(RATE * 1.0), 1.0)
        add(together, root + step, int(RATE * 1.8), 0.7)
    scale = cfg["volume"] * min(1.0, 30000 / max(1.0, max(map(abs, out))))
    return array.array("h", (int(v * scale * 1.4) if abs(v * scale * 1.4) < 32767
                             else (32767 if v > 0 else -32767) for v in out))


def stop_audio():
    if winsound:
        winsound.PlaySound(None, 0)


def play():
    stop_audio()
    samples = render()
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(WAV, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    if winsound:
        winsound.PlaySound(WAV, winsound.SND_FILENAME | winsound.SND_ASYNC
                           | winsound.SND_NODEFAULT)


def ask():
    global question, picked
    count = len(KINDS[cfg["kind"]])
    last = question[1] if question else None
    index = random.choice([i for i in range(count) if i != last])
    question, picked = (random.randint(60, 67), index), None
    play()


def answer(choice):
    global picked
    if question is None or picked is not None:
        return
    picked = choice
    cfg["asked"] += 1
    cfg["right"] += choice == question[1]


# ---- views ---------------------------------------------------------------

def node(kind, **fields):
    return dict(type=kind, **{k: v for k, v in fields.items() if v is not None})


def label(x, y, value, size, color="text", bold=False, anchor="center"):
    return {"type": "text", "x": x, "y": y, "text": value, "size": size,
            "color": color, "anchor": anchor, "bold": bold}


def play_sign(cx, cy):
    return {"type": "line", "color": "text", "width": 1.8, "closed": True,
            "points": [[cx - 4, cy - 7], [cx + 8, cy], [cx - 4, cy + 7]]}


def score():
    return "%d / %d" % (cfg["right"], cfg["asked"])


def tile():
    if tile_size == "small":
        view = node("canvas", width=44, height=44, id="mini", shapes=[play_sign(22, 22)])
    elif tile_size == "large":
        view = node("canvas", width=104, height=104, id="big", shapes=[
            label(52, 10, cfg["kind"], 10, "dim", True), play_sign(52, 45),
            label(52, 75, score(), 16, accent, True), label(52, 93, "new one", 9, "dim")])
    else:
        view = node("canvas", width=104, height=36, id="wide", shapes=[
            play_sign(16, 18), label(68, 12, cfg["kind"], 11, bold=True),
            label(68, 27, score(), 9, "dim")])
    return node("column", align="center", justify="center", children=[view])


def page():
    items = KINDS[cfg["kind"]]
    if question is None:
        words, detail, color = "Press New question", "Listen, then pick what you heard.", "dim"
    elif picked is None:
        words, detail, color = "What was that?", "You can replay it as often as you like.", "text"
    else:
        root, index = question
        name, steps, detail = items[index]
        ok = picked == index
        color = "#6FDDB5" if ok else "#F58FB0"
        words = "%s: %s  (%s)" % ("Right" if ok else "It was", name,
                                  " ".join(NAMES[(root + s) % 12] for s in steps))
    result = node("canvas", width=528, height=48, shapes=[
        label(264, 14, words, 17, color, True), label(264, 38, detail, 11, "dim")])
    rows = []
    for start in range(0, len(items), 4 if cfg["kind"] == "Intervals" else 3):
        per = 4 if cfg["kind"] == "Intervals" else 3
        rows.append(node("row", gap=6, children=[
            node("button", id="answer:%d" % i, label=items[i][0], width=(528 - 6 * (per - 1)) // per,
                 primary=(picked is not None and i == question[1]) or None)
            for i in range(start, min(start + per, len(items)))]))
    top = node("row", gap=8, children=[
        node("chips", id="kind", options=list(KINDS), selected=list(KINDS).index(cfg["kind"])),
        node("button", id="new", label="New question", icon="play", primary=True, width=150),
        node("button", id="again", label="Replay", width=90),
        node("button", id="clear", label=score(), width=80)])
    return node("column", gap=8, scroll=True, children=[top, result] + rows + [
        node("slider", id="volume", value=cfg["volume"], min=0, max=1, step=0.05, width=528)])


def draw():
    send({"type": "tile", "view": tile()})
    send({"type": "page", "view": page()})


# ---- events --------------------------------------------------------------

def on_event(msg):
    global question, picked
    id, kind, value = msg.get("id", ""), msg.get("kind"), msg.get("value")
    if id in ("mini", "wide", "big"):
        x, y = value["x"], value["y"]
        hit = {"mini": True, "wide": x <= 34, "big": 25 <= y <= 65 or y >= 84}[id]
        if not hit:
            send({"type": "open_page"})
            return
        if question is None or (id == "big" and y >= 84):
            ask()
        else:
            play()
        send({"type": "open_page"})  # that is where the answer goes
    elif id == "new":
        ask()
    elif id == "again":
        if question is None:
            ask()
        else:
            play()
    elif id.startswith("answer:"):
        answer(int(id[7:]))
    elif id == "kind":
        cfg["kind"] = list(KINDS)[value["index"]]
        question, picked = None, None
        stop_audio()
    elif id == "clear":  # the score button starts counting again
        cfg["right"] = cfg["asked"] = 0
    elif id == "volume":
        cfg["volume"] = max(0.0, min(1.0, float(value)))
    else:
        return
    save()
    draw()


def main():
    global tile_size, accent
    load()
    draw()
    for raw in sys.stdin:
        try:
            msg = json.loads(raw)
            kind = msg.get("type")
            if kind == "event":
                on_event(msg)
            elif kind == "layout" and msg.get("target") == "tile":
                width, height = msg.get("width", 104), msg.get("height", 36)
                tile_size = "large" if height >= 80 else "small" if width < 80 else "wide"
                draw()
            elif kind in ("hello", "theme"):
                theme = msg.get("theme", {}) if kind == "hello" else msg
                accent = theme.get("accent", accent)
                draw()
            elif kind == "page_open":
                draw()
            elif kind == "shutdown":
                break
        except Exception as error:  # keep running; stderr goes to fenn.log
            print("ear-trainer: %r" % error, file=sys.stderr, flush=True)
    stop_audio()
    save()


if __name__ == "__main__":
    main()
