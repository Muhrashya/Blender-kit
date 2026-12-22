"""
Final pictures and film for blender-kit v4.4.

  kit_render_output  setup   write size, frame rate, engine, samples, colour and grade into the scene
                     start   render a still, a shot or the whole timeline in a second, invisible Blender, so the
                             window stays usable and no call runs into a time limit
                     status  progress, time left, and a check of every frame (black, blown out, nothing moves)
                     cancel  stop a job; starting it again carries on where it stopped
                     edit    cut rendered shots together: cuts, crossfades, fades, titles -> one MP4
                     sprites one object seen from N directions over some frames -> one sprite sheet with a JSON

Frames are written one by one as PNG (or EXR) and turned into a video at the end, so a crash never costs the film.
"""
import array
import json
import math
import os
import signal
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import bpy
except ImportError:
    bpy = None

try:
    from .session_store import resolve_session_dir
    from .vision_inspect import _engine_ids, _needs_eevee
    from .film_scene import _fs_color, _fs_shots, _fs_subjects
    from .rigging_anim import _iter_action_fcurves
except ImportError:
    from session_store import resolve_session_dir
    from vision_inspect import _engine_ids, _needs_eevee
    from film_scene import _fs_color, _fs_shots, _fs_subjects
    from rigging_anim import _iter_action_fcurves

_RJ_PROCS: Dict[str, Any] = {}
# quality: share of the full size, EEVEE samples, Cycles samples
_RJ_QUALITY = {"draft": (0.35, 8, 16), "preview": (0.5, 24, 48), "final": (1.0, 64, 160), "master": (1.0, 128, 512)}
_RJ_ASPECTS = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "2.39:1": (2048, 858),
               "4:3": (1440, 1080), "4k": (3840, 2160)}
# colour grades in scene-linear light: gain and gamma tint, saturation, contrast, bloom strength, vignette
_RJ_GRADES = {
    "clean": {"sat": 1.0, "con": 0.0, "bloom": 0.0, "vig": 0.0},
    "cinematic": {"gain": (1.05, 1.0, 0.94), "gamma": (0.97, 1.0, 1.04), "sat": 1.04, "con": 3.0, "bloom": 0.15, "vig": 0.25},
    "teal_orange": {"gain": (1.12, 1.0, 0.86), "gamma": (0.90, 1.01, 1.10), "sat": 1.12, "con": 4.0, "bloom": 0.12, "vig": 0.25},
    "warm": {"gain": (1.10, 1.0, 0.86), "sat": 1.05, "con": 1.0, "bloom": 0.15, "vig": 0.15},
    "cold": {"gain": (0.90, 0.99, 1.12), "sat": 0.92, "con": 2.0, "bloom": 0.08, "vig": 0.2},
    "noir": {"sat": 0.0, "con": 9.0, "bloom": 0.1, "vig": 0.45},
    "vintage": {"gain": (1.08, 1.0, 0.84), "gamma": (1.05, 1.0, 0.95), "sat": 0.78, "con": -2.0, "bloom": 0.2, "vig": 0.4},
    "horror": {"gain": (0.90, 1.04, 0.96), "gamma": (0.94, 1.02, 1.0), "sat": 0.62, "con": 6.0, "bloom": 0.05, "vig": 0.5},
    "dreamy": {"gain": (1.05, 1.0, 1.04), "sat": 1.05, "con": -3.0, "bloom": 0.55, "vig": 0.0},
    "neon": {"gain": (1.04, 0.97, 1.08), "sat": 1.28, "con": 4.0, "bloom": 0.6, "vig": 0.3},
}

