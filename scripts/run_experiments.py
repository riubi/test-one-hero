"""Прогоны для журнала. Запуск: python scripts/run_experiments.py <этап> [...]

Каждый этап отправляет графы в ComfyUI (127.0.0.1:8188), складывает сетки в experiments/
и дописывает параметры каждой картинки в experiments/log.jsonl.
"""
import json
import os
import sys

import comfy_api as api
import workflows as wf
from grid import make_grid, save_jpg

ROOT = api.ROOT
EXP = os.path.join(ROOT, "experiments")
LOG = os.path.join(EXP, "log.jsonl")

PIER = wf.scene_v1(f"medium shot of {wf.HERO_V1}, standing on an old wooden pier, "
                "a tall lighthouse behind her, overcast morning")
BASE = dict(steps=20, cfg=7.0, sampler="euler", scheduler="normal", neg=wf.NEG_V1)  # дефолт ComfyUI, cfg 7


def log(stage, name, params, files, sec):
    os.makedirs(EXP, exist_ok=True)
    rec = {"stage": stage, "name": name, "time_s": round(sec, 1),
           "file": os.path.relpath(files[0], ROOT) if files else None}
    rec.update({k: v for k, v in params.items() if k not in ("notes",)})
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def gen(stage, name, **params):
    params.setdefault("prefix", f"{stage}/{name}")
    g = wf.build(**params)
    files, sec = api.run(g)
    log(stage, name, params, files, sec)
    print(f"{stage}/{name}: {sec:.0f}s -> {files[0]}", flush=True)
    return files[0]


def outdir(stage):
    d = os.path.join(EXP, stage)
    os.makedirs(d, exist_ok=True)
    return d


# ---------------- этапы ----------------

WORLD = [
    ("pier", f"{wf.HERO_V1}, standing on an old wooden pier, a lighthouse behind her"),
    ("archipelago", "misty northern archipelago, small rocky islands, each with a tiny "
                    "lighthouse, view from above, morning fog"),
    ("village", "fishermen houses on stilts above a grey sea, lanterns on ropes, fog"),
    ("workshop", "cozy workshop inside a lighthouse, shelves full of old brass lanterns, "
                 "maps, a kettle, round window"),
    ("portrait", f"portrait of {wf.HERO_V1}, looking at the viewer"),
    ("causeway", f"{wf.HERO_V1}, walking along a long stone causeway between islands, fog"),
    ("storm", "a dark lighthouse on a cliff at night, stormy sea, huge waves, rain"),
    ("boat", f"{wf.HERO_V1}, rowing a small wooden boat on a calm grey sea"),
    ("lantern", "a small brass lantern with a blue flame on a wooden table, still life"),
    ("fullbody", f"full body of {wf.HERO_V1}, standing, plain light background"),
    ("ferry", "an old steam ferry between rocky islands at dusk, warm windows"),
    ("lens", "a huge glass lighthouse lens inside a lantern room, sunset light"),
]


def stage_world():
    files, labels = [], []
    for i, (name, desc) in enumerate(WORLD):
        f = gen("01_world", name, prompt=wf.scene_v1(desc), seed=100 + i, **BASE)
        files.append(f)
        labels.append(f"{name}, seed {100 + i}")
    make_grid(files, labels, 4, os.path.join(outdir("01_world"), "world_grid.jpg"),
              tile_w=320, title="Первые 12 картинок мира: euler, normal, 20 шагов, cfg 7")


def sweep(stage, key, values, label_fmt, title, cols=None, **fixed):
    files, labels = [], []
    for v in values:
        params = dict(prompt=PIER, seed=1001, **BASE)
        params.update(fixed)
        params[key] = v
        name = f"{key}_{v}"
        files.append(gen(stage, name, **params))
        labels.append(label_fmt.format(v))
    out = os.path.join(outdir(stage), f"{key}.jpg")
    make_grid(files, labels, cols or len(values), out, tile_w=300, title=title)
    return files


def stage_params():
    sweep("02_params", "seed", [11, 222, 3333, 44444], "seed {}",
          "Seed: euler, normal, 20 шагов, cfg 7")
    sweep("02_params", "steps", [4, 8, 14, 20, 35, 50], "steps {}",
          "Steps: seed 1001, euler, normal, cfg 7", cols=6)
    sweep("02_params", "cfg", [1.5, 4.0, 7.0, 11.0, 16.0, 24.0], "cfg {}",
          "CFG: seed 1001, euler, normal, 20 шагов", cols=6)
    sweep("02_params", "sampler",
          ["euler", "euler_ancestral", "heun", "dpmpp_2m", "dpmpp_2m_sde", "ddim"], "{}",
          "Sampler: seed 1001, normal, 20 шагов, cfg 7", cols=6)
    sweep("02_params", "scheduler", ["normal", "karras", "exponential", "sgm_uniform", "simple",
                                     "beta"], "{}",
          "Scheduler: seed 1001, dpmpp_2m, 20 шагов, cfg 7", cols=6, sampler="dpmpp_2m")


PIER2 = wf.scene(f"{wf.HERO}, standing on an old wooden pier, a lighthouse behind her")


def stage_final_check():
    """Финальные настройки против базы на промпте v2, три seed."""
    files, labels = [], []
    for s in [1001, 11, 222]:
        files.append(gen("02_params", f"base_{s}", prompt=PIER2, seed=s,
                         steps=20, cfg=7.0, sampler="euler", scheduler="normal"))
        labels.append(f"база, seed {s}")
    for s in [1001, 11, 222]:
        files.append(gen("02_params", f"final_{s}", prompt=PIER2, seed=s, **wf.FINAL))
        labels.append(f"финал, seed {s}")
    make_grid(files, labels, 3, os.path.join(outdir("02_params"), "final_vs_base.jpg"),
              tile_w=360, title="Промпт v2: база (euler/normal/20/cfg 7) и финал "
                                "(dpmpp_2m/karras/28/cfg 6.5)")


TOWER = wf.scene("inside an abandoned lighthouse tower, a huge spiral staircase going up into "
                 "darkness, a small woman in a yellow raincoat with a blue lantern standing at "
                 "the bottom, warm dusk light from narrow windows, dust in the air")


