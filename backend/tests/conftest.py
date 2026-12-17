import pytest

from app.skills import skill_compiler


@pytest.fixture(autouse=True)
def isolated_compiler(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_compiler, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(skill_compiler, "GENERATED_SKILLS_DIR", tmp_path / "skills" / "generated")
