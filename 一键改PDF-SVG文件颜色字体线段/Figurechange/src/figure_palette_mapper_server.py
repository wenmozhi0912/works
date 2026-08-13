from __future__ import annotations

import argparse
import base64
import hashlib
import html
import http.client
import json
import math
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from statistics import median

import pymupdf as fitz


HOST = "127.0.0.1"
BROWSER_HOST = "localhost"
DEFAULT_PORT = 8768
MAX_PDF_BYTES = 150 * 1024 * 1024
MAX_SVG_BYTES = 120 * 1024 * 1024
MAX_DOCUMENTS = 3
MAX_TOTAL_PDF_BYTES = 300 * 1024 * 1024
DOCUMENT_TTL_SECONDS = 2 * 60 * 60
DOCUMENT_SWEEP_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 60
APP_VERSION = "2.9.0"
SERVER_MARKER = "figure-palette-mapper-pdf-v2"
SERVER_LOCK_NAME = ".figurechange-server.lock"
SERVER_LOCK_STARTUP_GRACE_SECONDS = 10
SERVER_LOCK_REUSE_WAIT_SECONDS = 3
SERVER_LOCK_POLL_SECONDS = 0.1
SESSION_TOKEN = secrets.token_urlsafe(24)
SERVER_INSTANCE_ID = secrets.token_urlsafe(18)
EDITOR_SHA256 = ""
OUTPUT_LOG_HANDLE = None
OUTPUT_WRITE_LOCK = threading.RLock()
CHROMIUM_EXECUTABLE: Path | None = None
EDITOR_REQUEST_EVENT = threading.Event()
FALLBACK_BROWSER_PROCESS: subprocess.Popen | None = None
FALLBACK_BROWSER_PROFILE: Path | None = None
REQUEST_LOG_QUEUE: queue.Queue[str | None] = queue.Queue(maxsize=1000)
PDF_IMPORT_MODES = frozenset({"embedded-fonts", "system-fonts"})
MAX_EMBEDDED_FONT_BYTES_PER_PAGE = 24 * 1024 * 1024

DOCUMENTS: OrderedDict[str, dict[str, object]] = OrderedDict()
DOCUMENT_LOCK = threading.Lock()
PYMUPDF_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Figurechange-PyMuPDF")
PYMUPDF_QUEUE_SLOTS = threading.BoundedSemaphore(3)
PYMUPDF_STATS_LOCK = threading.Lock()
PYMUPDF_ACTIVE_TASKS = 0
PYMUPDF_PEAK_TASKS = 0
BROWSER_EXPORT_SEMAPHORE = threading.BoundedSemaphore(1)


class TeeOutput:
    def __init__(self, *streams):
        self.streams = streams

    @property
    def encoding(self):
        return getattr(self.streams[0], "encoding", "utf-8")

    def write(self, text):
        with OUTPUT_WRITE_LOCK:
            for stream in self.streams:
                stream.write(text)
        return len(text)

    def flush(self):
        with OUTPUT_WRITE_LOCK:
            for stream in self.streams:
                stream.flush()

    def isatty(self):
        return any(getattr(stream, "isatty", lambda: False)() for stream in self.streams)


class ConversionBusyError(RuntimeError):
    pass


class ExistingServerError(RuntimeError):
    def __init__(self, url: str):
        super().__init__("Figurechange is already running.")
        self.url = url


def _execute_pymupdf_task(task):
    global PYMUPDF_ACTIVE_TASKS, PYMUPDF_PEAK_TASKS
    with PYMUPDF_STATS_LOCK:
        PYMUPDF_ACTIVE_TASKS += 1
        PYMUPDF_PEAK_TASKS = max(PYMUPDF_PEAK_TASKS, PYMUPDF_ACTIVE_TASKS)
    try:
        return task()
    finally:
        with PYMUPDF_STATS_LOCK:
            PYMUPDF_ACTIVE_TASKS -= 1


def run_pymupdf_task(task):
    if not PYMUPDF_QUEUE_SLOTS.acquire(blocking=False):
        raise ConversionBusyError("PyMuPDF conversion queue is full")
    try:
        return PYMUPDF_EXECUTOR.submit(_execute_pymupdf_task, task).result()
    finally:
        PYMUPDF_QUEUE_SLOTS.release()


def pymupdf_stats() -> tuple[int, int]:
    with PYMUPDF_STATS_LOCK:
        return PYMUPDF_ACTIVE_TASKS, PYMUPDF_PEAK_TASKS


def prune_documents_locked() -> None:
    cutoff = time.time() - DOCUMENT_TTL_SECONDS
    expired = [key for key, value in DOCUMENTS.items() if float(value["touched"]) < cutoff]
    for key in expired:
        DOCUMENTS.pop(key, None)
    total_bytes = sum(len(value["data"]) for value in DOCUMENTS.values())
    while len(DOCUMENTS) > MAX_DOCUMENTS or total_bytes > MAX_TOTAL_PDF_BYTES:
        _key, removed = DOCUMENTS.popitem(last=False)
        total_bytes -= len(removed["data"])


def prune_documents() -> None:
    with DOCUMENT_LOCK:
        prune_documents_locked()


def document_janitor(stop_event: threading.Event) -> None:
    while not stop_event.wait(DOCUMENT_SWEEP_SECONDS):
        prune_documents()


def safe_resource_reference(value: str) -> bool:
    normalized = html.unescape(value).strip().strip("\"'").strip()
    lowered = normalized.lower()
    return (
        not normalized
        or normalized.startswith("#")
        or lowered.startswith("data:image/")
        or lowered.startswith("data:font/")
        or lowered.startswith("data:application/font")
    )


def unsafe_svg_reference(data: bytes) -> str | None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("SVG 必须使用 UTF-8 编码") from error
    if re.search(r"<\?xml-stylesheet\b|@import\b", text, re.I):
        return "stylesheet"
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError(f"SVG XML 无效：{error}") from error
    url_pattern = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)", re.I)
    for element in root.iter():
        values = list(element.attrib.values())
        if element.tag.rsplit("}", 1)[-1].lower() == "style" and element.text:
            values.append(element.text)
        for attribute, value in element.attrib.items():
            if attribute.rsplit("}", 1)[-1].lower() in {"href", "src"} and not safe_resource_reference(value):
                return value[:160]
        for value in values:
            for match in url_pattern.finditer(value):
                if not safe_resource_reference(match.group(2)):
                    return match.group(2)[:160]
    return None


def svg_has_gradient(data: bytes) -> bool:
    return bool(re.search(br"<(?:[A-Za-z_][\w.-]*:)?(?:linearGradient|radialGradient)\b", data, re.I))


def svg_has_embedded_font(data: bytes) -> bool:
    return b'data-figurechange-pdf-fonts="embedded"' in data


SVG_IMAGE_TAG = re.compile(r"<image\b(?P<attributes>[^>]*)>", re.I | re.S)
SVG_ATTRIBUTE = re.compile(r"([A-Za-z_][\w:.-]*)\s*=\s*(['\"])(.*?)\2", re.S)
INLINE_PNG = re.compile(r"^data:image/png;base64,\s*(.*)$", re.I | re.S)
MAX_GRADIENT_IMAGE_PIXELS = 2_000_000
MAX_GRADIENT_STOPS = 64
MIN_SEGMENTED_GRADIENT_RECTS = 24
SVG_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
SVG_SOLID_SHAPE_TAG = re.compile(r"<(?P<tag>path|rect)\b(?P<attributes>[^>]*)/?>", re.I | re.S)
SVG_RECTANGLE_PATH = re.compile(
    rf"^\s*M\s*(?P<x0>{SVG_NUMBER})(?:\s*,\s*|\s+)(?P<y0>{SVG_NUMBER})\s*"
    rf"H\s*(?P<x1>{SVG_NUMBER})\s*V\s*(?P<y1>{SVG_NUMBER})\s*"
    rf"H\s*(?P<x2>{SVG_NUMBER})\s*Z\s*$",
    re.I,
)
SVG_HEX_COLOR = re.compile(r"^#(?P<hex>[0-9a-f]{3}|[0-9a-f]{6})$", re.I)


def svg_attributes(text: str) -> list[tuple[str, str]]:
    return [(match.group(1), match.group(3)) for match in SVG_ATTRIBUTE.finditer(text)]


@dataclass(frozen=True)
class SegmentedGradientRect:
    start: int
    end: int
    preserved_attributes: tuple[tuple[str, str], ...]
    x0: float
    y0: float
    x1: float
    y1: float
    color: tuple[int, int, int, int]


def parse_svg_hex_color(value: str) -> tuple[int, int, int, int] | None:
    match = SVG_HEX_COLOR.fullmatch(value.strip())
    if match is None:
        return None
    encoded = match.group("hex")
    if len(encoded) == 3:
        encoded = "".join(character * 2 for character in encoded)
    return int(encoded[0:2], 16), int(encoded[2:4], 16), int(encoded[4:6], 16), 255


def parse_segmented_gradient_rect(match: re.Match[str]) -> SegmentedGradientRect | None:
    attributes = svg_attributes(match.group("attributes"))
    attribute_map = {name.lower(): value for name, value in attributes}
    color = parse_svg_hex_color(attribute_map.get("fill", ""))
    if color is None:
        return None
    stroke = attribute_map.get("stroke", "none").strip().lower()
    style = attribute_map.get("style", "")
    if stroke not in {"", "none"} or re.search(r"(?:^|;)\s*(?:fill|stroke)\s*:", style, re.I):
        return None

    tag = match.group("tag").lower()
    try:
        if tag == "path":
            rectangle = SVG_RECTANGLE_PATH.fullmatch(attribute_map.get("d", ""))
            if rectangle is None:
                return None
            x0 = float(rectangle.group("x0"))
            y0 = float(rectangle.group("y0"))
            x1 = float(rectangle.group("x1"))
            y1 = float(rectangle.group("y1"))
            closing_x = float(rectangle.group("x2"))
            if abs(closing_x - x0) > max(0.001, abs(x1 - x0) * 0.001):
                return None
        else:
            x0 = float(attribute_map.get("x", "0"))
            y0 = float(attribute_map.get("y", "0"))
            width = float(attribute_map["width"])
            height = float(attribute_map["height"])
            if width <= 0 or height <= 0:
                return None
            x1 = x0 + width
            y1 = y0 + height
    except (KeyError, ValueError):
        return None
    if not all(math.isfinite(value) for value in (x0, y0, x1, y1)) or x0 == x1 or y0 == y1:
        return None

    geometry_attributes = {"d", "fill"} if tag == "path" else {"x", "y", "width", "height", "fill"}
    preserved = tuple((name, value) for name, value in attributes if name.lower() not in geometry_attributes)
    return SegmentedGradientRect(
        start=match.start(),
        end=match.end(),
        preserved_attributes=preserved,
        x0=min(x0, x1),
        y0=min(y0, y1),
        x1=max(x0, x1),
        y1=max(y0, y1),
        color=color,
    )


