import pytest

from app.skills import skill_compiler


@pytest.fixture(autouse=True)
def isolated_compiler(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_compiler, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(skill_compiler, "GENERATED_SKILLS_DIR", tmp_path / "skills" / "generated")


@pytest.fixture(autouse=True)
def isolated_ledger(tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "REVIEW_DB", tmp_path / "reviews.sqlite3")
    monkeypatch.setattr(settings, "HR_POLICY_FILE", "")
    monkeypatch.setattr(settings, "HR_POLICY_SHA256", "")


@pytest.fixture
def signed_in(request, isolated_ledger, monkeypatch):
    from app.core.identity import issue
    key = issue("test-manager", "manager")
    monkeypatch.setitem(request.module.client.headers, "Authorization", f"Bearer {key}")
