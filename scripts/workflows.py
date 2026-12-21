"""Все графы проекта собираются одной функцией build().

Флаги включают куски: img2img, ControlNet (поза), IP-Adapter (референс героя),
inpainting по маске и апскейл. Из этой же функции получаются json-файлы в workflows/.
"""
from comfy_api import Graph

CKPT = "DreamShaper_8_pruned.safetensors"
CONTROLNET = "control_v11p_sd15_openpose_fp16.safetensors"
CLIP_VISION = "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"
IPADAPTER = "ip-adapter-plus_sd15.safetensors"
UPSCALER = "4x-UltraSharp.safetensors"

# v1 - первый вариант описания (этапы 01_world, 02_params, 02_prompt)
HERO_V1 = ("young woman with a short black bob haircut and straight bangs, "
           "wearing a long mustard yellow raincoat with brass buttons, red knitted scarf, "
           "holding a small brass lantern with a blue flame")
STYLE_V1 = ("watercolor and ink storybook illustration, soft muted colors, "
            "loose brush strokes, visible paper texture")
NEG_V1 = ("photo, photorealistic, 3d render, cgi, blurry, lowres, jpeg artifacts, deformed, "
          "bad anatomy, bad hands, extra fingers, extra limbs, text, watermark, signature, "
          "frame, border, nsfw")

# v2 - после экспериментов с весами (JOURNAL.md, запись 6): мягкие веса 1.1,
# стиль в начале промпта, в негативе то, куда утекали цвета
HERO = ("young woman with a short black bob haircut and straight bangs, wearing a long "
        "(mustard yellow raincoat:1.1) with brass buttons and a (red scarf:1.1), holding a "
        "small brass lantern with a blue flame")
STYLE_HEAD = "watercolor and ink storybook illustration"
STYLE_TAIL = "soft muted colors, loose brush strokes, visible paper texture"
STYLE = f"{STYLE_HEAD}, {STYLE_TAIL}"
NEG = NEG_V1 + ", blue scarf, red coat, sweater"

# финальные настройки (выбор объяснён в JOURNAL.md)
FINAL = dict(steps=28, cfg=6.5, sampler="dpmpp_2m", scheduler="karras")

NOTES = {
    "ckpt": (
        "Load Checkpoint\n"
        "Грузит DreamShaper 8 (дообученный SD 1.5). Внутри три модели латентной диффузии:\n"
        "- UNet - сеть eps_theta(x_t, t, c), предсказывает шум в латенте\n"
        "- CLIP ViT-L/14 (текстовая часть) превращает промпт в условие c\n"
        "- VAE переводит картинку 512x768 в латент 64x96x4 и обратно (в 8 раз по стороне)\n"
        "Сама диффузия идёт в латенте, поэтому SD 1.5 влезает в 16 ГБ."),
    "clip": (
        "CLIP Text Encode (+ и -)\n"
        "Промпт режется на 77 токенов, текстовый энкодер CLIP выдаёт матрицу 77x768. "
        "Она попадает в UNet через cross-attention на каждом шаге.\n"
        "Позитивный и негативный промпты нужны для classifier-free guidance: "
        "негативный стоит на месте 'пустого' условия."),
    "latent": (
        "Empty Latent Image\n"
        "Пустой латент размера W/8 x H/8 x 4 (768x512 -> 96x64). "
        "Шум x_T ~ N(0, I) в него кладёт KSampler по seed, то есть seed - стартовая точка "
        "обратного процесса. Размер латента и есть размер кадра."),
    "ksampler": (
        "KSampler - обратный процесс диффузии\n"
        "Идёт от шума к картинке за steps шагов. На каждом шаге UNet считается дважды, "
        "с промптом и с негативом, и CFG их смешивает: eps = eps_neg + cfg * (eps_pos - eps_neg).\n"
        "sampler - численный решатель ОДУ/СДУ обратного процесса (euler, dpmpp_2m...), "
        "scheduler - расстановка уровней шума sigma по шагам (у karras они гуще у малых sigma).\n"
        "При denoise < 1 старт идёт с зашумлённой входной картинки вместо чистого шума (SDEdit).\n"
        "Финал: dpmpp_2m + karras, 28 шагов, cfg 6.5."),
    "vae": (
        "VAE Decode\n"
        "Декодер VAE переводит готовый латент z_0 обратно в пиксели. "
        "Мелкие детали (глаза, пальцы) теряются как раз тут и в сжатии 8x, "
        "поэтому потом правлю их inpainting'ом."),
    "img2img": (
        "img2img (VAE Encode + denoise)\n"
        "Набросок кодируется в латент, KSampler зашумляет его до уровня denoise и "
        "дальше идёт обратно. На 0.3 выходит почти копия наброска, на 0.95 от наброска остаётся "
        "только общее пятно цвета. Рабочее окно у меня 0.6-0.7 (кадр в башне - 0.68)."),
    "controlnet": (
        "ControlNet OpenPose\n"
        "Копия энкодера UNet, обученная на парах (скелет, картинка). Её выходы "
        "добавляются к skip-связям UNet. Поэтому поза задаётся жёстко, а стиль и детали "
        "остаются за промптом. Скелет нарисован скриптом (scripts/draw_pose.py), "
        "препроцессор не нужен. strength 0.85, end 0.8: в конце сеть отпускает детали."),
    "ipadapter": (
        "IP-Adapter Plus\n"
        "Референс героя идёт через CLIP Vision (ViT-H). Его признаки превращаются в "
        "16 дополнительных токенов и попадают в отдельный cross-attention UNet рядом с текстом "
        "(decoupled cross-attention). Так модель видит, как выглядит герой. "
        "Вес 0.7 с 30% шагов (start_at 0.3): первые шаги строят композицию только по "
        "тексту, а адаптер подключается, когда дело доходит до лица, причёски и одежды. Если "
        "включить его с нуля, вес 0.7 копирует серый фон и позу референса, а 0.9 раздваивает "
        "героиню."),
    "inpaint": (
        "Inpainting по маске\n"
        "Маска (белое = переделать) размыта по краям. SetLatentNoiseMask ограничивает "
        "денойзинг маской, Differential Diffusion делает переход мягким по градиенту маски. "
        "В конце ImageCompositeMasked вклеивает в исходный кадр только исправленный кусок.\n"
        "Если дефект мелкий (голова фигурки), кусок кадра сначала вырезается (ImageCrop) и "
        "увеличивается до ~768 px: иначе на голову приходится всего ~4x4 клетки латента."),
    "upscale": (
        "Апскейл\n"
        "4x-UltraSharp (ESRGAN) увеличивает кадр, потом уменьшаю до 2x (1536x1024) и делаю "
        "лёгкий img2img с denoise 0.3. Модель дорисовывает фактуру бумаги и мазков, а "
        "композиция не меняется. Шагов 12, а не 28: на 1536x1024 шаг стоит ~39 с, "
        "а при малом denoise меняется только мелочь."),
}