def stage_img2img():
    sk = api.put_input(os.path.join(ROOT, "assets", "sketch_tower.png"))
    files, labels = [os.path.join(ROOT, "assets", "sketch_tower.png")], ["набросок"]
    for dn in [0.3, 0.5, 0.65, 0.75, 0.85, 0.95]:
        files.append(gen("03_img2img", f"denoise_{dn}", prompt=TOWER, seed=7, init_image=sk,
                         denoise=dn))
        labels.append(f"denoise {dn}")
    files.append(gen("03_img2img", "txt2img", prompt=TOWER, seed=7))
    labels.append("без наброска (txt2img)")
    make_grid(files, labels, 4, os.path.join(outdir("03_img2img"), "denoise.jpg"), tile_w=320,
              title="img2img по наброску, seed 7, dpmpp_2m/karras/28/cfg 6.5")


ACTION = wf.scene(f"{wf.HERO}, leaping between wet black rocks on the shore, stormy night, "
                  "huge waves, rain, dramatic light from the lantern")


def stage_controlnet():
    pose = api.put_input(os.path.join(ROOT, "assets", "pose_leap.png"))
    files = [os.path.join(ROOT, "assets", "pose_leap.png")]
    labels = ["скелет (нарисован скриптом)"]
    for s in [21, 22]:
        files.append(gen("04_controlnet", f"nocn_{s}", prompt=ACTION, seed=s))
        labels.append(f"без ControlNet, seed {s}")
    for s in [21, 22]:
        for st, en in [(0.5, 1.0), (0.85, 0.8), (1.2, 1.0)]:
            files.append(gen("04_controlnet", f"cn_{st}_{en}_{s}", prompt=ACTION, seed=s,
                             pose=pose, cn_strength=st, cn_end=en))
            labels.append(f"strength {st}, end {en}, seed {s}")
    make_grid(files, labels, 3, os.path.join(outdir("04_controlnet"), "controlnet.jpg"),
              tile_w=320, title="ControlNet OpenPose: прыжок по камням")


REF = wf.scene(f"full body character design of {wf.HERO}, standing straight, front view, "
               "plain light grey background, simple, centered")


def stage_reference(seeds=(301, 302, 303, 304, 305, 306, 307, 308)):
    files, labels = [], []
    for s in seeds:
        files.append(gen("05_reference", f"ref_{s}", prompt=REF, seed=s, width=512, height=768))
        labels.append(f"seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("05_reference"), "candidates.jpg"),
              tile_w=256, title="Кандидаты в референс героя (512x768)")


HERO_VARIANTS = [
    ("A_base", wf.HERO_V1, wf.NEG_V1),
    ("B_scarf_weight", wf.HERO_V1.replace("red knitted scarf", "(red knitted scarf:1.3)"),
     wf.NEG_V1),
    ("C_neg_blue_scarf", wf.HERO_V1.replace("red knitted scarf", "(red knitted scarf:1.3)"),
     wf.NEG_V1 + ", blue scarf, yellow scarf"),
    ("D_reorder", "young woman with a short black bob haircut and straight bangs, "
                  "(red knitted scarf:1.3) around her neck, long mustard yellow raincoat with "
                  "brass buttons, holding a small brass lantern, (glowing blue fire inside the "
                  "lantern:1.2)", wf.NEG_V1 + ", blue scarf, yellow scarf"),
]


def stage_prompt_fix(seeds=(100, 1001)):
    files, labels = [], []
    for s in seeds:
        for name, hero, neg in HERO_VARIANTS:
            pr = wf.scene_v1(f"{hero}, standing on an old wooden pier, a lighthouse behind her")
            files.append(gen("02_prompt", f"{name}_{s}", prompt=pr, seed=s,
                             **{**BASE, "neg": neg}))
            labels.append(f"{name}, seed {s}")
    make_grid(files, labels, len(HERO_VARIANTS), os.path.join(outdir("02_prompt"),
              "scarf_fix.jpg"), tile_w=300,
              title="Шарф и огонь: веса в промпте и негатив (euler/normal/20/cfg 7)")


HERO_E = ("young woman with a short black bob haircut and straight bangs, wearing a long "
          "(mustard yellow raincoat:1.1) with brass buttons and a (red scarf:1.1), holding a "
          "small brass lantern with a blue flame")
NEG_E = wf.NEG_V1 + ", blue scarf, red coat, sweater"
STYLE_HEAD = "watercolor and ink storybook illustration"
STYLE_TAIL = "soft muted colors, loose brush strokes, visible paper texture"
HERO_VARIANTS2 = [
    ("E_soft_weights", f"{HERO_E}, standing on an old wooden pier, a lighthouse behind her, "
                       f"{wf.STYLE_V1}", NEG_E),
    ("F_style_first", f"{STYLE_HEAD}, {HERO_E}, standing on an old wooden pier, a lighthouse "
                      f"behind her, {STYLE_TAIL}", NEG_E),
    ("G_blue_flame", f"{STYLE_HEAD}, {HERO_E.replace('a blue flame', '(blue flame:1.15)')}, "
                     f"standing on an old wooden pier, a lighthouse behind her, {STYLE_TAIL}",
     NEG_E),
    ("H_medium_shot", f"{STYLE_HEAD}, medium shot of {HERO_E}, standing on an old wooden pier, "
                      f"a lighthouse behind her, overcast morning, {STYLE_TAIL}", NEG_E),
]


def stage_prompt_fix2(seeds=(100, 1001)):
    files, labels = [], []
    for s in seeds:
        for name, pr, neg in HERO_VARIANTS2:
            files.append(gen("02_prompt", f"{name}_{s}", prompt=pr, seed=s,
                             **{**BASE, "neg": neg}))
            labels.append(f"{name}, seed {s}")
    make_grid(files, labels, len(HERO_VARIANTS2), os.path.join(outdir("02_prompt"),
              "scarf_fix2.jpg"), tile_w=300,
              title="Второй раунд: веса 1.1, стиль в начале (euler/normal/20/cfg 7)")


# ---------------- IP-Adapter и сториборд ----------------

SCENES = {
    "home": wf.scene(f"medium shot of {wf.HERO}, sitting at a wooden workbench and polishing old "
                     "brass lanterns inside a cozy lighthouse workshop, shelves with lamps and "
                     "maps, morning sunlight through a round window"),
    "road": wf.scene("wide shot, a tiny young woman in a long mustard yellow raincoat and red "
                     "scarf rowing a small wooden boat between rocky islands, a dark unlit "
                     "lighthouse far away on a cliff, thick morning fog, pale light"),
    "tower": TOWER,
    "action": wf.scene(f"{wf.HERO}, leaping between wet black rocks on the shore, dark stormy "
                       "night, moonlight through clouds, huge waves, rain, the blue lantern "
                       "lights her face"),
    "final": wf.scene(f"close-up portrait of {wf.HERO}, dark night, her face lit from below "
                      "by the cold blue light of the lantern, calm tired smile, the lighthouse "
                      "shining again far behind her, deep blue shadows"),
}
# сравнение (запись 11) делалось с первой версией финальной сцены
FINAL_V1 = wf.scene(f"close-up portrait of {wf.HERO}, her face lit from below by the blue "
                    "lantern light, calm tired smile, night, a lighthouse shining in the "
                    "distance behind her")
