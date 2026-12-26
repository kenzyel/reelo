from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reelo_engine.main import create_app
from reelo_engine.video_gen import generate_scene_video


def _make_test_photo(path: Path, color: str = "red") -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:s=800x800:d=1",
            "-frames:v",
            "1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return path


def test_local_kenburns_requires_reference_photo(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Foto referensi produk"):
        generate_scene_video(
            prompt_en="Product showcase",
            negative_prompt="",
            output_path=tmp_path / "scene_1.mp4",
            provider="local_kenburns",
            api_key="",
            reference_image_path=None,
            duration_sec=3,
        )


def test_local_kenburns_renders_1080x1920_mp4(tmp_path: Path) -> None:
    photo = _make_test_photo(tmp_path / "product.png", color="0x1f7a4c")
    out_mp4 = tmp_path / "scene_1.mp4"

    result = generate_scene_video(
        prompt_en="Product showcase",
        negative_prompt="",
        output_path=out_mp4,
        provider="local_kenburns",
        api_key="",
        reference_image_path=photo,
        duration_sec=3,
        scene_number=1,
    )

    assert result["provider"] == "local_kenburns"
    assert result["duration_sec"] == 3
    assert out_mp4.is_file()
    assert out_mp4.stat().st_size > 10_000

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,r_frame_rate:format=duration",
            "-of",
            "json",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    meta = json.loads(probe.stdout)
    v_stream = next(s for s in meta["streams"] if s["codec_type"] == "video")
    a_stream = next(s for s in meta["streams"] if s["codec_type"] == "audio")
    assert v_stream["width"] == 1080
    assert v_stream["height"] == 1920
    assert a_stream["codec_type"] == "audio"
    assert float(meta["format"]["duration"]) >= 2.5


def test_affiliate_generate_scene_video_local_kenburns_no_api_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REELO_APPDATA_DIR", str(tmp_path / "appdata"))
    app = create_app(db_path=tmp_path / "test.db")

    with TestClient(app) as client:
        proj_resp = client.post(
            "/api/projects",
            json={"name": "Rendang Test", "type": "affiliate"},
        )
        assert proj_resp.status_code == 201
        project_id = proj_resp.json()["id"]

        client.post(
            f"/api/affiliate/projects/{project_id}/item",
            json={
                "title": "Bumbu Rendang",
                "description": "Enak",
                "price": "Rp 25.000",
                "reviews_text": "Mantap",
            },
        )

        photo_path = _make_test_photo(tmp_path / "prod1.png")
        with photo_path.open("rb") as fh:
            upload_resp = client.post(
                f"/api/affiliate/projects/{project_id}/photos",
                files={"files": ("prod1.png", fh, "image/png")},
                data={"auto_ground": "false"},
            )
        assert upload_resp.status_code == 200

        gen_resp = client.post(
            f"/api/affiliate/projects/{project_id}/generate-scene-video",
            json={
                "scene_number": 1,
                "prompt_en": "Product close-up",
                "negative_prompt": "",
                "provider": "local_kenburns",
                "reference_image_index": 0,
                "duration_sec": 3,
            },
        )
        assert gen_resp.status_code == 200
        assert "job_id" in gen_resp.json()
