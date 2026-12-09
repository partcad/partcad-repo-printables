#
# partcad-repo-printables, 2026
#
# Licensed under Apache License, Version 2.0.
#
"""The canary: the plugin against the live Printables.

test_printables_repo.py answers Printables from a table, written to what the
API was seen to answer. These ask the API itself the same questions, so that
when Printables changes - as it did on 2026-12-08, when it stopped handing a
free model's file to nobody - this repository says so the night it happens,
rather than PartCAD's CI on somebody's unrelated pull request.

They run only when asked: ``PRINTABLES_LIVE=1 python -m pytest test_live.py
-rs``, which is what the 'Canary' workflow does every night. A token in
``PRINTABLES_TOKEN`` adds the one question nobody may ask: a download. Its
tokens are short-lived, so one Printables no longer takes skips that question,
saying so, rather than failing every night until somebody renews it.
"""

import base64
import importlib.util
import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("PRINTABLES_LIVE") != "1", reason="asks the live Printables: set PRINTABLES_LIVE=1"
)

_HERE = os.path.dirname(os.path.abspath(__file__))
_SPEC = importlib.util.spec_from_file_location("printables_repo_live", os.path.join(_HERE, "printables_repo.py"))
plugin = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(plugin)
rm = plugin.rm

# The README's own example: a free model whose best file is a STEP of 130 KB.
MODEL = "271731"
# Read before the fixture takes it out of the environment, where the plugin
# would otherwise find it and ask as somebody where these mean nobody.
TOKEN = os.environ.get("PRINTABLES_TOKEN", "").strip()


@pytest.fixture
def site(tmp_path, monkeypatch):
    # Nothing kept from an earlier run: a cached answer would hide a change.
    monkeypatch.setenv("PARTCAD_PRINTABLES_CACHE", str(tmp_path))
    monkeypatch.delenv("PRINTABLES_TOKEN", raising=False)
    return lambda token="": plugin.Printables({"parameters": {"token": token}})


def test_a_model_is_answered_with_its_files(site):
    model = site().model(MODEL)
    assert model.title and model.author and model.license, vars(model)
    assert model.url.startswith("%s/model/%s" % (plugin.WEB, MODEL)), model.url
    assert any(f.format == "step" for f in model.files), model.files


def test_a_part_is_declared_without_a_login(site):
    config = site().get("objects/part/" + MODEL)
    assert config["type"] == "step" and config["path"].startswith(MODEL + "/"), config


def test_a_search_names_parts(site):
    hits = site().get("search/part?q=cable+clip&limit=5")
    assert hits, "Printables' search answered nothing for 'cable clip'"
    assert all(config.get("type") for config in hits.values()), hits


def test_nobody_is_refused_a_file_the_way_the_plugin_expects(site):
    # The one question asked as nobody that the plugin itself no longer asks:
    # whether it still need not. Printables counts it as a download attempt;
    # once a night is all it is asked.
    made = site()
    model = made.model(MODEL)
    answer = made._link(model, made.choose(model), None)
    said = plugin._messages(answer)
    assert not answer.get("ok"), (
        "Printables hands a free model's file to nobody again: the plugin could stop asking for a login for "
        "every file (see 'Printables.download')"
    )
    assert plugin._HUMAN_CHECK in said, "Printables refuses nobody a file another way now: %r" % (said or answer)


def test_a_signed_in_user_is_handed_a_file(site):
    if not TOKEN:
        pytest.skip("no PRINTABLES_TOKEN: a download was not tried")
    made = site(TOKEN)
    who = made.whoami({"token": TOKEN})
    if who is None:
        pytest.skip(
            "Printables no longer takes the PRINTABLES_TOKEN secret (its tokens are short-lived): a download was "
            "not tried; set a fresh one, the 'auth.access_token' cookie of a signed-in printables.com"
        )
    config = made.get("objects/part/%s;format=stl" % MODEL)
    # Raised as it is: a Refused here is Printables asking a signed-in user for
    # its human check too, which no login gets the plugin past.
    data = base64.b64decode(made.get("files/" + config["path"]))
    assert len(data) > 84, "an STL is at least its header and its count: %d bytes" % len(data)
