import hashlib
import json
import pathlib
import sys
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from bridge_installer import ensure_bridge_installed, inspect_bridge_installation  # noqa: E402
from config_store import DEFAULT_CONFIG, load_config, normalize_config, save_config  # noqa: E402
from osc import format_playing, format_presence, format_result  # noqa: E402
from service import ActivityGate, CardState  # noqa: E402


def test_config():
    with tempfile.TemporaryDirectory() as temporary:
        path = pathlib.Path(temporary) / "config.json"
        value = dict(DEFAULT_CONFIG)
        value.update({
            "osc_host": "10.0.0.168",
            "osc_port": "9000",
            "osc_player": "2",
            "osc_keepalive_interval": "5",
        })
        saved = save_config(value, str(path))
        loaded = load_config(str(path))
        assert loaded == saved
        assert loaded["osc_port"] == 9000
        assert loaded["osc_player"] == 2
        assert loaded["language"] == "zh-CN"
        assert loaded["osc_show_version"] is True
        assert loaded["activity_retry_limit"] == 5
        assert not path.read_bytes().startswith(b"\xef\xbb\xbf")

        legacy = dict(DEFAULT_CONFIG)
        legacy["osc_update_interval"] = 0.5
        assert normalize_config(legacy)["osc_update_interval"] == 1.0


def test_guest_name_normalization():
    assert CardState._is_guest_name("游客")
    assert CardState._is_guest_name("ＧＵＥＳＴ")
    assert CardState._is_guest_name(" guest ")
    assert not CardState._is_guest_name("HeyiWei")

    for invalid in (
        {"endpoint": "http://10.0.0.1:8891/events"},
        {"osc_host": "8.8.8.8"},
        {"osc_port": 0},
        {"osc_keepalive_interval": 1},
        {"activity_retry_limit": 0},
        {"language": "xx-XX"},
    ):
        value = dict(DEFAULT_CONFIG)
        value.update(invalid)
        try:
            normalize_config(value)
        except ValueError:
            pass
        else:
            raise AssertionError("accepted invalid config: " + repr(invalid))