COMPARE_SCENES = {"home": SCENES["home"], "road": SCENES["road"], "final": FINAL_V1}
REF_FILE = os.path.join(ROOT, "assets", "hero_ref.png")


def ref_name():
    return api.put_input(REF_FILE, "hero_ref.png")


def stage_ipa_weight():
    ref = ref_name()
    files, labels = [REF_FILE], ["референс"]
    files.append(gen("06_ipadapter", "w0_home", prompt=SCENES["home"], seed=41))
    labels.append("только промпт")
    for w in [0.3, 0.5, 0.7, 0.9]:
        files.append(gen("06_ipadapter", f"w{w}_home", prompt=SCENES["home"], seed=41, ref=ref,
                         ipa_weight=w))
        labels.append(f"IP-Adapter weight {w}")
    make_grid(files, labels, 3, os.path.join(outdir("06_ipadapter"), "weight.jpg"), tile_w=320,
              title="Вес IP-Adapter, сцена 'дом', seed 41")


def stage_compare(weight=None, seeds=(51, 52)):
    """Только промпт против IP-Adapter на трёх сценах, одинаковые seed."""
    ref = ref_name()
    w = float(weight or 0.5)
    files, labels = [], []
    for sc in ["home", "road", "final"]:
        for s in seeds:
            files.append(gen("07_compare", f"{sc}_prompt_{s}", prompt=COMPARE_SCENES[sc], seed=s))
            labels.append(f"{sc}: только промпт, seed {s}")
            files.append(gen("07_compare", f"{sc}_ipa_{s}", prompt=COMPARE_SCENES[sc], seed=s, ref=ref,
                             ipa_weight=w))
            labels.append(f"{sc}: IP-Adapter {w}, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("07_compare"), "prompt_vs_ipadapter.jpg"),
              tile_w=300, title="Только промпт и IP-Adapter, одинаковые seed")


def frame_params(sc, seed, **over):
    p = dict(prompt=SCENES[sc], seed=seed, ref=ref_name(), ipa_weight=0.7, ipa_start=0.3)
    if sc == "tower":
        p.update(init_image=api.put_input(os.path.join(ROOT, "assets", "sketch_tower.png")),
                 denoise=0.68)
    if sc == "action":
        p.update(pose=api.put_input(os.path.join(ROOT, "assets", "pose_leap.png")))
    p.update(over)
    return p


def stage_candidates(scenes=("home", "road", "tower", "action", "final"),
                     seeds=(61, 62, 63, 64)):
    for sc in scenes:
        files, labels = [], []
        for s in seeds:
            files.append(gen("08_candidates", f"{sc}_{s}", **frame_params(sc, s)))
            labels.append(f"seed {s}")
        make_grid(files, labels, len(seeds), os.path.join(outdir("08_candidates"), f"{sc}.jpg"),
                  tile_w=300, title=f"Кандидаты: {sc}")


# ---------------- inpainting и апскейл ----------------

def make_mask(name, shapes, size=(768, 512), blur=10):
    """shapes: [("ellipse"|"rect", x0, y0, x1, y1)], белое = переделать."""
    from PIL import Image, ImageDraw, ImageFilter
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    for kind, *box in shapes:
        (d.ellipse if kind == "ellipse" else d.rectangle)(box, fill=255)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    os.makedirs(os.path.join(ROOT, "assets", "masks"), exist_ok=True)
    path = os.path.join(ROOT, "assets", "masks", f"{name}.png")
    m.convert("RGB").save(path)
    return path


def inpaint(sc, src_png, mask_png, prompt, seed, denoise=0.75, tag="fix", ref=True, crop=None,
            neg=None):
    src = api.put_input(src_png, f"{sc}_{tag}_src.png")
    mask = api.put_input(mask_png, f"{sc}_{tag}_mask.png")
    p = dict(prompt=prompt, seed=seed, init_image=src, mask=mask, denoise=denoise)
    if crop:
        p["crop"] = list(crop)
    if neg:
        p["neg"] = neg
    if ref:
        p.update(ref=ref_name(), ipa_weight=0.7, ipa_start=0.3)
    return gen("09_inpaint", f"{sc}_{tag}_{seed}", **p)


def plain_upscale(src_png, name):
    g = api.Graph()
    img = g.add("LoadImage", image=api.put_input(src_png, f"{name}_plain_src.png"))
    um = g.add("UpscaleModelLoader", model_name=wf.UPSCALER)
    up = g.add("ImageUpscaleWithModel", upscale_model=um[0], image=img[0])
    sm = g.add("ImageScale", image=up[0], upscale_method="lanczos", width=1536, height=1024,
               crop="disabled")
    g.add("SaveImage", images=sm[0], filename_prefix=f"10_upscale/{name}_plain")
    files, sec = api.run(g)
    log("10_upscale", f"{name}_plain", {"src": os.path.relpath(src_png, ROOT)}, files, sec)
    return files[0]


def upscale(sc, src_png, seed, denoise=0.3, **over):
    # 1536x1024 идёт ~39 с/шаг против ~4.5 на 768x512. При denoise 0.3 меняется только фактура,
    # 12 шагов хватает (28 было бы 18 минут на кадр).
    over.setdefault("steps", 12)
    p = frame_params(sc, seed, **over)
    p.pop("init_image", None)
    p.pop("denoise", None)
    p["upscale_from"] = api.put_input(src_png, f"{sc}_up_src.png")
    p["upscale_denoise"] = denoise
    p["pose"] = None  # на апскейле поза уже есть в картинке
    return gen("10_upscale", f"{sc}_{denoise}", **p)


REF_BODY = ("full body character design of a young woman with a short black bob haircut and "
            "straight bangs, long mustard yellow raincoat with brass buttons, standing straight, "
            "front view, plain light grey background")


