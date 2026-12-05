import urllib.parse

from nudge.api import issue_url
from nudge.update import is_newer, pick_asset, Updater


def test_is_newer():
    assert is_newer("v1.0.1", "1.0.0") and is_newer("1.1.0", "1.0.9") and is_newer("v2.0.0", "1.9.9")
    assert not is_newer("v1.0.0", "1.0.0") and not is_newer("0.9.0", "1.0.0") and not is_newer("", "1.0.0")


def test_pick_asset():
    rel = {"assets": [{"name": "Nudge-1.1.0-windows-cpu.zip"}, {"name": "Nudge-1.1.0-windows-gpu.zip"}]}
    assert pick_asset(rel, "gpu")["name"].endswith("gpu.zip")
    assert pick_asset(rel, "cpu")["name"].endswith("cpu.zip")
    assert pick_asset({"assets": []}, "cpu") is None


def test_check_marks_available(monkeypatch):
    import nudge.update as up
    monkeypatch.setattr(up, "fetch_latest", lambda timeout=10: {"tag_name": "v9.9.9", "html_url": "https://x/rel", "assets": []})
    v = Updater().check()
    assert v["status"] == "available" and v["version"] == "9.9.9" and v["page"] == "https://x/rel"
    monkeypatch.setattr(up, "fetch_latest", lambda timeout=10: {"tag_name": "v0.0.1", "assets": []})
    assert Updater().check()["status"] == "none"

    def offline(timeout=10):
        raise OSError("no network")
    monkeypatch.setattr(up, "fetch_latest", offline)
    v = Updater().check()
    assert v["status"] == "error" and "GitHub" in v["error"]


def test_issue_url_hides_home_folder(tmp_path, monkeypatch):
    home = str(tmp_path / "Users" / "Someone")
    monkeypatch.setattr("os.path.expanduser", lambda p: home)
    log = tmp_path / "nudge.log"
    log.write_text(f"INFO starting, data={home}\\AppData\\Nudge\\data.json\nERROR boom\n", encoding="utf-8")
    url = issue_url(log)
    body = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["body"][0]
    assert url.startswith("https://github.com/") and "/issues/new?" in url
    assert "%USERPROFILE%\\AppData" in body and home not in body and "ERROR boom" in body
    assert len(url) < 8000
