"""forge.py cut 로직 유닛테스트 (PIPELINE.md §6.6)."""
import inspect
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

import forge as forge_mod
from forge import (
    parse_grid, parse_anims, parse_fps, make_demo_sheet, remove_background,
    slice_grid, map_anims, trim, normalize_frame, alpha_ratio, cut_sheet,
    cmd_cut, build_atlas,
)


def _white_with_red_square():
    """40×40 흰 배경 + 중앙 빨간 사각형(내부에 연결 안 된 흰 구멍 포함)."""
    img = Image.new("RGB", (40, 40), (255, 255, 255))
    for x in range(10, 30):
        for y in range(10, 30):
            img.putpixel((x, y), (200, 30, 30))
    for x in range(18, 22):
        for y in range(18, 22):
            img.putpixel((x, y), (255, 255, 255))
    return img


def _cell_sheet():
    """2×2 시트, 셀 20×20, 각 셀에 고유색 4×4 점(위치 제각각)."""
    img = Image.new("RGBA", (40, 40), (255, 255, 255, 255))
    marks = [
        ((2, 3), (255, 0, 0, 255)),
        ((25, 5), (0, 255, 0, 255)),
        ((5, 30), (0, 0, 255, 255)),
        ((28, 33), (255, 0, 255, 255)),
    ]
    for (x, y), color in marks:
        for dx in range(4):
            for dy in range(4):
                img.putpixel((x + dx, y + dy), color)
    return img


def _adaptive_4x4_sheet():
    """명목 1/4 경계와 어긋난 투명 가터를 가진 125×127 합성 시트."""
    img = Image.new("RGBA", (125, 127), (0, 0, 0, 0))
    x_spans = [(2, 20), (33, 51), (67, 89), (104, 123)]
    y_spans = [(2, 23), (36, 56), (70, 89), (94, 125)]
    colors = []

    for row, (top, bottom) in enumerate(y_spans):
        for col, (left, right) in enumerate(x_spans):
            index = row * 4 + col
            color = ((index + 1) * 10, 40, 80, 255)
            colors.append(color)
            for y in range(top, bottom):
                for x in range(left, right):
                    img.putpixel((x, y), color)

    return img, colors, x_spans, y_spans


def _opaque_rgb(cell):
    return {
        pixel[:3]
        for pixel in cell.getdata()
        if pixel[3] >= 8
    }


def _tiny_frames():
    red = Image.new("RGBA", (8, 8), (255, 0, 0, 255))
    blue = Image.new("RGBA", (8, 8), (0, 0, 255, 255))
    return [
        ("idle", [("idle_0", red), ("idle_1", blue)]),
        ("jump", [("jump_0", red)]),
    ]


def test_build_atlas_schema_exact():
    sheet, atlas = build_atlas(
        _tiny_frames(), (8, 8), "hero.png", {"idle": 6, "jump": 8},
    )

    assert sheet.size == (16, 16)
    assert set(atlas) == {"meta", "frames", "animations"}
    assert atlas["meta"] == {
        "image": "hero.png",
        "size": {"w": 16, "h": 16},
        "frameSize": {"w": 8, "h": 8},
        "generator": "forge v0.1",
    }
    assert atlas["frames"] == [
        {
            "id": "idle_0",
            "rect": {"x": 0, "y": 0, "w": 8, "h": 8},
            "pivot": {"x": 0.5, "y": 1.0},
        },
        {
            "id": "idle_1",
            "rect": {"x": 8, "y": 0, "w": 8, "h": 8},
            "pivot": {"x": 0.5, "y": 1.0},
        },
        {
            "id": "jump_0",
            "rect": {"x": 0, "y": 8, "w": 8, "h": 8},
            "pivot": {"x": 0.5, "y": 1.0},
        },
    ]
    assert atlas["animations"] == {
        "idle": {"frames": ["idle_0", "idle_1"], "fps": 6, "loop": True},
        "jump": {"frames": ["jump_0"], "fps": 8, "loop": False},
    }


@pytest.mark.parametrize(
    ("frames", "frame_size", "fps_map"),
    [
        (_tiny_frames(), (0, 8), {"idle": 6, "jump": 8}),
        ([('idle', [('idle_0', Image.new('RGBA', (7, 8)))])], (8, 8), {"idle": 6}),
        (_tiny_frames(), (8, 8), {"idle": 0, "jump": 8}),
    ],
)
def test_build_atlas_rejects_invalid_contract(frames, frame_size, fps_map):
    with pytest.raises(ValueError):
        build_atlas(frames, frame_size, "hero.png", fps_map)


def _completed(command, returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(command, returncode, stdout, stderr)


def test_pull_distinguishes_missing_adb_executable(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")

    def missing_adb(command, **kwargs):
        raise OSError("adb executable missing")

    result = forge_mod._pull_new_sprites(run=missing_adb)

    assert result.status is forge_mod.PullStatus.ADB_UNAVAILABLE
    assert result.paths == ()
    assert "adb executable missing" in result.detail


def test_pull_distinguishes_devices_command_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")

    def failed_devices(command, **kwargs):
        return _completed(command, returncode=1, stderr="adb server unavailable")

    result = forge_mod._pull_new_sprites(run=failed_devices)

    assert result.status is forge_mod.PullStatus.DEVICES_FAILED
    assert "adb server unavailable" in result.detail


@pytest.mark.parametrize(
    ("devices_stdout", "detail_fragment"),
    [
        ("List of devices attached\n\n", "none"),
        ("List of devices attached\nphone-1\toffline\n", "offline"),
        ("List of devices attached\nphone-1\tunauthorized\n", "unauthorized"),
    ],
)
def test_pull_reports_no_ready_device_state(
        tmp_path, monkeypatch, devices_stdout, detail_fragment):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")

    def devices(command, **kwargs):
        return _completed(command, stdout=devices_stdout)

    result = forge_mod._pull_new_sprites(run=devices)

    assert result.status is forge_mod.PullStatus.NO_READY_DEVICE
    assert detail_fragment in result.detail


def test_pull_rejects_multiple_ready_devices(tmp_path, monkeypatch):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")
    stdout = "List of devices attached\nphone-1\tdevice\nphone-2\tdevice\n"

    def devices(command, **kwargs):
        return _completed(command, stdout=stdout)

    result = forge_mod._pull_new_sprites(run=devices)

    assert result.status is forge_mod.PullStatus.MULTIPLE_DEVICES
    assert "phone-1" in result.detail and "phone-2" in result.detail


def test_pull_distinguishes_remote_list_failure(tmp_path, monkeypatch):
    incoming = tmp_path / "incoming"
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)

    def failed_list(command, **kwargs):
        if command == ["adb", "devices"]:
            return _completed(
                command, stdout="List of devices attached\nphone-1\tdevice\n",
            )
        assert command == [
            "adb", "-s", "phone-1", "shell", "ls", "-1", "/sdcard/Download",
        ]
        return _completed(command, returncode=1, stderr="Download denied")

    result = forge_mod._pull_new_sprites(run=failed_list)

    assert result.status is forge_mod.PullStatus.LIST_FAILED
    assert "Download denied" in result.detail
    assert not incoming.exists()


@pytest.mark.parametrize("write_partial", [False, True])
def test_pull_transfer_failure_cleans_partial_file(
        tmp_path, monkeypatch, write_partial):
    incoming = tmp_path / "incoming"
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)

    def failed_pull(command, **kwargs):
        if command == ["adb", "devices"]:
            return _completed(
                command, stdout="List of devices attached\nphone-1\tdevice\n",
            )
        if "shell" in command:
            return _completed(command, stdout="sprite_new.png\n")
        if write_partial:
            Path(command[-1]).write_bytes(b"partial")
        return _completed(command, returncode=1, stderr="transfer interrupted")

    result = forge_mod._pull_new_sprites(run=failed_pull)

    assert result.status is forge_mod.PullStatus.TRANSFER_FAILED
    assert "transfer interrupted" in result.detail
    assert not (incoming / "sprite_new.png").exists()
    assert list(incoming.glob("*.part")) == []


