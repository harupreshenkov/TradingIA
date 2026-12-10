"""Screen-space candle geometry. Coordinates are pixels, relative to the analysis image."""
from statistics import median

import cv2
import numpy as np
from PIL import Image


def valid_region(box):
    return (isinstance(box, (tuple, list)) and len(box) == 4
            and all(type(v) in (float, int) and 0 <= v <= 1 for v in box)
            and box[2] - box[0] >= .04 and box[3] - box[1] >= .04)


def geometry(image, manual=None):
    rgb = image.convert("RGB")
    rgb.thumbnail((960, 720), Image.Resampling.BILINEAR)
    width, height = rgb.size
    if manual is not None and not valid_region(manual):
        return rgb.size, None, []
    bounds = manual or (0, 0, 1, 1)
    x0, y0, x1, y1 = (round(k*v) for k, v in zip((width,height,width,height), bounds))
    pixels = np.asarray(rgb)[y0:y1,x0:x1]
    if min(pixels.shape[:2]) < 6:
        return rgb.size, None, []
    hsv = cv2.cvtColor(pixels, cv2.COLOR_RGB2HSV)
    candidates = []
    for kind, bands in (("alcista", [(36,91)]), ("bajista", [(0,10),(169,179)])):
        mask = np.zeros(hsv.shape[:2], np.uint8)
        for lo, hi in bands:
            mask |= cv2.inRange(hsv, (lo,85,65), (hi,255,255))
        # Horizontal opening removes vertical wicks before measuring the body.
        bodies = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((1,3), np.uint8))
        _, _, stats, _ = cv2.connectedComponentsWithStats(bodies)
        for x, y, w, h, area in stats[1:].tolist():
            # Saturated controls and large flat UI bands are not candle bodies.
            if not (3 <= w <= width*.035 and h <= height*.12 and area >= 6
                    and area >= .76*w*h and h <= 24*w):
                continue
            cx = x + w//2
            top, bottom = y, y + h
            wick = mask[:, max(x,cx-1):min(x+w,cx+2)].any(axis=1)
            while top > 0 and wick[top-1]:
                top -= 1
            while bottom < len(wick) and wick[bottom]:
                bottom += 1
            candidates.append(dict(direction=kind, x=x0+cx, width=w,
                body_top=y0+y, body_bottom=y0+y+h, high=y0+top, low=y0+bottom,
                body_height=h, range_height=bottom-top, upper_wick=y-top,
                lower_wick=bottom-y-h, possible_doji=h <= .16*(bottom-top)))

    # Require a sequence with comparable widths and regular horizontal spacing.
    # Dense UI/text fragments are ambiguous and must not cause unbounded searches.
    if len(candidates) > 200:
        return rgb.size, None, []
    ordered = sorted(candidates, key=lambda c:c["x"])
    runs = []
    for index, first in enumerate(ordered):
        for second in ordered[index+1:]:
            step = second["x"] - first["x"]
            if step > min(width*.16, 10*first["width"]):
                break
            if step < 1.1*first["width"] or abs(second["width"]-first["width"]) > max(2, .3*first["width"]):
                continue
            run = [first, second]
            for next_body in ordered:
                dx = next_body["x"] - run[-1]["x"]
                if dx > 1.22*step:
                    break
                if dx >= .78*step and abs(next_body["width"]-first["width"]) <= max(2,.3*first["width"]):
                    run.append(next_body)
            if len(run) >= 4 and max(c["body_bottom"] for c in run)-min(c["body_top"] for c in run) > 1.3*median(c["body_height"] for c in run):
                runs.append(run)
    if not runs:
        return rgb.size, (x0,y0,x1,y1) if manual else None, []
    best = max(runs, key=len)
    if any(len(run) >= .8*len(best) and not any(c in best for c in run) for run in runs):
        return rgb.size, None, []
    pad_x = max(c["width"] for c in best)
    pad_y = max(4, round(median(c["range_height"] for c in best)*.4))
    region = (x0,y0,x1,y1) if manual else (
        max(0,best[0]["x"]-pad_x), max(0,min(c["high"] for c in best)-pad_y),
        min(width,best[-1]["x"]+pad_x+1), min(height,max(c["low"] for c in best)+pad_y))
    return rgb.size, region, best
