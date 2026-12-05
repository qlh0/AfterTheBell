import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.db import Database
from app.engine import VersionConflict
from app.memory import store


@pytest.mark.parametrize("target", ["add_memory", "add_event"])
def test_interact_core_failure_rolls_back_and_request_can_retry(engine, db, monkeypatch, target):
    game_id = engine.start()["game_id"]
    old_turns = db.all_turns(game_id)
    old_events = db.list_events(game_id)
    state = db.load_state(game_id)
    if target == "add_event":
        state["turn_index"] = 4
        db.save_state(state)

    def fail(*args, **kwargs):
        raise RuntimeError("injected")

    with monkeypatch.context() as patch:
        patch.setattr(db, target, fail)
        with pytest.raises(RuntimeError, match="injected"):
            engine.interact(game_id, "我很担心你，今天还好吗？", "same_request", 0)
    assert db.load_state(game_id) == state
    assert db.load_snapshot(game_id, 1) is None
    assert db.get_cached_response(game_id, "same_request") is None
    assert db.all_turns(game_id) == old_turns
    assert db.list_events(game_id) == old_events
    assert not store.recall(db, game_id, "担心")
    result = engine.interact(game_id, "我很担心你，今天还好吗？", "same_request", 0)
    assert engine.interact(game_id, "我很担心你，今天还好吗？", "same_request", 0) == result
    assert sum(row["role"] == "player" for row in db.all_turns(game_id)) == 1


@pytest.mark.parametrize("same_request", [True, False])
def test_concurrent_interactions_commit_only_one_context(engine, db, monkeypatch, same_request):
    game_id = engine.start()["game_id"]
    original = db.save_state_cas
    barrier = Barrier(5)

    def concurrent(*args, **kwargs):
        barrier.wait(timeout=5)
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "save_state_cas", concurrent)

    def interact(index):
        request = "same_id" if same_request else f"req_{index}"
        try:
            return engine.interact(game_id, "我很担心你，今天还好吗？", request, 0)
        except VersionConflict:
            return None

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(interact, range(5)))
    assert sum(result is not None for result in results) == (5 if same_request else 1)
    assert sum(row["role"] == "player" for row in db.all_turns(game_id)) == 1
    assert db.load_state(game_id)["state_version"] == 1


def test_restore_is_atomic_and_skips_later_advance_at_same_turn(engine, db, monkeypatch):
    game_id = engine.start()["game_id"]
    one = engine.advance(game_id, "advance_1")
    two = engine.advance(game_id, "advance_2")
    assert one["turn"]["index"] == two["turn"]["index"] == 0
    with monkeypatch.context() as patch:
        def fail(*args, **kwargs):
            raise RuntimeError("injected")
        patch.setattr(db, "add_event", fail)
        with pytest.raises(RuntimeError):
            engine.restore(game_id, one["state_version"])
    assert db.load_state(game_id)["state_version"] == two["state_version"]
    restored = engine.restore(game_id, one["state_version"])
    rows = db.all_turns(game_id, restored["branch_id"])
    assert {row["state_version"] for row in rows} == {0, 1}
    assert len(db.all_turns(game_id)) > len(rows)


def test_start_is_atomic(engine, db, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("injected")
    monkeypatch.setattr(db, "add_turn", fail)
    with pytest.raises(RuntimeError):
        engine.start()
    assert db.list_games() == []


def test_legacy_owner_migration_is_idempotent(tmp_path):
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE memories (
                id INTEGER PRIMARY KEY, game_id TEXT, kind TEXT, content TEXT, importance INTEGER,
                turn_index INTEGER, source_event_id TEXT, tags_json TEXT, created_at TEXT
            );
            INSERT INTO memories VALUES (1, 'game', 'episode', '玩家说「原话」，她回应「听到了」', 4, 1, NULL, '[]', '');
            INSERT INTO memories VALUES (2, 'game', 'episode', '不明确来源', 5, 2, NULL, '[]', '');
        """)
    Database(path)
    db = Database(path)
    assert [m["content"] for m in store.recall(db, "game", "原话")] == ["玩家说「原话」，她回应「听到了」"]
    assert store.recall(db, "game", "原话", character_id="teacher") == []
    with db.read() as conn:
        assert conn.execute("SELECT count(*) FROM memories").fetchone()[0] == 2