def pixmap_profile(pixmap: fitz.Pixmap, horizontal: bool) -> tuple[list[tuple[int, int, int, int]], int, float]:
    width, height = pixmap.width, pixmap.height
    axis_length = width if horizontal else height
    cross_length = height if horizontal else width
    channels = pixmap.n
    alpha = bool(pixmap.alpha)
    color_channels = channels - int(alpha)
    samples = pixmap.samples

    def pixel(axis: int, cross: int) -> tuple[int, int, int, int]:
        x, y = (axis, cross) if horizontal else (cross, axis)
        start = (y * width + x) * channels
        if color_channels == 1:
            red = green = blue = samples[start]
        else:
            red, green, blue = samples[start : start + 3]
        opacity = samples[start + color_channels] if alpha else 255
        return red, green, blue, opacity

    profile: list[tuple[int, int, int, int]] = []
    for axis in range(axis_length):
        totals = [0, 0, 0, 0]
        for cross in range(cross_length):
            value = pixel(axis, cross)
            for channel in range(4):
                totals[channel] += value[channel]
        profile.append(tuple(round(total / cross_length) for total in totals))  # type: ignore[arg-type]

    maximum_error = 0
    total_error = 0
    for axis, expected in enumerate(profile):
        for cross in range(cross_length):
            value = pixel(axis, cross)
            error = max(abs(value[channel] - expected[channel]) for channel in range(4))
            maximum_error = max(maximum_error, error)
            total_error += error
    mean_error = total_error / max(1, axis_length * cross_length)
    return profile, maximum_error, mean_error


def pixmap_projected_profile(
    pixmap: fitz.Pixmap,
) -> tuple[tuple[float, float, float, float], list[tuple[int, int, int, int]], int, float] | None:
    width, height = pixmap.width, pixmap.height
    channels = pixmap.n
    alpha = bool(pixmap.alpha)
    color_channels = channels - int(alpha)
    samples = pixmap.samples

    def pixel(x: int, y: int) -> tuple[int, int, int, int]:
        start = (y * width + x) * channels
        if color_channels == 1:
            red = green = blue = samples[start]
        else:
            red, green, blue = samples[start : start + 3]
        opacity = samples[start + color_channels] if alpha else 255
        return red, green, blue, opacity

    horizontal_energy = vertical_energy = cross_energy = 0.0
    for y in range(height - 1):
        for x in range(width - 1):
            current = pixel(x, y)
            horizontal_delta = tuple(pixel(x + 1, y)[channel] - current[channel] for channel in range(4))
            vertical_delta = tuple(pixel(x, y + 1)[channel] - current[channel] for channel in range(4))
            horizontal_energy += sum(value * value for value in horizontal_delta)
            vertical_energy += sum(value * value for value in vertical_delta)
            cross_energy += sum(
                horizontal_delta[channel] * vertical_delta[channel] for channel in range(4)
            )
    if horizontal_energy + vertical_energy <= 0:
        return None

    angle = 0.5 * math.atan2(2 * cross_energy, horizontal_energy - vertical_energy)
    direction_x, direction_y = math.cos(angle), math.sin(angle)
    if (abs(direction_x) >= abs(direction_y) and direction_x < 0) or (
        abs(direction_y) > abs(direction_x) and direction_y < 0
    ):
        direction_x, direction_y = -direction_x, -direction_y

    corners = ((0.0, 0.0), (width - 1.0, 0.0), (0.0, height - 1.0), (width - 1.0, height - 1.0))
    corner_projections = [direction_x * x + direction_y * y for x, y in corners]
    minimum_projection, maximum_projection = min(corner_projections), max(corner_projections)
    projection_range = maximum_projection - minimum_projection
    if projection_range <= 0:
        return None

    bin_count = max(2, math.ceil(projection_range) + 1)
    totals = [[0, 0, 0, 0] for _ in range(bin_count)]
    counts = [0] * bin_count
    projected_pixels: list[tuple[float, tuple[int, int, int, int]]] = []
    for y in range(height):
        for x in range(width):
            position = (
                (direction_x * x + direction_y * y - minimum_projection)
                / projection_range
                * (bin_count - 1)
            )
            bin_index = max(0, min(bin_count - 1, round(position)))
            value = pixel(x, y)
            for channel in range(4):
                totals[bin_index][channel] += value[channel]
            counts[bin_index] += 1
            projected_pixels.append((position, value))

    profile: list[tuple[int, int, int, int] | None] = [
        tuple(round(total / counts[index]) for total in totals[index]) if counts[index] else None  # type: ignore[arg-type]
        for index in range(bin_count)
    ]
    known = [index for index, value in enumerate(profile) if value is not None]
    if len(known) < 2:
        return None
    for index, value in enumerate(profile):
        if value is not None:
            continue
        left = max((candidate for candidate in known if candidate < index), default=known[0])
        right = min((candidate for candidate in known if candidate > index), default=known[-1])
        amount = 0 if right == left else (index - left) / (right - left)
        profile[index] = tuple(
            round(profile[left][channel] + (profile[right][channel] - profile[left][channel]) * amount)  # type: ignore[index]
            for channel in range(4)
        )
    completed_profile = [value for value in profile if value is not None]

    maximum_error = 0
    total_error = 0
    for position, value in projected_pixels:
        expected = completed_profile[max(0, min(bin_count - 1, round(position)))]
        error = max(abs(value[channel] - expected[channel]) for channel in range(4))
        maximum_error = max(maximum_error, error)
        total_error += error
    mean_error = total_error / max(1, len(projected_pixels))

    center_x, center_y = (width - 1) / 2, (height - 1) / 2
    center_projection = direction_x * center_x + direction_y * center_y
    start_x = center_x + direction_x * (minimum_projection - center_projection)
    start_y = center_y + direction_y * (minimum_projection - center_projection)
    end_x = center_x + direction_x * (maximum_projection - center_projection)
    end_y = center_y + direction_y * (maximum_projection - center_projection)
    coordinates = (
        start_x / max(1, width - 1),
        start_y / max(1, height - 1),
        end_x / max(1, width - 1),
        end_y / max(1, height - 1),
    )
    return coordinates, completed_profile, maximum_error, mean_error


def simplify_gradient_profile(
    profile: list[tuple[int, int, int, int]], tolerance: float = 2.0
) -> list[int]:
    if len(profile) <= 2:
        return list(range(len(profile)))

    def simplify(current_tolerance: float) -> list[int]:
        retained = {0, len(profile) - 1}
        pending = [(0, len(profile) - 1)]
        while pending:
            left, right = pending.pop()
            if right - left <= 1:
                continue
            maximum_error = -1.0
            split = left + 1
            for index in range(left + 1, right):
                amount = (index - left) / (right - left)
                error = max(
                    abs(
                        profile[index][channel]
                        - (profile[left][channel] + (profile[right][channel] - profile[left][channel]) * amount)
                    )
                    for channel in range(4)
                )
                if error > maximum_error:
                    maximum_error = error
                    split = index
            if maximum_error > current_tolerance:
                retained.add(split)
                pending.extend(((left, split), (split, right)))
        return sorted(retained)

    indices = simplify(tolerance)
    while len(indices) > MAX_GRADIENT_STOPS and tolerance < 16:
        tolerance *= 1.5
        indices = simplify(tolerance)
    if len(indices) > MAX_GRADIENT_STOPS:
        indices = sorted(
            {
                round(index * (len(profile) - 1) / (MAX_GRADIENT_STOPS - 1))
                for index in range(MAX_GRADIENT_STOPS)
            }
        )
    return indices


def linear_gradient_from_png(
    data: bytes,
) -> tuple[tuple[float, float, float, float], list[tuple[int, int, int, int]]] | None:
    try:
        pixmap = fitz.Pixmap(data)
        if pixmap.width * pixmap.height > MAX_GRADIENT_IMAGE_PIXELS or pixmap.width < 2 or pixmap.height < 2:
            return None
        if pixmap.colorspace is None:
            return None
        if pixmap.colorspace.n not in {1, 3}:
            pixmap = fitz.Pixmap(fitz.csRGB, pixmap)
        if pixmap.n - int(bool(pixmap.alpha)) not in {1, 3}:
            return None
        horizontal = pixmap_profile(pixmap, True)
        vertical = pixmap_profile(pixmap, False)
    except Exception:
        return None

    candidates = [((0.0, 0.0, 1.0, 0.0), horizontal), ((0.0, 0.0, 0.0, 1.0), vertical)]
    coordinates, result = min(candidates, key=lambda item: (item[1][1], item[1][2]))
    profile, maximum_error, mean_error = result
    variation = max(
        max(value[channel] for value in profile) - min(value[channel] for value in profile)
        for channel in range(4)
    )
    if maximum_error <= 5 and mean_error <= 1.5 and variation >= 6:
        return coordinates, profile

    projected = pixmap_projected_profile(pixmap)
    if projected is None:
        return None
    coordinates, profile, maximum_error, mean_error = projected
    variation = max(
        max(value[channel] for value in profile) - min(value[channel] for value in profile)
        for channel in range(4)
    )
    if maximum_error > 8 or mean_error > 2.5 or variation < 6:
        return None
    return coordinates, profile


def radial_gradient_from_png(
    data: bytes,
) -> tuple[tuple[float, float, float, float], list[tuple[int, int, int, int]]] | None:
    try:
        pixmap = fitz.Pixmap(data)
        if pixmap.width * pixmap.height > MAX_GRADIENT_IMAGE_PIXELS or pixmap.width < 4 or pixmap.height < 4:
            return None
        if pixmap.colorspace is None:
            return None
        if pixmap.colorspace.n not in {1, 3}:
            pixmap = fitz.Pixmap(fitz.csRGB, pixmap)
        if pixmap.n - int(bool(pixmap.alpha)) not in {1, 3}:
            return None
    except Exception:
        return None

    width, height = pixmap.width, pixmap.height
    channels = pixmap.n
    alpha = bool(pixmap.alpha)
    color_channels = channels - int(alpha)
    samples = pixmap.samples

    def pixel(x: int, y: int) -> tuple[int, int, int, int]:
        start = (y * width + x) * channels
        if color_channels == 1:
            red = green = blue = samples[start]
        else:
            red, green, blue = samples[start : start + 3]
        opacity = samples[start + color_channels] if alpha else 255
        return red, green, blue, opacity

    border = [pixel(x, 0) for x in range(width)] + [pixel(x, height - 1) for x in range(width)]
    border += [pixel(0, y) for y in range(1, height - 1)]
    border += [pixel(width - 1, y) for y in range(1, height - 1)]
    background = []
    for channel in range(4):
        values = sorted(value[channel] for value in border)
        background.append(values[len(values) // 2])

    total_weight = weighted_x = weighted_y = 0.0
    for y in range(height):
        for x in range(width):
            value = pixel(x, y)
            weight = math.sqrt(sum((value[channel] - background[channel]) ** 2 for channel in range(4)))
            total_weight += weight
            weighted_x += x * weight
            weighted_y += y * weight
    if total_weight <= width * height:
        return None
    center_x, center_y = weighted_x / total_weight, weighted_y / total_weight
    maximum_radius = max(
        math.hypot(x - center_x, y - center_y)
        for x, y in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1))
    )
    if maximum_radius <= 1:
        return None

    bin_count = max(2, math.ceil(maximum_radius) + 1)
    totals = [[0, 0, 0, 0] for _ in range(bin_count)]
    counts = [0] * bin_count
    for y in range(height):
        for x in range(width):
            position = math.hypot(x - center_x, y - center_y) / maximum_radius * (bin_count - 1)
            bin_index = max(0, min(bin_count - 1, round(position)))
            value = pixel(x, y)
            for channel in range(4):
                totals[bin_index][channel] += value[channel]
            counts[bin_index] += 1

    profile: list[tuple[int, int, int, int] | None] = [
        tuple(round(total / counts[index]) for total in totals[index]) if counts[index] else None  # type: ignore[arg-type]
        for index in range(bin_count)
    ]
    known = [index for index, value in enumerate(profile) if value is not None]
    if len(known) < 2:
        return None
    for index, value in enumerate(profile):
        if value is not None:
            continue
        left = max((candidate for candidate in known if candidate < index), default=known[0])
        right = min((candidate for candidate in known if candidate > index), default=known[-1])
        amount = 0 if right == left else (index - left) / (right - left)
        profile[index] = tuple(
            round(profile[left][channel] + (profile[right][channel] - profile[left][channel]) * amount)  # type: ignore[index]
            for channel in range(4)
        )
    completed_profile = [value for value in profile if value is not None]

    maximum_error = 0
    total_error = 0
    for y in range(height):
        for x in range(width):
            position = math.hypot(x - center_x, y - center_y) / maximum_radius * (bin_count - 1)
            expected = completed_profile[max(0, min(bin_count - 1, round(position)))]
            value = pixel(x, y)
            error = max(abs(value[channel] - expected[channel]) for channel in range(4))
            maximum_error = max(maximum_error, error)
            total_error += error
    mean_error = total_error / max(1, width * height)
    variation = max(
        max(value[channel] for value in completed_profile) - min(value[channel] for value in completed_profile)
        for channel in range(4)
    )
    if maximum_error > 8 or mean_error > 2.5 or variation < 6:
        return None
    geometry = (
        center_x / max(1, width - 1),
        center_y / max(1, height - 1),
        maximum_radius / max(1, width - 1),
        maximum_radius / max(1, height - 1),
    )
    return geometry, completed_profile


