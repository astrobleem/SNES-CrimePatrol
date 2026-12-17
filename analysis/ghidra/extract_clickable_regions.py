from __future__ import annotations

import argparse
import csv
import json
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32, x86_const


FUN_00401460_START = 0x00401460
FUN_004037F0_START = 0x004037F0
FUN_00401240 = 0x00401240
FUN_00401300 = 0x00401300


MENU_REGIONS = [
    {
        "menu_state": "main_menu_DAT_004115c4",
        "name": "new_game_to_difficulty",
        "x_min": 61,
        "x_max": 95,
        "y_min": 30,
        "y_max": 53,
        "action": "clear DAT_004115c4 and load MENUS/difficulty.mpg",
    },
    {
        "menu_state": "main_menu_DAT_004115c4",
        "name": "trailers",
        "x_min": 57,
        "x_max": 88,
        "y_min": 51,
        "y_max": 63,
        "action": "clear DAT_004115c4 and load MENUS/Trailers.mpg",
    },
    {
        "menu_state": "main_menu_DAT_004115c4",
        "name": "quit",
        "x_min": 62,
        "x_max": 82,
        "y_min": 64,
        "y_max": 78,
        "action": "exit process when DAT_004113d8 and DAT_004115f4 allow it",
    },
    {
        "menu_state": "difficulty_menu_DAT_004115c0",
        "name": "difficulty_1",
        "x_min": 10,
        "x_max": 55,
        "y_min": 72,
        "y_max": 91,
        "action": "set DAT_00411488 = 1 and enter FUN_004076d0()",
    },
    {
        "menu_state": "difficulty_menu_DAT_004115c0",
        "name": "difficulty_2",
        "x_min": 58,
        "x_max": 90,
        "y_min": 72,
        "y_max": 91,
        "action": "set DAT_00411488 = 2 and enter FUN_004076d0()",
    },
    {
        "menu_state": "continue_menu_DAT_004115c8",
        "name": "continue_yes",
        "x_min": 61,
        "x_max": 95,
        "y_min": 30,
        "y_max": 53,
        "action": "clear DAT_004115c8 and load MENUS/difficulty.mpg",
    },
    {
        "menu_state": "continue_menu_DAT_004115c8",
        "name": "continue_no",
        "x_min": 59,
        "x_max": 95,
        "y_min": 61,
        "y_max": 78,
        "action": "clear DAT_004115c8, set DAT_004114b0 = 1, pause graph, seek to 1000",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "return_to_main",
        "x_min": 37,
        "x_max": 63,
        "y_min": 87,
        "y_max": 100,
        "action": "clear DAT_004115cc and load MENUS/Main.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "left_top",
        "x_min": 7,
        "x_max": 35,
        "y_min": 17,
        "y_max": 32,
        "action": "load Trailers/DLintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "left_mid_top",
        "x_min": 7,
        "x_max": 35,
        "y_min": 33,
        "y_max": 48,
        "action": "load Trailers/MDintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "left_mid_bottom",
        "x_min": 7,
        "x_max": 35,
        "y_min": 49,
        "y_max": 64,
        "action": "load Trailers/WSJRintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "left_bottom",
        "x_min": 7,
        "x_max": 35,
        "y_min": 65,
        "y_max": 82,
        "action": "load Trailers/SPintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "middle_top",
        "x_min": 36,
        "x_max": 64,
        "y_min": 17,
        "y_max": 32,
        "action": "load Trailers/SAintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "middle_mid_top",
        "x_min": 36,
        "x_max": 64,
        "y_min": 33,
        "y_max": 48,
        "action": "load Trailers/MD2intro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "middle_mid_bottom",
        "x_min": 36,
        "x_max": 64,
        "y_min": 49,
        "y_max": 64,
        "action": "load Trailers/CPintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "middle_bottom",
        "x_min": 36,
        "x_max": 64,
        "y_min": 65,
        "y_max": 82,
        "action": "load Trailers/OTintro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "right_top",
        "x_min": 65,
        "x_max": 95,
        "y_min": 17,
        "y_max": 32,
        "action": "load Trailers/DL2intro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "right_mid_top",
        "x_min": 65,
        "x_max": 95,
        "y_min": 33,
        "y_max": 48,
        "action": "load Trailers/BHIntro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "right_mid_bottom",
        "x_min": 65,
        "x_max": 95,
        "y_min": 49,
        "y_max": 64,
        "action": "load Trailers/DWIntro.mpg",
    },
    {
        "menu_state": "trailers_menu_DAT_004115cc",
        "name": "right_bottom",
        "x_min": 65,
        "x_max": 95,
        "y_min": 65,
        "y_max": 82,
        "action": "load Trailers/fdintro.mpg",
    },
]