_RJ_RUNNER = r'''
# Written by blender-kit render_output. Renders one job in a Blender without a window.
import json, os, shutil, sys, threading, time, traceback
JOB_FILE = sys.argv[-1]
with open(JOB_FILE, encoding="utf-8") as fh:
    JOB = json.load(fh)
DIR = os.path.dirname(os.path.abspath(JOB_FILE))
STATE = {"state": "starting", "done": 0, "total": 0, "frames": {}, "started": time.time(), "warnings": [], "pid": os.getpid()}
LOCK = threading.Lock()

def save(**kw):
    with LOCK:
        STATE.update(kw)
        STATE["beat"] = time.time()
        tmp = os.path.join(DIR, "progress.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(STATE, fh)
        for _ in range(20):  # Windows refuses to replace a file that is being read
            try:
                os.replace(tmp, os.path.join(DIR, "progress.json"))
                break
            except OSError:
                time.sleep(0.05)

def beat():
    while STATE["state"] in ("starting", "rendering", "encoding"):
        time.sleep(4)
        if STATE["state"] in ("starting", "rendering", "encoding"):
            save()

save()
threading.Thread(target=beat, daemon=True).start()
import bpy

def cancelled():
    return os.path.exists(os.path.join(DIR, "cancel"))

def stats(path):
    import numpy as np
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    step = max(1, int((w * h / 60000) ** 0.5))
    px = px.reshape(h, w, 4)[::step, ::step]
    lum = px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722
    if px[..., 3].min() < 0.5 and px[..., 3].max() > 0.5:
        lum = lum[px[..., 3] > 0.5]
    return lum, {"mean": round(float(lum.mean()), 4), "std": round(float(lum.std()), 4), "clipped": round(float((lum > 0.985).mean()), 4)}

def gpu():
    """Use the graphics card for Cycles when there is one."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            cards = [d for d in prefs.devices if d.type == kind]
            if cards:
                for d in prefs.devices:
                    d.use = d.type == kind
                return kind
        prefs.compute_device_type = "NONE"
    except Exception:
        pass
    return None

def shoot(sc):
    """Render the picture; a build without the denoiser gets one more try with it switched off."""
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as exc:
        if "enois" not in str(exc) or not hasattr(sc, "cycles"):
            raise
        sc.cycles.use_denoising = False
        save(note="this Blender has no denoiser: rendered without it, so use more samples")
        bpy.ops.render.render(write_still=True)

def video_settings(sc, path, crf):
    im = sc.render.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "VIDEO"
    im.file_format = "FFMPEG"
    ff = sc.render.ffmpeg
    ff.format, ff.codec, ff.constant_rate_factor, ff.ffmpeg_preset = "MPEG4", "H264", crf, "GOOD"
    ff.audio_codec = "NONE"
    ff.gopsize = 12
    sc.render.filepath = path

def plain(sc, w, h, fps):
    """An empty scene for the video editor whose colours pass through unchanged."""
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w - w % 2, h - h % 2, 100
    sc.render.fps, sc.render.fps_base = fps[0], fps[1]
    sc.view_settings.view_transform, sc.view_settings.exposure, sc.view_settings.gamma = "Standard", 0.0, 1.0
    try:
        sc.view_settings.look = "None"
        sc.sequencer_colorspace_settings.name = "sRGB"
    except TypeError:
        pass
    sc.render.use_sequencer, sc.render.use_compositing = True, False
    se = sc.sequence_editor_create()
    return se.strips if hasattr(se, "strips") else se.sequences

def add_images(strips, name, files, channel, start):
    st = strips.new_image(name, files[0], channel, start, fit_method="FIT")
    for f in files[1:]:
        st.elements.append(os.path.basename(f))
    return st

def place(st, start, length):
    """Exact start and end of a strip, whatever the property is called in this version."""
    try:
        st.frame_final_start, st.frame_final_end = start, start + length
    except AttributeError:
        st.left_handle, st.right_handle = start, start + length

def effect(strips, name, kind, channel, start, end, a=None, b=None):
    # the names of these arguments changed twice: 5.x length + input1, 4.5 frame_end + input1, older frame_end + seq1
    last = None
    for span in ({"length": end - start}, {"frame_end": end}):
        for pair in ({"input1": a, "input2": b}, {"seq1": a, "seq2": b}):
            try:
                return strips.new_effect(name=name, type=kind, channel=channel, frame_start=start, **span, **pair)
            except TypeError as exc:
                last = exc
    raise last

def only_air(ob):
    # fog and smoke are a volume in a box: the preview engine would draw the box
    outs = [next((n for n in s.material.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
            for s in ob.material_slots if s.material and s.material.node_tree]
    return bool(outs) and all(o and o.inputs["Volume"].is_linked and not o.inputs["Surface"].is_linked for o in outs)

def glance(sc):
    """A quick small picture of this frame, to see whether anything moved since the last one."""
    import numpy as np
    r = sc.render
    old = (r.resolution_percentage, r.use_compositing, r.filepath, r.image_settings.file_format, r.image_settings.color_mode, getattr(r.image_settings, "media_type", None))
    cy, ee = getattr(sc, "cycles", None), getattr(sc, "eevee", None)
    keep = (cy.samples, cy.use_denoising, cy.use_adaptive_sampling) if cy else None, ee.taa_render_samples if ee else None
    path = os.path.join(DIR, "glance.png")
    try:
        r.resolution_percentage, r.use_compositing, r.filepath = max(5, int(old[0] * 0.3)), False, path
        if old[5] is not None:
            r.image_settings.media_type = "IMAGE"
        r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGBA"
        if cy:
            cy.samples, cy.use_denoising, cy.use_adaptive_sampling = 1, False, False
        if ee:
            ee.taa_render_samples = 1
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path, check_existing=False)
        px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px
    finally:
        r.resolution_percentage, r.use_compositing, r.filepath = old[:3]
        if old[5] is not None:
            r.image_settings.media_type = old[5]
        r.image_settings.file_format, r.image_settings.color_mode = old[3], old[4]
        if cy:
            cy.samples, cy.use_denoising, cy.use_adaptive_sampling = keep[0]
        if ee:
            ee.taa_render_samples = keep[1]

def render_frames():
    sc = bpy.context.scene
    r = sc.render
    if r.engine == "BLENDER_WORKBENCH":
        for ob in sc.objects:
            if only_air(ob):
                ob.hide_render = True
    if JOB.get("camera"):
        for m in list(sc.timeline_markers):
            if m.camera is not None:
                sc.timeline_markers.remove(m)
        sc.camera = bpy.data.objects[JOB["camera"]]
    if r.engine == "CYCLES":
        kind = gpu()
        sc.cycles.device = "GPU" if kind else "CPU"
        save(device=kind or "CPU")
    r.use_file_extension = True
    r.use_overwrite, r.use_placeholder = True, False
    frames = JOB["frames"]
    ext = {"PNG": "png", "JPEG": "jpg", "OPEN_EXR": "exr", "OPEN_EXR_MULTILAYER": "exr"}[r.image_settings.file_format]
    os.makedirs(os.path.join(DIR, "frames"), exist_ok=True)
    save(state="rendering", total=len(frames), engine=r.engine)
    prev, still, spent, fresh = None, 0, 0.0, 0
    files, seen, copied = [], None, 0
    if getattr(sc, "rigidbody_world", None) or JOB.get("simulate"):
        # simulations without a bake only come out right when every frame before is stepped through
        for f in range(sc.frame_start, frames[0]):
            sc.frame_set(f)
    for i, f in enumerate(frames):
        if cancelled():
            save(state="cancelled")
            return None
        path = os.path.join(DIR, "frames", f"{JOB['name']}_{f:04d}.{ext}")
        files.append(path)
        sc.frame_set(f)
        if not (JOB.get("resume") and os.path.exists(path) and os.path.getsize(path) > 0):
            if sc.camera is None:
                raise RuntimeError("no camera in the scene: make one with camera_shot")
            t = time.time()
            same = False
            if JOB.get("reuse"):                                # drawn on twos: the same picture is copied, not rendered again
                now = glance(sc)
                same = seen is not None and i > 0 and now.shape == seen.shape and float(abs(now - seen).max()) < 0.002 and os.path.exists(files[-2])
                seen = now
            if same:
                shutil.copyfile(files[-2], path)
                copied += 1
            else:
                r.filepath = path
                shoot(sc)
                fresh += 1
            spent += time.time() - t
        row = {}
        if ext != "exr":
            lum, row = stats(path)
            if prev is not None and prev.shape == lum.shape and float(abs(prev - lum).max()) < 0.004:
                still += 1
            prev = lum
        STATE["frames"][str(f)] = row
        save(done=i + 1, last=path, seconds_per_frame=round(spent / max(1, fresh), 2))
    w = []
    rows = [(int(f), s) for f, s in STATE["frames"].items() if s]
    black = [f for f, s in rows if s["mean"] < 0.012]
    white = [f for f, s in rows if s["mean"] > 0.97]
    flat = [f for f, s in rows if s["std"] < 0.003 and s["mean"] >= 0.012]
    hot = [f for f, s in rows if s["clipped"] > 0.25 and s["mean"] <= 0.97]
    for label, bad in (("almost black", black), ("almost white", white), ("one flat colour", flat), ("more than a quarter blown out", hot)):
        if bad:
            w.append(f"{label}: {len(bad)} frame(s), first {bad[:6]}")
    if len(rows) > 3 and still >= len(rows) - 1:
        w.append("nothing moves: every frame is the same picture")
    save(warnings=w, **({"copied_frames": copied} if copied else {}))
    return files

def frame_files(folder):
    out = sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith((".png", ".jpg", ".jpeg")))
    if not out:
        raise RuntimeError(f"no PNG or JPG frames in {folder}")
    return out

def encode(files, path):
    save(state="encoding")
    img = bpy.data.images.load(files[0])
    w, h = img.size
    src = bpy.context.scene.render
    fps = (JOB["fps"][0], JOB["fps"][1])
    sc = bpy.data.scenes.new("KIT_ENCODE")
    strips = plain(sc, w, h, fps)
    files = [f for f in files for _ in range(int(JOB.get("hold", 1)))]   # step=2: every picture stands for two frames
    st = add_images(strips, "film", files, 1, 1)
    place(st, 1, len(files))
    sc.frame_start, sc.frame_end = 1, len(files)
    video_settings(sc, path, JOB.get("crf", "HIGH"))
    bpy.ops.render.render(animation=True, scene=sc.name)
    return path

def edit():
    w, h = JOB["size"]
    fps = (JOB["fps"][0], JOB["fps"][1])
    save(state="encoding", total=1)
    sc = bpy.data.scenes.new("KIT_EDIT")
    strips = plain(sc, w, h, fps)
    at, prev, plan = 1, None, []
    rate = fps[0] / fps[1]
    for i, c in enumerate(JOB["clips"]):
        ch = 1 + i % 2
        if c.get("title") is not None and not c.get("source"):
            n = max(2, int(round(float(c.get("seconds", 2.0)) * rate)))
            st = effect(strips, f"card{i}", "COLOR", ch, at, at + n)
            st.color = c.get("background", (0.0, 0.0, 0.0))
            files = None
        else:
            src = c["source"]
            if os.path.isdir(src):
                files = frame_files(src)
                a, b = int(c.get("from", 0)), int(c.get("to", len(files)))
                files = [f for f in files[a:b] for _ in range(int(c.get("hold", 1)))]
                n = len(files)
                st = add_images(strips, f"clip{i}", files, ch, at)
            else:
                st = strips.new_movie(f"clip{i}", src, ch, at, fit_method="FIT")
                n = int(getattr(st, "frame_final_duration", 0) or getattr(st, "duration", 0))
        kind = str(c.get("transition", "cut")).lower() if prev else "cut"
        over = 0
        if kind == "cross":
            over = min(int(c.get("transition_frames", 12)), n // 2, prev["n"] // 2)
        begin = at - over
        try:
            st.frame_start = begin if kind == "cross" else at
        except AttributeError:
            st.content_start = begin if kind == "cross" else at
        place(st, begin, n)
        if kind == "cross" and over > 0:
            effect(strips, f"x{i}", "GAMMA_CROSS", 4, begin, begin + over, prev["st"], st)
        elif kind == "fade" and prev:
            k = max(2, int(c.get("transition_frames", 24)) // 2)
            fade(prev["st"], prev["start"] + prev["n"] - k, prev["start"] + prev["n"] - 1, 1.0, 0.0)
            fade(st, begin, begin + k, 0.0, 1.0)
        if c.get("title") is not None:
            tx = effect(strips, f"title{i}", "TEXT", 5, begin, begin + (n if not c.get("source") else min(n, int(float(c.get("title_seconds", 2.5)) * rate))))
            tx.text = str(c["title"])
            tx.font_size = float(c.get("title_size", 0.07 * h))
            tx.color = (*c.get("title_color", (1.0, 1.0, 1.0)), 1.0)
            pos = {"center": (0.5, 0.5), "bottom": (0.5, 0.12), "top": (0.5, 0.88)}.get(c.get("title_position", "center" if not c.get("source") else "bottom"), (0.5, 0.5))
            tx.location = pos
            for prop, val in (("anchor_x", "CENTER"), ("anchor_y", "CENTER"), ("alignment_x", "CENTER"), ("align_x", "CENTER"), ("align_y", "CENTER")):
                try:
                    setattr(tx, prop, val)
                except (AttributeError, TypeError):
                    pass
            k = max(2, int(0.35 * rate))
            fade(tx, begin, begin + k, 0.0, 1.0)
        plan.append({"clip": c.get("source") or c.get("title"), "start": begin, "frames": n, "transition": kind})
        prev = {"st": st, "start": begin, "n": n}
        at = begin + n
    if JOB.get("fade_out"):
        k = int(JOB["fade_out"])
        fade(prev["st"], at - k, at - 1, 1.0, 0.0)
    if JOB.get("fade_in"):
        first = plan[0]
        fade(strips["card0"] if "card0" in strips else strips["clip0"], 1, 1 + int(JOB["fade_in"]), 0.0, 1.0)
    sc.frame_start, sc.frame_end = 1, at - 1
    video_settings(sc, JOB["video"], JOB.get("crf", "HIGH"))
    bpy.ops.render.render(animation=True, scene=sc.name)
    save(plan=plan, total_frames=at - 1, seconds=round((at - 1) / rate, 2))
    return JOB["video"]

def sprites():
    """The subject alone, from every direction, at one scale, with its foot point on the same pixel of every cell."""
    import math
    import numpy as np
    from mathutils import Vector
    sc = bpy.context.scene
    r = sc.render
    keep = set(JOB["subject"])
    for o in sc.objects:
        if o.type not in ("LIGHT", "CAMERA", "EMPTY", "ARMATURE") and o.name not in keep:
            o.hide_render = True
    for m in list(sc.timeline_markers):
        if m.camera is not None:
            sc.timeline_markers.remove(m)
    if r.engine == "CYCLES":
        sc.cycles.device = "GPU" if gpu() else "CPU"
    frames, n, px = JOB["frames"], JOB["directions"], JOB["cell"]
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for f in frames:
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for name in keep:
            o = bpy.data.objects[name].evaluated_get(dg)
            if o.type in ("EMPTY", "ARMATURE", "LIGHT", "CAMERA"):
                continue
            for c in o.bound_box:
                w = o.matrix_world @ Vector(c)
                lo = Vector((min(lo[i], w[i]) for i in range(3)))
                hi = Vector((max(hi[i], w[i]) for i in range(3)))
    foot = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    rad = max(1e-6, max((Vector((x, y)) - Vector((foot.x, foot.y))).length for x in (lo.x, hi.x) for y in (lo.y, hi.y)))
    el = math.radians(JOB["elevation"])
    height = hi.z - lo.z
    up_span = height * math.cos(el) + 2 * rad * math.sin(el)
    scale = max(2 * rad, up_span) * 1.06
    cam = bpy.data.objects.new("KIT_SPRITE_CAM", bpy.data.cameras.new("KIT_SPRITE_CAM"))
    sc.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = "ORTHO", scale
    cam.data.clip_start, cam.data.clip_end = 0.01 * scale, 40 * scale
    sc.camera = cam
    r.resolution_x = r.resolution_y = px
    r.resolution_percentage, r.film_transparent = 100, not JOB.get("glow")
    if JOB.get("glow"):
        # fire and sparks only give light, so their alpha would be near zero: shoot on black, then let brightness be the alpha
        sc.world = None
    r.use_compositing = False
    im = r.image_settings
    if hasattr(im, "media_type"):
        im.media_type = "IMAGE"
    im.file_format, im.color_mode = "PNG", "RGBA"
    names = {1: ["S"], 2: ["S", "N"], 4: ["S", "W", "N", "E"], 8: ["S", "SW", "W", "NW", "N", "NE", "E", "SE"]}.get(n) or [f"{360.0 * i / n:g}" for i in range(n)]
    os.makedirs(os.path.join(DIR, "frames"), exist_ok=True)
    save(state="rendering", total=n * len(frames), engine=r.engine)
    mid = foot + Vector((0, 0, height / 2))
    # several directions: one row each. One direction (an effect, a loop): the frames wrap into a grid
    cols = len(frames) if n > 1 else min(len(frames), JOB.get("columns") or math.ceil(math.sqrt(len(frames))))
    rows = n if n > 1 else math.ceil(len(frames) / cols)
    sheet = np.zeros((rows * px, cols * px, 4), dtype=np.float32)
    done, t0 = 0, time.time()
    empty = []
    for i in range(n):
        a = 2 * math.pi * i / n
        d = Vector((math.sin(a) * math.cos(el), -math.cos(a) * math.cos(el), math.sin(el)))
        cam.location = mid + d * 10 * scale
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler() if el < 1.55 else (0, 0, a)
        for k, f in enumerate(frames):
            if cancelled():
                save(state="cancelled")
                return None
            sc.frame_set(f)
            path = os.path.join(DIR, "frames", f"{JOB['name']}_{names[i]}_{f:04d}.png")
            r.filepath = path
            shoot(sc)
            img = bpy.data.images.load(path, check_existing=False)
            cell = np.empty(px * px * 4, dtype=np.float32)
            img.pixels.foreach_get(cell)
            bpy.data.images.remove(img)
            cell = cell.reshape(px, px, 4)[::-1]
            if JOB.get("glow"):
                a = cell[..., :3].max(axis=2)
                cell = np.dstack([cell[..., :3] / np.maximum(a, 1e-4)[..., None], np.where(a < 0.01, 0.0, a)]).astype(np.float32)
            if cell[..., 3].max() < 0.05:
                empty.append(f"{names[i]} frame {f}")
            y, x = (i, k) if n > 1 else divmod(k, cols)
            sheet[y * px:(y + 1) * px, x * px:(x + 1) * px] = cell
            done += 1
            save(done=done, last=path, seconds_per_frame=round((time.time() - t0) / done, 3))
    out = os.path.join(DIR, f"{JOB['name']}_sheet.png")
    img = bpy.data.images.new("KIT_SHEET", width=sheet.shape[1], height=sheet.shape[0], alpha=True)
    img.pixels.foreach_set(np.ascontiguousarray(sheet[::-1]).ravel())
    img.filepath_raw, img.file_format = out, "PNG"
    img.save()
    foot_y = px / 2 + (height / 2) * math.cos(el) / scale * px
    info = {"image": os.path.basename(out), "cell": [px, px], "grid": [cols, rows], "directions": names, "frames": frames, "fps": JOB["fps"][0] / JOB["fps"][1],
            "pivot_px": [round(px / 2, 2), round(foot_y, 2)], "pixels_per_metre": round(px / scale, 3), "elevation_deg": JOB["elevation"]}
    with open(os.path.join(DIR, f"{JOB['name']}_sheet.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2)
    save(sheet=out, sheet_info=info, warnings=[f"empty cells: {empty[:6]}"] if empty else [])
    return out

def fade(st, f0, f1, v0, v1):
    st.blend_alpha = v0
    st.keyframe_insert("blend_alpha", frame=f0)
    st.blend_alpha = v1
    st.keyframe_insert("blend_alpha", frame=f1)

try:
    if JOB["kind"] in ("frames", "sprites"):
        if os.path.abspath(bpy.data.filepath or "") != os.path.abspath(JOB["blend"]):
            bpy.ops.wm.open_mainfile(filepath=JOB["blend"])
        made = render_frames() if JOB["kind"] == "frames" else sprites()
        if made is not None:
            if JOB.get("video"):
                save(video=encode(made, JOB["video"]))
            save(state="done", finished=time.time())
    else:
        out = edit()
        save(state="done", video=out, done=1, finished=time.time())
except Exception as exc:
    save(state="failed", error=str(exc)[-600:], trace=traceback.format_exc()[-1500:])
    raise
if not bpy.app.binary_path:  # Blender as a Python module can hang while it closes
    sys.stdout.flush()
    os._exit(0)
'''