def stage_ref_fix(scarf_seeds=(401, 402, 403), flame_seeds=(411, 412, 413)):
    """Референс seed 305: дорисовать красный шарф, потом синий огонь в фонаре."""
    raw = os.path.join(ROOT, "assets", "hero_ref_raw.png")
    m_scarf = make_mask("ref_scarf", [("ellipse", 200, 150, 316, 236)], size=(512, 768), blur=6)
    m_flame = make_mask("ref_flame", [("ellipse", 344, 476, 406, 550)], size=(512, 768), blur=5)
    pr_scarf = wf.scene(f"{REF_BODY}, (red wool scarf wrapped around her neck:1.2)")
    pr_flame = wf.scene(f"{REF_BODY}, holding a small brass lantern with a (glowing blue "
                        "flame:1.2) inside, cold blue light")
    files, labels = [raw], ["seed 305, как есть"]
    for s in scarf_seeds:
        files.append(inpaint("ref", raw, m_scarf, pr_scarf, s, denoise=0.9, tag="scarf",
                             ref=False))
        labels.append(f"шарф, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("05_reference"), "fix_scarf.jpg"),
              tile_w=256, title="Inpainting референса: красный шарф (denoise 0.9)")
    return files


def stage_ref_flame(src=None, seeds=(411, 412, 413)):
    """Синий огонь в фонаре. Урок шарфа: в промпте только сам фонарь."""
    src = src or os.path.join(ROOT, "assets", "hero_ref_scarf.png")
    m_flame = os.path.join(ROOT, "assets", "masks", "ref_flame.png")
    pr = wf.scene("a small old brass lantern with a (glowing blue flame:1.3) inside, "
                  "cold blue light, blue glass")
    neg = wf.NEG + ", yellow flame, orange flame, warm light, candle"
    files, labels = [src], ["после шарфа (seed 408)"]
    for s in seeds:
        files.append(gen("09_inpaint", f"ref_flame_{s}", prompt=pr, neg=neg, seed=s,
                         init_image=api.put_input(src, "ref_flame_src.png"),
                         mask=api.put_input(m_flame, "ref_flame_mask.png"), denoise=0.9))
        labels.append(f"огонь, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("05_reference"), "fix_flame.jpg"),
              tile_w=256, title="Inpainting референса: синий огонь (denoise 0.9)")
    return files


def stage_ref_scarf2(seeds=(404, 405, 406)):
    """Второй заход: маска больше (шея + грудь), шарф с концами вниз, denoise 1.0."""
    raw = os.path.join(ROOT, "assets", "hero_ref_raw.png")
    m = make_mask("ref_scarf2", [("ellipse", 188, 140, 328, 250), ("rect", 236, 200, 292, 318)],
                  size=(512, 768), blur=6)
    pr = wf.scene(f"{REF_BODY}, (chunky red wool scarf wrapped around her neck:1.3), "
                  "long scarf ends hanging down the front of the raincoat")
    files, labels = [raw], ["seed 305, как есть"]
    for s in seeds:
        files.append(inpaint("ref", raw, m, pr, s, denoise=1.0, tag="scarf2", ref=False))
        labels.append(f"шарф v2, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("05_reference"), "fix_scarf2.jpg"),
              tile_w=256, title="Inpainting референса, второй заход: маска больше, denoise 1.0")


def stage_ref_scarf3(seeds=(407, 408, 409)):
    """Третий заход: в промпте только шарф, без жёлтого плаща, жёлтый и оранжевый в негатив."""
    raw = os.path.join(ROOT, "assets", "hero_ref_raw.png")
    m = os.path.join(ROOT, "assets", "masks", "ref_scarf2.png")
    pr = wf.scene("close view of a (crimson red knitted wool scarf:1.3) wrapped around the neck "
                  "of a young woman, scarf ends hanging down")
    neg = wf.NEG + ", yellow scarf, orange scarf, yellow, orange, brown"
    files, labels = [raw], ["seed 305, как есть"]
    for s in seeds:
        src = api.put_input(raw, "ref_scarf3_src.png")
        mask = api.put_input(m, "ref_scarf3_mask.png")
        files.append(gen("09_inpaint", f"ref_scarf3_{s}", prompt=pr, neg=neg, seed=s,
                         init_image=src, mask=mask, denoise=1.0))
        labels.append(f"шарф v3, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("05_reference"), "fix_scarf3.jpg"),
              tile_w=256, title="Третий заход: в промпте только шарф, жёлтый в негативе")


def stage_ref_style(seed=421):
    """Лёгкий img2img референса в акварель, чтобы IP-Adapter не тянул к цифровой картинке."""
    src = os.path.join(ROOT, "assets", "hero_ref_flame.png")
    pr = wf.scene(f"{REF_BODY}, red knitted scarf, holding a small brass lantern with a blue "
                  "flame, (watercolor painting:1.2), ink outlines")
    files, labels = [src], ["после inpainting (шарф 408, огонь 412)"]
    for dn in [0.35, 0.5]:
        files.append(gen("05_reference", f"style_{dn}", prompt=pr, seed=seed,
                         init_image=api.put_input(src, "ref_style_src.png"), denoise=dn,
                         width=512, height=768))
        labels.append(f"img2img denoise {dn}, seed {seed}")
    make_grid(files, labels, 3, os.path.join(outdir("05_reference"), "style.jpg"),
              tile_w=256, title="Референс в акварель (img2img)")


def stage_ipa_start(seed=51):
    """IP-Adapter не с первого шага: раскладку строит промпт, адаптер добавляет внешность."""
    ref = ref_name()
    files = [os.path.join(ROOT, "out", "07_compare", f"home_prompt_{seed}_00001_.png"),
             os.path.join(ROOT, "out", "07_compare", f"home_ipa_{seed}_00001_.png")]
    labels = ["только промпт", "IP-Adapter 0.5, с 0%"]
    for w, st in [(0.5, 0.25), (0.5, 0.4), (0.7, 0.3)]:
        files.append(gen("06_ipadapter", f"start_{w}_{st}_home", prompt=SCENES["home"],
                         seed=seed, ref=ref, ipa_weight=w, ipa_start=st))
        labels.append(f"IP-Adapter {w}, с {int(st * 100)}% шагов")
    make_grid(files, labels, 5, os.path.join(outdir("06_ipadapter"), "start_at.jpg"),
              tile_w=300, title=f"Когда включать IP-Adapter: start_at, сцена 'дом', seed {seed}")


def stage_candidates_rf():
    stage_candidates(scenes=("final",), seeds=(51, 52, 53))
    stage_candidates(scenes=("road",), seeds=(51, 52, 53))