def vectorize_svg_gradient_images(svg: str) -> tuple[str, int, int]:
    """Restore one-dimensional PDF shadings that PyMuPDF emitted as inline PNGs."""
    mask_content_ranges: list[tuple[int, int]] = []
    group_stack: list[tuple[int, bool]] = []
    for group in re.finditer(r"<(?P<closing>/)?g\b(?P<attributes>[^>]*)>", svg, re.I | re.S):
        if group.group("closing"):
            if group_stack:
                start, is_mask_content = group_stack.pop()
                if is_mask_content:
                    mask_content_ranges.append((start, group.end()))
            continue
        attributes = {name.lower(): value for name, value in svg_attributes(group.group("attributes"))}
        identifier = attributes.get("id", "")
        group_stack.append((group.start(), bool(re.fullmatch(r"mask_.+_contents", identifier, re.I))))

    generated_definitions: list[str] = []
    gradient_index = 1
    editable_count = 0
    mask_count = 0

    def replace(match: re.Match[str]) -> str:
        nonlocal gradient_index, editable_count, mask_count
        attributes = svg_attributes(match.group("attributes"))
        attribute_map = {name.lower(): value for name, value in attributes}
        href = attribute_map.get("xlink:href") or attribute_map.get("href")
        data_match = INLINE_PNG.match(href or "")
        if not data_match:
            return match.group(0)
        try:
            png = base64.b64decode(re.sub(r"\s+", "", data_match.group(1)), validate=True)
        except (ValueError, TypeError):
            return match.group(0)
        linear_gradient = linear_gradient_from_png(png)
        radial_gradient = None if linear_gradient is not None else radial_gradient_from_png(png)
        if linear_gradient is None and radial_gradient is None:
            return match.group(0)

        try:
            x = float(attribute_map.get("x", "0"))
            y = float(attribute_map.get("y", "0"))
            width = float(attribute_map["width"])
            height = float(attribute_map["height"])
        except (KeyError, ValueError):
            return match.group(0)
        if not all(math.isfinite(value) for value in (x, y, width, height)) or width <= 0 or height <= 0:
            return match.group(0)

        while f'id="figurechange-pdf-gradient-{gradient_index}"' in svg:
            gradient_index += 1
        gradient_id = f"figurechange-pdf-gradient-{gradient_index}"
        gradient_index += 1
        gradient_type = "linear" if linear_gradient is not None else "radial"
        normalized_geometry, profile = linear_gradient or radial_gradient  # type: ignore[misc]
        role = "mask" if any(start <= match.start() < end for start, end in mask_content_ranges) else "paint"
        if role == "mask":
            mask_count += 1
        else:
            editable_count += 1

        if gradient_type == "linear":
            x1, y1, x2, y2 = normalized_geometry
            gradient_tag = "linearGradient"
            geometry_attributes = (
                f'x1="{x + x1 * width:g}" y1="{y + y1 * height:g}" '
                f'x2="{x + x2 * width:g}" y2="{y + y2 * height:g}"'
            )
        else:
            center_x, center_y, radius_x, radius_y = normalized_geometry
            center_x = x + center_x * width
            center_y = y + center_y * height
            radius_x *= width
            radius_y *= height
            gradient_tag = "radialGradient"
            geometry_attributes = (
                'cx="0" cy="0" r="1" fx="0" fy="0" '
                f'gradientTransform="translate({center_x:g} {center_y:g}) scale({radius_x:g} {radius_y:g})"'
            )
        stop_indices = simplify_gradient_profile(profile)
        stops = []
        for index in stop_indices:
            red, green, blue, opacity = profile[index]
            offset = index / max(1, len(profile) - 1)
            opacity_attribute = "" if opacity >= 255 else f' stop-opacity="{opacity / 255:.6g}"'
            stops.append(
                f'<stop offset="{offset:.8g}" stop-color="#{red:02X}{green:02X}{blue:02X}"{opacity_attribute}/>'
            )
        generated_definitions.append(
            f'<{gradient_tag} id="{gradient_id}" gradientUnits="userSpaceOnUse" {geometry_attributes} '
            f'data-figurechange-gradient-role="{role}">{"".join(stops)}</{gradient_tag}>'
        )

        preserved = []
        for name, value in attributes:
            lowered = name.lower()
            if lowered in {"href", "xlink:href", "preserveaspectratio", "fill"}:
                continue
            if lowered == "style":
                value = re.sub(r"(?:^|;)\s*fill\s*:[^;]*", "", value, flags=re.I).strip(" ;")
                if not value:
                    continue
            preserved.append(f'{name}="{html.escape(value, quote=True)}"')
        preserved.append(f'fill="url(#{gradient_id})"')
        preserved.append('data-figurechange-pdf-gradient="true"')
        preserved.append(f'data-figurechange-gradient-role="{role}"')
        return f'<rect {" ".join(preserved)}/>'

    converted = SVG_IMAGE_TAG.sub(replace, svg)
    if generated_definitions:
        definition_markup = "\n".join(generated_definitions) + "\n"
        if re.search(r"<defs\b[^>]*>", converted, re.I):
            converted = re.sub(r"(<defs\b[^>]*>)", rf"\1\n{definition_markup}", converted, count=1, flags=re.I)
        else:
            converted = re.sub(r"(<svg\b[^>]*>)", rf"\1\n<defs>\n{definition_markup}</defs>", converted, count=1, flags=re.I)
    return converted, editable_count, mask_count


def segmented_rect_relation(
    first: SegmentedGradientRect, second: SegmentedGradientRect
) -> tuple[str, int] | None:
    candidates: list[tuple[float, str, int]] = []
    first_width, second_width = first.x1 - first.x0, second.x1 - second.x0
    first_height, second_height = first.y1 - first.y0, second.y1 - second.y0

    vertical_cross_tolerance = max(0.02, min(first_width, second_width) * 0.01)
    if max(abs(first.x0 - second.x0), abs(first.x1 - second.x1)) <= vertical_cross_tolerance:
        axis_tolerance = max(0.03, min(first_height, second_height) * 0.2)
        forward_gap = abs(second.y0 - first.y1)
        reverse_gap = abs(second.y1 - first.y0)
        if forward_gap <= axis_tolerance:
            candidates.append((forward_gap / axis_tolerance, "vertical", 1))
        if reverse_gap <= axis_tolerance:
            candidates.append((reverse_gap / axis_tolerance, "vertical", -1))

    horizontal_cross_tolerance = max(0.02, min(first_height, second_height) * 0.01)
    if max(abs(first.y0 - second.y0), abs(first.y1 - second.y1)) <= horizontal_cross_tolerance:
        axis_tolerance = max(0.03, min(first_width, second_width) * 0.2)
        forward_gap = abs(second.x0 - first.x1)
        reverse_gap = abs(second.x1 - first.x0)
        if forward_gap <= axis_tolerance:
            candidates.append((forward_gap / axis_tolerance, "horizontal", 1))
        if reverse_gap <= axis_tolerance:
            candidates.append((reverse_gap / axis_tolerance, "horizontal", -1))

    if not candidates:
        return None
    _score, orientation, direction = min(candidates)
    return orientation, direction


def build_segmented_gradient(
    rectangles: list[SegmentedGradientRect], orientation: str, gradient_id: str
) -> tuple[str, str] | None:
    if len(rectangles) < MIN_SEGMENTED_GRADIENT_RECTS:
        return None
    vertical = orientation == "vertical"
    ordered = sorted(rectangles, key=lambda item: item.y0 if vertical else item.x0)
    axis_starts = [item.y0 if vertical else item.x0 for item in ordered]
    axis_ends = [item.y1 if vertical else item.x1 for item in ordered]
    cross_starts = [item.x0 if vertical else item.y0 for item in ordered]
    cross_ends = [item.x1 if vertical else item.y1 for item in ordered]
    axis_sizes = [end - start for start, end in zip(axis_starts, axis_ends)]
    cross_sizes = [end - start for start, end in zip(cross_starts, cross_ends)]
    axis_size = median(axis_sizes)
    cross_size = median(cross_sizes)
    if axis_size <= 0 or cross_size <= 0:
        return None
    if any(abs(value - axis_size) > max(0.03, axis_size * 0.25) for value in axis_sizes):
        return None
    if any(abs(value - cross_size) > max(0.03, cross_size * 0.02) for value in cross_sizes):
        return None
    cross_tolerance = max(0.03, cross_size * 0.015)
    if max(cross_starts) - min(cross_starts) > cross_tolerance:
        return None
    if max(cross_ends) - min(cross_ends) > cross_tolerance:
        return None
    gap_tolerance = max(0.03, axis_size * 0.2)
    if any(abs(axis_starts[index] - axis_ends[index - 1]) > gap_tolerance for index in range(1, len(ordered))):
        return None

    axis_start, axis_end = min(axis_starts), max(axis_ends)
    cross_start, cross_end = median(cross_starts), median(cross_ends)
    if (axis_end - axis_start) / cross_size < 2.25 or axis_size / cross_size > 0.45:
        return None

    profile = [item.color for item in ordered]
    unique_colors = len(set(profile))
    if unique_colors < max(12, math.ceil(len(profile) * 0.45)):
        return None
    variation = max(
        max(value[channel] for value in profile) - min(value[channel] for value in profile)
        for channel in range(3)
    )
    deltas = [
        max(abs(profile[index][channel] - profile[index - 1][channel]) for channel in range(3))
        for index in range(1, len(profile))
    ]
    percentile_90 = sorted(deltas)[math.floor((len(deltas) - 1) * 0.9)]
    if variation < 16 or percentile_90 > 24 or sum(deltas) / len(deltas) > 12 or max(deltas) > 64:
        return None

    centers = [(start + end) / 2 for start, end in zip(axis_starts, axis_ends)]
    center_range = centers[-1] - centers[0]
    if center_range <= 0:
        return None
    stops = []
    for index in simplify_gradient_profile(profile):
        red, green, blue, opacity = profile[index]
        offset = (centers[index] - centers[0]) / center_range
        opacity_attribute = "" if opacity >= 255 else f' stop-opacity="{opacity / 255:.6g}"'
        stops.append(
            f'<stop offset="{offset:.8g}" stop-color="#{red:02X}{green:02X}{blue:02X}"{opacity_attribute}/>'
        )

    if vertical:
        x0, x1, y0, y1 = cross_start, cross_end, axis_start, axis_end
        gradient_geometry = f'x1="{(x0 + x1) / 2:.10g}" y1="{y0:.10g}" x2="{(x0 + x1) / 2:.10g}" y2="{y1:.10g}"'
    else:
        x0, x1, y0, y1 = axis_start, axis_end, cross_start, cross_end
        gradient_geometry = f'x1="{x0:.10g}" y1="{(y0 + y1) / 2:.10g}" x2="{x1:.10g}" y2="{(y0 + y1) / 2:.10g}"'
    definition = (
        f'<linearGradient id="{gradient_id}" gradientUnits="userSpaceOnUse" {gradient_geometry} '
        'data-figurechange-gradient-role="paint" data-figurechange-gradient-source="segmented-vector" '
        f'data-figurechange-gradient-link-group="{gradient_id}">'
        f'{"".join(stops)}</linearGradient>'
    )

    preserved = " ".join(
        f'{name}="{html.escape(value, quote=True)}"' for name, value in rectangles[0].preserved_attributes
    )
    geometry = f'M{x0:.10g} {y0:.10g}H{x1:.10g}V{y1:.10g}H{x0:.10g}Z'
    prefix = f"{preserved} " if preserved else ""
    replacement = (
        f'<path {prefix}d="{geometry}" fill="url(#{gradient_id})" '
        'data-figurechange-pdf-gradient="true" data-figurechange-pdf-segmented-gradient="true" '
        'data-figurechange-gradient-role="paint"/>'
    )
    return replacement, definition