def test_cmd_pull_no_new_files_is_nonzero_and_uses_stderr(monkeypatch, capsys):
    monkeypatch.setattr(
        forge_mod,
        "_pull_new_sprites",
        lambda: forge_mod.PullResult(
            forge_mod.PullStatus.NO_NEW_FILES, detail="nothing new",
        ),
    )

    assert forge_mod.cmd_pull(SimpleNamespace()) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "NO_NEW_FILES" in captured.err
    assert "nothing new" in captured.err


def test_pull_success_returns_only_new_paths_and_pins_serial(tmp_path, monkeypatch):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "sprite_old.png").write_bytes(b"old")
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    calls = []

    def successful_pull(command, **kwargs):
        calls.append(command)
        if command == ["adb", "devices"]:
            return _completed(
                command, stdout="List of devices attached\nphone-1\tdevice\n",
            )
        if "shell" in command:
            return _completed(
                command,
                stdout=(
                    "sprite_new_b.png\nignore.txt\nsprite_old.png\n"
                    "sprite_new_a.png\n"
                ),
            )
        remote_name = Path(command[-2]).name
        Path(command[-1]).write_bytes(remote_name.encode("ascii"))
        return _completed(command, stdout="1 file pulled")

    result = forge_mod._pull_new_sprites(run=successful_pull)

    expected = (
        incoming / "sprite_new_a.png",
        incoming / "sprite_new_b.png",
    )
    assert result == forge_mod.PullResult(forge_mod.PullStatus.OK, expected)
    assert all(path.is_file() and path.stat().st_size > 0 for path in expected)
    assert (incoming / "sprite_old.png").read_bytes() == b"old"
    assert list(incoming.glob("*.part")) == []
    assert all(command[:3] == ["adb", "-s", "phone-1"] for command in calls[1:])


def test_pull_decodes_non_ascii_adb_filenames_as_utf8(tmp_path, monkeypatch):
    incoming = tmp_path / "incoming"
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    remote_name = "sprite_new.png"

    def utf8_adb(command, **kwargs):
        assert kwargs.get("text") is True
        assert kwargs.get("encoding") == "utf-8"
        if command == ["adb", "devices"]:
            stdout = b"List of devices attached\nphone-1\tdevice\n"
        elif "shell" in command:
            stdout = ("\uac00\uc871\uc0ac\uc9c4.jpg\n" + remote_name + "\n").encode("utf-8")
        else:
            Path(command[-1]).write_bytes(b"png")
            stdout = b"1 file pulled\n"
        return _completed(command, stdout=stdout.decode(kwargs["encoding"]))

    result = forge_mod._pull_new_sprites(run=utf8_adb)

    expected = incoming / remote_name
    assert result == forge_mod.PullResult(forge_mod.PullStatus.OK, (expected,))
    assert expected.read_bytes() == b"png"


def test_cmd_pull_success_prints_received_paths(monkeypatch, capsys, tmp_path):
    path = tmp_path / "sprite_new.png"
    path.write_bytes(b"png")
    monkeypatch.setattr(
        forge_mod,
        "_pull_new_sprites",
        lambda: forge_mod.PullResult(forge_mod.PullStatus.OK, (path,)),
    )

    assert forge_mod.cmd_pull(SimpleNamespace()) == 0

    captured = capsys.readouterr()
    assert "sprite_new.png" in captured.out
    assert captured.err == ""


def _all_args(input_path=None):
    return SimpleNamespace(
        name="hero",
        input=input_path,
        grid="4x4",
        anims="idle:4,run:8,jump:4",
        size=None,
        tolerance=24,
        fps="idle:6,run:10,jump:8",
    )


def test_all_explicit_input_skips_pull_and_runs_cut_then_pack(
        tmp_path, monkeypatch):
    source = tmp_path / "chosen.png"
    source.write_bytes(b"chosen")
    calls = []
    original = _all_args(str(source))

    def forbidden_pull():
        raise AssertionError("explicit --input must not call adb pull")

    def fake_cut(args):
        calls.append(("cut", args.input, args is original))
        return 0

    def fake_pack(args):
        calls.append(("pack", args.name, args is original))
        return 0

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", forbidden_pull)
    monkeypatch.setattr(forge_mod, "cmd_cut", fake_cut)
    monkeypatch.setattr(forge_mod, "cmd_pack", fake_pack, raising=False)

    assert forge_mod.cmd_all(original) == 0

    assert calls == [
        ("cut", str(source), False),
        ("pack", "hero", False),
    ]
    assert original.input == str(source)


def test_all_missing_explicit_input_skips_pull_cut_and_pack(
        tmp_path, monkeypatch, capsys):
    missing = tmp_path / "missing.png"
    calls = []

    def forbidden_pull():
        calls.append("pull")
        raise AssertionError("explicit --input must not call adb pull")

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", forbidden_pull)
    monkeypatch.setattr(
        forge_mod, "cmd_cut", lambda args: calls.append("cut"),
    )
    monkeypatch.setattr(
        forge_mod, "cmd_pack", lambda args: calls.append("pack"), raising=False,
    )

    assert forge_mod.cmd_all(_all_args(str(missing))) == 1

    assert calls == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "입력 파일 없음" in captured.err


@pytest.mark.parametrize(
    "status",
    [status for status in forge_mod.PullStatus if status is not forge_mod.PullStatus.OK],
)
def test_all_default_never_falls_back_to_stale_incoming(
        tmp_path, monkeypatch, capsys, status):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    (incoming / "sprite_stale.png").write_bytes(b"stale")
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    calls = []

    def fake_pull():
        calls.append("pull")
        return forge_mod.PullResult(status, detail="expected pull failure")

    def forbidden(stage):
        def call(args):
            calls.append(stage)
            raise AssertionError(f"{stage} must not run after {status.name}")
        return call

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", fake_pull)
    monkeypatch.setattr(forge_mod, "cmd_cut", forbidden("cut"))
    monkeypatch.setattr(forge_mod, "cmd_pack", forbidden("pack"), raising=False)

    assert forge_mod.cmd_all(_all_args()) == 1

    assert calls == ["pull"]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert status.name in captured.err


