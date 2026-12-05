from app.engine import DAY_TWO_OPENING


def test_day_two_opens_in_transition_and_does_not_repeat(engine):
    game_id = engine.start()["game_id"]
    engine.advance(game_id, "advance_one")
    response = engine.advance(game_id, "advance_two")
    assert response["state"]["day"] == 2
    assert response["turn"]["index"] == 0
    assert response["narration"].count(DAY_TWO_OPENING) == 1
    assert engine.advance(game_id, "advance_two") == response
    assert DAY_TWO_OPENING not in engine.interact(game_id, "晚上好", "after_opening")["narration"]


def test_legacy_planning_snapshot_remains_playable(engine, db):
    game_id = engine.start()["game_id"]
    state = db.load_state(game_id)
    state.update(day=2, state_version=1, day2_plan={"status": "pending"},
                 pending_day_opening=DAY_TWO_OPENING)
    db.save_state(state)
    engine.restore(game_id, 1)
    assert "day2_plan" not in db.load_state(game_id)
    first = engine.interact(game_id, "你好", "legacy_first")
    assert first["narration"].count(DAY_TWO_OPENING) == 1
    assert DAY_TWO_OPENING not in engine.interact(game_id, "你好", "legacy_next")["narration"]


def test_retired_route_is_unregistered(client):
    assert "/game/{game_id}/day-plan" not in client.app.openapi()["paths"]