CAMPAIGN_SELECTION_REGIONS = [
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 0,
        "name": "rookie_practice",
        "x_min": 9,
        "x_max": 31,
        "y_min": 9,
        "y_max": 46,
        "scene_id": 1,
        "unlock_flag": "DAT_00410ac0 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 0,
        "name": "rookie_electronics_store",
        "x_min": 27,
        "x_max": 50,
        "y_min": 39,
        "y_max": 77,
        "scene_id": 2,
        "unlock_flag": "DAT_00410abc == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 0,
        "name": "rookie_gang",
        "x_min": 51,
        "x_max": 72,
        "y_min": 39,
        "y_max": 77,
        "scene_id": 3,
        "unlock_flag": "DAT_00410c9c == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 0,
        "name": "rookie_warehouse",
        "x_min": 70,
        "x_max": 92,
        "y_min": 9,
        "y_max": 46,
        "scene_id": 4,
        "unlock_flag": "DAT_00410ac4 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 1,
        "name": "undercover_airplane_drugs",
        "x_min": 10,
        "x_max": 37,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 5,
        "unlock_flag": "DAT_004111cc == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 1,
        "name": "undercover_stolen_cars",
        "x_min": 38,
        "x_max": 64,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 6,
        "unlock_flag": "DAT_00411288 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 1,
        "name": "undercover_strip_bar",
        "x_min": 65,
        "x_max": 92,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 7,
        "unlock_flag": "DAT_00410ee0 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 2,
        "name": "swat_drug_lab_1",
        "x_min": 10,
        "x_max": 37,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 10,
        "unlock_flag": "DAT_004112ac == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 2,
        "name": "swat_bank_robbery",
        "x_min": 38,
        "x_max": 64,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 8,
        "unlock_flag": "DAT_00410f34 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 2,
        "name": "swat_drug_lab_2",
        "x_min": 65,
        "x_max": 92,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 9,
        "unlock_flag": "DAT_00410ee8 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 3,
        "name": "delta_hangar",
        "x_min": 10,
        "x_max": 37,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 13,
        "unlock_flag": "DAT_00410ee4 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 3,
        "name": "delta_nuclear_plant",
        "x_min": 38,
        "x_max": 64,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 12,
        "unlock_flag": "DAT_00410ed0 == 0",
    },
    {
        "menu_state": "campaign_select_DAT_0041150c",
        "page": 3,
        "name": "delta_airport_terror",
        "x_min": 65,
        "x_max": 92,
        "y_min": 26,
        "y_max": 78,
        "scene_id": 11,
        "unlock_flag": "DAT_004111a8 == 0",
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract Crime Patrol clickable regions from CP.exe.")
    parser.add_argument(
        "binary",
        nargs="?",
        default=str(Path(__file__).resolve().parents[2] / "data" / "crimepack" / "Crime Patrol" / "CP.exe"),
        help="Path to CP.exe",
    )
    parser.add_argument(
        "--format",
        choices=("json", "csv"),
        default="json",
        help="Output format",
    )
    return parser.parse_args()


class PEView:
    def __init__(self, binary_path: Path) -> None:
        self.data = binary_path.read_bytes()
        pe_off = struct.unpack_from("<I", self.data, 0x3C)[0]
        num_sections = struct.unpack_from("<H", self.data, pe_off + 6)[0]
        opt_size = struct.unpack_from("<H", self.data, pe_off + 20)[0]
        sec_off = pe_off + 24 + opt_size
        self.image_base = struct.unpack_from("<I", self.data, pe_off + 24 + 28)[0]
        self.sections = []
        for idx in range(num_sections):
            off = sec_off + 40 * idx
            name = self.data[off : off + 8].split(b"\0", 1)[0].decode("ascii", "ignore")
            vsize, vaddr, rsize, rptr = struct.unpack_from("<IIII", self.data, off + 8)
            self.sections.append((name, vaddr, max(vsize, rsize), rptr))

    def va_to_offset(self, va: int) -> int:
        rva = va - self.image_base
        for _, vaddr, size, rptr in self.sections:
            if vaddr <= rva < vaddr + size:
                return rptr + (rva - vaddr)
        raise ValueError(f"VA out of range: 0x{va:08x}")

    def read_cstr(self, va: int) -> str | None:
        try:
            off = self.va_to_offset(va)
        except ValueError:
            return None
        out = []
        while off < len(self.data):
            b = self.data[off]
            if b == 0:
                break
            if b < 32 or b > 126:
                return None
            out.append(chr(b))
            off += 1
        return "".join(out)

    def disasm(self, start: int, end: int):
        code = self.data[self.va_to_offset(start) : self.va_to_offset(end)]
        md = Cs(CS_ARCH_X86, CS_MODE_32)
        md.detail = True
        return list(md.disasm(code, start))


def extract_hotspots(view: PEView) -> list[dict[str, object]]:
    insns = view.disasm(FUN_00401460_START, FUN_004037F0_START)
    rows: list[dict[str, object]] = []
    target_kind = {FUN_00401240: "head", FUN_00401300: "append"}
    for idx, insn in enumerate(insns):
        if insn.mnemonic != "call" or not insn.operands:
            continue
        operand = insn.operands[0]
        if operand.type != x86_const.X86_OP_IMM:
            continue
        target = operand.imm & 0xFFFFFFFF
        if target not in target_kind:
            continue
        pushes: list[int] = []
        scan = idx - 1
        while scan >= 0 and len(pushes) < 10:
            prev = insns[scan]
            if prev.mnemonic == "push" and prev.operands and prev.operands[0].type == x86_const.X86_OP_IMM:
                pushes.append(prev.operands[0].imm & 0xFFFFFFFF)
                scan -= 1
                continue
            if prev.mnemonic in {
                "mov",
                "cmp",
                "je",
                "jne",
                "jg",
                "jge",
                "jl",
                "jle",
                "jmp",
                "test",
                "or",
                "and",
                "xor",
                "sub",
                "add",
                "lea",
                "nop",
            }:
                scan -= 1
                continue
            break
        if len(pushes) != 10:
            continue
        row = {
            "call_address": f"0x{insn.address:08x}",
            "call_kind": target_kind[target],
            "frame_start": pushes[0],
            "frame_end": pushes[1],
            "left": pushes[2],
            "right": pushes[3],
            "top": pushes[4],
            "bottom": pushes[5],
            "failure_clip": view.read_cstr(pushes[6]),
            "last_in_chain": pushes[7],
            "score_delta": pushes[8],
            "branch_code": pushes[9],
        }
        rows.append(row)
    return rows


def emit_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, indent=2))


def emit_csv(hotspots: list[dict[str, object]]) -> None:
    fieldnames = [
        "call_address",
        "call_kind",
        "frame_start",
        "frame_end",
        "left",
        "right",
        "top",
        "bottom",
        "failure_clip",
        "last_in_chain",
        "score_delta",
        "branch_code",
    ]
    writer = csv.DictWriter(
        __import__("sys").stdout,
        fieldnames=fieldnames,
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(hotspots)


def main() -> None:
    args = parse_args()
    view = PEView(Path(args.binary))
    hotspots = extract_hotspots(view)
    if args.format == "csv":
        emit_csv(hotspots)
        return
    payload = {
        "coordinate_model": {
            "normalized_range": [0, 100],
            "mouse_mapping": "round(100 * mouse_x / width), round(100 * mouse_y / height)",
            "hotspot_expansion_on_difficulty_1": "expand each edge by 25% of width/height, then clamp to 0..100",
        },
        "menu_regions": MENU_REGIONS,
        "campaign_selection_regions": CAMPAIGN_SELECTION_REGIONS,
        "hotspots": hotspots,
    }
    emit_json(payload)


if __name__ == "__main__":
    main()