def test_all_default_uses_latest_path_and_runs_pull_cut_pack(
        tmp_path, monkeypatch):
    first = tmp_path / "sprite_001.png"
    latest = tmp_path / "sprite_002.png"
    first.write_bytes(b"first")
    latest.write_bytes(b"latest")
    original = _all_args()
    calls = []

    def fake_pull():
        calls.append("pull")
        return forge_mod.PullResult(forge_mod.PullStatus.OK, (first, latest))

    def fake_cut(args):
        calls.append(("cut", args.input, args is original))
        return 0

    def fake_pack(args):
        calls.append(("pack", args.input, args is original))
        return 0

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", fake_pull)
    monkeypatch.setattr(forge_mod, "cmd_cut", fake_cut)
    monkeypatch.setattr(forge_mod, "cmd_pack", fake_pack, raising=False)

    assert forge_mod.cmd_all(original) == 0

    assert calls == [
        "pull",
        ("cut", latest, False),
        ("pack", latest, False),
    ]
    assert original.input is None


def test_all_default_cut_failure_does_not_pack(tmp_path, monkeypatch):
    pulled = tmp_path / "sprite_new.png"
    pulled.write_bytes(b"new")
    calls = []

    def fake_pull():
        calls.append("pull")
        return forge_mod.PullResult(forge_mod.PullStatus.OK, (pulled,))

    def fake_cut(args):
        calls.append("cut")
        return 1

    def forbidden_pack(args):
        calls.append("pack")
        raise AssertionError("pack must not run after cut failure")

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", fake_pull)
    monkeypatch.setattr(forge_mod, "cmd_cut", fake_cut)
    monkeypatch.setattr(forge_mod, "cmd_pack", forbidden_pack, raising=False)

    assert forge_mod.cmd_all(_all_args()) == 1
    assert calls == ["pull", "cut"]


def _write_pack_inputs(frames_dir, anims=None, frame_size=(8, 8)):
    anims = [("idle", 2), ("jump", 1)] if anims is None else anims
    frames_dir.mkdir(parents=True)
    manifest = {
        "anims": [[name, count] for name, count in anims],
        "frameSize": {"w": frame_size[0], "h": frame_size[1]},
        "source": "test.png",
    }
    (frames_dir / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8",
    )
    colors = [(255, 0, 0, 255), (0, 0, 255, 255), (0, 255, 0, 255)]
    color_index = 0
    for name, count in anims:
        for index in range(count):
            Image.new("RGBA", frame_size, colors[color_index % len(colors)]).save(
                frames_dir / f"{name}_{index}.png",
            )
            color_index += 1


def test_cmd_pack_replaces_tree_and_writes_complete_outputs(
        tmp_path, monkeypatch, capsys):
    frames = tmp_path / "frames"
    atlas_root = tmp_path / "atlas"
    _write_pack_inputs(frames)
    old_output = atlas_root / "hero"
    old_output.mkdir(parents=True)
    (old_output / "preview_old.gif").write_bytes(b"stale")
    (old_output / "keep-me.txt").write_bytes(b"stale")
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    args = SimpleNamespace(name="hero", fps="idle:6,jump:8")

    assert forge_mod.cmd_pack(args) == 0

    output = atlas_root / "hero"
    assert {path.name for path in output.iterdir()} == {
        "hero.png",
        "atlas.json",
        "preview_idle.gif",
        "preview_jump.gif",
        "preview.html",
    }
    with Image.open(output / "hero.png") as sheet:
        assert sheet.mode == "RGBA"
        assert sheet.size == (16, 16)
        assert sheet.getpixel((0, 0)) == (255, 0, 0, 255)
        assert sheet.getpixel((8, 0)) == (0, 0, 255, 255)
        assert sheet.getpixel((0, 8)) == (0, 255, 0, 255)
    atlas = json.loads((output / "atlas.json").read_text(encoding="utf-8"))
    assert atlas["meta"] == {
        "image": "hero.png",
        "size": {"w": 16, "h": 16},
        "frameSize": {"w": 8, "h": 8},
        "generator": "forge v0.1",
    }
    assert atlas["animations"]["idle"] == {
        "frames": ["idle_0", "idle_1"], "fps": 6, "loop": True,
    }
    assert atlas["animations"]["jump"] == {
        "frames": ["jump_0"], "fps": 8, "loop": False,
    }
    assert "preview_idle.gif" in (output / "preview.html").read_text(encoding="utf-8")
    assert all((output / name).stat().st_size > 0 for name in (
        "preview_idle.gif", "preview_jump.gif", "preview.html",
    ))
    captured = capsys.readouterr()
    assert "[pack] 완료" in captured.out
    assert captured.err == ""


def _tree_bytes(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("failure", ["manifest", "frame", "size"])
def test_cmd_pack_input_failure_preserves_existing_output(
        tmp_path, monkeypatch, capsys, failure):
    frames = tmp_path / "frames"
    atlas_root = tmp_path / "atlas"
    if failure == "manifest":
        frames.mkdir()
    else:
        _write_pack_inputs(frames)
        if failure == "frame":
            (frames / "jump_0.png").unlink()
        else:
            Image.new("RGBA", (7, 8), "red").save(frames / "jump_0.png")
    output = atlas_root / "hero"
    output.mkdir(parents=True)
    (output / "hero.png").write_bytes(b"old png")
    (output / "atlas.json").write_bytes(b"old json")
    (output / "preview_old.gif").write_bytes(b"old gif")
    before = _tree_bytes(output)
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)

    assert forge_mod.cmd_pack(
        SimpleNamespace(name="hero", fps="idle:6,jump:8"),
    ) == 1

    assert _tree_bytes(output) == before
    assert list(atlas_root.glob(".hero-staging-*")) == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "[pack]" in captured.err


def test_cmd_pack_replace_failure_restores_existing_output(
        tmp_path, monkeypatch, capsys):
    frames = tmp_path / "frames"
    atlas_root = tmp_path / "atlas"
    _write_pack_inputs(frames)
    output = atlas_root / "hero"
    output.mkdir(parents=True)
    (output / "hero.png").write_bytes(b"old png")
    (output / "atlas.json").write_bytes(b"old json")
    before = _tree_bytes(output)
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    original_replace = Path.replace
    failed = False

    def fail_staging_replace_once(path, target):
        nonlocal failed
        target = Path(target)
        if (not failed and target == output
                and path.name.startswith(".hero-staging-")
                and not path.name.endswith("-previous")):
            failed = True
            raise OSError("replace blocked")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_staging_replace_once)

    assert forge_mod.cmd_pack(
        SimpleNamespace(name="hero", fps="idle:6,jump:8"),
    ) == 1

    assert failed
    assert _tree_bytes(output) == before
    assert list(atlas_root.glob(".hero-staging-*")) == []
    assert "replace blocked" in capsys.readouterr().err


