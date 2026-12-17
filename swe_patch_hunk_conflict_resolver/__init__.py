"""SWE Patch Hunk Conflict Resolver: merges non-conflicting unified diffs from parallel agents."""
from .core import (
    ConflictDetail,
    FilePatch,
    Hunk,
    PatchConflictError,
    ResolutionResult,
    detect_hunk_conflicts,
    parse_unified_diff,
    render_unified_diff,
    resolve_agent_patches,
)

__version__ = "0.1.0"
__all__ = [
    "ConflictDetail",
    "FilePatch",
    "Hunk",
    "PatchConflictError",
    "ResolutionResult",
    "detect_hunk_conflicts",
    "parse_unified_diff",
    "render_unified_diff",
    "resolve_agent_patches",
]
