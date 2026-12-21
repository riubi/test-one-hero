"""Маленькая обёртка над HTTP API ComfyUI.

Граф описываю один раз в питоне, а из него получаются:
- prompt в API-формате, его отправляю на /prompt
- workflow в UI-формате (ноды, связи, Note-заметки), его можно открыть в ComfyUI

Есть и обратный перевод UI -> API. Им я проверяю, что сохранённый json
собирается в тот же граф и даёт ту же картинку.
"""
import json
import os
import shutil
import time
import urllib.request
import uuid

SERVER = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_DIR = os.path.join(ROOT, "inputs")
OUTPUT_DIR = os.path.join(ROOT, "out")

WIDGET_TYPES = {"INT", "FLOAT", "STRING", "BOOLEAN", "COMBO"}

_object_info = None


def object_info():
    global _object_info
    if _object_info is None:
        with urllib.request.urlopen(SERVER + "/object_info") as r:
            _object_info = json.load(r)
    return _object_info


def _inputs_spec(class_type):
    """Список (имя, тип, опции, обязательный) в порядке, в котором их видит UI."""
    info = object_info()[class_type]
    order = info.get("input_order") or {k: list(v) for k, v in info["input"].items()}
    res = []
    for sec in ("required", "optional"):
        for name in order.get(sec, []):
            spec = info["input"][sec][name]
            t = spec[0]
            opts = spec[1] if len(spec) > 1 else {}
            res.append((name, t, opts, sec == "required"))
    return res


def _is_widget(t, opts):
    if opts.get("forceInput"):
        return False
    return isinstance(t, list) or t in WIDGET_TYPES


def _extra_widget_values(opts):
    """Скрытые значения, которые UI кладёт сразу после виджета."""
    extra = []
    if opts.get("control_after_generate"):
        extra.append("fixed")
    if opts.get("image_upload"):
        extra.append("image")
    return extra


SIZES = {
    "CheckpointLoaderSimple": (315, 98), "CLIPTextEncode": (400, 180),
    "EmptyLatentImage": (315, 106), "KSampler": (315, 262), "VAEDecode": (210, 46),
    "VAEEncode": (210, 46), "SaveImage": (420, 460), "LoadImage": (315, 314),
    "Note": (400, 260),
}


class Node:
    def __init__(self, graph, nid, class_type, inputs, title=None, pos=None):
        self.graph, self.id, self.type = graph, nid, class_type
        self.inputs, self.title, self.pos = inputs, title, pos

    def __getitem__(self, slot):
        return (self, slot)


class Graph:
    def __init__(self, name=""):
        self.name = name
        self.nodes = []
        self.notes = []  # (text, x, y, w, h)
        self._next = 1

    def add(self, class_type, title=None, pos=None, **inputs):
        n = Node(self, self._next, class_type, inputs, title, pos)
        self._next += 1
        self.nodes.append(n)
        return n

    def note(self, text, pos, size=(400, 260)):
        self.notes.append((text, pos, size))

    # ---------- API ----------
    def to_api(self):
        api = {}
        for n in self.nodes:
            ins = {}
            for k, v in n.inputs.items():
                if isinstance(v, Node):
                    v = (v, 0)
                if isinstance(v, tuple) and isinstance(v[0], Node):
                    ins[k] = [str(v[0].id), v[1]]
                else:
                    ins[k] = v
            api[str(n.id)] = {"class_type": n.type, "inputs": ins}
            if n.title:
                api[str(n.id)]["_meta"] = {"title": n.title}
        return api

    # ---------- UI ----------
    def _depths(self):
        depth = {}

        def d(n):
            if n.id in depth:
                return depth[n.id]
            parents = [v[0] if isinstance(v, tuple) else v for v in n.inputs.values()
                       if isinstance(v, Node) or (isinstance(v, tuple) and isinstance(v[0], Node))]
            depth[n.id] = 0 if not parents else 1 + max(d(p) for p in parents)
            return depth[n.id]

        for n in self.nodes:
            d(n)
        return depth

    def to_ui(self):
        info = object_info()
        depth = self._depths()
        col_y = {}
        links = []
        out_links = {}  # (node_id, slot) -> [link ids]
        in_links = {}   # (node_id, input name) -> link id
        lid = 0
        for n in self.nodes:
            for k, v in n.inputs.items():
                if isinstance(v, Node):
                    v = (v, 0)
                if isinstance(v, tuple) and isinstance(v[0], Node):
                    lid += 1
                    src, slot = v
                    t = info[src.type]["output"][slot]
                    in_names = [s[0] for s in _inputs_spec(n.type) if not _is_widget(s[1], s[2])]
                    links.append([lid, src.id, slot, n.id, in_names.index(k), t])
                    out_links.setdefault((src.id, slot), []).append(lid)
                    in_links[(n.id, k)] = lid

        order = sorted(self.nodes, key=lambda n: (depth[n.id], n.id))
        ui_nodes = []
        for i, n in enumerate(order):
            spec = _inputs_spec(n.type)
            inputs, widgets = [], []
            for name, t, opts, req in spec:
                if _is_widget(t, opts):
                    if name in n.inputs:
                        widgets.append(n.inputs[name])
                    elif "default" in opts:
                        widgets.append(opts["default"])
                    elif isinstance(t, list) and t:
                        widgets.append(t[0])
                    else:
                        continue
                    widgets.extend(_extra_widget_values(opts))
                else:
                    inputs.append({"name": name, "type": t, "link": in_links.get((n.id, name))})
            outs = []
            o_types = info[n.type]["output"]
            o_names = info[n.type].get("output_name") or o_types
            for s, (t, nm) in enumerate(zip(o_types, o_names)):
                outs.append({"name": nm, "type": t, "links": out_links.get((n.id, s), []),
                             "slot_index": s})
            w, h = SIZES.get(n.type, (315, 60 + 26 * (len(inputs) + len(widgets))))
            if n.pos is not None:
                pos = list(n.pos)
            else:
                c = depth[n.id]
                y = col_y.get(c, 0)
                pos = [c * 460, y]
                col_y[c] = y + h + 80
            node = {"id": n.id, "type": n.type, "pos": pos, "size": [w, h], "flags": {},
                    "order": i, "mode": 0, "inputs": inputs, "outputs": outs,
                    "properties": {"Node name for S&R": n.type}, "widgets_values": widgets}
            if n.title:
                node["title"] = n.title
            ui_nodes.append(node)

        nid = self._next
        for j, (text, pos, size) in enumerate(self.notes):
            ui_nodes.append({"id": nid, "type": "Note", "pos": list(pos), "size": list(size),
                             "flags": {}, "order": len(order) + j, "mode": 0, "inputs": [],
                             "outputs": [], "properties": {}, "widgets_values": [text],
                             "color": "#432", "bgcolor": "#653"})
            nid += 1
        return {"last_node_id": nid - 1, "last_link_id": lid, "nodes": ui_nodes,
                "links": links, "groups": [], "config": {},
                "extra": {"ds": {"scale": 0.75, "offset": [60, 360]}}, "version": 0.4}

    def save_ui(self, path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_ui(), f, ensure_ascii=False, indent=1)