@pytest.mark.parametrize("missing_name", ["hero.png", "atlas.json"])
def test_cmd_promote_missing_source_preserves_destination(
        tmp_path, monkeypatch, capsys, missing_name):
    atlas_root = tmp_path / "atlas"
    approved_root = tmp_path / "approved"
    source = atlas_root / "hero"
    source.mkdir(parents=True)
    if missing_name != "hero.png":
        (source / "hero.png").write_bytes(b"new png")
    if missing_name != "atlas.json":
        (source / "atlas.json").write_bytes(b"new json")
    destination = approved_root / "hero"
    destination.mkdir(parents=True)
    (destination / "hero.png").write_bytes(b"old png")
    (destination / "atlas.json").write_bytes(b"old json")
    (destination / "extra.txt").write_bytes(b"old extra")
    before = _tree_bytes(destination)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    monkeypatch.setattr(forge_mod, "APPROVED", approved_root)

    assert forge_mod.cmd_promote(SimpleNamespace(name="hero")) == 1

    assert _tree_bytes(destination) == before
    captured = capsys.readouterr()
    assert captured.out == ""
    assert missing_name in captured.err


def test_cmd_promote_success_replaces_with_exactly_two_files(
        tmp_path, monkeypatch, capsys):
    atlas_root = tmp_path / "atlas"
    approved_root = tmp_path / "approved"
    source = atlas_root / "hero"
    source.mkdir(parents=True)
    (source / "hero.png").write_bytes(b"new png")
    (source / "atlas.json").write_bytes(b"new json")
    destination = approved_root / "hero"
    destination.mkdir(parents=True)
    (destination / "hero.png").write_bytes(b"old png")
    (destination / "atlas.json").write_bytes(b"old json")
    (destination / "extra.txt").write_bytes(b"old extra")
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    monkeypatch.setattr(forge_mod, "APPROVED", approved_root)

    assert forge_mod.cmd_promote(SimpleNamespace(name="hero")) == 0

    assert _tree_bytes(destination) == {
        "hero.png": b"new png",
        "atlas.json": b"new json",
    }
    captured = capsys.readouterr()
    assert "[promote] 승격" in captured.out
    assert captured.err == ""


def test_cmd_promote_replace_failure_restores_destination(
        tmp_path, monkeypatch, capsys):
    atlas_root = tmp_path / "atlas"
    approved_root = tmp_path / "approved"
    source = atlas_root / "hero"
    source.mkdir(parents=True)
    (source / "hero.png").write_bytes(b"new png")
    (source / "atlas.json").write_bytes(b"new json")
    destination = approved_root / "hero"
    destination.mkdir(parents=True)
    (destination / "hero.png").write_bytes(b"old png")
    (destination / "atlas.json").write_bytes(b"old json")
    before = _tree_bytes(destination)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    monkeypatch.setattr(forge_mod, "APPROVED", approved_root)
    original_replace = Path.replace
    failed = False

    def fail_staging_replace_once(path, target):
        nonlocal failed
        target = Path(target)
        if (not failed and target == destination
                and path.name.startswith(".hero-staging-")
                and not path.name.endswith("-previous")):
            failed = True
            raise OSError("promote replace blocked")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_staging_replace_once)

    assert forge_mod.cmd_promote(SimpleNamespace(name="hero")) == 1

    assert failed
    assert _tree_bytes(destination) == before
    assert list(approved_root.glob(".hero-staging-*")) == []
    assert "promote replace blocked" in capsys.readouterr().err


@pytest.mark.parametrize("unsafe_name", ["../escape", "..\\escape"])
@pytest.mark.parametrize("command", ["pack", "promote"])
def test_pack_and_promote_reject_path_escape_name_with_code_two(
        tmp_path, monkeypatch, capsys, command, unsafe_name):
    work_root = tmp_path / "work"
    frames = work_root / "frames"
    atlas_root = work_root / "atlas"
    approved_root = work_root / "approved"
    _write_pack_inputs(frames)
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    monkeypatch.setattr(forge_mod, "ATLAS", atlas_root)
    monkeypatch.setattr(forge_mod, "APPROVED", approved_root)
    argv = (
        ["pack", "--name", unsafe_name]
        if command == "pack" else ["promote", unsafe_name]
    )

    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(argv)

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "--name 값 오류" in error
    assert "Traceback" not in error
    assert not (work_root / "escape").exists()
    assert not (tmp_path / "escape").exists()


def test_main_connects_pull_pack_and_promote_handlers(monkeypatch):
    calls = []

    def fake_pull(args):
        calls.append(("pull", vars(args).copy()))
        return 0

    def fake_pack(args):
        calls.append(("pack", args.name, args.fps))
        return 0

    def fake_promote(args):
        calls.append(("promote", args.name))
        return 0

    monkeypatch.setattr(forge_mod, "cmd_pull", fake_pull)
    monkeypatch.setattr(forge_mod, "cmd_pack", fake_pack)
    monkeypatch.setattr(forge_mod, "cmd_promote", fake_promote)

    assert forge_mod.main(["pull"]) == 0
    assert forge_mod.main(["pack", "--name", "mage", "--fps", "idle:7"]) == 0
    assert forge_mod.main(["promote", "mage"]) == 0
    assert [call[0] for call in calls] == ["pull", "pack", "promote"]
    assert calls[1] == ("pack", "mage", "idle:7")
    assert calls[2] == ("promote", "mage")


def test_main_all_connects_options_and_never_promotes(
        tmp_path, monkeypatch):
    source = tmp_path / "chosen.png"
    source.write_bytes(b"chosen")
    calls = []

    def forbidden_pull():
        raise AssertionError("explicit all must not call pull")

    def fake_cut(args):
        calls.append((
            "cut", args.input, args.grid, args.anims, args.size, args.tolerance,
        ))
        return 0

    def fake_pack(args):
        calls.append(("pack", args.name, args.fps))
        return 0

    def forbidden_promote(args):
        raise AssertionError("all must never call promote")

    monkeypatch.setattr(forge_mod, "_pull_new_sprites", forbidden_pull)
    monkeypatch.setattr(forge_mod, "cmd_cut", fake_cut)
    monkeypatch.setattr(forge_mod, "cmd_pack", fake_pack)
    monkeypatch.setattr(forge_mod, "cmd_promote", forbidden_promote)

    assert forge_mod.main([
        "all",
        "--input", str(source),
        "--name", "mage",
        "--grid", "1x1",
        "--anims", "idle:1",
        "--size", "8",
        "--tolerance", "5",
        "--fps", "idle:9",
    ]) == 0

    assert calls == [
        ("cut", str(source), "1x1", "idle:1", 8, 5),
        ("pack", "mage", "idle:9"),
    ]


def test_main_all_rejects_unsafe_name_before_cut(
        tmp_path, monkeypatch, capsys):
    source = tmp_path / "chosen.png"
    source.write_bytes(b"chosen")

    def forbidden_cut(args):
        raise AssertionError("unsafe --name must fail before cut")

    monkeypatch.setattr(forge_mod, "cmd_cut", forbidden_cut)

    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main([
            "all", "--input", str(source), "--name", "../escape",
        ])

    assert exc_info.value.code == 2
    assert "--name 값 오류" in capsys.readouterr().err