def test_card_state():
    config = normalize_config(DEFAULT_CONFIG)
    cards = CardState(config)
    assert cards.kind == "STARTING"
    assert "机台启动中" in cards.text
    menu = cards.handle({
        "event": "presence",
        "status": "MENU",
        "version": "Ver.CN1.56-B",
        "user_name": "游客",
    }, 1.0)
    assert "Ver.CN1.56-B" in menu["text"]
    assert "主界面挂机中" in menu["text"]
    assert "游客" not in menu["text"]
    login = cards.handle({
        "event": "presence",
        "status": "LOGIN",
        "remaining": 37,
        "version": "Ver.CN1.56-B",
    }, 1.2)
    assert "账号登陆中 37s" in login["text"]
    assert "版本号 Ver.CN1.56-B" in login["text"]
    mode = cards.handle({
        "event": "presence",
        "status": "MODE_SELECT",
        "remaining": 18,
        "version": "Ver.CN1.56-B",
        "user_name": "小蓝",
    }, 1.3)
    assert "『舞萌DX』 小蓝" in mode["text"]
    assert "18s 正在选择模式" in mode["text"]
    loading = cards.handle({
        "event": "presence",
        "status": "LOADING",
        "user_name": "小蓝",
        "version": "Ver.CN1.56-B",
    }, 1.4)
    assert loading["text"] == "『舞萌DX』 小蓝\n游戏加载中\n版本号 Ver.CN1.56-B"
    guest_loading = cards.handle({
        "event": "presence",
        "status": "LOADING",
        "user_name": "游客",
        "version": "Ver.CN1.56-B",
    }, 1.45)
    assert "游客" not in guest_loading["text"]
    map_select = cards.handle({
        "event": "presence",
        "status": "MAP_SELECT",
        "remaining": 30,
        "user_name": "小蓝",
        "version": "Ver.CN1.56-B",
    }, 1.5)
    assert "30s 正在选择地图区域" in map_select["text"]
    ticket_select = cards.handle({
        "event": "presence",
        "status": "TICKET_SELECT",
        "remaining": 20,
        "user_name": "小蓝",
        "version": "Ver.CN1.56-B",
    }, 1.6)
    assert "20s 正在选择倍票" in ticket_select["text"]
    preview = cards.handle({
        "event": "counts",
        "status": "PLAYING",
        "player": 1,
        "title": "Preview Song",
        "chart": "BASIC",
        "progress": 1.0,
        "achievement": 0,
        "dx_score": 0,
        "miss": 0,
    }, 1.5)
    assert preview is None
    selecting = cards.handle({
        "event": "presence",
        "status": "SELECTING",
        "remaining": 42,
        "title": "Test Song",
        "difficulty": "MASTER",
        "level": "14",
        "constant": 14.0,
        "author": "Chart Author",
        "composer": "Composer",
        "user_name": "小蓝",
        "version": "Ver.CN1.56-B",
    }, 2.0)
    assert "42s 正在选歌" in selecting["text"]
    assert "『舞萌DX』 小蓝" in selecting["text"]
    assert "难度：14  定数：14.0" in selecting["text"]
    assert "作者：Chart Author  曲师：Composer" in selecting["text"]
    assert "版本号 Ver.CN1.56-B" in selecting["text"]
    long_selecting = cards.handle({
        "event": "presence",
        "status": "SELECTING",
        "remaining": 40,
        "title": "Very Long Song Title " * 20,
        "difficulty": "Re:MASTER",
        "level": "14+",
        "constant": 14,
        "author": "Long Chart Author " * 10,
        "composer": "Long Composer " * 10,
        "user_name": "小蓝",
        "version": "Ver.CN1.56-B",
    }, 2.1)
    assert len(long_selecting["text"]) <= 144
    assert len(long_selecting["text"].splitlines()) <= 9
    assert long_selecting["text"].startswith("『舞萌DX』 小蓝\n")
    assert long_selecting["text"].endswith("版本号 Ver.CN1.56-B")
    assert cards.handle({"event": "counts", "status": "PLAYING", "player": 2}, 3.0) is None
    cards.handle({"event": "state", "status": "PLAYING"}, 3.0)
    playing = cards.handle({
        "event": "counts",
        "status": "PLAYING",
        "player": 1,
        "title": "Test Song",
        "achievement": 97.5,
        "miss": 1,
    }, 3.1)
    assert "ACH 97.5000%" in playing["text"]
    assert "『舞萌DX』 小蓝" in playing["text"]
    assert "版本号 Ver.CN1.56-B" in playing["text"]
    assert cards.handle({
        "event": "settle",
        "status": "RESULT",
        "player": 2,
        "title": "Inactive Player",
        "achievement": 0,
        "dx_score": 0,
    }, 3.9) is None
    result = cards.handle({
        "event": "settle",
        "status": "RESULT",
        "player": 1,
        "title": "Test Song",
        "achievement": 95.1234,
        "rank": "AAA",
    }, 4.0)
    assert "成绩：AAA · 达成率 95.1234%" in result["text"]
    assert "『舞萌DX』 小蓝" in result["text"]
    assert "版本号 Ver.CN1.56-B" in result["text"]
    assert cards.handle({"event": "presence", "status": "MENU", "version": "x"}, 5.0) is None
    assert cards.handle({"event": "presence", "status": "RESULT_SCREEN"}, 6.0) is None
    after_result = cards.handle({"event": "presence", "status": "MENU", "version": "x"}, 7.0)
    assert "版本号 x" in after_result["text"]

    late_cards = CardState(config)
    late_cards.handle({"event": "state", "status": "PLAYING"}, 8.0)
    late_playing = late_cards.handle({
        "event": "counts",
        "status": "PLAYING",
        "player": 1,
        "user_name": "中途启动",
        "version": "Ver.CN1.56-B",
        "title": "Late Start",
        "achievement": 1,
    }, 8.1)
    assert "『舞萌DX』 中途启动" in late_playing["text"]
    assert late_playing["text"].endswith("版本号 Ver.CN1.56-B")


