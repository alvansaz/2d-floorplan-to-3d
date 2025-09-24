import numpy as np
import cv2
import base64
from typing import List, Tuple


def _b64_png(img_bgr: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", img_bgr)
    if not ok:
        raise RuntimeError("Failed to encode PNG")
    return f"data:image/png;base64,{base64.b64encode(buf.tobytes()).decode('ascii')}"


def _classify_orientation(x1, y1, x2, y2, angle_deg_tol=15) -> str:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return "other"
    angle = np.degrees(np.arctan2(dy, dx))  # -180..180
    angle = (angle + 180) % 180  # 0..180
    # Snap to 0 or 90
    if min(abs(angle - 0), abs(angle - 180)) <= angle_deg_tol:
        return "horizontal"
    if abs(angle - 90) <= angle_deg_tol:
        return "vertical"
    return "other"


def _merge_intervals(intervals: List[Tuple[float, float]], gap: float) -> List[Tuple[float, float]]:
    if not intervals:
        return []
    intervals = sorted((min(a, b), max(a, b)) for a, b in intervals)
    merged = []
    cs, ce = intervals[0]
    for s, e in intervals[1:]:
        if s <= ce + gap:
            ce = max(ce, e)
        else:
            merged.append((cs, ce))
            cs, ce = s, e
    merged.append((cs, ce))
    return merged


def _merge_lines(lines_np: np.ndarray, h: int, w: int) -> List[Tuple[int, int, int, int]]:
    """Merge Hough line segments into longer orthogonal walls.
    Returns list of (x1,y1,x2,y2) for merged horizontal/vertical lines.
    """
    if lines_np is None or len(lines_np) == 0:
        return []

    eps = max(2, int(0.01 * max(h, w)))  # clustering tolerance
    gap = max(3, int(0.02 * max(h, w)))  # merge gap along axis

    horizontals = []  # (y, x1, x2)
    verticals = []    # (x, y1, y2)

    for l in lines_np[:, 0, :]:
        x1, y1, x2, y2 = map(int, l)
        if np.hypot(x2 - x1, y2 - y1) < eps:
            continue
        ori = _classify_orientation(x1, y1, x2, y2)
        if ori == "horizontal":
            y = int(round((y1 + y2) / 2))
            horizontals.append((y, min(x1, x2), max(x1, x2)))
        elif ori == "vertical":
            x = int(round((x1 + x2) / 2))
            verticals.append((x, min(y1, y2), max(y1, y2)))
        # else: ignore diagonals for now

    def cluster_and_merge(vals: List[Tuple[int, int, int]], is_horizontal: bool) -> List[Tuple[int, int, int, int]]:
        if not vals:
            return []
        # Sort by the constant axis (y for horizontal, x for vertical)
        vals.sort(key=lambda t: t[0])
        merged_segments = []
        i = 0
        while i < len(vals):
            # Start a cluster
            group = [vals[i]]
            j = i + 1
            while j < len(vals) and abs(vals[j][0] - group[-1][0]) <= eps:
                group.append(vals[j])
                j += 1
            # Refine cluster constant axis to mean value
            const_axis = int(round(np.mean([g[0] for g in group])))
            # Collect intervals along variable axis
            intervals = [(g[1], g[2]) for g in group]
            merged_intervals = _merge_intervals(intervals, gap=gap)
            for s, e in merged_intervals:
                if e - s < max(10, 0.03 * max(h, w)):
                    continue
                if is_horizontal:
                    merged_segments.append((int(s), const_axis, int(e), const_axis))
                else:
                    merged_segments.append((const_axis, int(s), const_axis, int(e)))
            i = j
        return merged_segments

    merged_h = cluster_and_merge(horizontals, is_horizontal=True)
    merged_v = cluster_and_merge(verticals, is_horizontal=False)

    return merged_h + merged_v


def _build_text_icon_mask(gray: np.ndarray) -> np.ndarray:
    """Heuristically detect text labels and small icon-like blobs to remove.
    Returns a single-channel 8-bit mask (255=remove).
    """
    h, w = gray.shape[:2]
    img_area = h * w
    mask = np.zeros((h, w), dtype=np.uint8)

    # 1) MSER for text regions
    try:
        mser = cv2.MSER_create()
        # Tune areas: letters/words are typically small relative to floorplan
        mser.setMinArea(60)
        mser.setMaxArea(int(0.02 * img_area))
        regions, boxes = mser.detectRegions(gray)
        pad = max(2, int(0.005 * max(h, w)))
        for (x, y, bw, bh) in boxes:
            x1 = max(0, x - pad); y1 = max(0, y - pad)
            x2 = min(w, x + bw + pad); y2 = min(h, y + bh + pad)
            cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)
    except Exception:
        # MSER may fail on some builds; ignore gracefully
        pass

    # 2) Small blob/icon removal via contours on binary image
    bin_img = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 5
    )
    contours, _ = cv2.findContours(bin_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 10:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        rect_area = bw * bh
        if rect_area <= 0:
            continue
        aspect = bw / max(1, bh)
        extent = float(area) / rect_area
        # Heuristics: remove mid-sized blobs typical of letters/icons; avoid long thin lines
        if (img_area * 0.0005) <= area <= (img_area * 0.03) and 0.2 <= aspect <= 5.0 and 0.2 <= extent <= 0.9:
            cv2.drawContours(mask, [cnt], -1, 255, -1)

    # 3) Clean up the mask
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.dilate(mask, kernel, iterations=1)
    mask = cv2.medianBlur(mask, 5)

    return mask


def _inpaint_remove(img_bgr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    # Inpaint to remove masked text/icons while preserving wall lines
    cleaned = cv2.inpaint(img_bgr, mask, 3, cv2.INPAINT_TELEA)
    return cleaned


def process_image(image_bytes: bytes) -> dict:
    """Decode bytes, remove text/icons, detect edges and merge walls, return geometry + debug."""
    nparr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Cannot decode image")

    h, w = img.shape[:2]

    # 0) Remove labels (text) and icon-like symbols
    gray0 = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mask_remove = _build_text_icon_mask(gray0)
    img_clean = _inpaint_remove(img, mask_remove)

    # 1) Preprocess + edges on cleaned image
    gray = cv2.cvtColor(img_clean, cv2.COLOR_BGR2GRAY)
    gray = cv2.bilateralFilter(gray, 9, 75, 75)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)

    # 2) Line detection (probabilistic Hough)
    min_line_len = int(0.04 * max(h, w))
    max_line_gap = int(0.01 * max(h, w))
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180,
        threshold=60,
        minLineLength=max(20, min_line_len),
        maxLineGap=max(10, max_line_gap),
    )

    # 3) Merge/snap lines into longer orthogonal walls
    merged = _merge_lines(lines, h, w)

    # 4) Convert to wall schema
    walls = []
    for x1, y1, x2, y2 in merged:
        walls.append({
            "polyline": [[int(x1), int(y1)], [int(x2), int(y2)]],
            "thickness": 0.15,
            "height": 2.7,
        })

    # Debug previews
    edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
    raw_overlay = img_clean.copy()
    if lines is not None:
        for l in lines[:, 0, :]:
            x1, y1, x2, y2 = map(int, l)
            cv2.line(raw_overlay, (x1, y1), (x2, y2), (0, 255, 0), 2)

    merged_overlay = img_clean.copy()
    for x1, y1, x2, y2 in merged:
        cv2.line(merged_overlay, (x1, y1), (x2, y2), (255, 0, 0), 3)

    # Debug: show mask and cleaned image
    mask_bgr = cv2.cvtColor(mask_remove, cv2.COLOR_GRAY2BGR)

    return {
        "units": "meter",
        "scale": {"pixels_per_meter": None},
        "walls": walls,
        "doors": [],
        "windows": [],
        "debug": {
            "mask_removed_png_base64": _b64_png(mask_bgr),
            "cleaned_png_base64": _b64_png(img_clean),
            "edges_png_base64": _b64_png(edges_bgr),
            "lines_overlay_png_base64": _b64_png(raw_overlay),
            "merged_overlay_png_base64": _b64_png(merged_overlay),
        },
    }

