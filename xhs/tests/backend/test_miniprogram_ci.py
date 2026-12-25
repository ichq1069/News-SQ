from __future__ import annotations

from backend.app.services.wechat import miniprogram_ci


def test_package_version_prefers_config_js(tmp_path, monkeypatch):
    (tmp_path / "config.js").write_text("module.exports = {\n  version: '3.0.5'\n}\n", encoding="utf-8")
    (tmp_path / "package.json").write_text('{"version": "2.9.83"}', encoding="utf-8")
    monkeypatch.setattr(miniprogram_ci, "project_root", lambda: tmp_path)
    assert miniprogram_ci.package_version() == "3.0.5"


def test_package_version_falls_back_to_package_json(tmp_path, monkeypatch):
    (tmp_path / "package.json").write_text('{"version": "3.1.0"}', encoding="utf-8")
    monkeypatch.setattr(miniprogram_ci, "project_root", lambda: tmp_path)
    assert miniprogram_ci.package_version() == "3.1.0"


def test_package_version_missing_files(tmp_path, monkeypatch):
    monkeypatch.setattr(miniprogram_ci, "project_root", lambda: tmp_path)
    assert miniprogram_ci.package_version() == ""


def test_validate_version_defaults_to_config_version(tmp_path, monkeypatch):
    (tmp_path / "config.js").write_text("module.exports = {\n  version: '3.0.5',\n}\n", encoding="utf-8")
    monkeypatch.setattr(miniprogram_ci, "project_root", lambda: tmp_path)
    assert miniprogram_ci._validate_version("") == "3.0.5"
