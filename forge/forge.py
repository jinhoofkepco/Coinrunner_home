#!/usr/bin/env python3
"""GameForge 에셋 파이프라인 CLI. 스펙: docs/PIPELINE.md"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from PIL import Image, ImageDraw, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent.parent          # GameForge/
WORK = ROOT / "forge" / "work"
INCOMING = WORK / "incoming"
FRAMES = WORK / "frames"
ATLAS = WORK / "atlas"
APPROVED = ROOT / "assets" / "approved"
GENERATOR = "forge v0.1"

DEFAULT_GRID = "4x4"
DEFAULT_ANIMS = "idle:4,run:8,jump:4"
DEFAULT_FPS = "idle:6,run:10,jump:8"
DEFAULT_LOOP = {"jump": False}   # 그 외 애니메이션은 loop=True


class PullStatus(Enum):
    OK = auto()
    ADB_UNAVAILABLE = auto()
    DEVICES_FAILED = auto()
    NO_READY_DEVICE = auto()
    MULTIPLE_DEVICES = auto()
    LIST_FAILED = auto()
    NO_NEW_FILES = auto()
    TRANSFER_FAILED = auto()


@dataclass(frozen=True)
class PullResult:
    status: PullStatus
    paths: tuple[Path, ...] = ()
    detail: str = ""


def _process_detail(result):
    return (result.stderr or "").strip() or (result.stdout or "").strip() or (
        f"exit {result.returncode}"
    )


def _pull_new_sprites(run=None):
    """adb 상태를 분류하고 이번 호출에 새로 받은 경로만 반환한다."""
    runner = subprocess.run if run is None else run
    try:
        devices_result = runner(
            ["adb", "devices"], capture_output=True, text=True, encoding="utf-8",
        )
    except OSError as exc:
        return PullResult(PullStatus.ADB_UNAVAILABLE, detail=str(exc))
    if devices_result.returncode != 0:
        return PullResult(
            PullStatus.DEVICES_FAILED, detail=_process_detail(devices_result),
        )

    device_states = []
    for raw_line in devices_result.stdout.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("List of devices attached") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            device_states.append((parts[0], parts[1]))
    ready = [serial for serial, state in device_states if state == "device"]
    state_detail = ", ".join(
        f"{serial}={state}" for serial, state in device_states
    ) or "none"
    if not ready:
        return PullResult(PullStatus.NO_READY_DEVICE, detail=state_detail)
    if len(ready) > 1:
        return PullResult(PullStatus.MULTIPLE_DEVICES, detail=state_detail)

    serial = ready[0]
    list_command = [
        "adb", "-s", serial, "shell", "ls", "-1", "/sdcard/Download",
    ]
    try:
        list_result = runner(
            list_command, capture_output=True, text=True, encoding="utf-8",
        )
    except OSError as exc:
        return PullResult(PullStatus.LIST_FAILED, detail=str(exc))
    if list_result.returncode != 0:
        return PullResult(PullStatus.LIST_FAILED, detail=_process_detail(list_result))

    names = sorted({
        line.strip()
        for line in list_result.stdout.splitlines()
        if re.fullmatch(r"sprite_[^/\\\r\n]*\.png", line.strip())
    })
    new_names = [name for name in names if not (INCOMING / name).exists()]
    if not new_names:
        return PullResult(PullStatus.NO_NEW_FILES, detail="no new sprite_*.png")

    try:
        INCOMING.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return PullResult(PullStatus.TRANSFER_FAILED, detail=str(exc))

    received = []
    for name in new_names:
        destination = INCOMING / name
        partial = destination.with_name(f"{destination.name}.part")
        try:
            partial.unlink(missing_ok=True)
            pull_result = runner(
                [
                    "adb", "-s", serial, "pull",
                    f"/sdcard/Download/{name}", str(partial),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            if pull_result.returncode != 0:
                partial.unlink(missing_ok=True)
                return PullResult(
                    PullStatus.TRANSFER_FAILED,
                    detail=f"{name}: {_process_detail(pull_result)}",
                )
            if not partial.is_file():
                partial.unlink(missing_ok=True)
                return PullResult(
                    PullStatus.TRANSFER_FAILED,
                    detail=f"{name}: adb pull 결과 파일 없음",
                )
            partial.replace(destination)
            received.append(destination)
        except OSError as exc:
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                pass
            return PullResult(PullStatus.TRANSFER_FAILED, detail=f"{name}: {exc}")
    return PullResult(PullStatus.OK, paths=tuple(received))


def build_atlas(frames_by_anim, frame_size, image_name, fps_map):
    """PIPELINE §3의 고정 스키마로 프레임 시트와 아틀라스를 조립한다."""
    if (not isinstance(frame_size, (tuple, list)) or len(frame_size) != 2
            or any(not isinstance(value, int) or isinstance(value, bool) or value < 1
                   for value in frame_size)):
        raise ValueError("frame_size는 양의 정수 (w, h)여야 함")
    if not isinstance(image_name, str) or not image_name:
        raise ValueError("image_name은 비어 있지 않은 문자열이어야 함")
    if not isinstance(fps_map, dict):
        raise ValueError("fps_map은 dict여야 함")

    fw, fh = frame_size
    rows = []
    seen_anims = set()
    for entry in frames_by_anim:
        if not isinstance(entry, (tuple, list)) or len(entry) != 2:
            raise ValueError("frames_by_anim 항목은 (animation, frames)여야 함")
        anim_name, frame_entries = entry
        if (not isinstance(anim_name, str)
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", anim_name)
                or anim_name in seen_anims):
            raise ValueError(f"animation 이름 오류 또는 중복: {anim_name!r}")
        seen_anims.add(anim_name)
        frames = list(frame_entries)
        if not frames:
            raise ValueError(f"animation 프레임 없음: {anim_name}")
        for index, frame_entry in enumerate(frames):
            if not isinstance(frame_entry, (tuple, list)) or len(frame_entry) != 2:
                raise ValueError("frame 항목은 (id, image)여야 함")
            frame_id, image = frame_entry
            if frame_id != f"{anim_name}_{index}":
                raise ValueError(f"frame id 오류: {frame_id!r}")
            if image.mode != "RGBA" or image.size != (fw, fh):
                raise ValueError(
                    f"frame 이미지 계약 오류: {frame_id} "
                    f"({image.mode}, {image.size[0]}x{image.size[1]})"
                )
        fps = fps_map.get(anim_name, 8)
        if not isinstance(fps, int) or isinstance(fps, bool) or fps < 1:
            raise ValueError(f"fps는 양의 정수여야 함: {anim_name}={fps!r}")
        rows.append((anim_name, frames, fps))

    if not rows:
        raise ValueError("animation이 하나 이상 필요함")

    sheet = Image.new(
        "RGBA",
        (max(len(frames) for _, frames, _ in rows) * fw, len(rows) * fh),
        (0, 0, 0, 0),
    )
    frames_json = []
    animations = {}
    for row, (anim_name, frames, fps) in enumerate(rows):
        frame_ids = []
        for col, (frame_id, image) in enumerate(frames):
            x, y = col * fw, row * fh
            sheet.paste(image, (x, y))
            frame_ids.append(frame_id)
            frames_json.append({
                "id": frame_id,
                "rect": {"x": x, "y": y, "w": fw, "h": fh},
                "pivot": {"x": 0.5, "y": 1.0},
            })
        animations[anim_name] = {
            "frames": frame_ids,
            "fps": fps,
            "loop": DEFAULT_LOOP.get(anim_name, True),
        }
    atlas = {
        "meta": {
            "image": image_name,
            "size": {"w": sheet.width, "h": sheet.height},
            "frameSize": {"w": fw, "h": fh},
            "generator": GENERATOR,
        },
        "frames": frames_json,
        "animations": animations,
    }
    return sheet, atlas


def parse_grid(text):
    m = re.fullmatch(r"(\d+)x(\d+)", text.strip())
    if not m:
        raise ValueError(f"--grid 형식 오류: {text!r} (예: 4x4)")
    cols, rows = int(m.group(1)), int(m.group(2))
    if cols < 1 or rows < 1:
        raise ValueError(f"--grid 열과 행은 1 이상이어야 함: {text!r}")
    return cols, rows


def parse_anims(text):
    out = []
    seen = set()
    for part in text.split(","):
        name, sep, num = part.strip().partition(":")
        if (not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name)
                or not num.isdigit()):
            raise ValueError(f"--anims 형식 오류: {part!r} (예: idle:4)")
        count = int(num)
        if count < 1:
            raise ValueError(f"--anims 값은 1 이상이어야 함: {part!r}")
        if name in seen:
            raise ValueError(f"--anims 이름 중복: {name!r}")
        seen.add(name)
        out.append((name, count))
    return out


def parse_fps(text):
    try:
        return dict(parse_anims(text))
    except ValueError as exc:
        message = str(exc).replace("--anims", "--fps").replace("idle:4", "idle:6")
        raise ValueError(message) from None


def _positive_size(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("--size는 1 이상의 정수여야 함") from None
    if value < 1:
        raise argparse.ArgumentTypeError("--size는 1 이상의 정수여야 함")
    return value


def _bounded_tolerance(text):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(
            "--tolerance는 0..255 범위의 정수여야 함"
        ) from None
    if not 0 <= value <= 255:
        raise argparse.ArgumentTypeError("--tolerance는 0..255 범위의 정수여야 함")
    return value


def _validate_cut_options(size, tolerance):
    if (size is not None
            and (not isinstance(size, int) or isinstance(size, bool) or size < 1)):
        raise ValueError("--size는 1 이상의 정수여야 함")
    if (not isinstance(tolerance, int) or isinstance(tolerance, bool)
            or not 0 <= tolerance <= 255):
        raise ValueError("--tolerance는 0..255 범위의 정수여야 함")


def make_demo_sheet(cell=256, cols=4, rows=4):
    """AI 생성물을 흉내낸 결정적 합성 시트: 흰 배경 + 프레임마다 포즈가 다른 캐릭터."""
    if cols * rows != 16:
        raise ValueError("데모 시트는 정확히 16개 셀이어야 함")
    img = Image.new("RGB", (cell * cols, cell * rows), (255, 255, 255))
    d = ImageDraw.Draw(img)
    u = cell / 256.0                     # 좌표 스케일 단위
    poses = []
    for i in range(4):                   # idle: 제자리 숨쉬기(몸 높이 미세 변화)
        poses.append({"bob": [0, 4, 8, 4][i], "leg": 10, "arm": 12})
    for i in range(8):                   # run: 다리/팔 스윙
        swing = [34, 22, 0, -22, -34, -22, 0, 22][i]
        poses.append({"bob": 4 if i % 2 else 0, "leg": swing, "arm": -swing})
    for i in range(4):                   # jump: 웅크림→도약→체공→착지
        poses.append([
            {"bob": 26, "leg": 6, "arm": 6},
            {"bob": -18, "leg": 2, "arm": 40},
            {"bob": -26, "leg": 24, "arm": 40},
            {"bob": 16, "leg": 8, "arm": 10},
        ][i])
    for idx, p in enumerate(poses):
        r, c = divmod(idx, cols)
        ox, oy = c * cell, r * cell
        cx = ox + cell / 2
        feet = oy + cell - 40 * u
        bob = p["bob"] * u
        body_top = feet - 130 * u + bob
        d.ellipse([cx - 34 * u, body_top, cx + 34 * u, feet - 34 * u + bob],
                  fill=(70, 110, 220))                                   # 몸통
        d.ellipse([cx - 26 * u, body_top - 50 * u, cx + 26 * u, body_top + 2 * u],
                  fill=(245, 200, 150))                                  # 머리
        leg = p["leg"] * u
        d.line([cx - 12 * u, feet - 36 * u + bob, cx - 12 * u - leg, feet],
               fill=(40, 40, 90), width=max(1, int(10 * u)))             # 왼다리
        d.line([cx + 12 * u, feet - 36 * u + bob, cx + 12 * u + leg, feet],
               fill=(40, 40, 90), width=max(1, int(10 * u)))             # 오른다리
        arm = p["arm"] * u
        d.line([cx, body_top + 24 * u, cx + 30 * u, body_top + 24 * u - arm],
               fill=(40, 40, 90), width=max(1, int(8 * u)))              # 팔
    return img


def remove_background(img, tolerance=24):
    """모서리 색과 비슷하며 모서리에 연결된 픽셀만 투명화한다."""
    if (not isinstance(tolerance, int) or isinstance(tolerance, bool)
            or not 0 <= tolerance <= 255):
        raise ValueError("tolerance는 0..255 범위의 정수여야 함")
    rgba = img.convert("RGBA")
    w, h = rgba.size
    source = rgba.tobytes()
    output = bytearray(source)

    # 출력 alpha를 바꾸기 전에 원본의 고유 corner RGBA와 시작점을 모두
    # 캡처한다. seed별 flood-fill은 immutable source만 읽고, 도달 결과의
    # 합집합만 output에 반영한다. 이로써 비슷한 두 corner 색의 tolerance를
    # palette union처럼 넓히지 않으면서도 각 seed 고유의 연결성은 보존한다.
    corners = dict.fromkeys(
        ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))
    )
    seed_groups = {}
    for cx, cy in corners:
        seed_index = cy * w + cx
        seed_offset = seed_index * 4
        seed_rgba = tuple(source[seed_offset:seed_offset + 4])
        seed_groups.setdefault(seed_rgba, []).append(seed_index)

    pixel_count = w * h
    allowed = bytearray(pixel_count)
    targets = list(seed_groups)
    for target_index, (r0, g0, b0, a0) in enumerate(targets):
        bit = 1 << target_index
        r_min, r_max = r0 - tolerance, r0 + tolerance
        g_min, g_max = g0 - tolerance, g0 + tolerance
        b_min, b_max = b0 - tolerance, b0 + tolerance
        a_min, a_max = a0 - tolerance, a0 + tolerance
        for position in range(pixel_count):
            offset = position * 4
            if (r_min <= source[offset] <= r_max
                    and g_min <= source[offset + 1] <= g_max
                    and b_min <= source[offset + 2] <= b_max
                    and a_min <= source[offset + 3] <= a_max):
                allowed[position] |= bit

    # reached의 각 bit는 enqueue할 때 먼저 기록한다. 따라서 동일한
    # (pixel, seed-bit)는 최대 한 번만 queue에 들어가며, BFS 중에는 RGBA를
    # 다시 비교하지 않는다. state 하위 4bit는 delta, 나머지는 pixel index다.
    reached = bytearray(pixel_count)
    queue = deque()
    for target_index, target in enumerate(targets):
        bit = 1 << target_index
        for seed_index in seed_groups[target]:
            new_bits = bit & allowed[seed_index] & (~reached[seed_index] & 15)
            if new_bits:
                reached[seed_index] |= new_bits
                queue.append((seed_index << 4) | new_bits)

    last_row_start = pixel_count - w
    while queue:
        state = queue.popleft()
        position = state >> 4
        bits = state & 15
        x = position % w

        if x:
            neighbor = position - 1
            new_bits = bits & allowed[neighbor] & (~reached[neighbor] & 15)
            if new_bits:
                reached[neighbor] |= new_bits
                queue.append((neighbor << 4) | new_bits)
        if x < w - 1:
            neighbor = position + 1
            new_bits = bits & allowed[neighbor] & (~reached[neighbor] & 15)
            if new_bits:
                reached[neighbor] |= new_bits
                queue.append((neighbor << 4) | new_bits)
        if position >= w:
            neighbor = position - w
            new_bits = bits & allowed[neighbor] & (~reached[neighbor] & 15)
            if new_bits:
                reached[neighbor] |= new_bits
                queue.append((neighbor << 4) | new_bits)
        if position < last_row_start:
            neighbor = position + w
            new_bits = bits & allowed[neighbor] & (~reached[neighbor] & 15)
            if new_bits:
                reached[neighbor] |= new_bits
                queue.append((neighbor << 4) | new_bits)

    for position, mask in enumerate(reached):
        if mask:
            output[position * 4 + 3] = 0
    return Image.frombytes("RGBA", (w, h), bytes(output))


def _alpha_projections(img):
    """alpha >= 8 픽셀 수를 X/Y축별로 한 번에 집계한다."""
    rgba = img if img.mode == "RGBA" else img.convert("RGBA")
    w, h = rgba.size
    alpha = rgba.getchannel("A").tobytes()
    x_counts = [0] * w
    y_counts = [0] * h
    for y in range(h):
        start = y * w
        row = alpha[start:start + w]
        occupied = 0
        for x, value in enumerate(row):
            if value >= 8:
                x_counts[x] += 1
                occupied += 1
        y_counts[y] = occupied
    return x_counts, y_counts


def _low_occupancy_runs(counts, maximum):
    """점유도가 maximum 이하인 [start, end) 연속 구간을 반환한다."""
    runs = []
    start = None
    for position, count in enumerate(counts):
        if count <= maximum:
            if start is None:
                start = position
        elif start is not None:
            runs.append((start, position))
            start = None
    if start is not None:
        runs.append((start, len(counts)))
    return runs


def _exact_seam(counts, run):
    """저점유 구간 안에서 foreground 양옆이 모두 비는 crop 좌표를 고른다."""
    start, end = run
    zero_runs = [
        candidate for candidate in _low_occupancy_runs(counts[start:end], 0)
        if candidate[1] - candidate[0] >= 2
    ]
    if not zero_runs:
        return None
    absolute = [(start + left, start + right) for left, right in zero_runs]
    left, right = max(
        absolute,
        key=lambda candidate: (
            candidate[1] - candidate[0],
            -abs((candidate[0] + candidate[1]) / 2 - (start + end) / 2),
        ),
    )
    return (left + right) // 2


def _detect_axis_boundaries(counts, divisions, orthogonal_length, axis_name):
    """명목 경계 부근의 넓은 저점유 가터를 찾아 crop 경계를 만든다."""
    length = len(counts)
    if divisions == 1:
        return [0, length]

    nominal = length / divisions
    maximum = max(1, int(orthogonal_length * 0.002))
    minimum_width = max(2, int(nominal * 0.01 + 0.5))
    runs = [
        run for run in _low_occupancy_runs(counts, maximum)
        if run[0] > 0 and run[1] < length
        and run[1] - run[0] >= minimum_width
    ]
    boundaries = [0]

    for index in range(1, divisions):
        expected = index * nominal
        search_radius = nominal * 0.40
        candidates = []
        for run in runs:
            center = (run[0] + run[1]) / 2
            if abs(center - expected) <= search_radius or run[0] <= expected <= run[1]:
                candidates.append(run)
        if not candidates:
            return None
        if len(candidates) > 1:
            ranges = ",".join(f"{start}-{end}" for start, end in candidates)
            raise ValueError(
                f"{axis_name}축 {index}번째 가터 후보가 모호하여 "
                f"안전하게 분할할 수 없음: 후보=[{ranges}]"
            )

        seam = _exact_seam(counts, candidates[0])
        if seam is None or counts[seam - 1] or counts[seam]:
            raise ValueError(
                f"{axis_name}축 {index}번째 가터에 foreground가 닿아 안전하게 분할할 수 없음"
            )
        if seam <= boundaries[-1]:
            raise ValueError(f"{axis_name}축 가터 순서가 올바르지 않음")
        boundaries.append(seam)

    boundaries.append(length)
    return boundaries


def _has_dominant_component(cell):
    """셀에 명확히 지배적인 8-연결 주 피사체가 있는지 검사한다."""
    w, h = cell.size
    alpha = (cell if cell.mode == "RGBA" else cell.convert("RGBA")).getchannel("A")
    mask = bytes(1 if value >= 8 else 0 for value in alpha.tobytes())
    occupied = sum(mask)
    if not occupied:
        return False

    minimum = max(4, (w * h + 1999) // 2000)
    visited = bytearray(w * h)
    component_sizes = []
    for origin, present in enumerate(mask):
        if not present or visited[origin]:
            continue
        visited[origin] = 1
        queue = deque([origin])
        component_size = 0
        while queue:
            position = queue.popleft()
            component_size += 1
            x, y = position % w, position // w
            for ny in range(max(0, y - 1), min(h, y + 2)):
                row = ny * w
                for nx in range(max(0, x - 1), min(w, x + 2)):
                    neighbor = row + nx
                    if mask[neighbor] and not visited[neighbor]:
                        visited[neighbor] = 1
                        queue.append(neighbor)
        component_sizes.append(component_size)

    component_sizes.sort(reverse=True)
    largest = component_sizes[0]
    if largest < minimum or largest * 2 <= occupied:
        return False
    if len(component_sizes) > 1 and component_sizes[1] * 2 > largest:
        return False
    return True


def slice_grid(img, cols, rows, diagnostics=None):
    """명확한 투명 가터를 따라 이미지를 행 우선 셀로 안전하게 나눈다."""
    if cols <= 0 or rows <= 0:
        raise ValueError("그리드 열과 행은 1 이상이어야 함")
    w, h = img.size
    if cols == rows == 1:
        if diagnostics is not None:
            diagnostics.clear()
            diagnostics.update({
                "mode": "single",
                "sourceSize": {"w": w, "h": h},
                "grid": {"cols": cols, "rows": rows},
                "xBounds": [0, w],
                "yBounds": [0, h],
                "cellWidths": [w],
                "cellHeights": [h],
            })
        return [img.copy()], (w, h)

    x_counts, y_counts = _alpha_projections(img)
    alpha = (img if img.mode == "RGBA" else img.convert("RGBA")).getchannel("A")
    fully_opaque = alpha.getextrema() == (255, 255)
    legacy_exact = fully_opaque and not (w % cols or h % rows)
    if fully_opaque:
        if not legacy_exact:
            raise ValueError(
                f"이미지 크기 {w}x{h}에서 그리드 {cols}x{rows}의 "
                "명확한 빈 가터를 찾을 수 없음"
            )
        cw, ch = w // cols, h // rows
        x_bounds = [column * cw for column in range(cols + 1)]
        y_bounds = [row * ch for row in range(rows + 1)]
        mode = "legacy-exact"
    else:
        x_bounds = _detect_axis_boundaries(x_counts, cols, h, "X")
        y_bounds = _detect_axis_boundaries(y_counts, rows, w, "Y")
        if x_bounds is None or y_bounds is None:
            raise ValueError(
                f"이미지 크기 {w}x{h}에서 그리드 {cols}x{rows}의 "
                "명확한 빈 가터를 찾을 수 없음"
            )
        if x_counts[0] or x_counts[-1] or y_counts[0] or y_counts[-1]:
            raise ValueError("이미지 바깥 경계에 foreground가 닿아 잘릴 가능성이 있음")
        exact_x = (
            w % cols == 0
            and x_bounds == [column * (w // cols) for column in range(cols + 1)]
        )
        exact_y = (
            h % rows == 0
            and y_bounds == [row * (h // rows) for row in range(rows + 1)]
        )
        mode = "exact" if exact_x and exact_y else "adaptive"

    cw, ch = w // cols, h // rows
    cells = [
        img.crop((x_bounds[c], y_bounds[r], x_bounds[c + 1], y_bounds[r + 1]))
        for r in range(rows)
        for c in range(cols)
    ]
    for index, cell in enumerate(cells):
        if not _has_dominant_component(cell):
            raise ValueError(f"그리드 셀 {index + 1}에 유효한 주 피사체가 없음")
    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update({
            "mode": mode,
            "sourceSize": {"w": w, "h": h},
            "grid": {"cols": cols, "rows": rows},
            "xBounds": list(x_bounds),
            "yBounds": list(y_bounds),
            "cellWidths": [
                x_bounds[index + 1] - x_bounds[index]
                for index in range(cols)
            ],
            "cellHeights": [
                y_bounds[index + 1] - y_bounds[index]
                for index in range(rows)
            ],
        })
    return cells, (cw, ch)


def map_anims(anims, n_cells):
    """애니메이션별 프레임 수를 행 우선 셀 ID로 펼친다."""
    total = sum(n for _, n in anims)
    if total != n_cells:
        raise ValueError(f"프레임 수 불일치: --anims 합계 {total} != 그리드 셀 {n_cells}")
    return [f"{name}_{i}" for name, n in anims for i in range(n)]


def trim(img):
    """알파 채널의 내용 경계로 이미지를 트림한다."""
    bbox = img.getchannel("A").getbbox()
    if bbox is None:
        return None, None
    return img.crop(bbox), bbox


def normalize_frame(content, canvas_size):
    """내용을 투명 캔버스의 바닥 중앙에 배치한다."""
    canvas = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    if content is not None:
        cw, ch = canvas_size
        tw, th = content.size
        canvas.paste(content, ((cw - tw) // 2, ch - th))
    return canvas


def alpha_ratio(img):
    """알파가 8 이상인 픽셀의 비율을 반환한다."""
    hist = img.getchannel("A").histogram()
    return sum(hist[8:]) / (img.width * img.height)


def _common_content_scale(contents, nominal_cell, target):
    """모든 trimmed content에 함께 적용할 최대 isotropic scale을 구한다."""
    nominal_width, nominal_height = nominal_cell
    target_width, target_height = target
    scale = min(
        target_width / nominal_width,
        target_height / nominal_height,
    )
    nonempty = [content for content in contents if content is not None]
    if nonempty:
        scale = min(
            scale,
            target_width / max(content.width for content in nonempty),
            target_height / max(content.height for content in nonempty),
        )
    return scale


def cut_sheet(img, cols, rows, anims, size=None, tolerance=24, diagnostics=None):
    """배경 제거, 슬라이스, 스케일, 트림, 정규화와 검사를 수행한다."""
    rgba = remove_background(img, tolerance)
    cells, (cw, ch) = slice_grid(rgba, cols, rows, diagnostics=diagnostics)
    ids = map_anims(anims, len(cells))
    target = (size, size) if size else (cw, ch)
    contents = [trim(cell)[0] for cell in cells]
    nominal_cell = (
        (rgba.width / cols, rgba.height / rows)
        if size else (cw, ch)
    )
    common_scale = _common_content_scale(contents, nominal_cell, target)
    if diagnostics is not None:
        diagnostics.update({
            "frameSize": {"w": target[0], "h": target[1]},
            "commonScale": float(common_scale),
        })
    frames, warnings = [], []
    for fid, content in zip(ids, contents):
        if content is not None and common_scale != 1.0:
            scaled_size = (
                max(1, int(content.width * common_scale + 0.5)),
                max(1, int(content.height * common_scale + 0.5)),
            )
            content = content.resize(scaled_size, Image.Resampling.NEAREST)
        frame = normalize_frame(content, target)
        ratio = alpha_ratio(frame)
        if ratio < 0.02:
            warnings.append(f"{fid}: 프레임이 거의 비어 있음 (알파 {ratio:.1%})")
        elif ratio > 0.90:
            warnings.append(f"{fid}: 배경 제거 실패 의심 (알파 {ratio:.1%})")
        frames.append((fid, frame))
    return frames, target, warnings


class _PackInputError(Exception):
    pass


def _validated_asset_name(text):
    if (not isinstance(text, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", text)):
        raise ValueError(
            f"--name 값 오류: {text!r} ([A-Za-z][A-Za-z0-9_-]* 만 허용)"
        )
    return text


def _close_frame_images(frames_by_anim):
    for _, frames in frames_by_anim:
        for _, image in frames:
            image.close()


def _load_pack_inputs():
    manifest_path = FRAMES / "manifest.json"
    if not manifest_path.is_file():
        raise _PackInputError(f"manifest 없음: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise _PackInputError(f"manifest를 읽을 수 없음: {exc}") from None
    if not isinstance(manifest, dict):
        raise _PackInputError("manifest는 JSON object여야 함")
    frame_size_json = manifest.get("frameSize")
    if not isinstance(frame_size_json, dict):
        raise _PackInputError("manifest.frameSize 누락 또는 형식 오류")
    fw, fh = frame_size_json.get("w"), frame_size_json.get("h")
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 1
           for value in (fw, fh)):
        raise _PackInputError("manifest.frameSize w/h는 양의 정수여야 함")
    anim_entries = manifest.get("anims")
    if not isinstance(anim_entries, list) or not anim_entries:
        raise _PackInputError("manifest.anims는 비어 있지 않은 목록이어야 함")

    frames_by_anim = []
    seen = set()
    try:
        for entry in anim_entries:
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                raise _PackInputError("manifest.anims 항목은 [name, count]여야 함")
            anim_name, count = entry
            if (not isinstance(anim_name, str)
                    or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", anim_name)
                    or anim_name in seen):
                raise _PackInputError(f"manifest animation 이름 오류 또는 중복: {anim_name!r}")
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                raise _PackInputError(f"manifest frame count 오류: {anim_name}={count!r}")
            seen.add(anim_name)
            frames = []
            frames_by_anim.append((anim_name, frames))
            for index in range(count):
                frame_id = f"{anim_name}_{index}"
                frame_path = FRAMES / f"{frame_id}.png"
                if not frame_path.is_file():
                    raise _PackInputError(f"프레임 누락: {frame_path.name}")
                try:
                    with Image.open(frame_path) as opened:
                        opened.load()
                        image = opened.convert("RGBA")
                except (UnidentifiedImageError, OSError) as exc:
                    raise _PackInputError(
                        f"프레임을 읽을 수 없음: {frame_path.name}: {exc}"
                    ) from None
                if image.size != (fw, fh):
                    actual = image.size
                    image.close()
                    raise _PackInputError(
                        f"프레임 크기 불일치: {frame_path.name} "
                        f"{actual[0]}x{actual[1]} != {fw}x{fh}"
                    )
                frames.append((frame_id, image))
    except Exception:
        _close_frame_images(frames_by_anim)
        raise
    return frames_by_anim, (fw, fh)


def _remove_tree_or_file(path):
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _replace_tree(staging, destination):
    """동일 parent의 staging을 destination으로 바꾸고 실패하면 이전 트리를 복구한다."""
    backup = staging.with_name(f"{staging.name}-previous")
    had_destination = destination.exists()
    if had_destination:
        destination.replace(backup)
    try:
        staging.replace(destination)
    except Exception:
        if had_destination and backup.exists():
            backup.replace(destination)
        raise
    if backup.exists():
        try:
            _remove_tree_or_file(backup)
        except Exception:
            destination.replace(staging)
            backup.replace(destination)
            raise


def _save_gif(frames, fps, path):
    rendered = []
    try:
        for _, image in frames:
            base = Image.new("RGB", image.size, (235, 235, 235))
            alpha = image.getchannel("A")
            try:
                base.paste(image, mask=alpha)
            finally:
                alpha.close()
            rendered.append(base)
        rendered[0].save(
            path,
            save_all=True,
            append_images=rendered[1:],
            duration=max(20, int(1000 / fps)),
            loop=0,
        )
    finally:
        for image in rendered:
            image.close()


def _preview_html(name, atlas):
    rows = "".join(
        f"<div class='anim'><h2>{anim_name} — {anim['fps']}fps, "
        f"loop={str(anim['loop']).lower()}, {len(anim['frames'])}프레임</h2>"
        f"<img src='preview_{anim_name}.gif'></div>"
        for anim_name, anim in atlas["animations"].items()
    )
    return f"""<!doctype html><meta charset="utf-8"><title>{name} 검수</title>