# ---------------------------------------------------------------------------------------------- scene settings
def _rj_set_media(im, kind: str) -> None:
    if hasattr(im, "media_type"):
        im.media_type = kind


def _rj_grade(scene, name: str, strength: float, glow: float = 0.0) -> Dict[str, Any]:
    """Colour grade as compositor nodes: glow round shining parts, bloom, colour balance, saturation, contrast, vignette."""
    name = str(name).lower()
    glow = max(0.0, min(2.0, float(glow or 0.0)))
    if name not in _RJ_GRADES and name != "none":
        return {"error": f"unknown grade '{name}'", "grades": ["none"] + list(_RJ_GRADES)}
    five = hasattr(scene, "compositing_node_group")
    scene["kit_grade_name"], scene["kit_grade_strength"], scene["kit_glow"] = name, float(strength), glow
    if name == "none" and not glow:
        if five:
            if scene.compositing_node_group and scene.compositing_node_group.name.startswith("KIT_Grade"):
                scene.compositing_node_group = None
        elif scene.node_tree and scene.node_tree.get("kit_grade"):
            scene.node_tree.nodes.clear()
            scene.use_nodes = False
        return {"grade": "none", "glow": 0.0}
    g, k = _RJ_GRADES.get(name, {}), max(0.0, min(1.5, float(strength)))
    if glow:
        for vl in scene.view_layers:
            vl.use_pass_emit = True
    if five:
        nt = scene.compositing_node_group
        if nt is None or not nt.name.startswith("KIT_Grade"):
            nt = bpy.data.node_groups.new("KIT_Grade", "CompositorNodeTree")
            nt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
            scene.compositing_node_group = nt
        nt.nodes.clear()
        out = nt.nodes.new("NodeGroupOutput")
    else:
        scene.use_nodes = True
        nt = scene.node_tree
        nt.nodes.clear()
        nt["kit_grade"] = True
        out = nt.nodes.new("CompositorNodeComposite")
    scene.render.use_compositing = True
    rl = nt.nodes.new("CompositorNodeRLayers")
    last = rl.outputs["Image"]
    x = 260

    def node(kind):
        nonlocal x
        n = nt.nodes.new(kind)
        n.location = (x, 0)
        x += 240
        return n

    def put(n, label, value):
        for s in n.inputs:
            if s.name == label and s.enabled and s.type not in ("RGBA",) == isinstance(value, (int, float)):
                try:
                    s.default_value = value
                    return True
                except (TypeError, ValueError):
                    continue
        for s in n.inputs:  # menus and colours
            if s.name == label:
                try:
                    s.default_value = value
                    return True
                except (TypeError, ValueError):
                    continue
        return False

    if glow:  # light from the shining parts only: it also shows on a white background and in transparent pictures
        shine = next((rl.outputs[s] for s in ("Emission", "Emit") if s in rl.outputs), None)
        if shine is None:
            return {"error": "this render engine gives no emission picture for the glow: use eevee or cycles"}
        wide = scene.render.resolution_x * scene.render.resolution_percentage / 100.0
        soft = None
        for share, part in ((0.012, 0.6), (0.05, 0.8)):
            b = node("CompositorNodeBlur")
            if "Size" in b.inputs and b.inputs["Size"].type == "VECTOR":
                b.inputs["Size"].default_value = (wide * share, wide * share)
            else:
                b.filter_type = "FAST_GAUSS"
                b.size_x = b.size_y = max(1, int(wide * share))
            nt.links.new(shine, b.inputs["Image"])
            soft = _rj_mix(nt, node, "ADD", part * glow, soft, b.outputs[0])

        def calc(op, a, b, clamp=False):
            m = node("ShaderNodeMath" if five else "CompositorNodeMath")
            m.operation, m.use_clamp = op, clamp
            for sock, v in ((m.inputs[0], a), (m.inputs[1], b)):
                if isinstance(v, (int, float)):
                    sock.default_value = v
                else:
                    nt.links.new(v, sock)
            return m.outputs[0]

        def strongest(colour):
            parts = node("CompositorNodeSeparateColor")
            nt.links.new(colour, parts.inputs[0])
            return calc("MAXIMUM", calc("MAXIMUM", parts.outputs[0], parts.outputs[1]), parts.outputs[2])

        power = strongest(soft)
        amount = calc("MINIMUM", power, 1.0)
        light = node("CompositorNodeRGBToBW")
        nt.links.new(last, light.inputs[0])
        # over a bright background the eye needs far more of it than over a dark one
        amount = calc("ADD", amount, calc("MULTIPLY", calc("MINIMUM", light.outputs[0], 1.0),
                                          calc("SUBTRACT", calc("POWER", amount, 0.45), amount)))
        amount = calc("MULTIPLY", amount, calc("SUBTRACT", 1.0, strongest(shine), True))  # the shining part itself stays as it is
        tint = _rj_mix(nt, node, "MULTIPLY", 1.0, soft, calc("DIVIDE", amount, calc("MAXIMUM", power, 1e-6)))
        sa = node("CompositorNodeSetAlpha")
        if hasattr(sa, "mode"):
            sa.mode = "REPLACE_ALPHA"
        else:
            put(sa, "Type", "Replace Alpha")
        nt.links.new(tint, sa.inputs["Image"])
        nt.links.new(amount, sa.inputs["Alpha"])
        over = node("CompositorNodeAlphaOver")
        pics = [s for s in over.inputs if s.type == "RGBA"]  # background, foreground
        nt.links.new(last, pics[0])
        nt.links.new(sa.outputs[0], pics[1])
        last = over.outputs[0]
    if g.get("bloom"):
        n = node("CompositorNodeGlare")
        if not put(n, "Type", "Bloom") and hasattr(n, "glare_type"):
            n.glare_type = "FOG_GLOW"
        put(n, "Threshold", 0.9)
        put(n, "Strength", g["bloom"] * k)
        put(n, "Size", 0.6)
        nt.links.new(last, n.inputs["Image"])
        last = n.outputs["Image"] if "Image" in n.outputs else n.outputs[0]
    if g.get("gain") or g.get("gamma"):
        n = node("CompositorNodeColorBalance")
        mix = lambda c: tuple(1.0 + (v - 1.0) * k for v in c) + (1.0,)
        cols = [s for s in n.inputs if s.type == "RGBA"]
        for label in ("gain", "gamma"):
            if not g.get(label):
                continue
            sock = next((s for s in cols if s.name.lower() == label), None)
            if sock is not None:
                sock.default_value = mix(g[label])
            elif hasattr(n, label):
                setattr(n, label, mix(g[label])[:3])
        nt.links.new(last, next(s for s in n.inputs if s.name == "Image"))
        last = n.outputs[0]
    if g.get("sat", 1.0) != 1.0:
        n = node("CompositorNodeHueSat")
        put(n, "Saturation", 1.0 + (g["sat"] - 1.0) * min(1.0, k))
        nt.links.new(last, n.inputs["Image"])
        last = n.outputs[0]
    if g.get("con"):
        n = node("CompositorNodeBrightContrast")
        con = next((s for s in n.inputs if s.name == "Contrast"), None)
        if con is not None:
            # 5.x takes contrast as a share, 4.x as points
            con.default_value = g["con"] * k * (0.012 if five else 1.0)
        nt.links.new(last, n.inputs["Image"])
        last = n.outputs[0]
    if g.get("vig"):
        mask, blur = node("CompositorNodeEllipseMask"), node("CompositorNodeBlur")
        if "Size" in mask.inputs:
            mask.inputs["Size"].default_value = (0.92, 0.92)
        else:
            mask.width, mask.height = 0.92, 0.92
        if "Size" in blur.inputs and blur.inputs["Size"].type == "VECTOR":
            blur.inputs["Size"].default_value = (scene.render.resolution_x * 0.22, scene.render.resolution_x * 0.22)
            if "Extend Bounds" in blur.inputs:
                blur.inputs["Extend Bounds"].default_value = False
        else:
            blur.size_x = blur.size_y = int(scene.render.resolution_x * 0.22)
        nt.links.new(mask.outputs[0], blur.inputs["Image"])
        if hasattr(bpy.types, "CompositorNodeMixRGB"):  # up to Blender 4.x
            m = node("CompositorNodeMixRGB")
            m.blend_type = "MULTIPLY"
            fac, a, b, res = m.inputs[0], m.inputs[1], m.inputs[2], m.outputs[0]
        else:
            m = node("ShaderNodeMix")
            m.data_type, m.blend_type = "RGBA", "MULTIPLY"
            fac = next(s for s in m.inputs if s.name == "Factor" and s.enabled)
            a, b = [s for s in m.inputs if s.name in ("A", "B") and s.enabled][:2]
            res = next(s for s in m.outputs if s.enabled)
        fac.default_value = min(1.0, g["vig"] * k)
        nt.links.new(last, a)
        nt.links.new(blur.outputs[0], b)
        last = res
    out.location = (x, 0)
    nt.links.new(last, out.inputs[0])
    return {"grade": name, "strength": k, "glow": glow}


