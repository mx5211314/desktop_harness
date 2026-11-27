# -*- coding: utf-8 -*-
"""render_whale.py —— 海盐蓝小鲸鱼桌宠贴图渲染器。

设计语言：轻盈的海洋插画，按尾鳍、侧鳍、身体、肚皮与表情分层，
以平滑蓝色渐变、奶白肚皮、柔和轮廓和克制的泡泡构成清晰的视觉层级。
帧集合（各帧独立 PNG，运行时 tk.PhotoImage 加载轮播）：
  whale_idle / whale_blink / whale_happy / whale_sleepy / whale_off
  whale_tail0..2（摆尾三帧）/ whale_spout0..3（喷水四帧）

用法：python render_whale.py（生成资源时需 Pillow，桌宠运行时不需要）
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

BASE = os.path.dirname(os.path.abspath(__file__))
S = 4                      # 超采样倍数
W, H = 190, 175            # 与桌宠默认画布一致，包含下方收入牌留白
PW, PH = W * S, H * S

# ---- 配色（浅蓝+白+淡紫）----
BODY_TOP = (193, 237, 250)
BODY = (99, 190, 230)
BODY_BOT = (63, 142, 201)
OUTLINE = (43, 100, 153)
BELLY = (249, 253, 255)
BELLY_SHADE = (207, 235, 247)
CHEEK = (245, 164, 183)
SPOUT = (90, 190, 236)
SPOUT_LIGHT = (193, 237, 250)
PURPLE = (142, 187, 231)
DARK = (33, 65, 94)
WHITE = (255, 255, 255)
SHADOW = (71, 112, 143)


def sc(v):
    return int(round(v * S))


def ellipse(d, box, **kw):
    d.ellipse([sc(box[0]), sc(box[1]), sc(box[2]), sc(box[3])], **kw)


def body_gradient(img, box, top, mid, bot, outline=None, width=3):
    """在椭圆蒙版内绘制平滑的纵向颜色过渡。"""
    x0, y0, x1, y1 = [sc(v) for v in box]
    grad = Image.new("RGB", (x1 - x0, y1 - y0), mid)
    gd = ImageDraw.Draw(grad)
    hgt = y1 - y0
    for yy in range(hgt):
        r = yy / max(1, hgt - 1)
        t = min(1.0, r / 0.68)
        t = t * t * (3 - 2 * t)
        c = tuple(int(top[i] + (mid[i] - top[i]) * t) for i in range(3))
        if r > 0.66:
            t = (r - 0.66) / 0.34
            t = t * t * (3 - 2 * t)
            c = tuple(int(mid[i] + (bot[i] - mid[i]) * t) for i in range(3))
        gd.line([(0, yy), (x1 - x0, yy)], fill=c)
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, x1 - x0 - 1, y1 - y0 - 1], fill=255)
    img.paste(grad, (x0, y0), mask)
    if outline:
        ImageDraw.Draw(img).ellipse([x0, y0, x1 - 1, y1 - 1],
                                    outline=outline, width=sc(width))


def draw_whale(action="idle", frame=0):
    """绘制完整鲸鱼插画；各状态帧等尺寸，可由 Tk.PhotoImage 轮播。"""
    img = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    breathe = frame % 2 if action == "idle" else 0
    cy = 88 + breathe * 0.7
    tail_ang = (-14, 0, 14)[frame % 3] if action == "tail" else 0
    spout_t = frame / 3 if action == "spout" else -1

    # 水花由清晰的小弧线组成，放在头顶背鳍之后、身体之前。
    if spout_t >= 0:
        height = (12, 23, 28, 18)[frame % 4]
        sy = 43 - height
        if frame < 3:
            d.line([(sc(92), sc(45)), (sc(92), sc(sy + 6))],
                   fill=SPOUT + (255,), width=sc(2.5))
            d.arc([sc(78), sc(sy), sc(106), sc(sy + 18)], 190, 350,
                  fill=SPOUT_LIGHT + (255,), width=sc(2.8))
        spread = (4, 10, 17, 23)[frame % 4]
        fall = 12 if frame == 3 else 0
        for x, y, r in ((92-spread, sy+5+fall, 2.6),
                         (92+spread, sy+3+fall, 2.1), (94, sy-3+fall, 1.8)):
            ellipse(d, (x-r, y-r, x+r, y+r), fill=SPOUT_LIGHT + (255,))

    # 轻盈尾鳍与侧鳍先于身体绘制，形成自然的遮挡关系。
    tail = Image.new("RGBA", (sc(52), sc(48)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tail)
    upper_tail = [(0, 25), (10, 22), (19, 7), (31, 2), (45, 4),
                  (39, 18), (29, 25), (17, 28)]
    lower_tail = [(0, 24), (15, 25), (29, 27), (40, 32), (47, 44),
                  (33, 47), (21, 41), (12, 31)]
    td.polygon([(sc(x), sc(y)) for x, y in upper_tail], fill=BODY_TOP + (255,))
    td.line([(sc(x), sc(y)) for x, y in upper_tail + [upper_tail[0]]],
            fill=OUTLINE + (255,), width=sc(2.2), joint="curve")
    td.polygon([(sc(x), sc(y)) for x, y in lower_tail], fill=BODY_BOT + (255,))
    td.line([(sc(x), sc(y)) for x, y in lower_tail + [lower_tail[0]]],
            fill=OUTLINE + (255,), width=sc(2.2), joint="curve")
    td.line([(sc(12), sc(26)), (sc(32), sc(23))], fill=BODY + (255,), width=sc(2))
    td.line([(sc(12), sc(27)), (sc(33), sc(35))], fill=(137, 203, 233, 255), width=sc(2))
    tail = tail.rotate(tail_ang, resample=Image.Resampling.BICUBIC, expand=False)
    img.alpha_composite(tail, (sc(135), sc(64)))
    fins = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fins)
    dorsal = [(51, 53), (56, 42), (61, 33), (67, 28), (74, 31),
              (82, 39), (90, 49), (98, 53)]
    fd.polygon([(sc(x), sc(y)) for x, y in dorsal], fill=BODY_TOP + (255,))
    fd.line([(sc(x), sc(y)) for x, y in dorsal], fill=OUTLINE + (255,),
            width=sc(2.4), joint="curve")
    fd.line([(sc(62), sc(43)), (sc(67), sc(34)), (sc(72), sc(39))],
            fill=(224, 248, 253, 220), width=sc(1.4), joint="curve")
    img.alpha_composite(fins)

    # 身体轮廓、柔和渐变与高光。
    body_box = (15, cy - 42, 151, cy + 49)
    body_gradient(img, body_box, BODY_TOP, BODY, BODY_BOT, outline=OUTLINE, width=2.8)
    bx0, by0, bx1, by1 = [sc(v) for v in body_box]
    body_mask = Image.new("L", (PW, PH), 0)
    ImageDraw.Draw(body_mask).ellipse([bx0, by0, bx1 - 1, by1 - 1], fill=255)
    glint = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glint)
    gd.ellipse([sc(30), sc(cy - 35), sc(114), sc(cy + 30)], fill=(255, 255, 255, 30))
    glint.putalpha(Image.composite(glint.getchannel("A"), Image.new("L", (PW, PH), 0), body_mask))
    img.alpha_composite(glint)

    # 乳白肚皮添加淡蓝阴影与细纹理，避免生硬色块。
    belly = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
    bd = ImageDraw.Draw(belly)
    bd.ellipse([sc(35), sc(cy + 5), sc(125), sc(cy + 48)],
               fill=BELLY + (255,), outline=BELLY_SHADE + (255,), width=sc(1.5))
    bd.arc([sc(51), sc(cy + 18), sc(112), sc(cy + 49)], 205, 337,
           fill=(190, 222, 239, 220), width=sc(1.2))
    belly.putalpha(Image.composite(belly.getchannel("A"), Image.new("L", (PW, PH), 0), body_mask))
    img.alpha_composite(belly)

    # 小侧鳍贴着肚皮边缘，保留鲸鱼的轮廓识别度。
    d = ImageDraw.Draw(img)
    d.ellipse([sc(121), sc(cy+16), sc(145), sc(cy+31)],
              fill=BODY_BOT + (255,), outline=OUTLINE + (255,), width=sc(1.4))
    d.arc([sc(123), sc(cy+17), sc(143), sc(cy+28)], 195, 340,
          fill=(154, 217, 240, 255), width=sc(1.3))

    d = ImageDraw.Draw(img)
    # 收敛的腮红、精神的目光与小巧嘴角。
    for x in (44, 124):
        ellipse(d, (x-10, cy+1, x+10, cy+9), fill=CHEEK + (132,))
    ey = cy - 10
    for ex in (66, 105):
        if action == "happy":
            d.arc([sc(ex-8), sc(ey-5), sc(ex+8), sc(ey+8)], 190, 350,
                  fill=DARK + (255,), width=sc(2.6))
        elif action == "blink":
            d.line([(sc(ex-6), sc(ey+2)), (sc(ex+6), sc(ey+2))],
                   fill=DARK + (255,), width=sc(2.3))
        elif action in ("off", "sleepy"):
            d.arc([sc(ex-7), sc(ey-6), sc(ex+7), sc(ey+4)], 10, 170,
                  fill=DARK + (255,), width=sc(2.4))
        else:
            ellipse(d, (ex-7.3, ey-8, ex+7.3, ey+7), fill=DARK + (255,))
            ellipse(d, (ex-4.8, ey-5.6, ex-1.1, ey-1.6), fill=WHITE + (255,))
            ellipse(d, (ex+1.5, ey+1.8, ex+4.3, ey+4.6), fill=WHITE + (210,))
    if action == "happy":
        d.chord([sc(82), sc(cy+4), sc(98), sc(cy+18)], 0, 180,
                fill=DARK + (255,))
        d.ellipse([sc(87), sc(cy+12), sc(95), sc(cy+16)], fill=CHEEK + (255,))
    elif action == "sleepy":
        ellipse(d, (87, cy+9, 93, cy+15), fill=DARK + (255,))
    elif action in ("off", "sleepy"):
        d.line([(sc(85), sc(cy+11)), (sc(96), sc(cy+11))],
               fill=DARK + (230,), width=sc(2))
    else:
        d.arc([sc(83), sc(cy+5), sc(98), sc(cy+16)], 15, 160,
              fill=DARK + (240,), width=sc(2))

    if spout_t < 0:
        ellipse(d, (88, cy-47, 96, cy-42), fill=BODY_BOT + (255,))
        ellipse(d, (90, cy-46, 92, cy-45), fill=(224, 247, 252, 255))
    if action not in ("off", "sleepy"):
        d.ellipse([sc(25), sc(cy-25), sc(30), sc(cy-20)],
                  outline=(227, 250, 255, 235), width=sc(1.2))
        d.ellipse([sc(151), sc(cy-18), sc(155), sc(cy-14)],
                  outline=(227, 250, 255, 215), width=sc(1.1))

    # 阴影使用实色浅蓝，兼容 Windows 色键透明，不经阈值化消失。
    ellipse(d, (51, 143, 139, 146), fill=(176, 209, 225, 255))
    return img


def save(img, name):
    """4x 超采样 -> LANCZOS 缩小 -> alpha 轻微平滑后二值化（避免 Tk 半透明发灰）。"""
    small = img.resize((W, H), Image.LANCZOS)
    r, g, b, a = small.split()
    a = a.filter(ImageFilter.GaussianBlur(0.6))
    a = a.point(lambda v: 255 if v >= 128 else 0)
    out = Image.merge("RGBA", (r, g, b, a))
    out.save(os.path.join(BASE, name))
    print("saved", name)


def main():
    frames = [("idle", 0), ("idle", 1),
              ("blink", 0),
              ("happy", 0),
              ("sleepy", 0),
              ("off", 0)]
    for a, f in frames:
        save(draw_whale(a, f), "whale_{}.png".format(a if a != "idle" else
                                                     ("idle0" if f == 0 else "idle1")))
    for f in range(3):
        save(draw_whale("tail", f), "whale_tail{}.png".format(f))
    for f in range(4):
        save(draw_whale("spout", f), "whale_spout{}.png".format(f))
    print("done")


if __name__ == "__main__":
    main()
