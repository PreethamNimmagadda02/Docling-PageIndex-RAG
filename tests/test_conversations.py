"""Saved conversations: the module and the API routes, on the real database. A test only ever reads or removes the
conversations it made itself (random ids, removed afterwards), because the live stack holds real ones."""
import asyncio
import types
import uuid

import pytest

from rag import conversations as conv
from rag import llm
from rag.db import apply_schema
from tests.fakes import _reply

NAME = "AMD revenue in 2022"


@pytest.fixture(autouse=True)
def namer():
    """Haiku is faked: it names every chat NAME (or raises, when .reply is an exception); .n counts its calls and
    .prompts keeps what it was asked."""
    calls = types.SimpleNamespace(n=0, reply=NAME, prompts=[])

    def fake(req):
        calls.n += 1
        calls.prompts.append(req["messages"][0]["content"])
        if isinstance(calls.reply, Exception):
            raise calls.reply
        return _reply(calls.reply)
    llm.set_backend(fake)
    return calls


@pytest.fixture(scope="module")
def schema():
    """The tests below call the module without starting the API, whose startup is what applies the schema."""
    apply_schema()


@pytest.fixture
def made(schema):
    """new() -> a fresh conversation id; everything made here is deleted afterwards, whatever else is stored."""
    ids: list[str] = []

    def new() -> str:
        ids.append(uuid.uuid4().hex)
        return ids[-1]
    yield new
    for i in ids:
        conv.delete(i)


def turn(question="What was AMD's revenue?", answer="It was $23.6 billion [1].") -> list[dict]:
    return [{"role": "user", "content": question},
            {"role": "assistant", "content": answer, "rendered": answer,
             "result": {"path": "fast", "system": "A", "cost": 0.0012, "latency": 3.1,
                        "citations": [{"doc_id": "AMD_2022_10K", "page": 50, "block": "#/texts/9", "sentence": "x",
                                       "in_context": True}]}}]


@pytest.mark.parametrize("messages,title", [
    ([{"role": "user", "content": "What was   AMD's\nrevenue?"}], "What was AMD's revenue?"),
    ([{"role": "assistant", "content": "hi"}, {"role": "user", "content": "q"}], "q"),
    ([{"role": "user", "content": "x" * 100}], "x" * 60 + "…"),
    ([{"role": "assistant", "content": "hi"}], "New conversation"),
])
def test_the_title_is_the_first_question_on_one_line_and_shortened(messages, title):
    assert conv.title_of(messages) == title


def test_save_get_list_and_delete_roundtrip(made):
    cid = made()
    assert conv.get(cid) is None
    assert conv.save(cid, turn(), "A", ["AMD_2022_10K"]) == {"conv_id": cid, "title": "What was AMD's revenue?"}
    got = conv.get(cid)
    assert got and got["messages"] == turn() and got["system"] == "A" and got["doc_ids"] == ["AMD_2022_10K"]
    assert next(c for c in conv.listing(200) if c["conv_id"] == cid)["messages"] == 2
    assert conv.delete(cid) is True and conv.get(cid) is None and conv.delete(cid) is False


def test_saving_again_replaces_the_contents_and_moves_it_to_the_top(made):
    first, second = made(), made()
    conv.save(first, turn("one"), "C", [])
    conv.save(second, turn("two"), "C", [])
    assert [c["conv_id"] for c in conv.listing(200) if c["conv_id"] in (first, second)] == [second, first]
    conv.save(first, turn("one") + turn("and then?", "More [1]."), "B", ["X"])
    assert [c["conv_id"] for c in conv.listing(200) if c["conv_id"] in (first, second)] == [first, second]
    got = conv.get(first)
    assert got and len(got["messages"]) == 4 and got["system"] == "B" and got["doc_ids"] == ["X"]


def test_deleting_one_leaves_the_others(made):
    keep, gone = made(), made()
    conv.save(keep, turn("keep"), "C", [])
    conv.save(gone, turn("gone"), "C", [])
    assert conv.delete(gone)
    assert conv.get(keep) and conv.get(gone) is None


# ---- API -----------------------------------------------------------------------------------------------------

def body(messages=None, **kw):
    return {"messages": turn() if messages is None else messages, "system": "A", "doc_ids": [], **kw}


def test_api_save_list_open_delete(client, made):
    cid = made()
    r = client.put(f"/conversations/{cid}", json=body(doc_ids=["AMD_2022_10K"]))
    assert r.status_code == 200 and r.json() == {"conv_id": cid, "title": NAME}
    row = next(c for c in client.get("/conversations").json() if c["conv_id"] == cid)
    assert row["messages"] == 2 and row["title"] == NAME and "T" in row["updated_at"]
    opened = client.get(f"/conversations/{cid}").json()
    assert opened["messages"][1]["result"]["citations"][0]["block"] == "#/texts/9"
    assert opened["system"] == "A" and opened["doc_ids"] == ["AMD_2022_10K"]
    assert client.delete(f"/conversations/{cid}").status_code == 204
    assert client.get(f"/conversations/{cid}").status_code == 404
    assert client.delete(f"/conversations/{cid}").status_code == 404
    assert cid not in {c["conv_id"] for c in client.get("/conversations").json()}


def test_api_listing_has_no_messages_and_honours_the_limit(client, made):
    ids = [made() for _ in range(3)]
    for i in ids:
        client.put(f"/conversations/{i}", json=body())
    rows = client.get("/conversations", params={"limit": 2}).json()
    assert len(rows) == 2 and all(set(r) == {"conv_id", "title", "messages", "updated_at"} for r in rows)
    assert client.get("/conversations", params={"limit": 0}).status_code == 422