def build(prompt, seed, neg=NEG, steps=FINAL["steps"], cfg=FINAL["cfg"],
          sampler=FINAL["sampler"], scheduler=FINAL["scheduler"], width=768, height=512,
          init_image=None, denoise=1.0,
          pose=None, cn_strength=0.85, cn_start=0.0, cn_end=0.8,
          ref=None, ipa_weight=0.5, ipa_type="linear", ipa_start=0.0, ipa_end=1.0,
          mask=None, crop=None, upscale_from=None, upscale_denoise=0.3,
          prefix="ComfyUI", notes=True, name=""):
    g = Graph(name)
    ckpt = g.add("CheckpointLoaderSimple", pos=(0, 0), ckpt_name=CKPT)
    model = ckpt[0]
    pos = g.add("CLIPTextEncode", title="Positive", pos=(460, 0), text=prompt, clip=ckpt[1])
    negn = g.add("CLIPTextEncode", title="Negative", pos=(460, 240), text=neg, clip=ckpt[1])
    positive, negative = pos[0], negn[0]
    y_extra = 300  # куда класть загрузчики дополнительных моделей
    note_list = ["ckpt", "clip"]

    if ref is not None:
        cv = g.add("CLIPVisionLoader", pos=(0, y_extra), clip_name=CLIP_VISION)
        ipm = g.add("IPAdapterModelLoader", pos=(0, y_extra + 120), ipadapter_file=IPADAPTER)
        ref_img = g.add("LoadImage", title="Hero reference", pos=(0, y_extra + 240), image=ref)
        ipa = g.add("IPAdapterAdvanced", pos=(460, 520), model=model, ipadapter=ipm[0],
                    image=ref_img[0], weight=ipa_weight, weight_type=ipa_type,
                    combine_embeds="concat", start_at=ipa_start, end_at=ipa_end,
                    embeds_scaling="V only", clip_vision=cv[0])
        model = ipa[0]
        y_extra += 600
        note_list.append("ipadapter")

    if pose is not None:
        cn = g.add("ControlNetLoader", pos=(0, y_extra), control_net_name=CONTROLNET)
        pose_img = g.add("LoadImage", title="Pose sketch", pos=(0, y_extra + 120), image=pose)
        apply = g.add("ControlNetApplyAdvanced", pos=(920, 240), positive=positive,
                      negative=negative, control_net=cn[0], image=pose_img[0],
                      strength=cn_strength, start_percent=cn_start, end_percent=cn_end)
        positive, negative = apply[0], apply[1]
        y_extra += 480
        note_list.append("controlnet")

    if mask is not None:
        dd = g.add("DifferentialDiffusion", pos=(920, 560), model=model, strength=1.0)
        model = dd[0]

    if upscale_from is not None:
        # апскейл готового кадра: ESRGAN x4 -> 2x -> лёгкий img2img
        src = g.add("LoadImage", title="Frame to upscale", pos=(0, y_extra), image=upscale_from)
        um = g.add("UpscaleModelLoader", pos=(0, y_extra + 360), model_name=UPSCALER)
        up = g.add("ImageUpscaleWithModel", pos=(460, y_extra), upscale_model=um[0], image=src[0])
        small = g.add("ImageScale", pos=(460, y_extra + 120), image=up[0],
                      upscale_method="lanczos", width=width * 2, height=height * 2,
                      crop="disabled")
        latent = g.add("VAEEncode", pos=(920, y_extra), pixels=small[0], vae=ckpt[2])[0]
        denoise = upscale_denoise
        note_list.append("upscale")
    elif init_image is not None:
        src = g.add("LoadImage", title="Init image", pos=(0, y_extra), image=init_image)
        pixels = src[0]
        if mask is not None:
            m_img = g.add("LoadImage", title="Mask (white = redo)", pos=(0, y_extra + 360),
                          image=mask)
            m = g.add("ImageToMask", pos=(460, y_extra + 360), image=m_img[0], channel="red")
            m_used = m[0]
            if crop is not None:
                # маленький кусок кадра: вырезать, увеличить до ~768, перерисовать, вернуть
                cx, cy, cw, ch = crop
                k = 768 / max(cw, ch)
                w2, h2 = int(cw * k) // 8 * 8, int(ch * k) // 8 * 8
                part = g.add("ImageCrop", pos=(460, y_extra), image=src[0], width=cw,
                             height=ch, x=cx, y=cy)
                pixels = g.add("ImageScale", pos=(460, y_extra + 140), image=part[0],
                               upscale_method="lanczos", width=w2, height=h2,
                               crop="disabled")[0]
                m_part = g.add("CropMask", pos=(460, y_extra + 500), mask=m[0], x=cx, y=cy,
                               width=cw, height=ch)
                m_img2 = g.add("MaskToImage", pos=(920, y_extra + 500), mask=m_part[0])
                m_big = g.add("ImageScale", pos=(920, y_extra + 600), image=m_img2[0],
                              upscale_method="bilinear", width=w2, height=h2, crop="disabled")
                m_used = g.add("ImageToMask", pos=(920, y_extra + 740), image=m_big[0],
                               channel="red")[0]
            enc = g.add("VAEEncode", pos=(920, y_extra), pixels=pixels, vae=ckpt[2])
            latent = g.add("SetLatentNoiseMask", pos=(920, y_extra + 120), samples=enc[0],
                           mask=m_used)[0]
            note_list.append("inpaint")
        else:
            enc = g.add("VAEEncode", pos=(460, y_extra), pixels=src[0], vae=ckpt[2])
            latent = enc[0]
            note_list.append("img2img")
    else:
        latent = g.add("EmptyLatentImage", pos=(460, 520 if ref is None else 820),
                       width=width, height=height, batch_size=1)[0]
        note_list.append("latent")

    ks = g.add("KSampler", pos=(1380, 0), model=model, seed=seed, steps=steps, cfg=cfg,
               sampler_name=sampler, scheduler=scheduler, positive=positive,
               negative=negative, latent_image=latent, denoise=denoise)
    dec = g.add("VAEDecode", pos=(1380, 330), samples=ks[0], vae=ckpt[2])
    image = dec[0]
    if mask is not None and upscale_from is None:
        if crop is not None:
            patch = g.add("ImageScale", pos=(1380, 440), image=image, upscale_method="lanczos",
                          width=crop[2], height=crop[3], crop="disabled")
            image = g.add("ImageCompositeMasked", pos=(1380, 580), destination=src[0],
                          source=patch[0], x=crop[0], y=crop[1], resize_source=False,
                          mask=m_part[0])[0]
        else:
            image = g.add("ImageCompositeMasked", pos=(1380, 440), destination=src[0],
                          source=image, x=0, y=0, resize_source=False, mask=m[0])[0]
    g.add("SaveImage", pos=(1840, 0), images=image, filename_prefix=prefix)
    note_list += ["ksampler", "vae"]

    if notes:
        xs = {"ckpt": 0, "clip": 460, "latent": 460, "ipadapter": 920, "controlnet": 920,
              "img2img": 920, "inpaint": 920, "upscale": 920, "ksampler": 1380, "vae": 1840}
        used = {}
        for k in note_list:
            x = xs[k]
            used[x] = used.get(x, 0) + 1
            g.note(NOTES[k], pos=(x, -300 * used[x]), size=(420, 270))
    return g


def scene_v1(desc):
    return f"{desc}, {STYLE_V1}"


def scene(desc):
    return f"{STYLE_HEAD}, {desc}, {STYLE_TAIL}"