<style>body{{font-family:sans-serif;background:#f4f4f4;margin:24px}}
.anim{{margin-bottom:16px}} img{{image-rendering:pixelated;border:1px solid #ccc;
min-width:128px;background:#fff}} h2{{font-size:15px;margin:4px 0}}</style>
<h1>{name} — 30초 검수 후 `forge promote {name}`</h1>
<h2>시트 ({atlas['meta']['size']['w']}×{atlas['meta']['size']['h']})</h2>
<img src="{atlas['meta']['image']}">{rows}"""


def cmd_pack(args):
    name = _validated_asset_name(args.name)
    fps_map = parse_fps(args.fps)
    frames_by_anim = []
    staging = None
    sheet = None
    try:
        frames_by_anim, frame_size = _load_pack_inputs()
        ATLAS.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f".{name}-staging-", dir=ATLAS))
        sheet, atlas = build_atlas(
            frames_by_anim, frame_size, f"{name}.png", fps_map,
        )
        sheet.save(staging / f"{name}.png")
        (staging / "atlas.json").write_text(
            json.dumps(atlas, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        for anim_name, frames in frames_by_anim:
            _save_gif(
                frames, fps_map.get(anim_name, 8),
                staging / f"preview_{anim_name}.gif",
            )
        (staging / "preview.html").write_text(
            _preview_html(name, atlas), encoding="utf-8",
        )
        if sheet is not None:
            sheet.close()
            sheet = None
        _close_frame_images(frames_by_anim)
        frames_by_anim = []
        _replace_tree(staging, ATLAS / name)
    except (_PackInputError, OSError) as exc:
        print(f"[pack] 실패: {exc}", file=sys.stderr)
        return 1
    finally:
        if sheet is not None:
            sheet.close()
        _close_frame_images(frames_by_anim)
        if staging is not None and staging.exists():
            try:
                shutil.rmtree(staging)
            except OSError as exc:
                print(f"[pack] staging 정리 실패: {exc}", file=sys.stderr)
    output = ATLAS / name
    print(f"[pack] 완료 → {output}")
    print(f"[pack] 검수: {output / 'preview.html'} 를 브라우저로 여세요.")
    return 0


def cmd_promote(args):
    name = _validated_asset_name(args.name)
    source = ATLAS / name
    required = (f"{name}.png", "atlas.json")
    missing = [filename for filename in required if not (source / filename).is_file()]
    if missing:
        print(
            f"[promote] 실패: 소스 파일 누락: {', '.join(missing)}",
            file=sys.stderr,
        )
        return 1

    staging = None
    try:
        APPROVED.mkdir(parents=True, exist_ok=True)
        staging = Path(
            tempfile.mkdtemp(prefix=f".{name}-staging-", dir=APPROVED)
        )
        for filename in required:
            shutil.copy2(source / filename, staging / filename)
        _replace_tree(staging, APPROVED / name)
    except OSError as exc:
        print(f"[promote] 실패: {exc}", file=sys.stderr)
        return 1
    finally:
        if staging is not None and staging.exists():
            try:
                shutil.rmtree(staging)
            except OSError as exc:
                print(f"[promote] staging 정리 실패: {exc}", file=sys.stderr)
    print(f"[promote] 승격: {APPROVED / name}")
    return 0


def cmd_demo(args):
    INCOMING.mkdir(parents=True, exist_ok=True)
    path = INCOMING / "sprite_demo.png"
    make_demo_sheet().save(path)
    print(f"[demo] 생성: {path}")
    return 0


def cmd_pull(args):
    result = _pull_new_sprites()
    if result.status is PullStatus.OK and result.paths:
        for path in result.paths:
            print(f"[pull] 수집: {path}")
        return 0
    status = PullStatus.NO_NEW_FILES if result.status is PullStatus.OK else result.status
    detail = result.detail or "이번 호출에서 받은 새 파일 없음"
    print(f"[pull] {status.name}: {detail}", file=sys.stderr)
    return 1


def cmd_all(args):
    _validated_asset_name(args.name)
    pipeline_args = argparse.Namespace(**vars(args))
    if pipeline_args.input is not None:
        source = Path(pipeline_args.input)
        if not source.exists():
            print(f"[all] 입력 파일 없음: {source}", file=sys.stderr)
            return 1
        if not source.is_file():
            print(f"[all] 입력 파일이 아님: {source}", file=sys.stderr)
            return 1
        if cmd_cut(pipeline_args) != 0:
            return 1
        return cmd_pack(pipeline_args)
    pull_result = _pull_new_sprites()
    if pull_result.status is not PullStatus.OK or not pull_result.paths:
        status = (
            PullStatus.NO_NEW_FILES
            if pull_result.status is PullStatus.OK else pull_result.status
        )
        detail = pull_result.detail or "이번 호출에서 받은 새 파일 없음"
        print(f"[all] {status.name}: {detail}", file=sys.stderr)
        return 1
    pipeline_args.input = pull_result.paths[-1]
    print(f"[all] pull 입력: {pipeline_args.input}")
    if cmd_cut(pipeline_args) != 0:
        return 1
    return cmd_pack(pipeline_args)


def _pick_input(explicit):
    if explicit:
        path = Path(explicit)
        if not path.exists():
            raise ValueError(f"[cut] 입력 파일 없음: {path}")
        if not path.is_file():
            raise ValueError(f"[cut] 입력 파일이 아님: {path}")
        return path
    candidates = sorted(
        (path for path in INCOMING.glob("*.png") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
    )
    if not candidates:
        raise ValueError(
            "[cut] work/incoming/에 png가 없습니다. forge pull 또는 forge demo 먼저."
        )
    return candidates[-1]


def cmd_cut(args):
    _validate_cut_options(args.size, args.tolerance)
    src = _pick_input(args.input)
    cols, rows = parse_grid(args.grid)
    anims = parse_anims(args.anims)
    print(f"[cut] 입력: {src.name} ({cols}x{rows}, {args.anims})")
    try:
        with Image.open(src) as opened:
            opened.load()
            img = opened.copy()
    except (UnidentifiedImageError, OSError):
        raise ValueError(f"[cut] 입력 PNG를 읽을 수 없음: {src}") from None
    diagnostics = {}
    frames, (fw, fh), warnings = cut_sheet(
        img,
        cols,
        rows,
        anims,
        size=args.size,
        tolerance=args.tolerance,
        diagnostics=diagnostics,
    )
    manifest = {
        "anims": [[name, count] for name, count in anims],
        "frameSize": {"w": fw, "h": fh},
        "source": src.name,
        "cut": diagnostics,
    }
    FRAMES.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{FRAMES.name}-staging-", dir=FRAMES.parent))
    backup = staging.with_name(f"{staging.name}-previous")
    try:
        for fid, frame in frames:
            frame.save(staging / f"{fid}.png")
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if FRAMES.exists():
            FRAMES.replace(backup)
            try:
                staging.replace(FRAMES)
            except Exception:
                backup.replace(FRAMES)
                raise
            try:
                shutil.rmtree(backup)
            except OSError as exc:
                print(f"[cut] 경고: 이전 frames 정리 실패: {exc}")
        else:
            staging.replace(FRAMES)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    for warning in warnings:
        print(f"[cut] 경고: {warning}")
    print(
        f"[cut] 분할: {diagnostics['mode']} "
        f"x={diagnostics['xBounds']} y={diagnostics['yBounds']} "
        f"scale={diagnostics['commonScale']:.6f}"
    )
    print(f"[cut] 완료: {len(frames)}프레임 → {FRAMES}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="forge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="합성 데모 시트를 work/incoming/에 생성 (폰 없이 개발용)")
    sub.add_parser("pull", help="adb로 기기 Download/sprite_*.png 수집")
    p_cut = sub.add_parser("cut", help="배경 제거 + 슬라이스 + 정규화")
    p_cut.add_argument("--input", default=None, help="입력 png (기본: incoming 최신)")
    p_cut.add_argument("--grid", default=DEFAULT_GRID)
    p_cut.add_argument("--anims", default=DEFAULT_ANIMS)
    p_cut.add_argument(
        "--size", type=_positive_size, default=None,
        help="프레임 한 변 px (기본: 셀 원본)",
    )
    p_cut.add_argument("--tolerance", type=_bounded_tolerance, default=24)
    p_pack = sub.add_parser("pack", help="시트 재조립 + atlas.json + 프리뷰")
    p_pack.add_argument("--name", default="hero")
    p_pack.add_argument("--fps", default=DEFAULT_FPS)
    p_promote = sub.add_parser("promote", help="검수 통과분을 assets/approved/로 승격")
    p_promote.add_argument("name")
    p_all = sub.add_parser("all", help="pull → cut → pack 연속 실행")
    p_all.add_argument("--name", default="hero")
    p_all.add_argument("--input", default=None, help="입력 png (지정 시 pull 생략)")
    p_all.add_argument("--grid", default=DEFAULT_GRID)
    p_all.add_argument("--anims", default=DEFAULT_ANIMS)
    p_all.add_argument(
        "--size", type=_positive_size, default=None,
        help="프레임 한 변 px (기본: 셀 원본)",
    )
    p_all.add_argument("--tolerance", type=_bounded_tolerance, default=24)
    p_all.add_argument("--fps", default=DEFAULT_FPS)
    args = parser.parse_args(argv)
    handlers = {
        "demo": cmd_demo,
        "pull": cmd_pull,
        "cut": cmd_cut,
        "pack": cmd_pack,
        "promote": cmd_promote,
        "all": cmd_all,
    }
    handler = handlers[args.command]
    try:
        return handler(args)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