def _rj_mix(nt, node, kind: str, factor: float, a, b):
    """a and b mixed; the node has another name since Blender 5. a may be nothing (black)."""
    if hasattr(bpy.types, "CompositorNodeMixRGB"):
        m = node("CompositorNodeMixRGB")
        m.blend_type = kind
        fac, ia, ib, res = m.inputs[0], m.inputs[1], m.inputs[2], m.outputs[0]
    else:
        m = node("ShaderNodeMix")
        m.data_type, m.blend_type = "RGBA", kind
        m.clamp_factor = False
        fac = next(s for s in m.inputs if s.name == "Factor" and s.enabled)
        ia, ib = [s for s in m.inputs if s.name in ("A", "B") and s.enabled][:2]
        res = next(s for s in m.outputs if s.enabled)
    fac.default_value = factor
    if a is None:
        ia.default_value = (0.0, 0.0, 0.0, 0.0)
    else:
        nt.links.new(a, ia)
    nt.links.new(b, ib)
    return res


def _rj_setup(scene, s: Dict[str, Any]) -> Dict[str, Any]:
    """Write the settings that were given; everything else stays as the scene has it."""
    r = scene.render
    q = str(s.get("quality") or "").lower()
    if q and q not in _RJ_QUALITY:
        return {"error": f"quality must be one of {list(_RJ_QUALITY)}"}
    size = s.get("resolution")
    if isinstance(size, str):
        if size not in _RJ_ASPECTS:
            return {"error": f"resolution must be [width, height] or one of {list(_RJ_ASPECTS)}"}
        size = _RJ_ASPECTS[size]
    if size:
        r.resolution_x, r.resolution_y = int(size[0]) - int(size[0]) % 2, int(size[1]) - int(size[1]) % 2
    if q:
        r.resolution_percentage = int(_RJ_QUALITY[q][0] * 100)
    if s.get("fps"):
        r.fps, r.fps_base = int(round(float(s["fps"]))), 1.0
    eng = str(s.get("engine") or "auto").lower()
    have = _engine_ids()
    eevee = next((e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in have), None)
    npr = _needs_eevee()
    note = None
    if eng == "auto":
        if npr:
            r.engine = eevee
        elif q in ("draft", "preview") and eevee and not bpy.app.background:
            r.engine = eevee
        elif r.engine == "BLENDER_WORKBENCH":
            r.engine = eevee or r.engine
    else:
        want = {"eevee": eevee, "cycles": "CYCLES" if "CYCLES" in have else None, "workbench": "BLENDER_WORKBENCH"}.get(eng)
        if want is None:
            return {"error": f"engine '{eng}' is not in this Blender", "engines": have}
        if want == "CYCLES" and npr:
            note = "toon, cel and halftone materials render black in Cycles, so EEVEE stays on"
            want = eevee
        r.engine = want
    n = s.get("samples")
    ev, cy = getattr(scene, "eevee", None), getattr(scene, "cycles", None)
    if n or q:
        if cy is not None:
            cy.samples = int(n or _RJ_QUALITY[q][2])
        if ev is not None and hasattr(ev, "taa_render_samples"):
            ev.taa_render_samples = int(n or _RJ_QUALITY[q][1])
    if cy is not None and q:                                    # on a processor the best noise filter takes longer than the picture itself
        for attr, value in (("denoising_quality", {"draft": "FAST", "preview": "FAST", "master": "HIGH"}.get(q, "BALANCED")),
                            ("denoising_prefilter", "ACCURATE" if q == "master" else "FAST")):
            if hasattr(cy, attr):
                try:
                    setattr(cy, attr, value)
                except TypeError:
                    pass
    if cy is not None and s.get("denoise") is not None:
        cy.use_denoising = bool(s["denoise"])
    if s.get("motion_blur") is not None:
        r.use_motion_blur = bool(s["motion_blur"])
        if hasattr(r, "motion_blur_shutter"):
            r.motion_blur_shutter = 0.5
    if s.get("transparent") is not None:
        r.film_transparent = bool(s["transparent"])
    if s.get("view"):
        try:
            scene.view_settings.view_transform = s["view"]
        except TypeError:
            return {"error": f"view transform '{s['view']}' is not in this Blender (AgX, Standard, Filmic ...)"}
    if s.get("exposure") is not None:
        scene.view_settings.exposure = float(s["exposure"])
    grade = None
    if s.get("grade") or s.get("glow") is not None:  # one of the two alone keeps the other as it was
        power = s["grade_strength"] if s.get("grade_strength") is not None else 1.0 if s.get("grade") else scene.get("kit_grade_strength", 1.0)
        grade = _rj_grade(scene, s.get("grade") or scene.get("kit_grade_name", "none"), power,
                          s["glow"] if s.get("glow") is not None else scene.get("kit_glow", 0.0))
        if "error" in grade:
            return grade
    if s.get("frames") and len(s["frames"]) == 2:
        scene.frame_start, scene.frame_end = int(s["frames"][0]), int(s["frames"][1])
    pct = r.resolution_percentage / 100.0
    out = {"engine": r.engine, "size": [int(r.resolution_x * pct), int(r.resolution_y * pct)], "fps": round(r.fps / r.fps_base, 3),
           "samples": (cy.samples if r.engine == "CYCLES" and cy else getattr(ev, "taa_render_samples", None)),
           "view": scene.view_settings.view_transform, "exposure": round(scene.view_settings.exposure, 3),
           "motion_blur": r.use_motion_blur, "transparent": r.film_transparent,
           "frame_range": [scene.frame_start, scene.frame_end],
           "seconds": round((scene.frame_end - scene.frame_start + 1) / (r.fps / r.fps_base), 2)}
    if grade:
        out.update(grade)
    if note:
        out["note"] = note
    return out


