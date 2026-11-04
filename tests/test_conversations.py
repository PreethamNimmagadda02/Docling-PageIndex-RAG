"""Saved conversations: the module and the API routes, on the real database. A test only ever reads or removes the
conversations it made itself (random ids, removed afterwards), because the live stack holds real ones."""
import uuid

import pytest
from fastapi.testclient import TestClient

from rag import conversations as conv


@pytest.fixture
def made():
    """new() -> a fresh conversation id; everything made here is deleted afterwards, whatever else is stored."""
    ids: list[str] = []

    def new() -> str:
        ids.append(uuid.uuid4().hex)
        return ids[-1]
    yield new
    for i in ids:
        conv.delete(i)


@pytest.fixture
def client():
    import api.main as main
    with TestClient(main.app) as c:
        yield c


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
    assert r.status_code == 200 and r.json() == {"conv_id": cid, "title": "What was AMD's revenue?"}
    row = next(c for c in client.get("/conversations").json() if c["conv_id"] == cid)
    assert row["messages"] == 2 and row["title"] == "What was AMD's revenue?" and "T" in row["updated_at"]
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