def test_languages_and_version_toggle():
    event = {
        "status": "SELECTING",
        "remaining": 42,
        "title": "Test Song",
        "difficulty": "MASTER",
        "level": "14",
        "constant": 14,
        "author": "Chart Author",
        "composer": "Composer",
        "version": "Ver.CN1.56-B",
    }
    expected = {
        "zh-CN": ("正在选歌", "【MASTER大师】", "难度：14", "版本号 Ver.CN1.56-B"),
        "zh-TW": ("正在選歌", "【MASTER大師】", "難度：14", "版本號 Ver.CN1.56-B"),
        "ja-JP": ("楽曲選択中", "MASTER", "レベル：14", "バージョン Ver.CN1.56-B"),
        "en-US": ("Selecting song", "MASTER", "Level: 14", "Version Ver.CN1.56-B"),
    }
    for language, fragments in expected.items():
        text = format_presence(event, language=language, show_version=True)
        for fragment in fragments:
            assert fragment in text, (language, text)
        assert len(text) <= 144
        without_version = format_presence(event, language=language, show_version=False)
        assert "Ver.CN1.56-B" not in without_version

    time_labels = {
        "zh-CN": "时间 1:00 / 2:00",
        "zh-TW": "時間 1:00 / 2:00",
        "ja-JP": "時間 1:00 / 2:00",
        "en-US": "Time 1:00 / 2:00",
    }
    for language, time_label in time_labels.items():
        playing = format_playing({
            "title": "Test Song",
            "track": 1,
            "elapsed_seconds": 60,
            "duration_seconds": 120,
        }, language=language, show_version=False)
        assert time_label in playing, (language, playing)

    result = format_result({
        "track": 3,
        "title": "Test Song",
        "chart": "MASTER",
        "level": "14",
        "constant": 14.0,
        "progress": 1.0,
        "achievement": 0,
        "dx_score": 0,
        "combo": 0,
        "miss": 80,
    }, language="zh-CN", show_version=False)
    assert "【MASTER大师】" in result
    assert "TRACK 3" in result
    assert "时间" not in result and "100%" not in result
    assert "成绩：D · 达成率 0.0000% · DX分 0" in result

    plus_result = format_result({
        "title": "Perfect Test",
        "rank": "Rank_SSSP",
        "achievement": 100.5,
        "dx_score": 3000,
    }, language="zh-CN", show_version=False)
    assert "成绩：SSS+ · 达成率 100.5000% · DX分 3000" in plus_result

    utage = format_presence({
        "status": "SELECTING",
        "remaining": 31,
        "title": "[宴]人マニア",
        "difficulty": "UTAGE X",
        "level": "14",
        "constant": 14.0,
        "author": "Manager.MaiStudio.StringID",
        "composer": "原口沙輔 feat.重音テト",
    }, language="zh-CN", show_version=False)
    assert "【UTAGE宴会场 X】" in utage
    assert "难度：14  定数：14.0" in utage
    assert "Manager.MaiStudio.StringID" not in utage
    assert "作者：未知" in utage

    starts = {
        "zh-CN": "机台启动中",
        "zh-TW": "機台啟動中",
        "ja-JP": "筐体を起動中",
        "en-US": "Arcade cabinet starting",
    }
    for language, phrase in starts.items():
        assert phrase in format_presence({"status": "STARTING"}, language, False)


def test_activity_gate():
    gate = ActivityGate(3)
    assert gate.failed() is False and gate.failures == 1
    assert gate.failed() is False and gate.failures == 2
    assert gate.failed() is True and gate.suspended is True
    assert gate.failed() is False and gate.failures == 3
    assert gate.connected() is True
    assert gate.failures == 0 and gate.suspended is False
    assert gate.connected() is False