def segmented_rectangles_connected(first: SegmentedGradientRect, second: SegmentedGradientRect) -> bool:
    first_width, first_height = first.x1 - first.x0, first.y1 - first.y0
    second_width, second_height = second.x1 - second.x0, second.y1 - second.y0
    gap_x = max(0.0, max(first.x0, second.x0) - min(first.x1, second.x1))
    gap_y = max(0.0, max(first.y0, second.y0) - min(first.y1, second.y1))
    overlap_x = max(0.0, min(first.x1, second.x1) - max(first.x0, second.x0))
    overlap_y = max(0.0, min(first.y1, second.y1) - max(first.y0, second.y0))
    tolerance_x = max(0.5, min(first_width, second_width) * 0.08)
    tolerance_y = max(0.5, min(first_height, second_height) * 0.08)
    return bool(
        (gap_x <= tolerance_x and overlap_y >= min(first_height, second_height) * 0.25)
        or (gap_y <= tolerance_y and overlap_x >= min(first_width, second_width) * 0.25)
    )


def segmented_gradient_link_candidates(
    rectangles: list[SegmentedGradientRect],
    run: list[SegmentedGradientRect],
    orientation: str,
) -> list[tuple[SegmentedGradientRect, float]]:
    """Find a contiguous solid-color matrix next to a segmented colorbar."""
    vertical = orientation == "vertical"
    ordered = sorted(run, key=lambda item: item.y0 if vertical else item.x0)
    axis_starts = [item.y0 if vertical else item.x0 for item in ordered]
    axis_ends = [item.y1 if vertical else item.x1 for item in ordered]
    cross_starts = [item.x0 if vertical else item.y0 for item in ordered]
    cross_ends = [item.x1 if vertical else item.y1 for item in ordered]
    strip_axis = median(end - start for start, end in zip(axis_starts, axis_ends))
    axis_start, axis_end = min(axis_starts), max(axis_ends)
    cross_start, cross_end = min(cross_starts), max(cross_ends)
    axis_length = axis_end - axis_start
    cross_size = cross_end - cross_start
    if strip_axis <= 0 or axis_length <= 0 or cross_size <= 0:
        return []

    centers = [(start + end) / 2 for start, end in zip(axis_starts, axis_ends)]
    center_range = centers[-1] - centers[0]
    if center_range <= 0:
        return []
    positions: dict[tuple[int, int, int, int], list[float]] = {}
    for item, center in zip(ordered, centers):
        positions.setdefault(item.color, []).append((center - centers[0]) / center_range)
    color_positions = {
        color: sum(offsets) / len(offsets)
        for color, offsets in positions.items()
    }

    run_ranges = {(item.start, item.end) for item in ordered}
    candidates: list[tuple[SegmentedGradientRect, float]] = []
    for rectangle in rectangles:
        if (rectangle.start, rectangle.end) in run_ranges or rectangle.color not in color_positions:
            continue
        if rectangle.preserved_attributes != ordered[0].preserved_attributes:
            continue
        item_axis_start = rectangle.y0 if vertical else rectangle.x0
        item_axis_end = rectangle.y1 if vertical else rectangle.x1
        item_cross_start = rectangle.x0 if vertical else rectangle.y0
        item_cross_end = rectangle.x1 if vertical else rectangle.y1
        item_axis_size = item_axis_end - item_axis_start
        item_axis_center = (item_axis_start + item_axis_end) / 2
        if item_axis_size < strip_axis * 1.5 or not axis_start <= item_axis_center <= axis_end:
            continue
        if item_cross_end <= cross_start:
            gap = cross_start - item_cross_end
        elif item_cross_start >= cross_end:
            gap = item_cross_start - cross_end
        else:
            continue
        if gap <= axis_length * 8:
            candidates.append((rectangle, gap))
    if not candidates:
        return []

    seed_limit = max(cross_size * 1.5, axis_length * 0.08, strip_axis * 4)
    selected = {index for index, (_rectangle, gap) in enumerate(candidates) if gap <= seed_limit}
    if not selected:
        return []

    bucket_size = max(
        0.5,
        axis_length / 200,
        median(min(item.x1 - item.x0, item.y1 - item.y0) for item, _gap in candidates),
    )
    buckets: dict[tuple[int, int], list[int]] = {}
    for index, (rectangle, _gap) in enumerate(candidates):
        x0 = math.floor(rectangle.x0 / bucket_size)
        x1 = math.floor(rectangle.x1 / bucket_size)
        y0 = math.floor(rectangle.y0 / bucket_size)
        y1 = math.floor(rectangle.y1 / bucket_size)
        for bucket_x in range(x0, x1 + 1):
            for bucket_y in range(y0, y1 + 1):
                buckets.setdefault((bucket_x, bucket_y), []).append(index)

    frontier = list(selected)
    while frontier:
        index = frontier.pop()
        rectangle = candidates[index][0]
        x0 = math.floor(rectangle.x0 / bucket_size) - 1
        x1 = math.floor(rectangle.x1 / bucket_size) + 1
        y0 = math.floor(rectangle.y0 / bucket_size) - 1
        y1 = math.floor(rectangle.y1 / bucket_size) + 1
        nearby = {
            candidate_index
            for bucket_x in range(x0, x1 + 1)
            for bucket_y in range(y0, y1 + 1)
            for candidate_index in buckets.get((bucket_x, bucket_y), ())
        }
        for candidate_index in nearby - selected:
            if segmented_rectangles_connected(rectangle, candidates[candidate_index][0]):
                selected.add(candidate_index)
                frontier.append(candidate_index)

    linked = sorted(
        (
            (candidates[index][0], color_positions[candidates[index][0].color])
            for index in selected
        ),
        key=lambda item: item[0].start,
    )
    visible: list[tuple[SegmentedGradientRect, float]] = []
    visible_buckets: dict[tuple[int, int], list[tuple[SegmentedGradientRect, float]]] = {}
    for rectangle, offset in reversed(linked):
        area = (rectangle.x1 - rectangle.x0) * (rectangle.y1 - rectangle.y0)
        bucket_keys = [
            (bucket_x, bucket_y)
            for bucket_x in range(
                math.floor(rectangle.x0 / bucket_size), math.floor(rectangle.x1 / bucket_size) + 1
            )
            for bucket_y in range(
                math.floor(rectangle.y0 / bucket_size), math.floor(rectangle.y1 / bucket_size) + 1
            )
        ]
        nearby = {
            item
            for bucket_key in bucket_keys
            for item in visible_buckets.get(bucket_key, ())
        }
        covered = any(
            max(0.0, min(rectangle.x1, later.x1) - max(rectangle.x0, later.x0))
            * max(0.0, min(rectangle.y1, later.y1) - max(rectangle.y0, later.y0))
            >= area * 0.96
            for later, _later_offset in nearby
        )
        if not covered:
            item = (rectangle, offset)
            visible.append(item)
            for bucket_key in bucket_keys:
                visible_buckets.setdefault(bucket_key, []).append(item)
    return sorted(visible, key=lambda item: item[0].start)


def annotate_segmented_gradient_link(fragment: str, gradient_id: str, offset: float, color: tuple[int, int, int, int]) -> str:
    attributes = (
        f' data-figurechange-gradient-link-group="{gradient_id}"'
        f' data-figurechange-gradient-offset="{offset:.8g}"'
        f' data-figurechange-gradient-original="#{color[0]:02X}{color[1]:02X}{color[2]:02X}"'
    )
    closing = fragment.rfind("/>")
    if closing >= 0:
        return fragment[:closing] + attributes + fragment[closing:]
    closing = fragment.rfind(">")
    return fragment if closing < 0 else fragment[:closing] + attributes + fragment[closing:]


def vectorize_svg_segmented_gradients(svg: str) -> tuple[str, int, int]:
    """Merge smoothly colored PDF rectangle strips into editable SVG gradients."""
    sequences: list[list[SegmentedGradientRect]] = []
    rectangles: list[SegmentedGradientRect] = []
    current: list[SegmentedGradientRect] = []
    for match in SVG_SOLID_SHAPE_TAG.finditer(svg):
        rectangle = parse_segmented_gradient_rect(match)
        if rectangle is not None:
            rectangles.append(rectangle)
        connected = bool(
            rectangle is not None
            and current
            and rectangle.preserved_attributes == current[-1].preserved_attributes
            and not svg[current[-1].end : rectangle.start].strip()
        )
        if rectangle is None or (current and not connected):
            if current:
                sequences.append(current)
            current = []
        if rectangle is not None:
            current.append(rectangle)
    if current:
        sequences.append(current)

    replacements: list[tuple[int, int, str]] = []
    definitions: list[str] = []
    linked_ranges: set[tuple[int, int]] = set()
    linked_count = 0
    gradient_index = 1
    for sequence in sequences:
        start = 0
        while start + 1 < len(sequence):
            relation = segmented_rect_relation(sequence[start], sequence[start + 1])
            if relation is None:
                start += 1
                continue
            end = start + 2
            while end < len(sequence) and segmented_rect_relation(sequence[end - 1], sequence[end]) == relation:
                end += 1
            run = sequence[start:end]
            while f'id="figurechange-pdf-segmented-gradient-{gradient_index}"' in svg:
                gradient_index += 1
            gradient_id = f"figurechange-pdf-segmented-gradient-{gradient_index}"
            built = build_segmented_gradient(run, relation[0], gradient_id)
            if built is None:
                start += 1
                continue
            replacement, definition = built
            replacements.append((run[0].start, run[-1].end, replacement))
            linked = [
                (rectangle, offset)
                for rectangle, offset in segmented_gradient_link_candidates(rectangles, run, relation[0])
                if (rectangle.start, rectangle.end) not in linked_ranges
            ]
            for rectangle, offset in linked:
                linked_ranges.add((rectangle.start, rectangle.end))
                replacements.append(
                    (
                        rectangle.start,
                        rectangle.end,
                        annotate_segmented_gradient_link(
                            svg[rectangle.start : rectangle.end], gradient_id, offset, rectangle.color
                        ),
                    )
                )
            linked_count += len(linked)
            definition = definition.replace(
                'data-figurechange-gradient-source="segmented-vector"',
                'data-figurechange-gradient-source="segmented-vector" '
                f'data-figurechange-gradient-linked-count="{len(linked)}"',
                1,
            )
            definitions.append(definition)
            gradient_index += 1
            start = end

    converted = svg
    for start, end, replacement in sorted(replacements, key=lambda item: item[0], reverse=True):
        converted = converted[:start] + replacement + converted[end:]
    if definitions:
        converted = inject_svg_definition(converted, "\n".join(definitions) + "\n")
    return converted, len(definitions), linked_count


