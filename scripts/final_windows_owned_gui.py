"""Final same-host owned GUI WGC witness, never distributed or executed outside GUI lab."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


class WitnessError(ValueError):
    """Missing/ambiguous fresh build or changed private witness."""


def demand(condition, code):
    if not condition:
        raise WitnessError(code)


def witness_sha(path):
    path = Path(path)
    demand(path.is_file() and not path.is_symlink() and path.resolve() == path,
           "FINAL_WGC_WITNESS_NOT_REGULAR")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate_artifact(trace, expected, source):
    """Strictly the fresh example named owned_gui_wgc at exact approved source."""
    expected, source = Path(expected).resolve(), Path(source).resolve()
    found = finished = 0
    for line in trace.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        demand(isinstance(item, dict), "FINAL_WGC_NON_OBJECT_COMPILER_ARTIFACT")
        if item.get("reason") == "build-finished":
            demand(item.get("success") is True, "FINAL_WGC_BUILD_FAILED")
            finished += 1
        if item.get("reason") != "compiler-artifact":
            continue
        target = item.get("target", {})
        if target.get("name") != "owned_gui_wgc":
            continue
        demand(target.get("kind") == ["example"] and target.get("crate_types") == ["bin"],
               "FINAL_WGC_EXAMPLE_ROLE_MISMATCH")
        demand(Path(target.get("src_path") or "").resolve() == source,
               "FINAL_WGC_EXACT_SOURCE_MISMATCH")
        demand(item.get("package_id", "").startswith("path+file:")
               and item["package_id"].endswith("#relayhush-platform@0.2.0"),
               "FINAL_WGC_PACKAGE_MISMATCH")
        demand(item.get("fresh") is False and item.get("features") == [],
               "FINAL_WGC_BUILD_IDENTITY_MISMATCH")
        demand(Path(item.get("executable") or "").resolve() == expected,
               "FINAL_WGC_EXECUTABLE_MISMATCH")
        found += 1
    demand(found == finished == 1, "FINAL_WGC_SINGLE_FRESH_ARTIFACT_REQUIRED")


def build_witness(runner, staged, root, rust, target, seconds=8 * 60):
    """Use caller's sanitized hosted runner, approved staged tree, no SDK or network."""
    staged, root = Path(staged).resolve(), Path(root).resolve()
    source = staged / "crates/platform/examples/owned_gui_wgc.rs"
    demand(source.is_file() and not source.is_symlink() and source.resolve() == source,
           "FINAL_WGC_SOURCE_NOT_REGULAR")
    build = root / "gui-wgc-target"
    demand(not build.exists(), "FINAL_WGC_TARGET_NOT_FRESH")
    witness = build / target / "release/examples/owned_gui_wgc.exe"
    before = witness_sha(source)
    previous = runner.env
    try:
        runner.env = dict(previous, RUSTUP_TOOLCHAIN=rust,
                          CARGO_TARGET_DIR=str(build),
                          RUSTFLAGS="-C target-feature=+crt-static",
                          CARGO_NET_OFFLINE="true", CARGO_INCREMENTAL="0")
        log = runner.run("final_gui_wgc_build", [
            "cargo", "build", "--locked", "--offline", "--release",
            "--target", target, "-p", "relayhush-platform", "--no-default-features",
            "--example", "owned_gui_wgc", "--message-format=json",
        ], cwd=staged, seconds=seconds)
    finally:
        runner.env = previous
    validate_artifact(log.read_text(encoding="utf-8-sig"), witness, source)
    demand(witness_sha(source) == before, "FINAL_WGC_SOURCE_CHANGED")
    return witness, witness_sha(witness)


def validate_witness(witness, held_sha):
    demand(witness_sha(witness) == held_sha, "FINAL_WGC_WITNESS_CHANGED")


def markers(text):
    """Only complete real WGC acceptance; any duplicate or partial gate is failure."""
    lines = text.splitlines()
    literals = (
        "EXACT_STAGED_VOICE_HASH_AND_FEATURE_PASS",
        "OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS",
        "NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)",
    )
    if any(lines.count(line) != 1 for line in literals):
        return False

    def unique(prefix, expr):
        candidates = [line for line in lines if line.startswith(prefix)]
        return re.fullmatch(expr, candidates[0]) if len(candidates) == 1 else None

    adapter = unique("RELAYHUSH_RENDERER_DX12 ", r"RELAYHUSH_RENDERER_DX12 (?:DiscreteGpu|IntegratedGpu|VirtualGpu|Cpu|Other)")
    language = unique("OWN_WGC_LANGUAGE_BODY_CHANGED ", r"OWN_WGC_LANGUAGE_BODY_CHANGED pixels=(\d+)")
    settings = unique("OWN_WGC_SETTINGS_BODY_CHANGED ", r"OWN_WGC_SETTINGS_BODY_CHANGED pixels=(\d+)")
    restart = unique("OWN_WGC_ENGLISH_RESTART_BODY_PASS ", r"OWN_WGC_ENGLISH_RESTART_BODY_PASS diff_english=(\d+) diff_russian=(\d+)")
    if not all((adapter, language, settings, restart)):
        return False
    frames = [re.fullmatch(r"OWN_WGC_GPU_BGRA_PASS dimensions=(\d+)x(\d+) colors=(\d+)", line)
              for line in lines if line.startswith("OWN_WGC_GPU_BGRA_PASS ")]
    if len(frames) != 4 or not all(frames):
        return False
    values = [tuple(map(int, frame.groups())) for frame in frames]
    if len({(w, h) for w, h, _ in values}) != 1 or not all(
        500 <= w <= 1920 and 300 <= h <= 1080 and colors >= 24
        for w, h, colors in values
    ):
        return False
    return (int(language[1]) >= 20 and int(settings[1]) >= 100
            and 0 <= int(restart[1]) < int(restart[2]) and int(restart[2]) >= 20)
