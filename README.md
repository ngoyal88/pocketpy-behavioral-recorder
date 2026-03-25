# Behavioral recorder POC

A small **pocketpy** host application that runs an embedded Python “game” loop, records player behavior from a native **`recorder`** module, exports telemetry for offline analysis, and optionally sends a prompt to **Groq**. This folder is the self-contained POC; it does not document the **pocketpy** interpreter or **godot-pocketpy** (those live elsewhere in the tree if present).

## What it does

- **`recorder` (C)** — Registered as a Python module. Each frame, `recorder.sample(self)` reads `x`, `y`, and `hp` via the public pocketpy C API, detects deaths and “stuck” conditions, and stores events in a **512-slot ring buffer** attached to the VM context (`py_setvmctx`). Optional **`silent_mode`** suppresses stdout during benchmarks while still filling the buffer.
- **`main.c`** — Initializes pocketpy, executes an embedded game script (multi-zone **200×200** simulation), writes **`events.json`**, prints events and a death heatmap, runs an **overhead benchmark** (10 000 frames with/without recorder), then finalizes the VM.
- **`summarizer.py` (CPython)** — Reads **`events.json`** (the embedded VM cannot be imported from CPython), buckets deaths on a **32×32** grid, prints top hotspots and a **16×16** ASCII heatmap.
- **`prompt_builder.py` (CPython)** — Builds a four-section prompt from **`events.json`** and calls **Groq** (`llama-3.3-70b-versatile`). Loads **`GROQ_API_KEY`** / **`groq_API_KEY`** from the environment and from a local **`.env`** file if present.

## Layout (this POC only)

| File | Role |
|------|------|
| `main.c` | Entry point, embedded `GAME_SCRIPT`, `game_loop`, JSON export, benchmark |
| `recorder.c` / `recorder.h` | Ring buffer, `recorder.sample` / `get_events`, JSON writer |
| `CMakeLists.txt` | Builds `poc` and links **pocketpy** |
| `summarizer.py` | Death clustering and heatmap from `events.json` |
| `prompt_builder.py` | Groq prompt + response |
| `events.json` | Written by `poc` after a run (overwrite) |
| `.env` | Optional API keys (do **not** commit) |

## Requirements

- **CMake** (3.15+), a C11 toolchain (e.g. **MinGW** / **MSVC** / **Clang** on Windows).
- **pocketpy** source tree on disk, wired in **`CMakeLists.txt`** via `add_subdirectory(../pocketpy pocketpy_build)`. If your checkout keeps pocketpy **inside** this repo (e.g. `poc/pocketpy/`), change that line to `add_subdirectory(pocketpy pocketpy_build)` to match your layout.
- **Python 3** for `summarizer.py` and `prompt_builder.py`.
- **`pip install groq`** for `prompt_builder.py`.

## Build

From this directory:

```bash
cmake -B build -G Ninja
cmake --build build
```

The executable is **`build/poc`** (or **`build/poc.exe`** on Windows).

## Run the host

```bash
./build/poc
```

Run from the project root so **`events.json`** is written next to the Python scripts. The first segment runs **500** frames of the embedded simulation; the benchmark section runs **10 000** frames per measurement.

## Python tools

After a successful `poc` run:

```bash
python summarizer.py
python prompt_builder.py
```

For Groq, set **`groq_API_KEY`** or **`GROQ_API_KEY`**, or add it to **`.env`** in this folder.

## Security

- Never commit **`.env`** or API keys.
- Rotate keys if they are exposed.

## License

Follow the licenses of **pocketpy** and any third-party code you link; this POC glue code is provided as-is for experimentation.