def set_pdf_svg_page_size(svg: str, width: float, height: float) -> str:
    """Keep the original PDF point dimensions through browser-based SVG/PDF export."""
    root = re.search(r"<svg\b(?P<attributes>[^>]*)>", svg, re.I | re.S)
    if root is None:
        return svg
    attributes = [
        (name, value)
        for name, value in svg_attributes(root.group("attributes"))
        if name.lower() not in {"width", "height"}
    ]
    attributes.append(("width", f"{width:.8g}pt"))
    attributes.append(("height", f"{height:.8g}pt"))
    replacement = "<svg " + " ".join(
        f'{name}="{html.escape(value, quote=True)}"' for name, value in attributes
    ) + ">"
    return svg[: root.start()] + replacement + svg[root.end() :]


PDF_TEXT_TAG = re.compile(
    r"<(?P<tag>(?:[A-Za-z_][\w.-]*:)?(?:text|tspan))\b(?P<attributes>[^>]*)>",
    re.I | re.S,
)
PDF_FONT_FAMILY_ATTRIBUTE = re.compile(r"\bfont-family\s*=\s*(['\"])(?P<value>.*?)\1", re.I | re.S)
PDF_SUBSET_PREFIX = re.compile(r"^[A-Z]{6}\+")
PDF_FONT_ALIASES: dict[str, tuple[str, str | None, str | None]] = {
    "arialmt": ("Arial", None, None),
    "arialregular": ("Arial", None, None),
    "arialbold": ("Arial", "700", None),
    "arialboldmt": ("Arial", "700", None),
    "arialitalic": ("Arial", None, "italic"),
    "arialitalicmt": ("Arial", None, "italic"),
    "arialoblique": ("Arial", None, "italic"),
    "arialbolditalic": ("Arial", "700", "italic"),
    "arialbolditalicmt": ("Arial", "700", "italic"),
    "arialboldoblique": ("Arial", "700", "italic"),
    "arialnarrow": ("Arial Narrow", None, None),
    "arialnarrowmt": ("Arial Narrow", None, None),
    "arialnarrowbold": ("Arial Narrow", "700", None),
    "arialnarrowboldmt": ("Arial Narrow", "700", None),
    "arialnarrowitalic": ("Arial Narrow", None, "italic"),
    "arialnarrowitalicmt": ("Arial Narrow", None, "italic"),
    "arialnarrowbolditalic": ("Arial Narrow", "700", "italic"),
    "arialnarrowbolditalicmt": ("Arial Narrow", "700", "italic"),
    "timesnewromanpsmt": ("Times New Roman", None, None),
    "timesnewromanpsboldmt": ("Times New Roman", "700", None),
    "timesnewromanpsitalicmt": ("Times New Roman", None, "italic"),
    "timesnewromanpsbolditalicmt": ("Times New Roman", "700", "italic"),
    "helvetica": ("Helvetica", None, None),
    "helveticabold": ("Helvetica", "700", None),
    "helveticaoblique": ("Helvetica", None, "italic"),
    "helveticaboldoblique": ("Helvetica", "700", "italic"),
}


def strip_pdf_subset_prefix(name: str) -> str:
    return PDF_SUBSET_PREFIX.sub("", name.strip())


def pdf_font_alias(original: str) -> tuple[str, str | None, str | None] | None:
    name = strip_pdf_subset_prefix(original)
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    return PDF_FONT_ALIASES.get(key)


def css_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", " ")
        .replace("\n", " ")
        .replace("<", "\\3C ")
        .replace(">", "\\3E ")
    )
    return f'"{escaped}"'


def web_font_descriptor(data: bytes) -> tuple[str, str] | None:
    signature = data[:4]
    if signature in {b"\x00\x01\x00\x00", b"true", b"typ1", b"ttcf"}:
        return "font/ttf", "truetype"
    if signature == b"OTTO":
        return "font/otf", "opentype"
    if signature == b"wOFF":
        return "font/woff", "woff"
    if signature == b"wOF2":
        return "font/woff2", "woff2"
    return None


def inject_svg_definition(svg: str, markup: str) -> str:
    if not markup:
        return svg
    definitions = re.search(r"<defs\b[^>]*>", svg, re.I)
    if definitions:
        return svg[: definitions.end()] + "\n" + markup + svg[definitions.end() :]
    root = re.search(r"<svg\b[^>]*>", svg, re.I | re.S)
    if root:
        return svg[: root.end()] + "\n<defs>" + markup + "</defs>" + svg[root.end() :]
    return svg


def svg_font_families(svg: str) -> list[str]:
    families: list[str] = []
    seen: set[str] = set()
    for match in PDF_FONT_FAMILY_ATTRIBUTE.finditer(svg):
        family = html.unescape(match.group("value")).strip()
        if family and family not in seen:
            seen.add(family)
            families.append(family)
    return families


def embed_pdf_fonts(document: object, page: object, svg: str) -> tuple[str, int, int]:
    """Embed extractable PDF fonts while keeping every glyph as live SVG text."""
    used_families = svg_font_families(svg)
    assigned_families: set[str] = set()
    seen_xrefs: set[int] = set()
    rules: list[str] = []
    embedded_fonts = 0
    skipped_families: set[str] = set()
    embedded_bytes = 0
    emitted_rules: set[tuple[str, str, str, str]] = set()

    def append_rule(family: str, encoded: str, mime_type: str, format_name: str, weight: str | None = None, style: str | None = None) -> None:
        descriptor_weight = weight or "400"
        descriptor_style = style or "normal"
        key = (family, descriptor_weight, descriptor_style, encoded)
        if key in emitted_rules:
            return
        emitted_rules.add(key)
        rules.append(
            "@font-face{"
            f"font-family:{css_string(family)};"
            f"font-weight:{descriptor_weight};font-style:{descriptor_style};"
            f"src:url(data:{mime_type};base64,{encoded}) format({css_string(format_name)});"
            "font-display:block}"
        )

    for font in page.get_fonts(full=True):
        xref = int(font[0])
        base_name = str(font[3] or "").strip()
        if xref <= 0 or xref in seen_xrefs or not base_name:
            continue
        seen_xrefs.add(xref)
        exact = [family for family in used_families if family == base_name and family not in assigned_families]
        candidates = exact or [
            family
            for family in used_families
            if strip_pdf_subset_prefix(family) == strip_pdf_subset_prefix(base_name)
            and family not in assigned_families
        ]
        if not candidates:
            continue
        try:
            _extracted_name, _extension, _font_type, font_data = document.extract_font(xref)
        except Exception:
            skipped_families.update(candidates)
            continue
        descriptor = web_font_descriptor(font_data or b"")
        if descriptor is None or embedded_bytes + len(font_data) > MAX_EMBEDDED_FONT_BYTES_PER_PAGE:
            skipped_families.update(candidates)
            continue
        mime_type, format_name = descriptor
        encoded = base64.b64encode(font_data).decode("ascii")
        for family in candidates:
            append_rule(family, encoded, mime_type, format_name)
            alias = pdf_font_alias(family)
            if alias is not None:
                append_rule(alias[0], encoded, mime_type, format_name, alias[1], alias[2])
            assigned_families.add(family)
        if candidates:
            embedded_fonts += 1
            embedded_bytes += len(font_data)

    skipped_families.update(set(used_families) - assigned_families)
    if skipped_families:
        svg = add_pdf_font_fallbacks(svg, skipped_families)
    if rules:
        style = (
            '<style type="text/css" data-figurechange-pdf-fonts="embedded">'
            + "".join(rules)
            + "</style>"
        )
        svg = inject_svg_definition(svg, style)
    svg, _canonicalized_fonts = canonicalize_pdf_font_aliases(svg)
    return svg, embedded_fonts, len(skipped_families)


def compatible_pdf_font_family(original: str) -> tuple[str, str | None, str | None]:
    name = strip_pdf_subset_prefix(original)
    lowered = re.sub(r"[^a-z0-9]", "", name.lower())
    alias = pdf_font_alias(original)
    if alias is not None:
        canonical, weight, style = alias
        if canonical == "Arial Narrow":
            return '"Arial Narrow", Arial, sans-serif', weight, style
        if canonical == "Arial":
            return "Arial, Helvetica, sans-serif", weight, style
        if canonical == "Times New Roman":
            return '"Times New Roman", Times, serif', weight, style
        if canonical == "Helvetica":
            return "Helvetica, Arial, sans-serif", weight, style
    weight = "700" if "bold" in lowered else None
    style = "italic" if "italic" in lowered or "oblique" in lowered else None

    if "arialnarrow" in lowered:
        family = '"Arial Narrow", Arial, sans-serif'
    elif "arial" in lowered or "helvetica" in lowered or "nimbussans" in lowered:
        family = "Arial, Helvetica, sans-serif"
    elif "timesnewroman" in lowered or "timesroman" in lowered or "nimbusroman" in lowered:
        family = '"Times New Roman", Times, serif'
    elif "adobesong" in lowered or "simsun" in lowered or "songti" in lowered:
        family = '"Songti SC", SimSun, serif'
    elif "courier" in lowered or "nimbusmono" in lowered:
        family = '"Courier New", Courier, monospace'
    else:
        family = f"{css_string(name)}, sans-serif"
    return family, weight, style


def canonicalize_pdf_font_aliases(svg: str) -> tuple[str, int]:
    """Replace only known PDF/PostScript aliases while preserving their source names."""
    canonicalized_families: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        attributes = match.group("attributes")
        family_match = PDF_FONT_FAMILY_ATTRIBUTE.search(attributes)
        if family_match is None:
            return match.group(0)
        original = html.unescape(family_match.group("value")).strip()
        alias = pdf_font_alias(original)
        if alias is None:
            return match.group(0)
        family, weight, style = compatible_pdf_font_family(original)
        replacement = f'font-family="{html.escape(family, quote=True)}"'
        attributes = attributes[: family_match.start()] + replacement + attributes[family_match.end() :]
        if "data-figurechange-pdf-font-family" not in attributes:
            attributes += f' data-figurechange-pdf-font-family="{html.escape(original, quote=True)}"'
        if weight and not re.search(r"\bfont-weight\s*=", attributes, re.I):
            attributes += f' font-weight="{weight}"'
        if style and not re.search(r"\bfont-style\s*=", attributes, re.I):
            attributes += f' font-style="{style}"'
        canonicalized_families.add(original)
        return f'<{match.group("tag")}{attributes}>'

    return PDF_TEXT_TAG.sub(replace, svg), len(canonicalized_families)


