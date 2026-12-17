"""Core unified-diff parser, overlap detector, and hunk conflict resolver."""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$"
)


class PatchConflictError(ValueError):
    """Raised when a unified diff is malformed or unresolvable under strict mode."""


@dataclass(frozen=True)
class Hunk:
    """Single unified-diff hunk anchored in old-file and new-file coordinates."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: Tuple[str, ...]
    header_suffix: str = ""
    agent_id: str = ""

    @property
    def old_end(self) -> int:
        if self.old_count == 0:
            return self.old_start
        return self.old_start + self.old_count - 1

    @property
    def delta(self) -> int:
        return self.new_count - self.old_count

    def signature(self, ignore_whitespace: bool = False) -> Tuple[str, ...]:
        if not ignore_whitespace:
            return self.lines
        return tuple(line[0] + " ".join(line[1:].split()) for line in self.lines)


@dataclass(frozen=True)
class FilePatch:
    """Parsed per-file unified diff containing one or more hunks."""

    old_path: str
    new_path: str
    hunks: Tuple[Hunk, ...]
    agent_id: str = ""

    @property
    def canonical_path(self) -> str:
        target = self.new_path if self.new_path != "/dev/null" else self.old_path
        if target.startswith("a/") or target.startswith("b/"):
            return target[2:]
        return target


@dataclass(frozen=True)
class ConflictDetail:
    """Structured conflict record between two agent hunks on the same file."""

    file_path: str
    agent_a: str
    agent_b: str
    conflict_type: str
    old_range_a: Tuple[int, int]
    old_range_b: Tuple[int, int]
    reason: str

    def to_dict(self) -> Dict[str, object]:
        return {
            "file_path": self.file_path,
            "agent_a": self.agent_a,
            "agent_b": self.agent_b,
            "conflict_type": self.conflict_type,
            "old_range_a": list(self.old_range_a),
            "old_range_b": list(self.old_range_b),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ResolutionResult:
    """Result of resolving multiple parallel agent diffs."""

    clean: bool
    merged_diff: str
    merged_files: Tuple[FilePatch, ...]
    conflicts: Tuple[ConflictDetail, ...]
    deduplicated_count: int
    rebased_hunk_count: int

    def to_dict(self) -> Dict[str, object]:
        return {
            "clean": self.clean,
            "conflict_count": len(self.conflicts),
            "deduplicated_count": self.deduplicated_count,
            "rebased_hunk_count": self.rebased_hunk_count,
            "conflicts": [c.to_dict() for c in self.conflicts],
            "merged_diff": self.merged_diff,
        }


def parse_unified_diff(diff_text: str, agent_id: str = "agent") -> List[FilePatch]:
    """Parse a unified diff string into a list of FilePatch objects."""
    if not isinstance(diff_text, str):
        raise PatchConflictError("diff_text must be a string")
    lines = diff_text.splitlines()
    patches: List[FilePatch] = []
    idx = 0
    n = len(lines)

    while idx < n:
        line = lines[idx]
        if line.startswith("diff --git "):
            idx += 1
            continue
        if line.startswith("--- "):
            old_path = line[4:].strip().split("\t")[0]
            idx += 1
            if idx >= n or not lines[idx].startswith("+++ "):
                raise PatchConflictError(f"Missing +++ header after {line}")
            new_path = lines[idx][4:].strip().split("\t")[0]
            idx += 1
            hunks: List[Hunk] = []
            while idx < n and not lines[idx].startswith("--- ") and not lines[idx].startswith("diff --git "):
                if lines[idx].startswith("@@ "):
                    m = HUNK_HEADER_RE.match(lines[idx])
                    if not m:
                        raise PatchConflictError(f"Malformed hunk header: {lines[idx]}")
                    old_start = int(m.group(1))
                    old_count = int(m.group(2)) if m.group(2) is not None else 1
                    new_start = int(m.group(3))
                    new_count = int(m.group(4)) if m.group(4) is not None else 1
                    suffix = m.group(5)
                    idx += 1
                    hunk_lines: List[str] = []
                    while idx < n:
                        cur = lines[idx]
                        if cur.startswith("@@ ") or cur.startswith("--- ") or cur.startswith("diff --git "):
                            break
                        if cur.startswith("\\ No newline at end of file"):
                            idx += 1
                            continue
                        if not cur or cur[0] not in (" ", "+", "-"):
                            raise PatchConflictError(f"Invalid hunk body line: {cur!r}")
                        hunk_lines.append(cur)
                        idx += 1
                    obs_old = sum(1 for hl in hunk_lines if hl[0] in (" ", "-"))
                    obs_new = sum(1 for hl in hunk_lines if hl[0] in (" ", "+"))
                    if obs_old != old_count or obs_new != new_count:
                        raise PatchConflictError(
                            f"Hunk line count mismatch in {new_path}: "
                            f"declared (-{old_count},+{new_count}) vs observed (-{obs_old},+{obs_new})"
                        )
                    hunks.append(
                        Hunk(
                            old_start=old_start,
                            old_count=old_count,
                            new_start=new_start,
                            new_count=new_count,
                            lines=tuple(hunk_lines),
                            header_suffix=suffix,
                            agent_id=agent_id,
                        )
                    )
                else:
                    idx += 1
            patches.append(FilePatch(old_path=old_path, new_path=new_path, hunks=tuple(hunks), agent_id=agent_id))
            continue
        idx += 1

    return patches


def _hunks_overlap(a: Hunk, b: Hunk) -> bool:
    """Return True if two hunks touch overlapping or conflicting insertion points."""
    if a.old_count == 0 and b.old_count == 0:
        return a.old_start == b.old_start
    if a.old_count == 0:
        return b.old_start <= a.old_start <= b.old_end
    if b.old_count == 0:
        return a.old_start <= b.old_start <= a.old_end
    return not (a.old_end < b.old_start or b.old_end < a.old_start)


def _changed_lines_only(hunk: Hunk) -> Tuple[List[str], List[str]]:
    deletes = [ln[1:] for ln in hunk.lines if ln.startswith("-")]
    adds = [ln[1:] for ln in hunk.lines if ln.startswith("+")]
    return deletes, adds


def _classify_overlap(file_path: str, a: Hunk, b: Hunk) -> Tuple[str, str]:
    """Classify two overlapping hunks as identical, whitespace_only, or semantic_overlap."""
    if a.old_start == b.old_start and a.old_count == b.old_count and a.signature() == b.signature():
        return "identical_edit", "Both agents emitted identical hunk changes"
    if _changed_lines_only(a) == _changed_lines_only(b) and a.old_start == b.old_start:
        return "identical_edit", "Agents emitted identical +/- operations"
    if a.signature(ignore_whitespace=True) == b.signature(ignore_whitespace=True):
        return "whitespace_only", "Overlapping hunks differ only by whitespace"
    del_a, add_a = _changed_lines_only(a)
    del_b, add_b = _changed_lines_only(b)
    if (del_a and not add_a and add_b) or (del_b and not add_b and add_a):
        return "delete_vs_modify", f"Deletion collides with modification in {file_path}"
    return "semantic_overlap", f"Divergent edits overlap in {file_path} around old lines {a.old_start}-{a.old_end}"


def detect_hunk_conflicts(agent_diffs: Dict[str, str]) -> List[ConflictDetail]:
    """Detect all overlapping hunk conflicts across a mapping of agent_id -> unified diff."""
    by_file: Dict[str, List[Tuple[str, Hunk]]] = {}
    for agent_id, diff_text in agent_diffs.items():
        for fp in parse_unified_diff(diff_text, agent_id=agent_id):
            bucket = by_file.setdefault(fp.canonical_path, [])
            for hunk in fp.hunks:
                bucket.append((agent_id, hunk))

    conflicts: List[ConflictDetail] = []
    for file_path, items in sorted(by_file.items()):
        for i in range(len(items)):
            ag_a, h_a = items[i]
            for j in range(i + 1, len(items)):
                ag_b, h_b = items[j]
                if ag_a == ag_b:
                    continue
                if _hunks_overlap(h_a, h_b):
                    ctype, reason = _classify_overlap(file_path, h_a, h_b)
                    conflicts.append(
                        ConflictDetail(
                            file_path=file_path,
                            agent_a=ag_a,
                            agent_b=ag_b,
                            conflict_type=ctype,
                            old_range_a=(h_a.old_start, h_a.old_end),
                            old_range_b=(h_b.old_start, h_b.old_end),
                            reason=reason,
                        )
                    )
    return conflicts


def render_unified_diff(file_patches: Sequence[FilePatch]) -> str:
    """Serialize FilePatch objects back into a valid unified diff."""
    chunks: List[str] = []
    for fp in file_patches:
        if not fp.hunks:
            continue
        chunks.append(f"--- {fp.old_path}")
        chunks.append(f"+++ {fp.new_path}")
        for h in fp.hunks:
            chunks.append(
                f"@@ -{h.old_start},{h.old_count} +{h.new_start},{h.new_count} @@{h.header_suffix}"
            )
            chunks.extend(h.lines)
    return "\n".join(chunks) + ("\n" if chunks else "")


def resolve_agent_patches(
    agent_diffs: Dict[str, str],
    strategy: str = "fail-on-overlap",
) -> ResolutionResult:
    """
    Merge parallel agent diffs by deduplicating identical edits, rebasing disjoint
    hunks, and surfacing or arbitrating true semantic overlaps.

    Supported strategies:
      - 'fail-on-overlap': deduplicates identical/whitespace-equivalent hunks, keeps
        disjoint hunks, and records any semantic conflict (clean=False if any).
      - 'prefer-first': keeps the first agent's hunk on conflict and records conflict.
      - 'prefer-minimal': keeps the hunk with fewer changed lines on conflict.
    """
    if strategy not in ("fail-on-overlap", "prefer-first", "prefer-minimal"):
        raise PatchConflictError(f"Unsupported strategy: {strategy}")
    if not agent_diffs:
        return ResolutionResult(True, "", (), (), 0, 0)

    by_file: Dict[str, List[FilePatch]] = {}
    for agent_id, diff_text in agent_diffs.items():
        for fp in parse_unified_diff(diff_text, agent_id=agent_id):
            by_file.setdefault(fp.canonical_path, []).append(fp)

    merged_files: List[FilePatch] = []
    conflicts: List[ConflictDetail] = []
    deduped = 0
    rebased = 0

    for file_path, file_patches in sorted(by_file.items()):
        old_path = file_patches[0].old_path
        new_path = file_patches[0].new_path
        all_hunks: List[Hunk] = []
        for fp in file_patches:
            all_hunks.extend(fp.hunks)

        all_hunks.sort(key=lambda h: (h.old_start, h.old_count, h.agent_id))
        accepted: List[Hunk] = []

        for candidate in all_hunks:
            collided_idx: Optional[int] = None
            for idx, existing in enumerate(accepted):
                if _hunks_overlap(existing, candidate):
                    collided_idx = idx
                    break
            if collided_idx is None:
                accepted.append(candidate)
                continue

            existing = accepted[collided_idx]
            ctype, reason = _classify_overlap(file_path, existing, candidate)
            if ctype in ("identical_edit", "whitespace_only"):
                deduped += 1
                continue

            conflicts.append(
                ConflictDetail(
                    file_path=file_path,
                    agent_a=existing.agent_id,
                    agent_b=candidate.agent_id,
                    conflict_type=ctype,
                    old_range_a=(existing.old_start, existing.old_end),
                    old_range_b=(candidate.old_start, candidate.old_end),
                    reason=reason,
                )
            )
            if strategy == "prefer-minimal":
                cand_ops = sum(1 for ln in candidate.lines if ln[0] in ("+", "-"))
                exist_ops = sum(1 for ln in existing.lines if ln[0] in ("+", "-"))
                if cand_ops < exist_ops:
                    accepted[collided_idx] = candidate

        # Rebase new_start coordinates across accepted disjoint hunks
        cumulative_delta = 0
        rebased_hunks: List[Hunk] = []
        for h in accepted:
            new_start = h.old_start + cumulative_delta if h.old_count > 0 else h.old_start + cumulative_delta
            if new_start != h.new_start:
                rebased += 1
            rebased_hunks.append(
                Hunk(
                    old_start=h.old_start,
                    old_count=h.old_count,
                    new_start=max(0, new_start),
                    new_count=h.new_count,
                    lines=h.lines,
                    header_suffix=h.header_suffix,
                    agent_id=h.agent_id,
                )
            )
            cumulative_delta += h.delta

        merged_files.append(
            FilePatch(
                old_path=old_path,
                new_path=new_path,
                hunks=tuple(rebased_hunks),
                agent_id="merged",
            )
        )

    clean = len(conflicts) == 0
    if strategy == "fail-on-overlap" and not clean:
        merged_diff = ""
    else:
        merged_diff = render_unified_diff(merged_files)

    return ResolutionResult(
        clean=clean,
        merged_diff=merged_diff,
        merged_files=tuple(merged_files),
        conflicts=tuple(conflicts),
        deduplicated_count=deduped,
        rebased_hunk_count=rebased,
    )