def test_parse_grid():
    assert parse_grid("4x4") == (4, 4)
    assert parse_grid("6x2") == (6, 2)
    with pytest.raises(ValueError):
        parse_grid("4by4")


@pytest.mark.parametrize("text", ["0x4", "4x0"])
def test_parse_grid_requires_positive_dimensions(text):
    with pytest.raises(ValueError):
        parse_grid(text)


def test_parse_anims_order_and_counts():
    assert parse_anims("idle:4,run:8,jump:4") == [("idle", 4), ("run", 8), ("jump", 4)]
    with pytest.raises(ValueError):
        parse_anims("idle-4")


@pytest.mark.parametrize("text", ["../escape:16", "idle:0", "idle:1,idle:2"])
def test_parse_anims_rejects_invalid_entries(text):
    with pytest.raises(ValueError):
        parse_anims(text)


def test_parse_fps():
    assert parse_fps("idle:6,run:10,jump:8") == {"idle": 6, "run": 10, "jump": 8}


@pytest.mark.parametrize("text", ["../escape:16", "idle:0", "idle:1,idle:2"])
def test_parse_fps_rejects_invalid_entries(text):
    with pytest.raises(ValueError):
        parse_fps(text)


def test_parse_fps_error_names_fps_option():
    with pytest.raises(ValueError) as exc_info:
        parse_fps("idle-6")

    message = str(exc_info.value)
    assert "--fps" in message
    assert "--anims" not in message


def test_demo_sheet_is_deterministic_white_bg():
    a = make_demo_sheet(cell=64)
    b = make_demo_sheet(cell=64)
    assert a.size == (256, 256)
    assert a.tobytes() == b.tobytes()          # 결정적
    assert a.getpixel((0, 0)) == (255, 255, 255)   # 모서리는 흰 배경
    # 셀 중앙 어딘가에는 비-흰 픽셀(캐릭터)이 있어야 함
    assert a.getpixel((32, 40)) != (255, 255, 255)


def test_demo_sheet_requires_exactly_sixteen_cells():
    with pytest.raises(ValueError):
        make_demo_sheet(cols=3, rows=4)


def test_remove_background_clears_connected_white_only():
    out = remove_background(_white_with_red_square(), tolerance=24)
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((39, 39))[3] == 0
    assert out.getpixel((15, 15))[3] == 255
    assert out.getpixel((19, 19))[3] == 255


def test_remove_background_respects_tolerance():
    img = Image.new("RGB", (10, 10), (250, 250, 250))
    img.putpixel((5, 5), (0, 0, 0))
    out = remove_background(img, tolerance=24)
    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((5, 5))[3] == 255


def test_remove_background_handles_distinct_corner_colors_independently():
    left = (210, 220, 230)
    right = (245, 230, 210)
    img = Image.new("RGB", (20, 20), right)
    for x in range(2):
        for y in range(20):
            img.putpixel((x, y), left)
    for y in range(1, 19):
        img.putpixel((2, y), (0, 0, 0))

    out = remove_background(img, tolerance=10)

    assert out.getpixel((0, 10))[3] == 0
    assert out.getpixel((2, 0))[3] == 0
    assert out.getpixel((19, 10))[3] == 0
    assert out.getpixel((2, 10))[3] == 255


def test_remove_background_corner_palette_does_not_widen_seed_tolerance():
    image = Image.new("RGB", (12, 10), (100, 100, 100))
    for y in range(image.height):
        image.putpixel((10, y), (0, 0, 0))
        image.putpixel((11, y), (110, 100, 100))
    for y in range(3, 7):
        for x in range(3, 7):
            image.putpixel((x, y), (120, 100, 100))

    out = remove_background(image, tolerance=10)

    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((11, 5))[3] == 0
    assert out.getpixel((10, 5))[3] == 255
    assert out.getpixel((4, 4))[3] == 255


def test_remove_background_keeps_each_original_corner_seed_reachability():
    image = Image.new("RGB", (12, 10), (100, 100, 100))
    for y in range(image.height):
        image.putpixel((11, y), (110, 100, 100))
    for y in range(3, 7):
        for x in range(8, 11):
            image.putpixel((x, y), (120, 100, 100))

    out = remove_background(image, tolerance=10)

    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((11, 5))[3] == 0
    assert out.getpixel((9, 4))[3] == 0


def test_remove_background_combines_seed_reachability_in_one_queue(monkeypatch):
    real_deque = forge_mod.deque
    constructions = 0

    class CountingDeque:
        def __init__(self, *args, **kwargs):
            nonlocal constructions
            constructions += 1
            self._inner = real_deque(*args, **kwargs)

        def __bool__(self):
            return bool(self._inner)

        def append(self, value):
            self._inner.append(value)

        def popleft(self):
            return self._inner.popleft()

    monkeypatch.setattr(forge_mod, "deque", CountingDeque)
    image = Image.new("RGB", (12, 10), (100, 100, 100))
    for position, color in zip(
        ((0, 0), (11, 0), (0, 9), (11, 9)),
        ((10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120)),
    ):
        image.putpixel(position, color)

    remove_background(image, tolerance=0)

    assert constructions == 1


def test_remove_background_corner_palette_preserves_opaque_same_rgb_from_transparent_seed():
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for y in range(1, 7):
        image.putpixel((1, y), (0, 0, 0, 255))

    out = remove_background(image, tolerance=24)

    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((1, 1))[3] == 255


@pytest.mark.parametrize("tolerance", [-1, 256, 24.0, True])
def test_remove_background_rejects_invalid_tolerance(tolerance):
    with pytest.raises(ValueError):
        remove_background(Image.new("RGB", (1, 1), "white"), tolerance=tolerance)


def test_slice_grid_row_major():
    cells, (cw, ch) = slice_grid(_cell_sheet(), 2, 2)
    assert (cw, ch) == (20, 20) and len(cells) == 4
    assert cells[0].getpixel((2, 3)) == (255, 0, 0, 255)
    assert cells[1].getpixel((5, 5)) == (0, 255, 0, 255)
    assert cells[2].getpixel((5, 10)) == (0, 0, 255, 255)


@pytest.mark.parametrize(("cols", "rows"), [(0, 1), (1, 0), (-1, 1), (1, -1)])
def test_slice_grid_rejects_nonpositive_grid(cols, rows):
    with pytest.raises(ValueError):
        slice_grid(Image.new("RGBA", (40, 40)), cols, rows)


@pytest.mark.parametrize(
    ("image_size", "cols", "rows"),
    [((41, 40), 2, 2), ((40, 41), 2, 2)],
)
def test_slice_grid_rejects_nondivisible_image_without_gutters(
    image_size, cols, rows,
):
    with pytest.raises(ValueError):
        slice_grid(
            Image.new("RGBA", image_size, (20, 30, 40, 255)),
            cols,
            rows,
        )


@pytest.mark.parametrize("alpha", [8, 254])
def test_slice_grid_legacy_exact_requires_fully_opaque_alpha_255(alpha):
    sheet = Image.new("RGBA", (40, 40), (20, 30, 40, alpha))

    with pytest.raises(ValueError, match="명확한 빈 가터"):
        slice_grid(sheet, 2, 2)


