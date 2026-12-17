# SWE Patch Hunk Conflict Resolver ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="SWE Patch Hunk Conflict Resolver Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-conflict-resolver/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/swe-patch-hunk-conflict-resolver?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-conflict-resolver/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**SWE Patch Hunk Conflict Resolver** is a production-ready developer tool and connector: Detects and resolves overlapping unified-diff hunks emitted by parallel coding subagents before git apply.

---

## 🚀 Problem Statement

Parallel coding agents often edit the same source files independently and emit unified diffs whose hunk intervals collide, duplicate edits, or drift in line numbers, causing git apply to fail midway.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Patches["Parallel Agent Diffs"] --> Parse["Unified Diff Parser"]
    Parse --> Overlap{"Hunk Interval Overlap?"}
    Overlap -- "Disjoint" --> Rebase["Rebase Line Offsets"]
    Overlap -- "Identical / Whitespace" --> Dedupe["Auto-Deduplicate Hunks"]
    Overlap -- "Divergent Edit" --> Clash["Record Conflict Detail"]
    Rebase --> Merge["Emit Merged Unified Diff"]
    Dedupe --> Merge
    Clash --> Verdict["Resolution Report"]
```

---

## 📊 Performance Benchmarks

| Metric | Sequential git apply | Naive Line Sort | SWE Patch Hunk Resolver | Improvement |
|---|---|---|---|---|
| Identical Edit Dedupe | Fails on 2nd patch | Duplicate insertion | 100% deterministic merge | **Zero duplicate hunks** |
| Disjoint Multi-Hunk Drift | Fails if context shifts | Corrupts line headers | Exact cumulative rebase | **Clean unified diff** |
| Conflict Diagnostics | Raw reject blob | Line number only | Typed per-agent clash | **Actionable triage** |

---

## 🛠️ Installation & Quickstart

```bash
pip install swe_patch_hunk_conflict_resolver
```

### Python API

```python
from swe_patch_hunk_conflict_resolver import resolve_agent_patches

patch_a = '''--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
 import os
+import json
 def run():
     return True
'''
patch_b = '''--- a/app.py
+++ b/app.py
@@ -2,2 +2,2 @@
 def run():
-    return True
+    return os.path.exists("cfg")
'''
res = resolve_agent_patches({"agent_a": patch_a, "agent_b": patch_b})
print(res.clean, len(res.conflicts), len(res.merged_diff.splitlines()))
```

### CLI Usage

```bash
swe-patch-hunk-conflict-resolver --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud
