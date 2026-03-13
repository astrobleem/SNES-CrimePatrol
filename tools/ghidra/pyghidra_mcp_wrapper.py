from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath


UV_TOOL_SITE_PACKAGES = Path(
    r"C:\Users\chad\AppData\Roaming\uv\tools\pyghidra-mcp\Lib\site-packages"
)

if str(UV_TOOL_SITE_PACKAGES) not in sys.path:
    sys.path.insert(0, str(UV_TOOL_SITE_PACKAGES))

from pyghidra_mcp.context import PyGhidraContext


def _patched_init_project_programs(self: PyGhidraContext) -> None:
    from ghidra.program.model.listing import Program

    all_binary_paths = self.list_binaries()
    for binary_path_s in all_binary_paths:
        project_path = PurePosixPath(binary_path_s)
        folder_path = project_path.parent.as_posix()
        if folder_path in ("", "."):
            folder_path = "/"
        elif not folder_path.startswith("/"):
            folder_path = f"/{folder_path}"

        program_name = project_path.name
        program: Program = self.project.openProgram(folder_path, program_name, False)
        if program is None:
            raise RuntimeError(
                f"Failed to reopen project program '{binary_path_s}' from '{folder_path}'"
            )

        program_info = self._init_program_info(program)
        self.programs[binary_path_s] = program_info


def _patched_init_all_chroma_collections(self: PyGhidraContext) -> None:
    # Chroma initialization is optional for MCP usage and destabilizes stdio startup.
    return None


PyGhidraContext._init_project_programs = _patched_init_project_programs
PyGhidraContext._init_all_chroma_collections = _patched_init_all_chroma_collections

from pyghidra_mcp.server import main


if __name__ == "__main__":
    main()