@pytest.mark.parametrize("cid", ["short", "../etc", "G" * 32, "A" * 32, "a" * 33])
def test_api_rejects_malformed_ids(client, cid):
    assert client.put(f"/conversations/{cid}", json=body()).status_code in (400, 404)
    assert client.get(f"/conversations/{cid}").status_code == 404
    assert client.delete(f"/conversations/{cid}").status_code == 404


@pytest.mark.parametrize("bad", [
    {"messages": []},                                                    # nothing to save
    {"messages": [{"role": "system", "content": "x"}]},                  # only user and assistant turns
    {"messages": [{"role": "user"}]},                                    # content is required
    {"messages": [{"role": "user", "content": "q"}] * (conv.MAX_MESSAGES + 1)},
    {"system": "Z"},
    {"doc_ids": ["../x"]},
])
def test_api_rejects_a_bad_body_and_saves_nothing(client, made, bad):
    cid = made()
    assert client.put(f"/conversations/{cid}", json=body(**bad)).status_code in (400, 422)
    assert conv.get(cid) is None


def test_api_keeps_only_the_known_message_fields(client, made):
    cid = made()
    messy = turn()
    messy[0]["junk"] = "x" * 10
    client.put(f"/conversations/{cid}", json=body(messy))
    assert "junk" not in client.get(f"/conversations/{cid}").json()["messages"][0]


# ---- names ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("reply,name", [
    ("Nike fiscal 2023 revenue", "Nike fiscal 2023 revenue"),
    ('"TCP connection states."', "TCP connection states"),
    ("Name: GeM handbook overview", "GeM handbook overview"),
    ("\n**Intern role requirements**\nBecause the question asks...", "Intern role requirements"),
    ("x" * (conv.TITLE_CHARS + 1), None),
    ("  ", None),
])
def test_a_reply_is_cleaned_into_a_name(reply, name):
    assert conv.clean_name(reply) == name


def test_the_first_save_with_an_answer_names_the_chat_and_later_saves_keep_the_name(client, made, namer):
    cid = made()
    assert client.put(f"/conversations/{cid}", json=body(doc_ids=["AMD_2022_10K"])).json()["title"] == NAME
    asked = namer.prompts[0]
    assert "Documents: AMD" in asked and "What was AMD's revenue?" in asked and "$23.6 billion" in asked and "[1]" not in asked
    namer.reply = "Something else"
    r = client.put(f"/conversations/{cid}", json=body(turn() + turn("And in 2021?", "It was $16.4 billion [1].")))
    assert r.json()["title"] == NAME and namer.n == 1        # named once, never asked again


def test_a_question_without_an_answer_is_not_named(namer):
    assert asyncio.run(conv.suggest_name([{"role": "user", "content": "What was AMD's revenue?"}], [])) is None
    assert namer.n == 0


@pytest.mark.parametrize("failure", [llm.LLMUnavailable("no key"), "x" * 100], ids=["call fails", "unusable reply"])
def test_without_a_usable_name_the_question_is_the_name(client, made, namer, failure):
    cid = made()
    namer.reply = failure
    assert client.put(f"/conversations/{cid}", json=body()).json()["title"] == "What was AMD's revenue?"
    assert not conv.is_named(cid)
    if isinstance(failure, Exception):   # a junk reply is cached, so only a failed call is asked again by a later save
        namer.reply = NAME
        assert client.put(f"/conversations/{cid}", json=body(turn() + turn("And in 2021?", "Less."))).json()["title"] == NAME


def test_a_name_passed_to_save_is_kept_by_later_saves(made):
    cid = made()
    assert conv.save(cid, turn(), "C", [], name="AMD notes")["title"] == "AMD notes"
    assert conv.save(cid, turn() + turn("more?", "Yes."), "C", [])["title"] == "AMD notes" and conv.is_named(cid)


def test_renaming_sets_the_name_keeps_the_place_in_the_list_and_survives_saving(client, made, namer):
    older, newer = made(), made()
    client.put(f"/conversations/{older}", json=body())
    client.put(f"/conversations/{newer}", json=body())
    r = client.patch(f"/conversations/{older}", json={"title": "  My   AMD\nnotes "})
    assert r.status_code == 200 and r.json() == {"conv_id": older, "title": "My AMD notes"}
    rows = [c for c in client.get("/conversations").json() if c["conv_id"] in (older, newer)]
    assert [c["conv_id"] for c in rows] == [newer, older] and rows[1]["title"] == "My AMD notes"
    namer.reply = "Something else"
    assert client.put(f"/conversations/{older}", json=body(turn() + turn("more?", "Yes."))).json()["title"] == "My AMD notes"


@pytest.mark.parametrize("title", ["", "   ", "x" * (conv.TITLE_MAX + 1)])
def test_renaming_rejects_an_empty_or_long_name(client, made, title):
    cid = made()
    client.put(f"/conversations/{cid}", json=body())
    assert client.patch(f"/conversations/{cid}", json={"title": title}).status_code == 422
    assert (conv.get(cid) or {}).get("title") == NAME


@pytest.mark.parametrize("cid", [uuid.uuid4().hex, "short", "../etc", "G" * 32])
def test_renaming_an_unknown_or_malformed_id_is_a_404(client, cid):
    assert client.patch(f"/conversations/{cid}", json={"title": "x"}).status_code == 404

