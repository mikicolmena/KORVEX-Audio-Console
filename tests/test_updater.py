import json

import pytest

from korvex import meta
from korvex.updater import UpdateChecker


class FakeReply:
    def __init__(self, payload): self._data = json.dumps(payload).encode()
    def error(self):
        from PyQt6.QtNetwork import QNetworkReply
        return QNetworkReply.NetworkError.NoError
    def readAll(self): return self._data
    def deleteLater(self): pass


def release(tag, digest="sha256:ABC"):
    return {"tag_name": tag, "html_url": "https://x", "body": "notas", "name": tag,
            "assets": [{"name": f"korvex-audio-console_{tag.lstrip('v')}_all.deb",
                        "browser_download_url": "https://x/a.deb", "digest": digest},
                       {"name": "otro.zip", "browser_download_url": "https://x/b"}]}


@pytest.fixture
def upd(qapp):
    u = UpdateChecker()
    got = []
    u.checked.connect(got.append)
    return u, got


def test_newer_release(upd):
    u, got = upd
    u._check_reply = FakeReply(release("v99.0.0"))
    u._on_checked()
    assert got[-1]["version"] == "99.0.0"
    assert u.latest["deb_name"] == "korvex-audio-console_99.0.0_all.deb"
    assert u.latest["sha256"] == "abc"


def test_same_version_is_up_to_date(upd):
    u, got = upd
    u._check_reply = FakeReply(release("v" + meta.APP_VERSION))
    u._on_checked()
    assert got[-1] == {} and u.latest == {}


def test_check_does_not_replace_what_is_being_installed(upd):
    u, got = upd
    u.latest = {"version": "50.0.0"}
    u._dl_reply = object()               # descargando
    u._check_reply = FakeReply(release("v99.0.0"))
    u._on_checked()
    assert u.latest == {"version": "50.0.0"}
    u.install()                          # ocupado: no empieza otra descarga
    assert u._check_reply is None


def test_bad_json(upd):
    u, got = upd
    r = FakeReply({}); r._data = b"<html>"
    u._check_reply = r
    u._on_checked()
    assert "error" in got[-1]


@pytest.mark.parametrize("digest", ["", "md5:abc", "sha256:no-es-hex"])
def test_release_without_sha256_is_not_installed(upd, digest):
    u, _got = upd
    u._check_reply = FakeReply(release("v99.0.0", digest=digest))
    u._on_checked()
    res = []
    u.install_finished.connect(lambda ok, msg: res.append(ok))
    u.install()
    assert res == [False] and u._dl_reply is None   # ni siquiera se descarga


def test_downloaded_debs_are_cleaned(qapp, tmp_path):
    from korvex.updater import UpdateChecker, updates_dir
    import os
    os.makedirs(updates_dir())
    for n in ("korvex-audio-console_1.5.1_all.deb", "korvex-audio-console_1.9.0_all.deb"):
        open(os.path.join(updates_dir(), n), "wb").close()
    UpdateChecker()
    assert os.listdir(updates_dir()) == []