FRAMES = {  # кадр сториборда -> исходник из 08_candidates / 06_ipadapter
    "1_home": os.path.join(ROOT, "out", "06_ipadapter", "start_0.7_0.3_home_00001_.png"),
    "3_tower": os.path.join(ROOT, "out", "08_candidates", "tower_72_00001_.png"),
    "4_action": os.path.join(ROOT, "out", "08_candidates", "action_25_00001_.png"),
    "2_road": os.path.join(ROOT, "out", "08_candidates", "road_52_00001_.png"),
}


def stage_fix_tower(seeds=(81, 82, 83)):
    """У фигурки вместо головы абажур. Inpainting с кропом: кусок 192x216 -> 680x768."""
    src = FRAMES["3_tower"]
    m = make_mask("tower_head", [("ellipse", 356, 340, 416, 406)], blur=4)
    pr = wf.scene("back view of a young woman, her head seen from behind, (short black bob "
                  "haircut:1.2), black hair, red scarf, long mustard yellow raincoat")
    neg = wf.NEG + ", lamp, lampshade, light bulb, glowing head, face"
    files, labels = [src], ["seed 72, как есть"]
    for s in seeds:
        files.append(inpaint("tower", src, m, pr, s, denoise=0.9, tag="head", ref=False,
                             crop=(290, 296, 192, 216), neg=neg))
        labels.append(f"голова, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("09_inpaint"), "tower_head.jpg"),
              tile_w=300, title="Башня: голова-абажур, inpainting с кропом (denoise 0.9)")


def stage_fix_tower2(seeds=(84, 85, 86)):
    """Второй заход: маска только на голову, в негатив голые плечи."""
    src = FRAMES["3_tower"]
    m = make_mask("tower_head2", [("ellipse", 362, 338, 410, 394)], blur=3)
    pr = wf.scene("back view of a young woman, her head seen from behind, (short black bob "
                  "haircut:1.2), black hair, collar of a yellow raincoat, red scarf")
    neg = wf.NEG + ", lamp, lampshade, light bulb, glowing head, face, bare shoulders, " \
                   "bare back, skin, white hair"
    files, labels = [src], ["seed 72, как есть"]
    for s in seeds:
        files.append(inpaint("tower", src, m, pr, s, denoise=0.85, tag="head2", ref=False,
                             crop=(290, 296, 192, 216), neg=neg))
        labels.append(f"голова v2, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("09_inpaint"), "tower_head2.jpg"),
              tile_w=300, title="Башня, второй заход: маска только на голову")


def stage_final_night(seeds=(51, 52, 53)):
    """Финал через img2img от тёмного цветового наброска: палитра ночи + IP-Adapter."""
    sk = api.put_input(os.path.join(ROOT, "assets", "sketch_night.png"))
    files, labels = [os.path.join(ROOT, "assets", "sketch_night.png")], ["набросок палитры"]
    for s in seeds:
        files.append(gen("08_candidates", f"final_night_{s}",
                         **frame_params("final", s, init_image=sk, denoise=0.8)))
        labels.append(f"denoise 0.8, seed {s}")
    make_grid(files, labels, 4, os.path.join(outdir("08_candidates"), "final_night.jpg"),
              tile_w=300, title="Финал: img2img от ночной палитры + IP-Adapter 0.7 с 30%")


NIGHT_NEG = wf.NEG + ", grey background, plain background, simple background, daylight"


def stage_final_night2(seed=51):
    """Ночь, заход 2. start_at считается по абсолютной sigma, а img2img стартует с меньшей
    sigma, поэтому при denoise 0.8 адаптер 0.3 выключен всего 5 шагов из 28. Сдвигаю start_at
    позже и убираю серый фон негативом."""
    sk = api.put_input(os.path.join(ROOT, "assets", "sketch_night.png"))
    files, labels = [], []
    for d, w, st in [(0.75, 0.7, 0.3), (0.75, 0.7, 0.5), (0.75, 0.5, 0.5), (0.65, 0.7, 0.4)]:
        files.append(gen("08_candidates", f"final_night2_d{d}_w{w}_s{st}",
                         **frame_params("final", seed, init_image=sk, denoise=d,
                                        ipa_weight=w, ipa_start=st, neg=NIGHT_NEG)))
        labels.append(f"denoise {d}, IPA {w} с {st}")
    make_grid(files, labels, 4, os.path.join(outdir("08_candidates"), "final_night2.jpg"),
              tile_w=300, title=f"Финал, заход 2: позже IPA + негатив серого фона, seed {seed}")


def stage_fix_final(seeds=(121, 122)):
    """Финал: дорисовать маяк за спиной и красный шарф (кроп)."""
    src = os.path.join(ROOT, "out", "08_candidates", "final_night2_d0.75_w0.7_s0.5_00001_.png")
    m1 = make_mask("final_light", [("ellipse", 575, 40, 745, 290)], blur=10)
    pr1 = wf.scene("night seascape, far away a small lighthouse on a rocky island shining a "
                   "bright beam of light, dark blue night sky, black sea")
    neg1 = wf.NEG + ", woman, person, face, hair"
    files, labels = [src], ["seed 51, как есть"]
    step1 = None
    for s in seeds:
        f = inpaint("final", src, m1, pr1, s, denoise=0.95, tag="light", ref=False, neg=neg1)
        files.append(f)
        labels.append(f"маяк, seed {s}")
        step1 = step1 or f
    m2 = make_mask("final_scarf", [("ellipse", 318, 266, 470, 345)], blur=6)
    pr2 = wf.scene("a (crimson red knitted wool scarf:1.3) wrapped around the neck, over a "
                   "yellow raincoat, dark night")
    neg2 = wf.NEG + ", brown scarf, orange scarf, yellow scarf, brown"
    for s in (s + 2 for s in seeds):
        files.append(inpaint("final", step1, m2, pr2, s, denoise=0.8, tag="scarf", ref=False,
                             crop=(280, 215, 232, 170), neg=neg2))
        labels.append(f"красный шарф, seed {s}")
    make_grid(files, labels, 5, os.path.join(outdir("09_inpaint"), "final_fix.jpg"),
              tile_w=300, title="Финал: маяк за спиной и шарф")