def test_slice_grid_adaptive_nondivisible_gutters_are_row_major():
    sheet, colors, _, _ = _adaptive_4x4_sheet()

    cells, _ = slice_grid(sheet, 4, 4)

    assert len(cells) == 16
    assert [_opaque_rgb(cell) for cell in cells] == [
        {color[:3]} for color in colors
    ]


def test_slice_grid_adaptive_gutter_keeps_last_row_out_of_previous_row():
    sheet, colors, x_spans, y_spans = _adaptive_4x4_sheet()

    cells, _ = slice_grid(sheet, 4, 4)

    for col in range(4):
        previous_row_colors = _opaque_rgb(cells[8 + col])
        last_row_colors = _opaque_rgb(cells[12 + col])
        last_color = colors[12 + col]
        expected_pixels = (
            (x_spans[col][1] - x_spans[col][0])
            * (y_spans[3][1] - y_spans[3][0])
        )

        assert last_color[:3] not in previous_row_colors
        assert last_row_colors == {last_color[:3]}
        assert sum(
            1 for pixel in cells[12 + col].getdata()
            if pixel[:3] == last_color[:3] and pixel[3] >= 8
        ) == expected_pixels


@pytest.mark.parametrize("with_noise", [False, True], ids=["empty", "noise-only"])
def test_slice_grid_adaptive_rejects_cell_without_dominant_component(with_noise):
    sheet = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
    for y in range(5, 15):
        for x in range(5, 15):
            sheet.putpixel((x, y), (200, 20, 20, 255))
    if with_noise:
        noise_pixels = [
            (22, 2), (25, 5), (28, 8),
            (31, 11), (34, 14), (37, 17),
        ]
        for x, y in noise_pixels:
            sheet.putpixel((x, y), (20, 20, 200, 255))

    with pytest.raises(ValueError):
        slice_grid(sheet, 2, 1)


def test_slice_grid_adaptive_preserves_one_by_one_contract():
    sheet = Image.new("RGBA", (13, 17), (0, 0, 0, 0))
    for y in range(4, 15):
        for x in range(3, 10):
            sheet.putpixel((x, y), (80, 160, 40, 255))

    cells, cell_size = slice_grid(sheet, 1, 1)

    assert cell_size == sheet.size
    assert len(cells) == 1
    assert cells[0].tobytes() == sheet.tobytes()


def test_slice_grid_adaptive_rejects_ambiguous_gutters():
    sheet = Image.new("RGBA", (100, 40), (0, 0, 0, 0))
    for left, right in ((5, 30), (45, 55), (70, 95)):
        for y in range(8, 32):
            for x in range(left, right):
                sheet.putpixel((x, y), (180, 40, 80, 255))

    with pytest.raises(ValueError, match="모호"):
        slice_grid(sheet, 2, 1)


def test_slice_grid_rejects_intra_frame_blank_as_ambiguous_gutter():
    sheet = Image.new("RGBA", (100, 40), (0, 0, 0, 0))
    for left, right, color in (
        (5, 30, (220, 30, 30, 255)),
        (46, 54, (220, 30, 30, 255)),
        (63, 95, (30, 30, 220, 255)),
    ):
        for y in range(8, 32):
            for x in range(left, right):
                sheet.putpixel((x, y), color)

    with pytest.raises(
        ValueError,
        match=r"모호.*후보=\[30-46,54-63\]",
    ):
        slice_grid(sheet, 2, 1)


def test_slice_grid_rejects_divisible_transparent_intra_frame_exact_seam():
    sheet = Image.new("RGBA", (100, 40), (0, 0, 0, 0))
    for left, right, color in (
        (5, 49, (220, 30, 30, 255)),
        (51, 60, (220, 30, 30, 255)),
        (70, 95, (30, 30, 220, 255)),
    ):
        for y in range(8, 32):
            for x in range(left, right):
                sheet.putpixel((x, y), color)

    with pytest.raises(
        ValueError,
        match=r"모호.*후보=\[49-51,60-70\]",
    ):
        slice_grid(sheet, 2, 1)


def test_slice_grid_rejects_equal_blobs_without_a_dominant_component():
    sheet = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
    for y in range(10, 90):
        for x in range(10, 80):
            sheet.putpixel((x, y), (220, 30, 30, 255))
    blob_origins = [(105, 5 + index * 9) for index in range(10)]
    for left, top in blob_origins:
        for y in range(top, top + 5):
            for x in range(left, left + 5):
                sheet.putpixel((x, y), (30, 30, 220, 255))

    with pytest.raises(ValueError, match="주 피사체"):
        slice_grid(sheet, 2, 1)


def test_slice_grid_adaptive_rejects_foreground_on_outer_boundary():
    sheet = Image.new("RGBA", (80, 40), (0, 0, 0, 0))
    for left, right in ((0, 25), (50, 75)):
        for y in range(8, 32):
            for x in range(left, right):
                sheet.putpixel((x, y), (40, 100, 200, 255))

    with pytest.raises(ValueError, match="바깥 경계"):
        slice_grid(sheet, 2, 1)


def test_cut_sheet_common_scale_is_independent_of_detected_cell_width():
    sheet = Image.new("RGB", (91, 40), (255, 255, 255))
    for left in (5, 45):
        for y in range(10, 30):
            for x in range(left, left + 20):
                sheet.putpixel((x, y), (200, 30, 30))

    frames, frame_size, _ = cut_sheet(
        sheet, 2, 1, [("idle", 2)], size=128,
    )

    assert frame_size == (128, 128)
    bboxes = [trim(frame)[1] for _, frame in frames]
    bbox_sizes = [
        (right - left, bottom - top)
        for left, top, right, bottom in bboxes
    ]
    assert bbox_sizes[0] == bbox_sizes[1]


def test_cut_sheet_common_scale_is_isotropic():
    sheet = Image.new("RGB", (100, 40), (255, 255, 255))
    for left in (10, 65):
        for y in range(15, 25):
            for x in range(left, left + 10):
                sheet.putpixel((x, y), (30, 160, 80))

    frames, _, _ = cut_sheet(
        sheet, 2, 1, [("idle", 2)], size=128,
    )

    for _, frame in frames:
        left, top, right, bottom = trim(frame)[1]
        assert right - left == bottom - top


def test_cut_sheet_diagnostics_are_json_serializable_and_complete():
    sheet = Image.new("RGBA", (91, 40), (0, 0, 0, 0))
    for left, right, color in (
        (5, 25, (220, 30, 30, 255)),
        (55, 75, (30, 30, 220, 255)),
    ):
        for y in range(10, 30):
            for x in range(left, right):
                sheet.putpixel((x, y), color)
    diagnostics = {}

    frames, frame_size, _ = cut_sheet(
        sheet,
        2,
        1,
        [("idle", 2)],
        size=64,
        diagnostics=diagnostics,
    )

    assert len(frames) == 2
    assert frame_size == (64, 64)
    assert diagnostics == {
        "mode": "adaptive",
        "sourceSize": {"w": 91, "h": 40},
        "grid": {"cols": 2, "rows": 1},
        "xBounds": [0, 40, 91],
        "yBounds": [0, 40],
        "cellWidths": [40, 51],
        "cellHeights": [40],
        "frameSize": {"w": 64, "h": 64},
        "commonScale": pytest.approx(64 / 45.5),
    }
    json.dumps(diagnostics)


