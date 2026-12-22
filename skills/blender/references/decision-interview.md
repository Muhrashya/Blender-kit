# Decision questions (Q1, Q2, Q3...)

Contents: 1 when to ask | 2 question format | 3 stage decision tables | 4 recording decisions

## 1. When to ask
`ask_mode` in `docs/blender/config.md` decides:
| ask_mode | Behavior |
|---|---|
| `when_needed` (default) | Never ask before the first version of new work: build it, show `look` pictures, then ask at most ONE question, and only if a choice changes the result and no `(Recommended)` default is safe. Every other open branch takes its `(Recommended)` option, labeled [ASSUMED] and said in one line, which the user can reverse later |
| `stage_decisions` | Before each stage with open choices, ask the `Q1..Qn` list below (max 4) |
| `every_call` | Confirm before every mutating call |
| `upfront_grill` | Ask all stage tables below once, at the start |

In every mode, inspect the scene (`get_scene_info`, `look`) and any reference pictures first. Never ask what the request, `config.md`, `state.md` or the live scene already answers: a gateway `constraints` value (tri budget, seconds, theme) is an answer.

## 2. Question format
A short numbered list (the app's own question tool when there is one, else markdown):
- `Q1:`, `Q2:`, `Q3:` (max 4 per stage).
- Best choice for this case first, prefixed with `(Recommended)`.
- One short phrase on what each choice changes.

Example:
- **Q1: What is it for?**
  - `(Recommended) a picture or video from Blender` - smooth quads, detail where the camera is close.
  - `a game or app` - triangle budget, baked textures, a checked file.
  - `both` - one detailed version and one light one.

## 3. Stage decision tables
| Stage | Open choices worth a question |
|---|---|
| `blender` (new work) | What is it for (picture, film, game or app, both)? Which theme, when neither prompt nor picture shows one? |
| `blender-ref` | Real size, when nothing in the picture gives one? Which parts matter most when the views disagree? |
| `blender-model` | Real height or length? Parts that must move or come off? Tripo or Meshy only when the user named them |
| `blender-film` | Length and picture shape? Who or what does the viewer follow? After the animatic: which shot to change? |
| `blender-scene` | Time of day and weather? What does the camera see (whole place or one corner)? |
| `blender-light` | Mood: safe, tense, sad, magical? Is colour accuracy wanted (product) or feeling (film)? |
| `blender-render` | Size and shape? Preview now or final (say the hours)? |
| `blender-topology` | All quads for smoothing, or triangles within a budget? The budget? |
| `blender-material` / `blender-uv-bake` | Procedural (stays in Blender) or baked pictures (leaves Blender)? |
| `blender-rig` / `blender-animate` | Which clips? Loop or once? How far does it travel? |
| `blender-hair` / `blender-face` | Real strands or solid locks? Which expressions are used? |
| `blender-vfx` / `blender-vfx-sim` | Where does it play: this render, a video, or rebuilt in another program? |

## 4. Recording decisions
Lock every user answer into `<session_dir>/assets/<asset>/state.md` under `Decisions` with the [USER] label so later stages never ask again or override it.