def add_pdf_font_fallbacks(svg: str, unresolved_families: set[str]) -> str:
    def replace(match: re.Match[str]) -> str:
        attributes = match.group("attributes")
        family_match = PDF_FONT_FAMILY_ATTRIBUTE.search(attributes)
        if family_match is None:
            return match.group(0)
        original = html.unescape(family_match.group("value")).strip()
        if original not in unresolved_families:
            return match.group(0)
        fallback, weight, style = compatible_pdf_font_family(original)
        family = fallback if pdf_font_alias(original) is not None else f"{css_string(original)}, {fallback}"
        replacement = f'font-family="{html.escape(family, quote=True)}"'
        attributes = attributes[: family_match.start()] + replacement + attributes[family_match.end() :]
        if "data-figurechange-pdf-font-family" not in attributes:
            attributes += f' data-figurechange-pdf-font-family="{html.escape(original, quote=True)}"'
        if weight and not re.search(r"\bfont-weight\s*=", attributes, re.I):
            attributes += f' font-weight="{weight}"'
        if style and not re.search(r"\bfont-style\s*=", attributes, re.I):
            attributes += f' font-style="{style}"'
        return f'<{match.group("tag")}{attributes}>'

    return PDF_TEXT_TAG.sub(replace, svg)


def normalize_pdf_fonts_for_system(svg: str) -> tuple[str, int]:
    """Use installed font families without changing SVG text content into paths."""
    normalized_families: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        attributes = match.group("attributes")
        family_match = PDF_FONT_FAMILY_ATTRIBUTE.search(attributes)
        if family_match is None:
            return match.group(0)
        original = html.unescape(family_match.group("value")).strip()
        family, weight, style = compatible_pdf_font_family(original)
        replacement = f'font-family="{html.escape(family, quote=True)}"'
        attributes = attributes[: family_match.start()] + replacement + attributes[family_match.end() :]
        if "data-figurechange-pdf-font-family" not in attributes:
            attributes += f' data-figurechange-pdf-font-family="{html.escape(original, quote=True)}"'
        if weight and not re.search(r"\bfont-weight\s*=", attributes, re.I):
            attributes += f' font-weight="{weight}"'
        if style and not re.search(r"\bfont-style\s*=", attributes, re.I):
            attributes += f' font-style="{style}"'
        normalized_families.add(original)
        return f'<{match.group("tag")}{attributes}>'

    return PDF_TEXT_TAG.sub(replace, svg), len(normalized_families)


def parse_svg_length(value: str | None) -> float | None:
    match = re.fullmatch(r"\s*([-+]?\d*\.?\d+)\s*(px|pt|pc|in|cm|mm|q)?\s*", value or "", re.I)
    if not match:
        return None
    factors = {
        "px": 1.0,
        "pt": 96 / 72,
        "pc": 16.0,
        "in": 96.0,
        "cm": 96 / 2.54,
        "mm": 96 / 25.4,
        "q": 96 / 101.6,
    }
    return float(match.group(1)) * factors[(match.group(2) or "px").lower()]


def svg_canvas_size(data: bytes) -> tuple[float, float]:
    root = ET.fromstring(data.decode("utf-8-sig"))
    view_box = [float(item) for item in re.split(r"[\s,]+", root.get("viewBox", "").strip()) if item]
    view_width = view_box[2] if len(view_box) == 4 and view_box[2] > 0 else None
    view_height = view_box[3] if len(view_box) == 4 and view_box[3] > 0 else None
    width = parse_svg_length(root.get("width")) or view_width or 1000.0
    height = parse_svg_length(root.get("height")) or view_height or 700.0
    if not math.isfinite(width) or not math.isfinite(height) or width <= 0 or height <= 0:
        raise ValueError("SVG 画布尺寸无效")
    if width > 20_000 or height > 20_000:
        raise ValueError("渐变 PDF 导出的单边画布上限为 20000 px")
    return width, height


def find_chromium() -> Path | None:
    configured = os.environ.get("FIGURECHANGE_CHROMIUM", "").strip().strip("\"'")
    if configured:
        candidate = Path(os.path.expandvars(configured)).expanduser()
        if candidate.is_file():
            return candidate.resolve()

    names = (
        ("chrome.exe", "msedge.exe", "brave.exe", "chromium.exe")
        if os.name == "nt"
        else ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser")
    )
    for name in names:
        found = shutil.which(name)
        if found:
            return Path(found)
    if os.name == "nt":
        roots = [os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")]
        suffixes = (
            Path("Google/Chrome/Application/chrome.exe"),
            Path("Microsoft/Edge/Application/msedge.exe"),
            Path("BraveSoftware/Brave-Browser/Application/brave.exe"),
            Path("Chromium/Application/chrome.exe"),
        )
        for root in filter(None, roots):
            for suffix in suffixes:
                candidate = Path(root) / suffix
                if candidate.is_file():
                    return candidate
    elif sys.platform == "darwin":
        application_roots = (Path("/Applications"), Path.home() / "Applications")
        application_suffixes = (
            Path("Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
            Path("Chromium.app/Contents/MacOS/Chromium"),
            Path("Brave Browser.app/Contents/MacOS/Brave Browser"),
        )
        for root in application_roots:
            for suffix in application_suffixes:
                candidate = root / suffix
                if candidate.is_file():
                    return candidate
    return None


def chromium_svg_to_pdf(data: bytes) -> bytes:
    browser = CHROMIUM_EXECUTABLE or find_chromium()
    if browser is None:
        raise RuntimeError("渐变或嵌入字体 PDF 导出需要本机安装 Chrome、Edge 或 Chromium；SVG 导出仍可正常使用")
    width, height = svg_canvas_size(data)
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    temp_name = tempfile.mkdtemp(prefix="figurechange-gradient-pdf-")
    try:
        temp = Path(temp_name)
        source = temp / "source.svg"
        wrapper = temp / "wrapper.html"
        output = temp / "output.pdf"
        source.write_bytes(data)
        wrapper.write_text(
            "<!doctype html><meta charset=\"utf-8\"><style>"
            f"@page{{size:{width:.6f}px {height:.6f}px;margin:0}}"
            f"html,body{{width:{width:.6f}px;height:{height:.6f}px;margin:0;overflow:hidden;background:white}}"
            f"img{{display:block;width:{width:.6f}px;height:{height:.6f}px}}"
            "</style><img src=\"source.svg\" alt=\"\">",
            encoding="utf-8",
        )
        command = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--disable-background-networking",
            "--disable-extensions",
            "--disable-crash-reporter",
            "--no-first-run",
            "--no-default-browser-check",
            "--allow-file-access-from-files",
            f"--user-data-dir={temp / 'profile'}",
            f"--print-to-pdf={output}",
            "--no-pdf-header-footer",
            wrapper.as_uri(),
        ]
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=REQUEST_TIMEOUT_SECONDS,
            creationflags=creation_flags,
        )
        if completed.returncode or not output.is_file():
            detail = (completed.stderr or completed.stdout or "Chrome/Edge 未生成 PDF").strip().splitlines()[-1]
            raise RuntimeError(detail[:300])
        pdf = output.read_bytes()
        if not pdf.startswith(b"%PDF-"):
            raise RuntimeError("Chrome/Edge 返回了无效 PDF")
        return pdf
    finally:
        shutil.rmtree(temp_name, ignore_errors=True)


