from __future__ import annotations

import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EXTRACTOR_PATH = ROOT / "analysis" / "ghidra" / "extract_clickable_regions.py"
DEFAULT_BINARY = ROOT / "data" / "crimepack" / "Crime Patrol" / "CP.exe"
OUT_BASE = ROOT / "data" / "crimepatrol"
FPS = 23.9777


def load_extractor():
    spec = importlib.util.spec_from_file_location("crimepatrol_extract", EXTRACTOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load extractor from {EXTRACTOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ms_from_frame(frame: int) -> int:
    return int(round(frame * 1000.0 / FPS))


def set_time(node: ET.Element, tag: str, ms_total: int, frame: int) -> None:
    child = ET.SubElement(node, tag)
    minutes, rem = divmod(ms_total, 60_000)
    seconds, ms = divmod(rem, 1000)
    child.set("min", str(minutes))
    child.set("second", str(seconds))
    child.set("ms", str(ms))
    child.set("frame", str(frame))


def sanitize(name: str) -> str:
    name = name.lower()
    name = re.sub(r"[^a-z0-9]+", "_", name)
    return name.strip("_")


def failure_clip_to_death_name(path: str) -> str:
    stem = sanitize(Path(path).with_suffix("").as_posix())
    return f"death_{stem}"


def build_death_chapter(failure_clip: str) -> ET.Element:
    chapter = ET.Element("chapter", {"name": failure_clip_to_death_name(failure_clip)})
    timeline = ET.SubElement(chapter, "timeline")
    set_time(timeline, "timestart", 0, 0)
    set_time(timeline, "timeend", 1, 0)
    params = ET.SubElement(chapter, "params")
    ET.SubElement(params, "int", {"key": "kills_player", "value": "1"})
    ET.SubElement(params, "str", {"key": "source_clip", "value": failure_clip})
    ET.SubElement(chapter, "macros")
    ET.SubElement(chapter, "events")
    result = ET.SubElement(chapter, "result")
    ET.SubElement(result, "lastcheckpoint")
    return chapter


def build_hotspot_chapter(index: int, hotspot: dict[str, object]) -> ET.Element:
    chapter_name = f"cp_zone_{index:03d}"
    chapter = ET.Element("chapter", {"name": chapter_name})
    timeline = ET.SubElement(chapter, "timeline")
    frame_start = int(hotspot["frame_start"])
    frame_end = int(hotspot["frame_end"])
    set_time(timeline, "timestart", ms_from_frame(frame_start), frame_start)
    set_time(timeline, "timeend", ms_from_frame(frame_end), frame_end)

    params = ET.SubElement(chapter, "params")
    ET.SubElement(params, "str", {"key": "failure_clip", "value": str(hotspot["failure_clip"])})
    ET.SubElement(params, "int", {"key": "left", "value": str(hotspot["left"])})
    ET.SubElement(params, "int", {"key": "right", "value": str(hotspot["right"])})
    ET.SubElement(params, "int", {"key": "top", "value": str(hotspot["top"])})
    ET.SubElement(params, "int", {"key": "bottom", "value": str(hotspot["bottom"])})
    ET.SubElement(params, "int", {"key": "score", "value": str(hotspot["score_delta"])})
    ET.SubElement(params, "int", {"key": "branch", "value": str(hotspot["branch_code"])})
    ET.SubElement(params, "str", {"key": "source_call", "value": str(hotspot["call_address"])})

    ET.SubElement(chapter, "macros")
    events = ET.SubElement(chapter, "events")

    event = ET.SubElement(events, "event", {"type": "cp_click", "name": f"zone_{index:03d}"})
    event_tl = ET.SubElement(event, "timeline")
    set_time(event_tl, "timestart", ms_from_frame(frame_start), frame_start)
    set_time(event_tl, "timeend", ms_from_frame(frame_end), frame_end)
    event_params = ET.SubElement(event, "params")
    ET.SubElement(event_params, "int", {"key": "left", "value": str(hotspot["left"])})
    ET.SubElement(event_params, "int", {"key": "right", "value": str(hotspot["right"])})
    ET.SubElement(event_params, "int", {"key": "top", "value": str(hotspot["top"])})
    ET.SubElement(event_params, "int", {"key": "bottom", "value": str(hotspot["bottom"])})
    ET.SubElement(event_params, "int", {"key": "score", "value": str(hotspot["score_delta"])})
    ET.SubElement(event_params, "int", {"key": "branch", "value": str(hotspot["branch_code"])})
    event_result = ET.SubElement(event, "result")
    ET.SubElement(event_result, "playchapter", {"name": f"todo_success_{index:03d}"})

    result = ET.SubElement(chapter, "result")
    ET.SubElement(result, "playchapter", {"name": failure_clip_to_death_name(str(hotspot["failure_clip"]))})
    return chapter


def indent(elem: ET.Element, level: int = 0) -> None:
    pad = "\n" + level * "  "
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = pad + "  "
        for child in elem:
            indent(child, level + 1)
        if not child.tail or not child.tail.strip():
            child.tail = pad
    elif level and (not elem.tail or not elem.tail.strip()):
        elem.tail = pad


def write_xml(path: Path, root: ET.Element) -> None:
    indent(root)
    path.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")


def main() -> None:
    extractor = load_extractor()
    view = extractor.PEView(DEFAULT_BINARY)
    hotspots = extractor.extract_hotspots(view)

    OUT_BASE.mkdir(parents=True, exist_ok=True)
    (OUT_BASE / "events_provisional").mkdir(parents=True, exist_ok=True)

    menu_payload = {
        "coordinate_model": {
            "normalized_range": [0, 100],
            "mouse_mapping": "round(100 * mouse_x / width), round(100 * mouse_y / height)",
            "difficulty_1_hitbox_rule": "expand each side by 25 percent, clamp to 0..100",
        },
        "menu_regions": extractor.MENU_REGIONS,
        "campaign_selection_regions": extractor.CAMPAIGN_SELECTION_REGIONS,
    }
    (OUT_BASE / "menu_regions.json").write_text(json.dumps(menu_payload, indent=2), encoding="utf-8")
    (OUT_BASE / "hotspots.json").write_text(json.dumps(hotspots, indent=2), encoding="utf-8")

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for hotspot in hotspots:
        clip = str(hotspot["failure_clip"])
        scene_key = clip.rsplit("/", 1)[0] if "/" in clip else clip
        grouped[scene_key].append(hotspot)

    manifest = []
    written_death = set()
    for index, hotspot in enumerate(hotspots):
        xml_path = OUT_BASE / "events_provisional" / f"cp_zone_{index:03d}.xml"
        write_xml(xml_path, build_hotspot_chapter(index, hotspot))
        failure_clip = str(hotspot["failure_clip"])
        death_name = failure_clip_to_death_name(failure_clip)
        if death_name not in written_death:
            death_path = OUT_BASE / "events_provisional" / f"{death_name}.xml"
            write_xml(death_path, build_death_chapter(failure_clip))
            written_death.add(death_name)
        manifest.append(
            {
                "chapter": f"cp_zone_{index:03d}",
                "scene_group": failure_clip.rsplit("/", 1)[0] if "/" in failure_clip else failure_clip,
                "failure_clip": failure_clip,
                "death_chapter": death_name,
                "frame_start": hotspot["frame_start"],
                "frame_end": hotspot["frame_end"],
                "rect": {
                    "left": hotspot["left"],
                    "right": hotspot["right"],
                    "top": hotspot["top"],
                    "bottom": hotspot["bottom"],
                },
                "todo_success_chapter": f"todo_success_{index:03d}",
            }
        )

    scene_manifest = [
        {
            "scene_group": scene,
            "hotspot_count": len(scene_hotspots),
            "failure_clips": sorted({str(h["failure_clip"]) for h in scene_hotspots}),
        }
        for scene, scene_hotspots in sorted(grouped.items())
    ]
    (OUT_BASE / "scene_manifest.json").write_text(json.dumps(scene_manifest, indent=2), encoding="utf-8")
    (OUT_BASE / "event_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