def stage_fix_final2(seeds=(131, 132)):
    """Финал, заход 2: маяк через кроп (кусок 212x280 перерисовывается целиком, и маяк
    возвращается маленьким), шарф - маска больше и с IP-Adapter."""
    src = os.path.join(ROOT, "out", "08_candidates", "final_night2_d0.75_w0.7_s0.5_00001_.png")
    m1 = make_mask("final_light2", [("ellipse", 575, 15, 755, 275)], blur=10)
    pr1 = wf.scene("a lighthouse on a rocky cliff by the sea at night, its lamp shining bright, "
                   "dark blue night sky")
    neg1 = wf.NEG + ", woman, person, face, hair, stars"
    files, labels = [src], ["seed 51, как есть"]
    step1 = None
    for s in seeds:
        f = inpaint("final", src, m1, pr1, s, denoise=1.0, tag="light2", ref=False, neg=neg1,
                    crop=(556, 0, 212, 280))
        files.append(f)
        labels.append(f"маяк через кроп, seed {s}")
        step1 = step1 or f
    m2 = make_mask("final_scarf2", [("ellipse", 300, 250, 500, 385)], blur=8)
    pr2 = wf.scene("a thick (crimson red wool scarf:1.3) wrapped around her neck, dark night")
    neg2 = wf.NEG + ", brown scarf, orange scarf, yellow scarf, knitted collar"
    for s in (s + 2 for s in seeds):
        files.append(inpaint("final", step1, m2, pr2, s, denoise=0.9, tag="scarf2", ref=True,
                             neg=neg2))
        labels.append(f"шарф + IP-Adapter, seed {s}")
    make_grid(files, labels, 5, os.path.join(outdir("09_inpaint"), "final_fix2.jpg"),
              tile_w=300, title="Финал, заход 2: маяк через кроп, шарф с референсом")


def stage_fix_road2(seed=115):
    """Дорога, добивка: значки-буквы на левом борту и на весле (апскейл их проявил)."""
    src = _o("09_inpaint", "road_face_113_00001_.png")
    m = make_mask("road_text2", [("rect", 186, 326, 210, 354), ("rect", 238, 382, 284, 408)],
                  blur=3)
    pr = wf.scene("dark brown wooden boat hull, plain red oar blade")
    neg = wf.NEG + ", text, letters, writing, signature, numbers"
    f = inpaint("road", src, m, pr, seed, denoise=0.75, tag="text2", ref=False, neg=neg)
    make_grid([src, f], ["лицо, seed 113", f"без значков, seed {seed}"], 2,
              os.path.join(outdir("09_inpaint"), "road_fix2.jpg"), tile_w=400,
              title="Дорога: значки на борту и весле")


def _seeds(seeds):
    return [int(x) for x in str(seeds).split(",")]


def stage_fix_action_arm(seeds="141,142,143"):
    """Шторм: у Ивы три руки. Убираю нижнюю правую (если смотреть на кадр), поднятая с фонарём
    и левая остаются. Кроп 176x150 -> 768 px."""
    src = _o("09_inpaint", "action_flame_91_00001_.png")
    m = make_mask("action_arm", [("ellipse", 438, 203, 532, 287)], blur=6)
    pr = wf.scene("side of a long mustard yellow raincoat, stormy grey night sky behind")
    neg = wf.NEG + ", hand, arm, fingers, sleeve, extra limbs"
    files, labels = [src], ["три руки, как было"]
    for sd in _seeds(seeds):
        files.append(inpaint("action", src, m, pr, sd, denoise=0.9, tag="arm", ref=False,
                             crop=(396, 160, 176, 150), neg=neg))
        labels.append(f"без лишней руки, seed {sd}")
    make_grid(files, labels, len(files), os.path.join(outdir("09_inpaint"), "action_arm.jpg"),
              tile_w=300, title="Шторм: лишняя рука")


ARM_NEG = wf.NEG + ", hand, arm, fingers, sleeve, extra limbs, cloud, smoke, splash, paint stain"