# ---------------------------------------------------------------------------------------------- jobs
def _rj_root(asset_name: str) -> Path:
    d = Path(resolve_session_dir(asset_name)) / "renders"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _rj_clean(name: str) -> str:
    keep = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(name).strip())
    return keep.strip("_") or "render"


def _rj_launch(job_dir: Path, job: Dict[str, Any]) -> Dict[str, Any]:
    for f in ("cancel", "progress.json"):
        p = job_dir / f
        if p.exists():
            p.unlink()
    job_file = job_dir / "job.json"
    job_file.write_text(json.dumps(job, indent=2), encoding="utf-8")
    runner = job_dir / "render_job.py"
    runner.write_text(_RJ_RUNNER, encoding="utf-8")
    exe = bpy.app.binary_path
    if exe and "blender" in Path(exe).name.lower():
        # factory settings: the second Blender must not start this add-on's server on the same port
        cmd = [exe, "--factory-startup", "-b"]
        if job["kind"] != "edit":
            cmd.append(job["blend"])
        cmd += ["--python-exit-code", "1", "--python", str(runner), "--", str(job_file)]
    else:  # bpy as a Python module
        cmd = [sys.executable, "-I", str(runner), str(job_file)]
    log = open(job_dir / "render.log", "w", encoding="utf-8", errors="replace")
    kw: Dict[str, Any] = {"stdout": log, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL, "cwd": str(job_dir)}
    if sys.platform == "win32":
        kw["creationflags"] = 0x08000000 | 0x00004000  # no console window, below-normal priority
    else:
        kw["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kw)
    except OSError as exc:
        return {"error": f"could not start the render Blender: {exc}"}
    finally:
        log.close()
    _RJ_PROCS[str(job_dir)] = proc
    return {"pid": proc.pid}


def _rj_foreign(job_dir: Path) -> int:
    """Process id of a render that another Blender session started and that still works (it writes a sign of life every 4 s), or 0."""
    if _RJ_PROCS.get(str(job_dir)) is not None:
        return 0
    try:
        st = json.loads((job_dir / "progress.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    if st.get("state") in ("starting", "rendering", "encoding") and time.time() - st.get("beat", 0) < 15:
        return int(st.get("pid") or -1)
    return 0


def _rj_busy(job_dir: Path) -> bool:
    """True while a job really works. A Blender that has written "done" and is only closing gets a few seconds."""
    proc = _RJ_PROCS.get(str(job_dir))
    if proc is None:
        return _rj_foreign(job_dir) != 0      # Blender was closed and opened again, the render went on
    if proc.poll() is not None:
        return False
    try:
        state = json.loads((job_dir / "progress.json").read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError):
        state = None
    if state not in ("done", "failed", "cancelled"):
        return True
    end = time.time() + 6
    while proc.poll() is None and time.time() < end:
        time.sleep(0.1)
    if proc.poll() is None:
        proc.terminate()
        time.sleep(0.3)
    return False


def _rj_reap(job_dir: Path, st: Dict[str, Any]):
    """A Blender that has finished its job but does not go away would keep its memory: end it after a while."""
    proc = _RJ_PROCS.get(str(job_dir))
    if proc is not None and proc.poll() is None and st.get("state") in ("done", "failed", "cancelled") and time.time() - st.get("beat", time.time()) > 12:
        proc.terminate()


def _rj_status(job_dir: Path) -> Dict[str, Any]:
    name = job_dir.name
    if not (job_dir / "job.json").is_file():
        return {"error": f"no render job '{name}'"}
    job = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    st: Dict[str, Any] = {}
    for _ in range(5):
        try:
            st = json.loads((job_dir / "progress.json").read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            time.sleep(0.05)
    _rj_reap(job_dir, st)
    proc = _RJ_PROCS.get(str(job_dir))
    alive = proc is not None and proc.poll() is None
    state = st.get("state", "starting")
    if state in ("starting", "rendering", "encoding") and not alive:
        if proc is not None or time.time() - st.get("beat", 0) > 60:
            state = "failed" if proc is not None and proc.returncode else "stopped"
    out: Dict[str, Any] = {"job": name, "state": state, "folder": str(job_dir)}
    total, done = st.get("total", 0), st.get("done", 0)
    if job["kind"] != "edit":
        out.update({"done": done, "total": total, "percent": round(100.0 * done / total, 1) if total else 0.0,
                    "frames_dir": str(job_dir / "frames"), "engine": st.get("engine"), "last_picture": st.get("last")})
        if st.get("device"):
            out["device"] = st["device"]
        if st.get("note"):
            out["note"] = st["note"]
        if st.get("seconds_per_frame") and total:
            out["seconds_per_frame"] = st["seconds_per_frame"]
            if state == "rendering":
                out["seconds_left"] = int((total - done) * st["seconds_per_frame"])
        rows = [v for v in st.get("frames", {}).values() if v]
        if rows:
            out["brightness"] = {"lowest": min(v["mean"] for v in rows), "highest": max(v["mean"] for v in rows)}
        if state == "done":
            out["warnings"] = st.get("warnings", [])
            out["pass"] = done == total and not st.get("warnings")
    else:
        out.update({"plan": st.get("plan"), "seconds": st.get("seconds")})
        if state == "done":
            out["pass"] = True
    if st.get("sheet"):
        out["sheet"], out["sheet_info"] = st["sheet"], st.get("sheet_info")
    if st.get("video") and Path(st["video"]).is_file():
        out["video"] = st["video"]
        out["video_kb"] = round(Path(st["video"]).stat().st_size / 1024)
    if state in ("failed", "stopped"):
        out["error"] = st.get("error") or "the render Blender ended without a message"
        try:
            tail = (job_dir / "render.log").read_text(encoding="utf-8", errors="replace").strip().splitlines()
            out["log_tail"] = [x[:300] for x in tail if "Warning" not in x][-8:]
        except OSError:
            pass
        out["next"] = "fix the cause, then start the job again with the same name: finished frames are kept"
    elif state in ("starting", "rendering", "encoding"):
        out["next"] = f"render_output(action='status', name='{name}') again later"
    return out


def _rj_digest(scene) -> int:
    """A number that changes with models, motion, light and materials: a job that goes on later must never mix pictures
    of two states of the scene."""
    n = 0

    def add(*v):
        nonlocal n
        n = zlib.crc32(repr(v).encode(), n)

    def values(tree):
        for node in (tree.nodes if tree else ()):
            add(node.name, node.bl_idname, node.mute, getattr(getattr(node, "image", None), "name", ""))
            for i in node.inputs:
                v = getattr(i, "default_value", None)
                add(round(v, 5) if isinstance(v, float) else tuple(round(x, 5) for x in v) if hasattr(v, "__len__") and not isinstance(v, str) else v if isinstance(v, (int, str)) else 0, i.is_linked)
    used = set()
    for o in sorted(scene.objects, key=lambda o: o.name):
        if o.hide_render and not (o.animation_data and o.animation_data.action):
            continue
        used |= {s.material for s in o.material_slots if s.material}
        ad = o.animation_data
        still = not (ad and (ad.action or len(ad.drivers) or len(ad.nla_tracks)))
        add(o.name, o.type, o.parent.name if o.parent else "", [(m.type, m.show_render) for m in o.modifiers], [s.material.name if s.material else "" for s in o.material_slots],
            [round(x, 5) for row in o.matrix_basis for x in row] if still else ad.action.name if ad.action else "")
        if o.type == "MESH":
            for data, what, size in ((o.data.vertices, "co", 3 * len(o.data.vertices)), (o.data.loops, "vertex_index", len(o.data.loops))):
                row = array.array("f" if what == "co" else "i", [0]) * size
                data.foreach_get(what, row)
                n = zlib.crc32(row.tobytes(), n)
        elif o.type == "LIGHT":
            add(o.data.type, round(o.data.energy, 4), tuple(round(c, 4) for c in o.data.color))
        elif o.type == "CAMERA":
            add(o.data.type, round(o.data.lens, 4), round(o.data.ortho_scale, 4), round(o.data.shift_x, 4), round(o.data.shift_y, 4), o.data.dof.use_dof)
    for act in sorted((a for a in bpy.data.actions if a.users), key=lambda a: a.name):
        for fc in _iter_action_fcurves(act):
            row = array.array("f", [0]) * (2 * len(fc.keyframe_points))
            fc.keyframe_points.foreach_get("co", row)
            n = zlib.crc32(row.tobytes(), zlib.crc32(f"{act.name}{fc.data_path}{fc.array_index}".encode(), n))
    for m in sorted(used, key=lambda m: m.name):
        add(m.name)
        values(m.node_tree)
    if scene.world:
        values(scene.world.node_tree)
    return n


def _rj_held_drawings() -> bool:
    """True when something in the scene moves in held poses: drawn effects, stepped or held keys (anime, comic, voxel, pixel)."""
    if any(o.get("kit_fx_drawn") for o in bpy.context.scene.objects):
        return True
    for act in bpy.data.actions:
        for fc in _iter_action_fcurves(act):
            if any(m.type == "STEPPED" and m.frame_step >= 2 for m in fc.modifiers):
                return True
            keys = fc.keyframe_points
            if len(keys) > 3 and all(k.interpolation == "CONSTANT" for k in keys):
                return True
    return False


def kit_render_output(
    action: str = "start",
    name: Optional[str] = None,
    camera: Optional[str] = None,
    frame: Optional[int] = None,
    frames: Optional[List[int]] = None,
    step: int = 1,
    resolution: Any = None,
    fps: Optional[float] = None,
    quality: Optional[str] = None,
    engine: Optional[str] = None,
    samples: Optional[int] = None,
    denoise: Optional[bool] = None,
    motion_blur: Optional[bool] = None,
    transparent: Optional[bool] = None,
    view: Optional[str] = None,
    exposure: Optional[float] = None,
    grade: Optional[str] = None,
    grade_strength: Optional[float] = None,
    glow: Optional[float] = None,
    file_format: str = "png",
    video: Optional[bool] = None,
    passes: Optional[List[str]] = None,
    clips: Optional[List[Dict[str, Any]]] = None,
    fade_in_s: float = 0.0,
    fade_out_s: float = 0.0,
    subject: Any = None,
    directions: int = 8,
    elevation_deg: float = 30.0,
    cell_px: int = 128,
    columns: Optional[int] = None,
    resume: bool = True,
    wait_s: float = 0.0,
    asset_name: str = "Film",
    reuse: Optional[bool] = None,
) -> Dict[str, Any]:
    """Render stills, shots and films in the background, watch them, and cut them together.

    quality: draft, preview, final or master (size and samples in one word). resolution: [w, h] or 16:9, 9:16,
    1:1, 4:5, 2.39:1, 4:3, 4k. grade: clean, cinematic, teal_orange, warm, cold, noir, vintage, horror, dreamy,
    neon. glow 0-2 lets shining parts light up their surroundings in the picture. One frame gives a still, more give frames plus an MP4 (video=False for frames only). camera renders that
    shot alone. passes (EXR): z, mist, normal, vector, cryptomatte, emission, shadow, ao.
    edit takes clips in order: {"source": job name or folder or video, "transition": cut|cross|fade,
    "transition_frames", "title", "title_position"} or a title card {"title", "seconds", "background"}.
    sprites shows the subject alone from `directions` sides (rows S, SW, W ... , columns = frames), seen from
    elevation_deg above the horizon, each cell cell_px wide, all at one scale with the foot point on one pixel.
    directions=1 is a flipbook: the frames wrap into a grid with `columns` cells per row (default square)."""
    if bpy is None:
        return {"error": "render_output needs Blender"}
    action = str(action or "start").lower()
    scene = bpy.context.scene
    root = _rj_root(asset_name)
    if action == "list":
        return {"jobs": [_rj_status(d) for d in sorted(root.iterdir()) if (d / "job.json").is_file()], "folder": str(root)}
    if action in ("status", "cancel"):
        if not name:
            jobs = [d for d in root.iterdir() if (d / "job.json").is_file()]
            if not jobs:
                return {"error": "no render jobs yet"}
            job_dir = max(jobs, key=lambda d: (d / "job.json").stat().st_mtime)
        else:
            job_dir = root / _rj_clean(name)
        if action == "cancel" and (job_dir / "job.json").is_file():
            (job_dir / "cancel").write_text("1", encoding="utf-8")
            proc = _RJ_PROCS.get(str(job_dir))
            end = time.time() + 8
            while proc is not None and proc.poll() is None and time.time() < end:
                time.sleep(0.2)
            if proc is not None and proc.poll() is None:
                proc.terminate()
            if proc is None:                    # started by another Blender session: it reads the cancel file after its picture
                while _rj_foreign(job_dir) and time.time() < end:
                    time.sleep(0.5)
                pid = _rj_foreign(job_dir)
                if pid > 0:
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
                    st = json.loads((job_dir / "progress.json").read_text(encoding="utf-8"))
                    st["state"] = "cancelled"
                    (job_dir / "progress.json").write_text(json.dumps(st), encoding="utf-8")
            out = _rj_status(job_dir)
            out["state"] = "cancelled" if out.get("state") != "done" else "done"
            out.pop("error", None)
            return out
        end = time.time() + max(0.0, min(75.0, float(wait_s)))
        out = _rj_status(job_dir)
        while out.get("state") in ("starting", "rendering", "encoding") and time.time() < end:
            time.sleep(0.5)
            out = _rj_status(job_dir)
        return out
    settings = {"resolution": resolution, "fps": fps, "quality": quality, "engine": engine, "samples": samples, "denoise": denoise,
                "motion_blur": motion_blur, "transparent": transparent, "view": view, "exposure": exposure, "grade": grade,
                "grade_strength": grade_strength, "glow": glow}
    if action == "setup":
        out = _rj_setup(scene, {**settings, "frames": frames})
        if "error" not in out:
            out["next"] = "look(mode='shots', shading='rendered') to see it, then render_output(action='start')"
        return out
    if action not in ("start", "edit", "sprites"):
        return {"error": "action must be setup, start, status, cancel, edit, sprites or list"}

    if action == "edit":
        if not clips:
            return {"error": "edit needs clips: a list of rendered shots and title cards in order"}
        rows, size = [], None
        for c in clips:
            c = dict(c)
            if c.get("source"):
                src = Path(str(c["source"]))
                if not src.exists():
                    job = root / _rj_clean(str(c["source"]))
                    src = job / "frames"
                if not src.exists():
                    return {"error": f"clip '{c['source']}' is not a finished job, a folder or a video"}
                if src.is_dir() and not any(p.suffix.lower() in (".png", ".jpg", ".jpeg") for p in src.iterdir()):
                    return {"error": f"clip '{c['source']}' has no PNG or JPG frames"}
                if "hold" not in c and (src.parent / "job.json").is_file():   # a shot rendered with step=2 keeps its speed
                    try:
                        c["hold"] = max(1, int(json.loads((src.parent / "job.json").read_text(encoding="utf-8")).get("hold", 1)))
                    except (OSError, ValueError):
                        pass
                c["source"] = str(src)
                if size is None and src.is_dir():
                    first = next(p for p in sorted(src.iterdir()) if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
                    img = bpy.data.images.load(str(first), check_existing=False)
                    size = [int(img.size[0]), int(img.size[1])]
                    bpy.data.images.remove(img)
            elif c.get("title") is None:
                return {"error": "every clip needs a source or a title"}
            for k in ("title_color", "background"):
                if c.get(k):
                    c[k] = list(_fs_color(c[k]))
            rows.append(c)
        if isinstance(resolution, str):
            resolution = _RJ_ASPECTS.get(resolution)
        size = [int(v) for v in resolution] if resolution else size or [scene.render.resolution_x, scene.render.resolution_y]
        name = _rj_clean(name or "film")
        job_dir = root / name
        if _rj_busy(job_dir):
            return {"error": f"job '{name}' is still running: wait, cancel it, or use another name"}
        job_dir.mkdir(parents=True, exist_ok=True)
        rate = float(fps) if fps else scene.render.fps / scene.render.fps_base
        job = {"kind": "edit", "name": name, "clips": rows, "size": size, "fps": [int(round(rate)), 1.0], "video": str(job_dir / f"{name}.mp4"),
               "fade_in": int(fade_in_s * rate), "fade_out": int(fade_out_s * rate)}
        run = _rj_launch(job_dir, job)
        if "error" in run:
            return run
        return kit_render_output(action="status", name=name, wait_s=wait_s or 60.0, asset_name=asset_name)

    if action == "sprites":
        objs, missing = _fs_subjects([subject] if isinstance(subject, str) else subject)
        if missing or not objs:
            return {"error": f"subject not found: {missing or subject}"}
        n = int(directions)
        if not 1 <= n <= 32:
            return {"error": "directions must be 1 to 32 (1, 4, 8 and 16 are usual)"}
        arms = {m.object for o in objs for m in o.modifiers if m.type == "ARMATURE" and m.object}
        family = {o.name for o in objs} | {c.name for a in list(arms) + objs for c in a.children_recursive}  # hair, held things
        todo = list(range(int(frames[0]), int(frames[1]) + 1, max(1, int(step)))) if frames and len(frames) == 2 else [int(frame if frame is not None else scene.frame_current)]
        wide = len(todo) if n > 1 else min(len(todo), int(columns or math.ceil(math.sqrt(len(todo)))))
        if n * len(todo) > 2048 or max(n if n > 1 else math.ceil(len(todo) / wide), wide) * int(cell_px) > 16384:
            return {"error": f"{n} x {len(todo)} cells of {cell_px} px are too many for one sheet: use step, fewer directions or smaller cells"}
        name = _rj_clean(name or f"sprites_{objs[0].name}")
        job_dir = root / name
        if _rj_busy(job_dir):
            return {"error": f"job '{name}' is still running: wait, cancel it, or use another name"}
        (job_dir / "frames").mkdir(parents=True, exist_ok=True)
        for p in (job_dir / "frames").iterdir():
            if p.is_file():
                p.unlink()
        eng = _rj_setup(scene, {"engine": engine, "samples": samples, "quality": None, "view": view, "exposure": exposure})
        if "error" in eng:
            return eng
        blend = job_dir / "scene.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True)
        rate = float(fps) if fps else scene.render.fps / scene.render.fps_base
        job = {"kind": "sprites", "name": name, "blend": str(blend), "subject": sorted(family), "frames": todo, "directions": n, "cell": int(cell_px), "columns": int(columns) if columns else None,
               "glow": all(o.get("kit_sim") in ("fire", "embers") for o in objs),
               "elevation": max(0.0, min(90.0, float(elevation_deg))), "fps": [int(round(rate / max(1, int(step)))) or 1, 1.0]}
        run = _rj_launch(job_dir, job)
        if "error" in run:
            return run
        return kit_render_output(action="status", name=name, wait_s=wait_s or 60.0, asset_name=asset_name)

    # ---- start
    done = _rj_setup(scene, settings)
    if "error" in done:
        return done
    shots = _fs_shots(scene)
    if camera:
        cam = bpy.data.objects.get(camera)
        if cam is None or cam.type != "CAMERA":
            return {"error": f"camera '{camera}' not found", "cameras": [o.name for o in scene.objects if o.type == "CAMERA"]}
        row = next((s for s in shots if s["camera"] == camera), None)
        span = frames or (row["frames"] if row else [scene.frame_start, scene.frame_end])
    else:
        if scene.camera is None and not shots:
            return {"error": "no camera in the scene: make one with camera_shot"}
        span = frames or [scene.frame_start, scene.frame_end]
    todo = [int(frame)] if frame is not None else list(range(int(span[0]), int(span[1]) + 1, max(1, int(step))))
    if not todo:
        return {"error": "no frames to render: check frames and step"}
    fmt = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "exr": "OPEN_EXR_MULTILAYER" if passes else "OPEN_EXR"}.get(str(file_format).lower())
    if fmt is None:
        return {"error": "file_format must be png, jpg or exr"}
    name = _rj_clean(name or (camera or ("still" if len(todo) == 1 else "film")))
    job_dir = root / name
    if _rj_busy(job_dir):
        return {"error": f"job '{name}' is still running: wait, cancel it, or use another name"}
    (job_dir / "frames").mkdir(parents=True, exist_ok=True)
    pct = scene.render.resolution_percentage / 100.0
    stamp = {"size": done["size"], "engine": done["engine"], "samples": done["samples"], "format": fmt, "camera": camera, "grade": done.get("grade"),
             "view": done["view"], "exposure": done["exposure"], "transparent": done["transparent"], "scene": _rj_digest(scene)}
    old = {}
    try:
        old = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    state = {}
    try:
        state = json.loads((job_dir / "progress.json").read_text(encoding="utf-8")).get("state")
    except (OSError, ValueError, AttributeError):
        pass
    keep = bool(resume) and old.get("stamp") == stamp and state in ("cancelled", "rendering", "failed", "starting")
    if not keep:  # a new take: never mix it with the frames of an older one
        for p in (job_dir / "frames").iterdir():
            if p.is_file():
                p.unlink()
    vl = bpy.context.view_layer
    pass_props = {"z": "use_pass_z", "mist": "use_pass_mist", "normal": "use_pass_normal", "vector": "use_pass_vector", "emission": "use_pass_emit",
                  "shadow": "use_pass_shadow", "ao": "use_pass_ambient_occlusion", "cryptomatte": "use_pass_cryptomatte_object"}
    bad = [p for p in (passes or []) if p not in pass_props]
    if bad:
        return {"error": f"unknown passes {bad}", "passes": list(pass_props)}
    im = scene.render.image_settings
    before = {"fmt": im.file_format, "media": getattr(im, "media_type", None), "mode": im.color_mode, "path": scene.render.filepath}
    passes_before = {pass_props[p]: getattr(vl, pass_props[p]) for p in (passes or [])}
    packed = []
    for img in bpy.data.images:  # pictures that live only in memory would be blank in the copy
        if img.is_dirty and img.users and img.source in ("GENERATED", "FILE") and img.name not in ("Render Result", "Viewer Node"):
            try:
                img.pack()
                packed.append(img.name)
            except RuntimeError:
                pass
    blend = job_dir / "scene.blend"
    try:
        _rj_set_media(im, "MULTI_LAYER_IMAGE" if fmt == "OPEN_EXR_MULTILAYER" else "IMAGE")
        im.file_format = fmt
        if fmt != "JPEG":
            im.color_mode = "RGBA" if scene.render.film_transparent or fmt.startswith("OPEN_EXR") else "RGB"
        for p in passes or []:
            setattr(vl, pass_props[p], True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend), copy=True)
    finally:
        if before["media"] is not None:
            im.media_type = before["media"]
        im.file_format = before["fmt"]
        try:
            im.color_mode = before["mode"]
        except TypeError:
            pass
        for k, v in passes_before.items():
            setattr(vl, k, v)
    want_video = (len(todo) > 1 and fmt in ("PNG", "JPEG") and not scene.render.film_transparent) if video is None else bool(video) and len(todo) > 1
    blur = done.get("motion_blur")
    job = {"kind": "frames", "name": name, "blend": str(blend), "camera": camera, "frames": todo, "resume": keep, "stamp": stamp, "hold": max(1, int(step)),
           "reuse": len(todo) > 2 and not blur and (_rj_held_drawings() if reuse is None else bool(reuse)),
           "fps": [scene.render.fps, scene.render.fps_base], "video": str(job_dir / f"{name}.mp4") if want_video else None,
           "simulate": any(m.type in ("CLOTH", "SOFT_BODY", "FLUID", "DYNAMIC_PAINT", "PARTICLE_SYSTEM") for o in scene.objects for m in o.modifiers)}
    run = _rj_launch(job_dir, job)
    if "error" in run:
        return run
    out = kit_render_output(action="status", name=name, wait_s=wait_s, asset_name=asset_name)
    out["settings"] = {k: done[k] for k in ("engine", "size", "fps", "samples", "view") if k in done}
    out["seconds_of_film"] = round(len(todo) * max(1, int(step)) / (scene.render.fps / scene.render.fps_base), 2)
    if job["reuse"]:
        out["reuse"] = "frames that look like the one before are copied, not rendered again (reuse=False switches it off)"
    if keep:
        out["resumed"] = "frames that were finished before are kept"
    if done.get("note"):
        out["note"] = done["note"]
    if packed:
        out["packed_images"] = packed
    if pct < 1:
        out["size_note"] = f"rendered at {int(pct * 100)}% of the full size; quality='final' for the real one"
    return out
