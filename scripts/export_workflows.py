"""Сохраняет workflow в UI-формате (workflows/*.json) и проверяет их.

Графы пересобираются из experiments/log.jsonl по имени прогона, то есть ровно с теми
параметрами, с которыми делалась картинка. Проверка:
1) json -> обратно в API (comfy_api.ui_to_api) должен совпасть с исходным графом
2) --run: один workflow прогоняется заново из json, картинка сравнивается с исходной
Входные картинки (референс, скелет, наброски, маски, исходные кадры) копируются в
workflows/inputs/, их надо положить в папку input ComfyUI.
"""
import inspect
import json
import os
import shutil
import sys

import numpy as np
from PIL import Image

import comfy_api as api
import workflows as wf

ROOT = api.ROOT
LOG = os.path.join(ROOT, "experiments", "log.jsonl")
OUT = os.path.join(ROOT, "workflows")

# имя файла -> (этап, имя прогона в логе)
EXPORTS = {
    "v1_txt2img.json": ("02_params", "final_1001"),
    "v2_img2img.json": ("03_img2img", "denoise_0.65"),
    "v3_controlnet_pose.json": ("04_controlnet", "cn_0.85_0.8_21"),
    "v4_ipadapter.json": ("06_ipadapter", "start_0.7_0.3_home"),
    "v5_frame_ipadapter_controlnet.json": ("08_candidates", "action_25"),
    "v6_inpaint_crop.json": ("09_inpaint", "tower_head2_85"),
    "v7_upscale.json": ("10_upscale", "home_0.3"),
    "v8_inpaint_crop_ipadapter.json": ("09_inpaint", "action_hand2_155"),
}
IN_DIR = os.path.join(OUT, "inputs")  # картинки, на которые ссылаются LoadImage
BUILD_ARGS = set(inspect.signature(wf.build).parameters)


def records():
    res = {}
    with open(LOG, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            res[(r["stage"], r["name"])] = r  # последний прогон с таким именем
    return res


def graph_for(rec, name):
    kw = {k: v for k, v in rec.items() if k in BUILD_ARGS}
    kw["name"] = name
    return wf.build(**kw)


def strip_meta(a):
    return {k: {"class_type": v["class_type"], "inputs": v["inputs"]} for k, v in a.items()}


def main(run_check=False):
    os.makedirs(OUT, exist_ok=True)
    recs = records()
    for fname, key in EXPORTS.items():
        rec = recs[key]
        g = graph_for(rec, fname)
        path = os.path.join(OUT, fname)
        g.save_ui(path)
        with open(path, encoding="utf-8") as f:
            ui = json.load(f)
        same = api.ui_to_api(ui) == strip_meta(g.to_api())
        n_notes = sum(1 for n in ui["nodes"] if n["type"] == "Note")
        print(f"{fname}: {len(ui['nodes'])} нод ({n_notes} Note), {len(ui['links'])} связей, "
              f"seed {rec['seed']}, json -> API совпадает: {same}")
        if not same:
            sys.exit(1)
        os.makedirs(IN_DIR, exist_ok=True)
        for n in ui["nodes"]:
            if n["type"] == "LoadImage":
                img = n["widgets_values"][0]
                shutil.copyfile(os.path.join(api.INPUT_DIR, img), os.path.join(IN_DIR, img))
    if run_check:
        fname, key = "v1_txt2img.json", EXPORTS["v1_txt2img.json"]
        with open(os.path.join(OUT, fname), encoding="utf-8") as f:
            ui = json.load(f)
        prompt = api.ui_to_api(ui)
        for node in prompt.values():
            if node["class_type"] == "SaveImage":
                node["inputs"]["filename_prefix"] = "check/v1_from_json"
        # сбросить кэш ComfyUI, иначе KSampler не пересчитается
        import urllib.request
        req = urllib.request.Request(api.SERVER + "/free", method="POST",
                                     data=json.dumps({"free_memory": True}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req).read()
        files = api.wait(api.queue(prompt, ui))
        a = np.asarray(Image.open(files[0]).convert("RGB"), dtype=np.int16)
        b = np.asarray(Image.open(os.path.join(ROOT, recs[key]["file"])).convert("RGB"),
                       dtype=np.int16)
        diff = np.abs(a - b)
        print(f"перезапуск {fname} из json: max |diff| = {diff.max()}, "
              f"mean = {diff.mean():.3f}")


if __name__ == "__main__":
    main(run_check="--run" in sys.argv)