def prefill(src, mask_shapes, name):
    """Закрашивает область гладким фоном (cv2.inpaint, метод Telea), чтобы диффузии было
    от чего оттолкнуться. Возвращает путь к новой картинке."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw
    im = np.array(Image.open(src).convert("RGB"))
    m = Image.new("L", (im.shape[1], im.shape[0]), 0)
    d = ImageDraw.Draw(m)
    for kind, *box in mask_shapes:
        (d.ellipse if kind == "ellipse" else d.rectangle)(box, fill=255)
    out = cv2.inpaint(im, np.array(m), 7, cv2.INPAINT_TELEA)
    path = _o("09_inpaint", f"{name}.png")
    Image.fromarray(out).save(path)
    return path


def stage_fix_action_arm2():
    """Лишняя рука, заход 2. a) тот же кроп, но промпт про пустое небо и облака в негативе;
    b) сначала закрашиваю руку гладким фоном, потом inpainting на 0.55, только чтобы вернуть
    фактуру и край плаща."""
    src = _o("09_inpaint", "action_flame_91_00001_.png")
    shapes = [("ellipse", 438, 203, 532, 287)]
    m = make_mask("action_arm", shapes, blur=6)
    files, labels = [src], ["три руки, как было"]
    pr_a = wf.scene("empty dark grey sky, smooth even background, side of a yellow raincoat")
    for sd in (143, 144):
        files.append(inpaint("action", src, m, pr_a, sd, denoise=0.9, tag="arm2", ref=False,
                             crop=(396, 160, 176, 150), neg=ARM_NEG))
        labels.append(f"пустое небо, seed {sd}")
    pre = prefill(src, [("ellipse", 446, 210, 528, 282)], "action_arm_prefill")
    files.append(pre)
    labels.append("рука закрашена фоном")
    pr_b = wf.scene("dark grey night sky, side of a long mustard yellow raincoat")
    for sd in (145, 146):
        files.append(inpaint("action", pre, m, pr_b, sd, denoise=0.55, tag="arm3", ref=False,
                             crop=(396, 160, 176, 150), neg=ARM_NEG))
        labels.append(f"закраска + 0.55, seed {sd}")
    make_grid(files, labels, 3, os.path.join(outdir("09_inpaint"), "action_arm2.jpg"),
              tile_w=300, title="Шторм: лишняя рука, заход 2")


def stage_fix_action_hand(src, seeds="151,152", ref="0", tag="hand"):
    """Шторм: фонарь висит рядом с ладонью. Перерисовываю кисть так, чтобы она держала дужку.
    Кроп 128x128 -> 768 px."""
    src = _o("09_inpaint", src)
    m = make_mask("action_hand", [("ellipse", 482, 14, 542, 74)], blur=4)
    pr = wf.scene("a raised hand gripping the metal ring handle of a small brass lantern with a "
                  "blue flame, fingers closed around the handle")
    neg = wf.NEG + ", open palm, extra fingers, extra hand"
    files, labels = [src], ["фонарь рядом с ладонью"]
    for sd in _seeds(seeds):
        files.append(inpaint("action", src, m, pr, sd, denoise=0.85, tag=tag, ref=ref == "1",
                             crop=(440, 0, 128, 128), neg=neg))
        labels.append(f"кисть на дужке, seed {sd}" + (" + IP-Adapter" if ref == "1" else ""))
    make_grid(files, labels, len(files),
              os.path.join(outdir("09_inpaint"), f"action_{tag}{'_ref' if ref == '1' else ''}.jpg"),
              tile_w=300, title="Шторм: кисть и фонарь")


def stage_fix_action_ribbon(src, seeds="161,162"):
    """Шторм: вторая жёлтая лента за спиной, похожая на второй шарф. Закрашиваю небом."""
    src = _o("09_inpaint", src)
    m = make_mask("action_ribbon", [("ellipse", 135, 68, 205, 142), ("ellipse", 168, 70, 262, 112),
                                    ("ellipse", 238, 80, 322, 132), ("ellipse", 245, 110, 335, 165)],
                  blur=6)
    pr = wf.scene("dark grey stormy night sky, edge of the full moon, clouds")
    neg = wf.NEG + ", ribbon, scarf, cloth, fabric, yellow"
    files, labels = [src], ["с лентой"]
    for sd in _seeds(seeds):
        files.append(inpaint("action", src, m, pr, sd, denoise=0.95, tag="ribbon", ref=False,
                             neg=neg))
        labels.append(f"без ленты, seed {sd}")
    make_grid(files, labels, len(files), os.path.join(outdir("09_inpaint"), "action_ribbon.jpg"),
              tile_w=300, title="Шторм: вторая лента")


def stage_fix_action_ribbon2(src="action_hand2_155_00001_.png", seeds="163,164"):
    """Лента, заход 2: как с рукой. Закрашиваю ленту фоном, потом inpainting на 0.5,
    без луны в промпте (в первом заходе она размножилась)."""
    src = _o("09_inpaint", src)
    shapes = [("ellipse", 135, 68, 205, 142), ("ellipse", 168, 70, 262, 112),
              ("ellipse", 238, 80, 322, 132), ("ellipse", 245, 110, 335, 165)]
    m = make_mask("action_ribbon", shapes, blur=6)
    pre = prefill(src, shapes, "action_ribbon_prefill")
    pr = wf.scene("dark grey stormy night sky, smooth even background")
    neg = wf.NEG + ", ribbon, scarf, cloth, fabric, yellow, moon, cloud, smoke"
    files, labels = [src, pre], ["с лентой", "лента закрашена фоном"]
    for sd in _seeds(seeds):
        files.append(inpaint("action", pre, m, pr, sd, denoise=0.5, tag="ribbon2", ref=False,
                             neg=neg))
        labels.append(f"закраска + 0.5, seed {sd}")
    make_grid(files, labels, len(files), os.path.join(outdir("09_inpaint"), "action_ribbon2.jpg"),
              tile_w=300, title="Шторм: вторая лента, заход 2")


def stage_fix_action_specks(src="action_ribbon2_163_00001_.png", seed=165):
    """После ленты в небе остались тёмные точки. Тот же приём: закраска фоном и 0.5."""
    src = _o("09_inpaint", src)
    shapes = [("ellipse", 205, 70, 232, 97), ("ellipse", 230, 104, 246, 120)]
    m = make_mask("action_specks", shapes, blur=3)
    pre = prefill(src, shapes, "action_specks_prefill")
    f = inpaint("action", pre, m, wf.scene("dark grey stormy night sky, smooth even background"),
                int(seed), denoise=0.5, tag="specks", ref=False,
                neg=wf.NEG + ", dots, spots, moon, cloud")
    make_grid([src, f], ["точки в небе", f"без точек, seed {seed}"], 2,
              os.path.join(outdir("09_inpaint"), "action_specks.jpg"), tile_w=400,
              title="Шторм: точки после ленты")


def stage_story_one(frame, denoise=0.3):
    """Переделать один кадр сториборда и общий лист."""
    sc, seed, src, over = STORY[frame]
    f = upscale(sc, src, seed, denoise=float(denoise), **over)
    save_jpg(f, os.path.join(ROOT, "storyboard", f"{frame}.jpg"), quality=88)
    make_grid([os.path.join(ROOT, "storyboard", f"{k}.jpg") for k in STORY],
              [CAPTIONS[k] for k in STORY], 3, os.path.join(ROOT, "storyboard", "storyboard.jpg"),
              tile_w=480, title="Туманный архипелаг: последний огонь", quality=85)


def stage_fix_action(seeds=(91, 92)):
    """Шторм: убрать чайник на воде, огонь в фонаре сделать синим (кроп)."""
    src = FRAMES["4_action"]
    m1 = make_mask("action_kettle", [("ellipse", 118, 400, 232, 512)], blur=8)
    pr1 = wf.scene("stormy sea, dark green waves with white foam, splashes")
    neg1 = wf.NEG + ", kettle, teapot, lantern, object"
    files, labels = [src], ["seed 25, как есть"]
    step1 = None
    for s in seeds:
        f = inpaint("action", src, m1, pr1, s, denoise=0.95, tag="kettle", ref=False, neg=neg1)
        files.append(f)
        labels.append(f"без чайника, seed {s}")
        step1 = step1 or f
    m2 = make_mask("action_flame", [("ellipse", 500, 38, 552, 104)], blur=4)
    pr2 = wf.scene("a small old brass lantern with a (glowing blue flame:1.3) inside, cold "
                   "blue light, blue glass, stormy night sky")
    neg2 = wf.NEG + ", yellow flame, orange flame, warm light, candle"
    for s in seeds:
        files.append(inpaint("action", step1, m2, pr2, s, denoise=0.85, tag="flame", ref=False,
                             crop=(430, 0, 192, 160), neg=neg2))
        labels.append(f"синий огонь, seed {s}")
    make_grid(files, labels, 5, os.path.join(outdir("09_inpaint"), "action_fix.jpg"),
              tile_w=300, title="Шторм: чайник и огонь")


def stage_fix_home(seeds=(101, 102)):
    """Дом: шарф из коричневого в красный (кроп), убрать бирюзовый шар над фонариком."""
    src = FRAMES["1_home"]
    m1 = make_mask("home_scarf", [("ellipse", 462, 218, 590, 322)], blur=6)
    pr1 = wf.scene("a (crimson red knitted wool scarf:1.3) wrapped around the neck, over a "
                   "yellow raincoat")
    neg1 = wf.NEG + ", brown scarf, orange scarf, yellow scarf, brown"
    files, labels = [src], ["seed 51, как есть"]
    step1 = None
    for s in seeds:
        f = inpaint("home", src, m1, pr1, s, denoise=0.8, tag="scarf", ref=False,
                    crop=(420, 170, 240, 200), neg=neg1)
        files.append(f)
        labels.append(f"красный шарф, seed {s}")
        step1 = step1 or f
    m2 = make_mask("home_ball", [("ellipse", 218, 318, 278, 382)], blur=6)
    pr2 = wf.scene("bright window, soft morning light, plain wall, wooden window sill")
    neg2 = wf.NEG + ", ball, sphere, lamp, lantern, object"
    for s in seeds:
        files.append(inpaint("home", step1, m2, pr2, s, denoise=0.95, tag="ball", ref=False,
                             neg=neg2))
        labels.append(f"без шара, seed {s}")
    make_grid(files, labels, 5, os.path.join(outdir("09_inpaint"), "home_fix.jpg"),
              tile_w=300, title="Дом: шарф и лишний шар")


def stage_fix_road():
    """Дорога: буквы на борту, лицо (кроп + IP-Adapter), дальний маяк погасить."""
    src = FRAMES["2_road"]
    files, labels = [src], ["seed 52, как есть"]
    m1 = make_mask("road_text", [("rect", 522, 314, 592, 350)], blur=5)
    pr1 = wf.scene("side of an old brown wooden rowing boat, plain wooden planks")
    f1 = inpaint("road", src, m1, pr1, 111, denoise=0.9, tag="text", ref=False,
                 neg=wf.NEG + ", letters, text, writing, name")
    files.append(f1)
    labels.append("без букв, seed 111")
    m2 = make_mask("road_light", [("ellipse", 612, 86, 662, 138)], blur=4)
    pr2 = wf.scene("a dark unlit lighthouse tower top, no light, grey stone, dead lamp")
    f2 = inpaint("road", f1, m2, pr2, 112, denoise=0.85, tag="light", ref=False,
                 crop=(540, 40, 192, 160), neg=wf.NEG + ", light, glow, lit lamp, yellow")
    files.append(f2)
    labels.append("дальний маяк погас, seed 112")
    m3 = make_mask("road_face", [("ellipse", 322, 226, 368, 278)], blur=4)
    pr3 = wf.scene(f"face of {wf.HERO}, calm face, eyes open, looking ahead")
    for s in (113, 114):
        files.append(inpaint("road", f2, m3, pr3, s, denoise=0.6, tag="face", ref=True,
                             crop=(250, 190, 192, 160)))
        labels.append(f"лицо, seed {s}")
    make_grid(files, labels, 5, os.path.join(outdir("09_inpaint"), "road_fix.jpg"),
              tile_w=300, title="Дорога: буквы, маяк, лицо")


# ---------------- апскейл и сториборд ----------------

# путь к файлу в out/
def _o(*parts):
    return os.path.join(ROOT, "out", *parts)


# кадр -> (сцена, seed исходной генерации, исправленный png, особые параметры сцены),
# заполнено по итогам 08/09
STORY = {
    "1_home": ("home", 51, _o("09_inpaint", "home_ball_102_00001_.png"), {}),
    "2_road": ("road", 52, _o("09_inpaint", "road_text2_115_00001_.png"), {}),
    "3_tower": ("tower", 72, _o("09_inpaint", "tower_head2_85_00001_.png"), {}),
    "4_action": ("action", 25, _o("09_inpaint", "action_specks_165_00001_.png"), {}),
    "5_final": ("final", 51, _o("09_inpaint", "final_scarf2_133_00001_.png"),
                {"neg": NIGHT_NEG, "ipa_start": 0.5}),
}
CAPTIONS = {
    "1_home": "1. Дом. Утро, средний план",
    "2_road": "2. Дорога. Туман, общий план",
    "3_tower": "3. Заброшенный маяк. Сумерки",
    "4_action": "4. Шторм. Ночь, прыжок",
    "5_final": "5. Финал. Ночь, крупный план",
}


def crop_zoom(path, box, out_w=380):
    from PIL import Image
    im = Image.open(path).convert("RGB")
    sx = im.width / 768
    c = im.crop(tuple(int(v * sx) for v in box))
    return c.resize((out_w, round(out_w * c.height / c.width)), Image.LANCZOS)


def stage_upscale_test(frame="1_home", box=(400, 60, 640, 300)):
    """Апскейл одного кадра: просто ESRGAN и ESRGAN + img2img с разным denoise."""
    sc, seed, src, over = STORY[frame]
    outs = [("исходник 768x512, увеличен", src), ("4x-UltraSharp -> 1536x1024",
                                                    plain_upscale(src, frame))]
    for dn in (0.2, 0.3, 0.45):
        outs.append((f"+ img2img denoise {dn}", upscale(sc, src, seed, denoise=dn, **over)))
    tmp = []
    for i, (lab, f) in enumerate(outs):
        path = os.path.join(api.OUTPUT_DIR, f"zoom_{frame}_{i}.png")
        crop_zoom(f, box).save(path)
        tmp.append(path)
    make_grid(tmp, [o[0] for o in outs], 5, os.path.join(outdir("10_upscale"),
              f"{frame}_zoom.jpg"), tile_w=300,
              title=f"Апскейл, кусок кадра '{frame}' (seed {seed})")


def stage_storyboard(denoise=0.3):
    os.makedirs(os.path.join(ROOT, "storyboard"), exist_ok=True)
    finals = []
    for frame, (sc, seed, src, over) in STORY.items():
        f = upscale(sc, src, seed, denoise=denoise, **over)
        out = os.path.join(ROOT, "storyboard", f"{frame}.jpg")
        save_jpg(f, out, quality=88)
        finals.append(out)
    make_grid(finals, [CAPTIONS[k] for k in STORY], 3,
              os.path.join(ROOT, "storyboard", "storyboard.jpg"), tile_w=480,
              title="Туманный архипелаг: последний огонь", quality=85)


if __name__ == "__main__":
    st, args = sys.argv[1], sys.argv[2:]
    if st == "many":
        for x in args:
            globals()[f"stage_{x}"]()
    else:
        globals()[f"stage_{st}"](*args)