def ui_to_api(ui):
    """Обратный перевод UI-json в prompt. Note и выключенные ноды пропускаются."""
    info = object_info()
    links = {l[0]: l for l in ui["links"]}
    api = {}
    for node in ui["nodes"]:
        if node["type"] not in info or node.get("mode", 0) in (2, 4):
            continue
        ins = {}
        vals = list(node.get("widgets_values", []))
        for name, t, opts, req in _inputs_spec(node["type"]):
            if _is_widget(t, opts):
                if not vals:
                    continue
                ins[name] = vals.pop(0)
                for _ in _extra_widget_values(opts):
                    vals.pop(0)
        for inp in node.get("inputs", []):
            if inp.get("link") is not None:
                l = links[inp["link"]]
                ins[inp["name"]] = [str(l[1]), l[2]]
        api[str(node["id"])] = {"class_type": node["type"], "inputs": ins}
    return api


def put_input(src_path, name=None):
    """Кладёт картинку в папку inputs/ ComfyUI и возвращает имя для LoadImage."""
    os.makedirs(INPUT_DIR, exist_ok=True)
    name = name or os.path.basename(src_path)
    dst = os.path.join(INPUT_DIR, name)
    if os.path.abspath(src_path) != os.path.abspath(dst):
        shutil.copyfile(src_path, dst)
    return name


def queue(api, workflow=None):
    body = {"prompt": api, "client_id": str(uuid.uuid4())}
    if workflow is not None:
        body["extra_data"] = {"extra_pnginfo": {"workflow": workflow}}
    req = urllib.request.Request(SERVER + "/prompt", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return json.load(r)["prompt_id"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()) from None


def wait(prompt_id, timeout=3600):
    t0 = time.time()
    while time.time() - t0 < timeout:
        with urllib.request.urlopen(f"{SERVER}/history/{prompt_id}") as r:
            h = json.load(r)
        if prompt_id in h:
            item = h[prompt_id]
            st = item.get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st.get("messages"), ensure_ascii=False)[:3000])
            files = []
            for out in item["outputs"].values():
                for im in out.get("images", []):
                    if im.get("type") == "output":
                        files.append(os.path.join(OUTPUT_DIR, im["subfolder"], im["filename"]))
            return files
        time.sleep(1)
    raise TimeoutError(prompt_id)


def run(graph, embed_workflow=True):
    """Запускает граф и возвращает пути сохранённых картинок и время в секундах."""
    t0 = time.time()
    ui = graph.to_ui() if embed_workflow else None
    pid = queue(graph.to_api(), ui)
    files = wait(pid)
    return files, time.time() - t0