def test_map_anims_ids_and_mismatch():
    ids = map_anims([("idle", 2), ("run", 2)], 4)
    assert ids == ["idle_0", "idle_1", "run_0", "run_1"]
    with pytest.raises(ValueError):
        map_anims([("idle", 3)], 4)


def test_trim_uses_alpha_not_rgb():
    img = Image.new("RGBA", (20, 20), (255, 255, 255, 0))
    for x in range(4, 9):
        for y in range(10, 16):
            img.putpixel((x, y), (10, 10, 10, 255))
    content, bbox = trim(img)
    assert bbox == (4, 10, 9, 16)
    assert content.size == (5, 6)


def test_normalize_bottom_center():
    content = Image.new("RGBA", (6, 10), (200, 0, 0, 255))
    frame = normalize_frame(content, (32, 32))
    assert frame.size == (32, 32)
    assert frame.getpixel((13, 31))[3] == 255
    assert frame.getpixel((13, 22))[3] == 255
    assert frame.getpixel((13, 21))[3] == 0
    assert frame.getpixel((12, 31))[3] == 0
    assert frame.getpixel((0, 0))[3] == 0


def test_alpha_ratio_half():
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    for x in range(5):
        for y in range(10):
            img.putpixel((x, y), (5, 5, 5, 255))
    assert alpha_ratio(img) == pytest.approx(0.5)


def test_alpha_ratio_includes_alpha_eight_but_not_seven():
    img = Image.new("RGBA", (2, 1), (0, 0, 0, 7))
    img.putpixel((1, 0), (0, 0, 0, 8))
    assert alpha_ratio(img) == pytest.approx(0.5)


def test_cut_sheet_end_to_end_scale_preserved():
    """서로 크기가 다른 두 도형이 정규화 후에도 상대 크기를 유지해야 함."""
    img = Image.new("RGB", (40, 20), (255, 255, 255))
    for x in range(5, 10):
        for y in range(5, 10):
            img.putpixel((x, y), (200, 0, 0))
    for x in range(22, 32):
        for y in range(5, 15):
            img.putpixel((x, y), (0, 0, 200))
    frames, (fw, fh), warnings = cut_sheet(img, 2, 1, [("idle", 2)])
    assert (fw, fh) == (20, 20)
    assert [fid for fid, _ in frames] == ["idle_0", "idle_1"]
    h0 = trim(frames[0][1])[1]
    h1 = trim(frames[1][1])[1]
    assert (h0[3] - h0[1]) == 5 and (h1[3] - h1[1]) == 10
    assert h0[3] == 20 and h1[3] == 20


def test_cut_sheet_size_resizes_cells_before_trim():
    img = Image.new("RGB", (40, 20), (255, 255, 255))
    for x in range(5, 10):
        for y in range(5, 10):
            img.putpixel((x, y), (200, 0, 0))
    for x in range(22, 32):
        for y in range(5, 15):
            img.putpixel((x, y), (0, 0, 200))

    frames, frame_size, _ = cut_sheet(
        img, 2, 1, [("idle", 2)], size=40,
    )

    assert frame_size == (40, 40)
    b0 = trim(frames[0][1])[1]
    b1 = trim(frames[1][1])[1]
    assert (b0[2] - b0[0], b0[3] - b0[1]) == (10, 10)
    assert (b1[2] - b1[0], b1[3] - b1[1]) == (20, 20)
    assert b0[3] == 40 and b1[3] == 40


def test_cut_sheet_emits_alpha_ratio_warnings():
    empty = Image.new("RGB", (10, 10), (255, 255, 255))
    _, _, empty_warnings = cut_sheet(empty, 1, 1, [("idle", 1)])
    assert len(empty_warnings) == 1
    assert "거의 비어 있음" in empty_warnings[0]

    crowded = Image.new("RGB", (10, 10), (0, 0, 0))
    corner_colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)]
    for xy, color in zip([(0, 0), (9, 0), (0, 9), (9, 9)], corner_colors):
        crowded.putpixel(xy, color)
    _, _, crowded_warnings = cut_sheet(crowded, 1, 1, [("idle", 1)])
    assert len(crowded_warnings) == 1
    assert "배경 제거 실패 의심" in crowded_warnings[0]