def test_bridge_coexistence():
    with tempfile.TemporaryDirectory() as temporary:
        root = pathlib.Path(temporary)
        resource = root / "resource"
        payload = resource / "payload"
        package = root / "Package"
        (package / "Mods").mkdir(parents=True)
        payload.mkdir(parents=True)
        (package / "Sinmai.exe").write_bytes(b"exe")
        (package / "MelonLoader").mkdir()

        installed = b"DGHub bridge build"
        bundled = b"standalone bridge build"
        installed_hash = hashlib.sha256(installed).hexdigest()
        bundled_hash = hashlib.sha256(bundled).hexdigest()
        (package / "Mods" / "XiaoLanMaiBrdge.dll").write_bytes(installed)
        (package / "XiaoLanMaiBrdge.ini").write_text("Enabled=true\n", encoding="utf-8")
        (package / "XiaoLanMaiBrdge.dghub.json").write_text(json.dumps({
            "plugin": "maimai_link",
            "bridge_version": "1.4.2",
            "dll_sha256": installed_hash,
        }), encoding="utf-8")
        (payload / "XiaoLanMaiBrdge.dll").write_bytes(bundled)
        (payload / "XiaoLanMaiBrdge.ini").write_text("Enabled=true\n", encoding="utf-8")
        (payload / "bridge.json").write_text(json.dumps({
            "plugin_version": "2.0.1",
            "bridge_version": "1.4.2",
            "sha256": bundled_hash,
        }), encoding="utf-8")

        result = ensure_bridge_installed(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert result["state"] == "ok", result
        assert (package / "Mods" / "XiaoLanMaiBrdge.dll").read_bytes() == installed
        assert not result["backup"], result

        # A legacy file must not make an already compatible build replaceable.
        marker = package / "XiaoLanMaiBrdge.dghub.json"
        original_marker = marker.read_bytes()
        legacy = package / "Mods" / "MaiDGBridge.dll"
        legacy.write_bytes(b"old bridge")
        for running in ([str(package)], []):
            cleaned = ensure_bridge_installed(
                str(resource), str(package), auto_detect=False, running_packages=running
            )
            assert (package / "Mods" / "XiaoLanMaiBrdge.dll").read_bytes() == installed
            assert marker.read_bytes() == original_marker
            assert legacy.exists() == bool(running)
        assert cleaned["state"] == "ok"
        assert (pathlib.Path(cleaned["backup"]) / "Mods" / legacy.name).read_bytes() == b"old bridge"
        again = ensure_bridge_installed(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert again["state"] == "ok" and not again["backup"]


def test_bridge_inspection():
    with tempfile.TemporaryDirectory() as temporary:
        root = pathlib.Path(temporary)
        resource = root / "resource"
        payload = resource / "payload"
        package = root / "Package"
        (package / "Mods").mkdir(parents=True)
        payload.mkdir(parents=True)
        (package / "Sinmai.exe").write_bytes(b"exe")

        bundled = b"bundled bridge"
        bundled_hash = hashlib.sha256(bundled).hexdigest()
        (payload / "XiaoLanMaiBrdge.dll").write_bytes(bundled)
        (payload / "XiaoLanMaiBrdge.ini").write_text("Enabled=true\n", encoding="utf-8")
        (payload / "bridge.json").write_text(json.dumps({
            "plugin_version": "2.1.14",
            "bridge_version": "1.4.18",
            "sha256": bundled_hash,
        }), encoding="utf-8")

        missing = inspect_bridge_installation(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert missing["state"] == "missing", missing

        old = b"old bridge"
        old_hash = hashlib.sha256(old).hexdigest()
        dll = package / "Mods" / "XiaoLanMaiBrdge.dll"
        marker = package / "XiaoLanMaiBrdge.dghub.json"
        dll.write_bytes(old)
        marker.write_text(json.dumps({
            "bridge_version": "1.4.14",
            "dll_sha256": old_hash,
        }), encoding="utf-8")
        outdated = inspect_bridge_installation(
            str(resource), str(package), auto_detect=False, running_packages=[str(package)]
        )
        assert outdated["state"] == "outdated" and outdated["game_running"], outdated

        deferred = ensure_bridge_installed(
            str(resource), str(package), auto_detect=False, running_packages=[str(package)]
        )
        assert deferred["state"] == "warn", deferred
        assert dll.read_bytes() == old

        installed = ensure_bridge_installed(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert installed["state"] == "ok" and installed["backup"], installed
        current = inspect_bridge_installation(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert current["state"] == "current", current
        assert current["installed_version"] == "1.4.18", current

        future = b"future bridge"
        future_hash = hashlib.sha256(future).hexdigest()
        dll.write_bytes(future)
        marker.write_text(json.dumps({
            "bridge_version": "1.4.18",
            "dll_sha256": future_hash,
        }), encoding="utf-8")
        no_downgrade = inspect_bridge_installation(
            str(resource), str(package), auto_detect=False, running_packages=[]
        )
        assert no_downgrade["state"] == "current", no_downgrade
        assert no_downgrade["installed_version"] == "1.4.18", no_downgrade


if __name__ == "__main__":
    test_config()
    test_guest_name_normalization()
    test_card_state()
    test_languages_and_version_toggle()
    test_activity_gate()
    test_bridge_coexistence()
    test_bridge_inspection()
    print("standalone ok: config, state machine, live-play gating, bridge inspection")