def process_is_running(pid: object) -> bool:
    try:
        numeric_pid = int(pid)
    except (TypeError, ValueError):
        return False
    if numeric_pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, numeric_pid)
            if not handle:
                return False
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        except (AttributeError, OSError):
            return False
    try:
        os.kill(numeric_pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def local_health_payload(port: int, timeout: float = 0.6) -> dict[str, object] | None:
    """Read the loopback health endpoint without consulting system proxy settings."""
    connection = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        connection.request(
            "GET",
            "/api/health",
            headers={
                "Host": f"{HOST}:{port}",
                "Connection": "close",
            },
        )
        response = connection.getresponse()
        data = response.read()
        if response.status != 200:
            return None
        payload = json.loads(data.decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def local_port_accepts_connections(port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def local_health_diagnostic(port: int, timeout: float = 2.0) -> str:
    connection = http.client.HTTPConnection(HOST, port, timeout=timeout)
    try:
        connection.request(
            "GET",
            "/api/health",
            headers={"Host": f"{HOST}:{port}", "Connection": "close"},
        )
        response = connection.getresponse()
        data = response.read(256)
        return f"httpStatus={response.status}, bytes={len(data)}"
    except (OSError, http.client.HTTPException) as error:
        detail = str(error).replace("\r", " ").replace("\n", " ")
        return f"{type(error).__name__}: {detail[:160]}"
    finally:
        connection.close()


def read_server_lock(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def server_lock_identity(payload: dict[str, object]) -> tuple[object, ...]:
    return (
        payload.get("pid"),
        payload.get("port"),
        payload.get("version"),
        payload.get("editorSha256"),
        payload.get("instanceId"),
        payload.get("started"),
    )


def remove_server_lock_if_matches(path: Path, payload: dict[str, object]) -> None:
    current = read_server_lock(path)
    if current and server_lock_identity(current) != server_lock_identity(payload):
        return
    try:
        path.unlink()
    except OSError:
        pass


def server_url_from_lock_payload(
    payload: dict[str, object],
    expected_editor_sha256: str,
) -> str | None:
    try:
        port = int(payload.get("port", 0))
        expected_pid = int(payload.get("pid", 0))
    except (TypeError, ValueError):
        return None
    instance_id = str(payload.get("instanceId") or "")
    if (
        payload.get("version") != APP_VERSION
        or payload.get("editorSha256") != expected_editor_sha256
        or not instance_id
        or expected_pid <= 0
        or not (1 <= port <= 65535)
    ):
        return None
    return existing_server_url(
        port,
        expected_editor_sha256,
        expected_pid=expected_pid,
        expected_instance_id=instance_id,
    )


def existing_server_from_lock(
    root: Path,
    expected_editor_sha256: str,
    *,
    wait_for_startup: bool = True,
    remove_stale: bool = True,
) -> str | None:
    lock_path = root / SERVER_LOCK_NAME
    payload = read_server_lock(lock_path)
    if not payload:
        if remove_stale and lock_path.exists():
            remove_server_lock_if_matches(lock_path, payload)
        return None

    existing = server_url_from_lock_payload(payload, expected_editor_sha256)
    if existing:
        return existing

    try:
        age = max(0.0, time.time() - float(payload.get("started", 0)))
    except (TypeError, ValueError):
        age = SERVER_LOCK_STARTUP_GRACE_SECONDS + 1
    should_wait = (
        wait_for_startup
        and age <= SERVER_LOCK_STARTUP_GRACE_SECONDS
        and process_is_running(payload.get("pid"))
    )
    deadline = time.monotonic() + (SERVER_LOCK_REUSE_WAIT_SECONDS if should_wait else 0)
    while time.monotonic() < deadline:
        time.sleep(SERVER_LOCK_POLL_SECONDS)
        current = read_server_lock(lock_path)
        if not current:
            return None
        payload = current
        existing = server_url_from_lock_payload(payload, expected_editor_sha256)
        if existing:
            return existing

    if remove_stale:
        try:
            locked_port = int(payload.get("port", 0))
            locked_pid = int(payload.get("pid", 0))
        except (TypeError, ValueError):
            locked_port = 0
            locked_pid = 0
        lock_matches_current_release = (
            payload.get("version") == APP_VERSION
            and payload.get("editorSha256") == expected_editor_sha256
            and bool(payload.get("instanceId"))
            and locked_pid > 0
            and 1 <= locked_port <= 65535
        )
        if (
            lock_matches_current_release
            and process_is_running(locked_pid)
            and local_port_accepts_connections(locked_port)
        ):
            raise RuntimeError(
                "An existing Figurechange process is listening on "
                f"{HOST}:{locked_port} but its health check did not answer. "
                "Close the earlier Figurechange window, then start it again."
            )
        remove_server_lock_if_matches(lock_path, payload)
    return None


def claim_server_lock(root: Path, port: int, expected_editor_sha256: str) -> Path:
    lock_path = root / SERVER_LOCK_NAME
    descriptor = None
    for _attempt in range(3):
        try:
            descriptor = os.open(
                str(lock_path),
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                0o600,
            )
            break
        except FileExistsError:
            existing = existing_server_from_lock(
                root,
                expected_editor_sha256,
                wait_for_startup=True,
                remove_stale=True,
            )
            if existing:
                raise ExistingServerError(existing)
        except OSError as error:
            raise RuntimeError(f"Cannot create the Figurechange server lock: {error}") from error
    if descriptor is None:
        raise RuntimeError("Figurechange could not acquire its server lock.")
    payload = {
        "pid": os.getpid(),
        "port": port,
        "version": APP_VERSION,
        "editorSha256": EDITOR_SHA256,
        "instanceId": SERVER_INSTANCE_ID,
        "started": time.time(),
    }
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=True)
        handle.write("\n")
    return lock_path


def release_server_lock(path: Path | None) -> None:
    if path is None:
        return
    payload = read_server_lock(path)
    if payload.get("pid") == os.getpid() and payload.get("instanceId") == SERVER_INSTANCE_ID:
        try:
            path.unlink()
        except OSError:
            pass


class LocalThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request: object, client_address: object) -> None:
        _error_type, error, _traceback = sys.exc_info()
        if isinstance(error, (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def enqueue_request_log(line: str) -> None:
    try:
        REQUEST_LOG_QUEUE.put_nowait(line)
    except queue.Full:
        pass


def request_log_worker() -> None:
    while True:
        line = REQUEST_LOG_QUEUE.get()
        if line is None:
            return
        try:
            if OUTPUT_LOG_HANDLE is not None:
                with OUTPUT_WRITE_LOCK:
                    OUTPUT_LOG_HANDLE.write(line + "\n")
                    OUTPUT_LOG_HANDLE.flush()
            else:
                sys.__stderr__.write(line + "\n")
                sys.__stderr__.flush()
        except (OSError, ValueError):
            pass


class PaletteMapperHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FigurePaletteMapper/1.0"

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(REQUEST_TIMEOUT_SECONDS)

    def log_message(self, format_string: str, *args: object) -> None:
        try:
            message = format_string % args
        except (TypeError, ValueError):
            message = format_string
        message = re.sub(r"(token=)[^&\s]+", r"\1<redacted>", message)
        enqueue_request_log(
            f"{self.address_string()} - - [{self.log_date_time_string()}] {message}"
        )

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.headers.get("Origin") == "null":
            self.send_header("Access-Control-Allow-Origin", "null")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Figurechange-Token")
            self.send_header(
                "Access-Control-Expose-Headers",
                "X-PDF-Page, X-PDF-Page-Count, X-PDF-Embedded-Images, "
                "X-PDF-Vectorized-Gradients, X-PDF-Vectorized-Gradient-Masks, "
                "X-PDF-Vectorized-Segmented-Gradients, X-PDF-Linked-Gradient-Elements, "
                "X-PDF-Import-Mode, X-PDF-Live-Text, X-PDF-Text-Elements, "
                "X-PDF-Embedded-Fonts, X-PDF-Skipped-Fonts, X-PDF-Normalized-Fonts, "
                "X-Figurechange-PDF-Engine",
            )
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            self.send_header("Vary", "Origin")
        else:
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self' blob: data:; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; "
            "connect-src 'self'; object-src 'none'; frame-ancestors 'none'",
        )
        super().end_headers()

    def request_host_allowed(self) -> bool:
        raw_host = self.headers.get("Host", "")
        try:
            parsed = urllib.parse.urlsplit(f"//{raw_host}")
            port = parsed.port
        except ValueError:
            return False
        return (
            parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            and (port is None or port == self.server.server_port)
        )

    def request_origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        if origin == "null":
            return True
        try:
            parsed = urllib.parse.urlsplit(origin)
            port = parsed.port or (80 if parsed.scheme == "http" else 443)
        except ValueError:
            return False
        return (
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
            and port == self.server.server_port
        )

    def api_request_allowed(self) -> bool:
        if not self.request_host_allowed():
            self.send_json({"error": "invalid-host", "message": "请求主机无效"}, status=421)
            return False
        if not self.request_origin_allowed():
            self.send_json({"error": "invalid-origin", "message": "请求来源无效"}, status=403)
            return False
        supplied_token = self.headers.get("X-Figurechange-Token", "")
        if not secrets.compare_digest(supplied_token, SESSION_TOKEN):
            self.send_json({"error": "invalid-token", "message": "请通过 Figurechange 启动器重新打开编辑器"}, status=403)
            return False
        return True

    def content_type_is(self, expected: str) -> bool:
        actual = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if actual == expected:
            return True
        self.send_json({"error": "unsupported-media-type", "message": f"请求类型必须为 {expected}"}, status=415)
        return False

    def do_OPTIONS(self) -> None:
        if self.request_host_allowed() and self.headers.get("Origin") == "null":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(403)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if not self.request_host_allowed():
            self.send_json({"error": "invalid-host"}, status=421)
            return
        if parsed.path == "/api/health":
            browser = CHROMIUM_EXECUTABLE
            active_tasks, peak_tasks = pymupdf_stats()
            self.send_json(
                {
                    "ok": True,
                    "service": SERVER_MARKER,
                    "version": APP_VERSION,
                    "token": SESSION_TOKEN,
                    "editorSha256": EDITOR_SHA256,
                    "serverPid": os.getpid(),
                    "instanceId": SERVER_INSTANCE_ID,
                    "chromiumAvailable": browser is not None,
                    "chromiumExecutable": browser.name if browser else "",
                    "pymupdfWorkerCount": 1,
                    "pymupdfActiveTasks": active_tasks,
                    "pymupdfPeakConcurrency": peak_tasks,
                }
            )
            return
        if parsed.path == "/api/pdf/page":
            if not self.api_request_allowed():
                return
            self.send_pdf_page(urllib.parse.parse_qs(parsed.query))
            return
        if parsed.path == "/":
            self.send_response(302)
            self.send_header("Location", f"/figure_palette_mapper.html?token={urllib.parse.quote(SESSION_TOKEN)}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parsed.path != "/figure_palette_mapper.html":
            self.send_json({"error": "not-found"}, status=404)
            return
        if not EDITOR_REQUEST_EVENT.is_set():
            EDITOR_REQUEST_EVENT.set()
            enqueue_request_log(
                "[{0}] Browser reached the Figurechange editor through {1}.".format(
                    time.strftime("%Y-%m-%d %H:%M:%S"),
                    self.headers.get("Host", "loopback"),
                )
            )
        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if not self.api_request_allowed():
            return
        if parsed.path == "/api/shutdown":
            self.send_json({"ok": True, "message": "Figurechange service is stopping."})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if parsed.path == "/api/pdf/open":
            self.open_pdf(urllib.parse.parse_qs(parsed.query))
            return
        if parsed.path == "/api/svg-to-pdf":
            self.convert_svg_to_pdf()
            return
        self.send_json({"error": "unknown-endpoint"}, status=404)

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if not self.api_request_allowed():
            return
        if parsed.path != "/api/pdf/document":
            self.send_json({"error": "unknown-endpoint"}, status=404)
            return
        document_id = urllib.parse.parse_qs(parsed.query).get("id", [""])[0]
        with DOCUMENT_LOCK:
            DOCUMENTS.pop(document_id, None)
        self.send_json({"ok": True})

    def read_body(self, limit: int) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            self.send_json({"error": "empty-body", "message": "没有收到文件内容"}, status=400)
            return None
        if length > limit:
            self.send_json({"error": "file-too-large", "message": "文件超过本地转换上限"}, status=413)
            return None
        return self.rfile.read(length)

    def open_pdf(self, query: dict[str, list[str]]) -> None:
        if not self.content_type_is("application/pdf"):
            return
        data = self.read_body(MAX_PDF_BYTES)
        if data is None:
            return
        if not data.lstrip().startswith(b"%PDF-"):
            self.send_json({"error": "invalid-pdf", "message": "文件不是有效 PDF"}, status=422)
            return

        def inspect_pdf():
            with fitz.open(stream=data, filetype="pdf") as document:
                return bool(document.needs_pass), document.page_count

        try:
            needs_pass, page_count = run_pymupdf_task(inspect_pdf)
            if page_count < 1:
                raise ValueError("empty PDF")
        except ConversionBusyError:
            self.send_json({"error": "server-busy", "message": "PDF 转换队列繁忙，请稍后重试"}, status=429)
            return
        except Exception as error:
            self.send_json({"error": "invalid-pdf", "message": f"无法读取 PDF：{error}"}, status=422)
            return
        if needs_pass:
            self.send_json({"error": "encrypted-pdf", "message": "暂不支持需要密码的 PDF"}, status=422)
            return

        document_id = secrets.token_urlsafe(18)
        filename = query.get("filename", ["figure.pdf"])[0]
        filename = Path(filename).name or "figure.pdf"
        with DOCUMENT_LOCK:
            DOCUMENTS[document_id] = {
                "data": data,
                "filename": filename,
                "page_count": page_count,
                "touched": time.time(),
            }
            prune_documents_locked()
        self.send_json({"documentId": document_id, "fileName": filename, "pageCount": page_count})

    def send_pdf_page(self, query: dict[str, list[str]]) -> None:
        document_id = query.get("id", [""])[0]
        import_mode = query.get("mode", ["embedded-fonts"])[0]
        if import_mode not in PDF_IMPORT_MODES:
            self.send_json({"error": "invalid-import-mode", "message": "PDF 导入模式无效"}, status=400)
            return
        try:
            page_number = int(query.get("page", ["1"])[0])
        except ValueError:
            page_number = 0
        with DOCUMENT_LOCK:
            stored = DOCUMENTS.get(document_id)
            if stored:
                stored["touched"] = time.time()
                DOCUMENTS.move_to_end(document_id)
        if not stored:
            self.send_json({"error": "document-expired", "message": "PDF 会话已过期，请重新导入"}, status=404)
            return
        page_count = int(stored["page_count"])
        pdf_data = stored["data"]
        if page_number < 1 or page_number > page_count:
            self.send_json({"error": "invalid-page", "message": "PDF 页码超出范围"}, status=400)
            return

        def convert_page():
            with fitz.open(stream=pdf_data, filetype="pdf") as document:
                page = document.load_page(page_number - 1)
                svg = page.get_svg_image(text_as_path=False)
                page_width = page.rect.width
                page_height = page.rect.height
                if import_mode == "embedded-fonts":
                    svg, embedded_fonts, skipped_fonts = embed_pdf_fonts(document, page, svg)
                    normalized_fonts = 0
                else:
                    svg, normalized_fonts = normalize_pdf_fonts_for_system(svg)
                    embedded_fonts = 0
                    skipped_fonts = 0
            svg = set_pdf_svg_page_size(svg, page_width, page_height)
            svg, image_gradients, vectorized_masks = vectorize_svg_gradient_images(svg)
            svg, segmented_gradients, linked_gradient_elements = vectorize_svg_segmented_gradients(svg)
            vectorized_gradients = image_gradients + segmented_gradients
            text_elements = len(re.findall(r"<(?:[A-Za-z_][\w.-]*:)?text\b", svg, re.I))
            return (
                svg.encode("utf-8"),
                svg,
                vectorized_gradients,
                vectorized_masks,
                segmented_gradients,
                linked_gradient_elements,
                text_elements,
                embedded_fonts,
                skipped_fonts,
                normalized_fonts,
            )

        try:
            (
                payload,
                svg,
                vectorized_gradients,
                vectorized_masks,
                segmented_gradients,
                linked_gradient_elements,
                text_elements,
                embedded_fonts,
                skipped_fonts,
                normalized_fonts,
            ) = run_pymupdf_task(convert_page)
        except ConversionBusyError:
            self.send_json({"error": "server-busy", "message": "PDF 转换队列繁忙，请稍后重试"}, status=429)
            return
        except Exception as error:
            self.send_json({"error": "conversion-failed", "message": f"PDF 页面转换失败：{error}"}, status=500)
            return
        self.send_bytes(
            payload,
            "image/svg+xml; charset=utf-8",
            extra_headers={
                "X-PDF-Page": str(page_number),
                "X-PDF-Page-Count": str(page_count),
                "X-PDF-Embedded-Images": str(len(re.findall(r"<image\b", svg, re.I))),
                "X-PDF-Vectorized-Gradients": str(vectorized_gradients),
                "X-PDF-Vectorized-Gradient-Masks": str(vectorized_masks),
                "X-PDF-Vectorized-Segmented-Gradients": str(segmented_gradients),
                "X-PDF-Linked-Gradient-Elements": str(linked_gradient_elements),
                "X-PDF-Import-Mode": import_mode,
                "X-PDF-Live-Text": "true",
                "X-PDF-Text-Elements": str(text_elements),
                "X-PDF-Embedded-Fonts": str(embedded_fonts),
                "X-PDF-Skipped-Fonts": str(skipped_fonts),
                "X-PDF-Normalized-Fonts": str(normalized_fonts),
            },
        )

    def convert_svg_to_pdf(self) -> None:
        if not self.content_type_is("image/svg+xml"):
            return
        data = self.read_body(MAX_SVG_BYTES)
        if data is None:
            return
        try:
            external_reference = unsafe_svg_reference(data)
        except ValueError as error:
            self.send_json({"error": "invalid-svg", "message": str(error)}, status=422)
            return
        if external_reference:
            self.send_json(
                {
                    "error": "external-resource",
                    "message": "SVG 含未嵌入的外部资源；请先嵌入图片、字体或符号后再导出 PDF",
                },
                status=422,
            )
            return
        if svg_has_gradient(data) or svg_has_embedded_font(data):
            if not BROWSER_EXPORT_SEMAPHORE.acquire(blocking=False):
                self.send_json({"error": "server-busy", "message": "PDF 导出任务繁忙，请稍后重试"}, status=429)
                return
            try:
                pdf = chromium_svg_to_pdf(data)
                conversion_engine = "chromium-gradient" if svg_has_gradient(data) else "chromium-font"
            except Exception as error:
                self.send_json({"error": "conversion-failed", "message": f"SVG 转 PDF 失败：{error}"}, status=422)
                return
            finally:
                BROWSER_EXPORT_SEMAPHORE.release()
        else:
            def convert_svg():
                with fitz.open(stream=data, filetype="svg") as svg_document:
                    return svg_document.convert_to_pdf()

            try:
                pdf = run_pymupdf_task(convert_svg)
                conversion_engine = "pymupdf"
            except ConversionBusyError:
                self.send_json({"error": "server-busy", "message": "PDF 转换队列繁忙，请稍后重试"}, status=429)
                return
            except Exception as error:
                self.send_json({"error": "conversion-failed", "message": f"SVG 转 PDF 失败：{error}"}, status=422)
                return
        self.send_bytes(pdf, "application/pdf", extra_headers={"X-Figurechange-PDF-Engine": conversion_engine})

    def send_json(self, value: dict[str, object], status: int = 200) -> None:
        self.send_bytes(
            json.dumps(value, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            status=status,
        )

    def send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = 200,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass


def existing_server_url(
    port: int,
    expected_editor_sha256: str,
    *,
    expected_pid: int | None = None,
    expected_instance_id: str | None = None,
) -> str | None:
    payload = local_health_payload(port)
    if (
        payload
        and payload.get("service") == SERVER_MARKER
        and payload.get("editorSha256") == expected_editor_sha256
        and (expected_pid is None or payload.get("serverPid") == expected_pid)
        and (
            expected_instance_id is None
            or payload.get("instanceId") == expected_instance_id
        )
        and payload.get("token")
    ):
        token = urllib.parse.quote(str(payload["token"]))
        return f"http://{BROWSER_HOST}:{port}/figure_palette_mapper.html?token={token}"
    return None


def open_browser(url: str) -> bool:
    try:
        if webbrowser.open(url):
            return True
    except Exception:
        pass

    if os.name == "nt":
        try:
            os.startfile(url)
            return True
        except OSError:
            pass
    return False


def open_chromium_without_proxy(browser: Path | None, url: str) -> bool:
    global FALLBACK_BROWSER_PROCESS, FALLBACK_BROWSER_PROFILE
    if browser is None:
        return False
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    profile = None
    try:
        profile = Path(tempfile.mkdtemp(prefix="figurechange-local-browser-"))
        FALLBACK_BROWSER_PROCESS = subprocess.Popen(
            [
                str(browser),
                f"--user-data-dir={profile}",
                "--proxy-server=direct://",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                f"--app={url}",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
        )
        FALLBACK_BROWSER_PROFILE = profile
        return True
    except OSError:
        if profile is not None:
            shutil.rmtree(profile, ignore_errors=True)
        return False


def cleanup_fallback_browser() -> None:
    global FALLBACK_BROWSER_PROCESS, FALLBACK_BROWSER_PROFILE
    process = FALLBACK_BROWSER_PROCESS
    profile = FALLBACK_BROWSER_PROFILE
    FALLBACK_BROWSER_PROCESS = None
    FALLBACK_BROWSER_PROFILE = None
    if process is not None and process.poll() is None:
        try:
            process.terminate()
            process.wait(timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            try:
                process.kill()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                pass
    if profile is not None:
        shutil.rmtree(profile, ignore_errors=True)


def open_browser_when_ready(port: int, url: str, browser: Path | None) -> None:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        health = local_health_payload(port, timeout=0.75)
        if (
            health
            and health.get("serverPid") == os.getpid()
            and health.get("instanceId") == SERVER_INSTANCE_ID
        ):
            print(
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                f"Local service self-check passed on {HOST}:{port}.",
                flush=True,
            )
            open_browser(url)
            if EDITOR_REQUEST_EVENT.wait(10):
                return
            print(
                "[WARNING] The default browser did not reach the local editor. "
                "Retrying in an isolated local Chromium window without a proxy.",
                flush=True,
            )
            if open_chromium_without_proxy(browser, url) and EDITOR_REQUEST_EVENT.wait(10):
                return
            fallback = url.replace(f"http://{BROWSER_HOST}:", f"http://{HOST}:", 1)
            print(
                "[ERROR] BROWSER_LOOPBACK_UNREACHABLE: Figurechange itself is healthy, "
                "but the browser did not connect. Check browser/VPN/proxy loopback rules.",
                flush=True,
            )
            print(f"Open manually: {url}", flush=True)
            print(f"Alternate address: {fallback}", flush=True)
            return
        time.sleep(0.1)
    print(
        "[ERROR] LOCAL_SERVICE_SELF_TEST_FAILED: The server bound a port but did not "
        "answer its own direct loopback health check. "
        f"tcpConnect={local_port_accepts_connections(port)}, "
        f"httpProbe={local_health_diagnostic(port)}, "
        f"host={HOST}, port={port}, pid={os.getpid()}.",
        flush=True,
    )


def configure_output_log(path: Path) -> None:
    global OUTPUT_LOG_HANDLE
    resolved = path.expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_LOG_HANDLE = open(resolved, "a", encoding="utf-8", buffering=1)
    sys.stdout = TeeOutput(OUTPUT_LOG_HANDLE, sys.stdout)
    sys.stderr = TeeOutput(OUTPUT_LOG_HANDLE, sys.stderr)
    print(
        "\n[{0}] Figurechange {1} local service starting.".format(
            time.strftime("%Y-%m-%d %H:%M:%S"), APP_VERSION
        ),
        flush=True,
    )


def main() -> int:
    global CHROMIUM_EXECUTABLE, EDITOR_SHA256
    parser = argparse.ArgumentParser(description="Serve the local SVG/PDF palette mapper")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--log-file", type=Path)
    args = parser.parse_args()

    if args.log_file:
        configure_output_log(args.log_file)

    root = args.root.resolve()
    editor_path = root / "figure_palette_mapper.html"
    if not editor_path.is_file():
        raise RuntimeError(f"Editor HTML was not found: {editor_path}")
    EDITOR_SHA256 = hashlib.sha256(editor_path.read_bytes()).hexdigest()

    existing = existing_server_from_lock(root, EDITOR_SHA256) or next(
        (
            url
            for candidate_port in range(args.port, args.port + 20)
            if (url := existing_server_url(candidate_port, EDITOR_SHA256))
        ),
        None,
    )
    if existing:
        if not args.no_browser:
            open_browser(existing)
        return 0

    CHROMIUM_EXECUTABLE = find_chromium()
    handler = lambda *handler_args, **kwargs: PaletteMapperHandler(  # noqa: E731
        *handler_args, directory=str(root), **kwargs
    )
    server = None
    for port in range(args.port, args.port + 20):
        try:
            server = LocalThreadingHTTPServer((HOST, port), handler)
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError("No free local port is available")

    server_lock = None
    try:
        server_lock = claim_server_lock(root, server.server_port, EDITOR_SHA256)
    except ExistingServerError as error:
        server.server_close()
        if not args.no_browser:
            open_browser(error.url)
        return 0
    except RuntimeError:
        server.server_close()
        raise

    token = urllib.parse.quote(SESSION_TOKEN)
    url = f"http://{BROWSER_HOST}:{server.server_port}/figure_palette_mapper.html?token={token}"
    print(f"Palette mapper: {url}", flush=True)
    print("Keep this window open while editing PDF files. Press Ctrl+C to stop.", flush=True)
    browser = CHROMIUM_EXECUTABLE
    if browser:
        print(f"PDF export engine: {browser.name}", flush=True)
    else:
        print(
            "PDF export warning: gradient and embedded-font export needs Chrome, Edge, Brave, "
            "Chromium, or FIGURECHANGE_CHROMIUM.",
            flush=True,
        )
    request_log_thread = threading.Thread(
        target=request_log_worker,
        daemon=True,
        name="Figurechange-request-log",
    )
    request_log_thread.start()
    if not args.no_browser:
        threading.Thread(
            target=open_browser_when_ready,
            args=(server.server_port, url, browser),
            daemon=True,
            name="Figurechange-browser-launch",
        ).start()
    janitor_stop = threading.Event()
    janitor_thread = threading.Thread(target=document_janitor, args=(janitor_stop,), daemon=True)
    janitor_thread.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        janitor_stop.set()
        server.server_close()
        janitor_thread.join(timeout=1)
        cleanup_fallback_browser()
        try:
            REQUEST_LOG_QUEUE.put_nowait(None)
        except queue.Full:
            pass
        request_log_thread.join(timeout=0.5)
        if sys.version_info >= (3, 9):
            PYMUPDF_EXECUTOR.shutdown(wait=True, cancel_futures=True)
        else:
            PYMUPDF_EXECUTOR.shutdown(wait=True)
        release_server_lock(server_lock)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"[ERROR] SERVER_START_FAILED: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1)