def test_cmd_cut_writes_frames_manifest_and_diagnostics(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(forge_mod, "INCOMING", tmp_path / "incoming")
    monkeypatch.setattr(forge_mod, "FRAMES", tmp_path / "frames")
    forge_mod.INCOMING.mkdir(parents=True)
    make_demo_sheet(cell=64).save(forge_mod.INCOMING / "sprite_demo.png")

    class Args:
        input = None
        grid = "4x4"
        anims = "idle:4,run:8,jump:4"
        size = None
        tolerance = 24

    assert cmd_cut(Args()) == 0
    files = sorted(p.name for p in forge_mod.FRAMES.glob("*.png"))
    assert len(files) == 16 and "idle_0.png" in files and "jump_3.png" in files
    manifest = json.loads(
        (forge_mod.FRAMES / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["anims"] == [["idle", 4], ["run", 8], ["jump", 4]]
    assert manifest["frameSize"] == {"w": 64, "h": 64}
    assert manifest["source"] == "sprite_demo.png"
    assert manifest["cut"]["mode"] == "adaptive"
    assert manifest["cut"]["sourceSize"] == {"w": 256, "h": 256}
    assert manifest["cut"]["grid"] == {"cols": 4, "rows": 4}
    assert manifest["cut"]["xBounds"] == [0, 66, 128, 193, 256]
    assert manifest["cut"]["yBounds"] == [0, 64, 128, 189, 256]
    assert manifest["cut"]["frameSize"] == {"w": 64, "h": 64}
    assert isinstance(manifest["cut"]["commonScale"], float)
    json.dumps(manifest["cut"])
    output = capsys.readouterr().out
    assert "[cut] 분할: adaptive x=[0, 66, 128, 193, 256]" in output
    assert "y=[0, 64, 128, 189, 256] scale=" in output


@pytest.mark.parametrize("value", ["0", "-1", "not-an-int"])
def test_cut_cli_rejects_invalid_size_without_traceback(value, capsys):
    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(["cut", "--size", value])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "--size는 1 이상의 정수여야 함" in error
    assert "Traceback" not in error


@pytest.mark.parametrize("value", ["-1", "256", "not-an-int"])
def test_cut_cli_rejects_invalid_tolerance_without_traceback(value, capsys):
    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(["cut", "--tolerance", value])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "--tolerance는 0..255 범위의 정수여야 함" in error
    assert "Traceback" not in error


def test_cmd_cut_uses_explicit_input_instead_of_newer_incoming(tmp_path, monkeypatch):
    incoming = tmp_path / "incoming"
    frames = tmp_path / "frames"
    incoming.mkdir()
    make_demo_sheet(cell=16).save(incoming / "newer.png")
    explicit = tmp_path / "chosen.png"
    make_demo_sheet(cell=16).save(explicit)
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    monkeypatch.setattr(forge_mod, "FRAMES", frames)

    assert forge_mod.main(["cut", "--input", str(explicit)]) == 0

    manifest = json.loads((frames / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"] == "chosen.png"


def test_cmd_cut_uses_latest_incoming_png(tmp_path, monkeypatch):
    incoming = tmp_path / "incoming"
    frames = tmp_path / "frames"
    incoming.mkdir()
    older = incoming / "older.png"
    newer = incoming / "newer.png"
    make_demo_sheet(cell=16).save(older)
    make_demo_sheet(cell=16).save(newer)
    os.utime(older, (1000, 1000))
    os.utime(newer, (2000, 2000))
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    monkeypatch.setattr(forge_mod, "FRAMES", frames)

    assert forge_mod.main(["cut"]) == 0

    manifest = json.loads((frames / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"] == "newer.png"


def test_cmd_cut_processing_failure_preserves_existing_frames(tmp_path, monkeypatch):
    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4), "white").save(source)
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "keep.png").write_bytes(b"old-frame")
    (frames / "manifest.json").write_text('{"old": true}', encoding="utf-8")
    before = {path.name: path.read_bytes() for path in frames.iterdir()}
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    monkeypatch.setattr(
        forge_mod, "cut_sheet",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("cut failed")),
    )
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1", size=None, tolerance=24,
    )

    with pytest.raises(ValueError, match="cut failed"):
        cmd_cut(args)

    assert {path.name: path.read_bytes() for path in frames.iterdir()} == before


def test_cmd_cut_output_failure_preserves_existing_frames(tmp_path, monkeypatch):
    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4), "white").save(source)
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "keep.png").write_bytes(b"old-frame")
    (frames / "manifest.json").write_text('{"old": true}', encoding="utf-8")
    before = {path.name: path.read_bytes() for path in frames.iterdir()}
    monkeypatch.setattr(forge_mod, "FRAMES", frames)

    class FailingFrame:
        def save(self, path):
            raise OSError("save failed")

    monkeypatch.setattr(
        forge_mod, "cut_sheet",
        lambda *args, **kwargs: ([('idle_0', FailingFrame())], (4, 4), []),
    )
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1", size=None, tolerance=24,
    )

    with pytest.raises(OSError, match="save failed"):
        cmd_cut(args)

    assert {path.name: path.read_bytes() for path in frames.iterdir()} == before


def test_cmd_cut_success_replaces_frames_without_stale_png(tmp_path, monkeypatch):
    source = tmp_path / "source.png"
    img = Image.new("RGB", (8, 8), "white")
    img.putpixel((4, 4), (0, 0, 0))
    img.save(source)
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "stale.png").write_bytes(b"stale")
    (frames / "manifest.json").write_text('{"old": true}', encoding="utf-8")
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1", size=None, tolerance=24,
    )

    assert cmd_cut(args) == 0

    assert {path.name for path in frames.iterdir()} == {"idle_0.png", "manifest.json"}


def test_cut_cli_rejects_directory_input_without_traceback(tmp_path, capsys):
    directory = tmp_path / "not-a-file.png"
    directory.mkdir()

    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(["cut", "--input", str(directory)])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "[cut] 입력 파일이 아님" in error
    assert "Traceback" not in error


def test_cut_cli_rejects_corrupt_explicit_png_without_traceback(tmp_path, capsys):
    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"not a png")

    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(["cut", "--input", str(corrupt)])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "[cut] 입력 PNG를 읽을 수 없음" in error
    assert "Traceback" not in error


def test_cut_cli_rejects_corrupt_latest_incoming_without_traceback(
        tmp_path, monkeypatch, capsys):
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    corrupt = incoming / "latest.png"
    corrupt.write_bytes(b"not a png")
    monkeypatch.setattr(forge_mod, "INCOMING", incoming)
    monkeypatch.setattr(forge_mod, "FRAMES", tmp_path / "frames")

    with pytest.raises(SystemExit) as exc_info:
        forge_mod.main(["cut"])

    assert exc_info.value.code == 2
    error = capsys.readouterr().err
    assert "[cut] 입력 PNG를 읽을 수 없음" in error
    assert "Traceback" not in error


@pytest.mark.parametrize("size", [0, -1, 1.5, True])
def test_cmd_cut_direct_rejects_invalid_size(tmp_path, monkeypatch, size):
    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4), "white").save(source)
    monkeypatch.setattr(forge_mod, "FRAMES", tmp_path / "frames")
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1", size=size, tolerance=24,
    )

    with pytest.raises(ValueError, match="--size"):
        cmd_cut(args)


@pytest.mark.parametrize("tolerance", [-1, 256, 24.0, True])
def test_cmd_cut_direct_rejects_invalid_tolerance(
        tmp_path, monkeypatch, tolerance):
    source = tmp_path / "source.png"
    Image.new("RGB", (4, 4), "white").save(source)
    monkeypatch.setattr(forge_mod, "FRAMES", tmp_path / "frames")
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1",
        size=None, tolerance=tolerance,
    )

    with pytest.raises(ValueError, match="--tolerance"):
        cmd_cut(args)


def test_cmd_cut_promotion_failure_restores_frames_and_cleans_staging(
        tmp_path, monkeypatch):
    source = tmp_path / "source.png"
    img = Image.new("RGB", (8, 8), "white")
    img.putpixel((4, 4), (0, 0, 0))
    img.save(source)
    frames = tmp_path / "frames"
    frames.mkdir()
    (frames / "keep.png").write_bytes(b"old-frame")
    (frames / "manifest.json").write_text('{"old": true}', encoding="utf-8")
    before = {path.name: path.read_bytes() for path in frames.iterdir()}
    monkeypatch.setattr(forge_mod, "FRAMES", frames)
    original_replace = Path.replace
    promotion_failed = False

    def fail_promotion_once(path, target):
        nonlocal promotion_failed
        target = Path(target)
        is_staging = path.name.startswith(f".{frames.name}-staging-")
        is_backup = path.name.endswith("-previous")
        if target == frames and is_staging and not is_backup and not promotion_failed:
            promotion_failed = True
            raise OSError("promotion failed")
        return original_replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_promotion_once)
    args = SimpleNamespace(
        input=str(source), grid="1x1", anims="idle:1", size=None, tolerance=24,
    )

    with pytest.raises(OSError, match="promotion failed"):
        cmd_cut(args)

    assert promotion_failed
    assert frames.is_dir()
    assert {path.name: path.read_bytes() for path in frames.iterdir()} == before
    assert list(tmp_path.glob(f".{frames.name}-staging-*")) == []


def test_main_has_no_unimplemented_scaffold_fallback():
    source = inspect.getsource(forge_mod.main)

    scaffold_message = "아직 " + "구현되지 않음"
    assert scaffold_message not in source
