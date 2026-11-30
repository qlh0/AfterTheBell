from uuid import uuid4


def test_exploration_budget_clues_and_timeline(client):
    start = client.post("/game/start", json={"exploration": True}).json()
    game = start["game_id"]
    path = f"/game/{game}"
    assert start["state"]["meters"] == {"affection": 50}
    assert start["state"]["turn"]["scene_remaining"] == 10

    def step(text, mode="action"):
        response = client.post(f"{path}/interact", json={
            "text": text, "mode": mode, "request_id": uuid4().hex,
        })
        assert response.status_code == 200, response.text
        return response.json()

    first = step("搜索教室")
    assert "笔记本" in "".join(first["narration"])
    assert first["turn"]["scene_remaining"] == 9
    notebook = step("翻开笔记本")
    assert notebook["presentation"]["prop_view"] == "prop_notebook"
    assert "理科重点班" in "".join(notebook["narration"])
    form = step("查看分班意向表")
    assert form["presentation"]["prop_view"] == "prop_class_form"
    dialogue = step("我喜欢你", "dialogue")
    assert dialogue["state"]["meters"]["affection"] > 50
    assert dialogue["turn"]["scene_remaining"] == 6

    for index in range(5):
        current = step("看看窗外")
        assert current["state"]["scene"] == "classroom"
        assert current["turn"]["scene_remaining"] == 5 - index
    moved = step("翻开笔记本")
    assert moved["state"]["scene"] == "school_gate"
    assert moved["turn"]["scene_remaining"] == 10
    assert moved["presentation"]["prop_view"] == "prop_notebook"

    teacher = step("找老师问问许栀为什么分班")
    assert teacher["presentation"]["prop_view"] == "teacher_gojo"
    assert teacher["speaker"] == "teacher"
    assert "课程更适合自己" in teacher["dialogue"]
    for _ in range(8):
        assert not step("看看路灯")["ending"]
    final = step("看看路灯")
    assert final["turn"]["index"] == 20
    assert final["ending"]
    assert client.get(f"{path}/record").status_code == 200

    steps = client.get(f"{path}/timeline", params={"branch_id": "main"}).json()["steps"]
    assert [item["index"] for item in steps] == list(range(21))
    restored = client.post(f"{path}/restore/{notebook['state_version']}").json()
    assert restored["state"]["turn"]["index"] == 2
    assert restored["state"]["turn"]["scene_remaining"] == 8
    assert restored["presentation"]["prop_view"] == "prop_notebook"
    assert max(item["turn_index"] for item in restored["history"]) == 2
    assert step("查看分班表")["turn"]["index"] == 3
    branch_steps = client.get(f"{path}/timeline", params={"branch_id": restored["branch_id"]}).json()["steps"]
    assert [item["index"] for item in branch_steps] == [0, 1, 2, 3]


def test_player_choices_change_disclosure_and_initiative(client, monkeypatch):
    from app.narrative import director_llm

    # Make unrelated director choices identical across routes.
    monkeypatch.setattr(director_llm, "choose", lambda *args, **kwargs: director_llm.DirectorChoice(None))
    start = client.post("/game/start", json={"exploration": True}).json()
    path = f"/game/{start['game_id']}"

    def step(text, mode="dialogue"):
        response = client.post(f"{path}/interact", json={
            "text": text, "mode": mode, "request_id": uuid4().hex,
        })
        assert response.status_code == 200, response.text
        return response.json()

    def score(response):
        return response["state"]["meters"]["affection"]

    question = "你为什么想换班？"
    assert "更适合我" in step(question)["dialogue"]

    assert client.post(f"{path}/restore/0").status_code == 200
    assert score(step("我不许你去重点班，听我的。")) == 42
    low = step(question)
    assert "想好了再说" in low["dialogue"]
    assert "放学碰不到" not in low["dialogue"]
    step("离开当前场景", "action")
    assert step(question)["scheduled_event_id"] is None

    assert client.post(f"{path}/restore/0").status_code == 200
    assert score(step("给许栀一点空间", "action")) == 54
    assert score(step("给许栀一点空间", "action")) == 54
    assert score(step("翻开许栀的笔记本", "action")) == 54
    assert score(step("报不报是你自己的事，我支持你的决定。")) == 60
    assert score(step("你想报理科重点班的话，我支持你的决定。分班以后我们还能一起走。")) == 68
    assert score(step("其实我喜欢你，很久了。")) == 73
    assert score(step("我有点担心你。")) == 76
    step("离开当前场景", "action")
    high = step(question)
    assert "放学碰不到" in high["dialogue"]
    assert "还愿意等我一起走" in high["dialogue"]
    assert high["scheduled_event_id"] == "walk_home"
    assert score(high) == 76
    step("离开当前场景", "action")
    record = client.get(f"{path}/record").json()
    assert any(
        item.get("impact", {}).get("disclosure") == "invites_future_walk"
        for item in record["transcript"]
    )


def test_teacher_conversation_consumes_steps_and_restores(client):
    game = client.post("/game/start", json={"exploration": True}).json()
    path = f"/game/{game['game_id']}"
    assert "谈恋爱" not in "".join(game["narration"])
    def send(text, mode="dialogue"):
        response = client.post(path + "/interact", json={
            "text": text, "mode": mode, "request_id": uuid4().hex,
        })
        assert response.status_code == 200, response.text
        return response.json()
    opening = send("找老师", "action")
    assert opening["presentation"]["teacher_active"]
    assert opening["turn"]["scene_remaining"] == 9
    assert "理科重点班" in opening["dialogue"]
    reply = send("我的成绩怎么提高？")
    assert reply["speaker"] == "teacher"
    assert "题" in reply["dialogue"]
    assert reply["turn"]["scene_remaining"] == 8
    restored = client.post(f"{path}/restore/{reply['state_version']}").json()
    assert restored["presentation"]["teacher_active"]
    assert restored["history"][-1]["role"] == "teacher"
    assert send("你今天还好吗？", "xuzhi")["speaker"] == "xuzhi"
    moved = send("离开当前场景", "action")
    assert moved["state"]["scene"] == "school_gate"
    assert not moved["presentation"]["teacher_active"]
    assert "老师" not in "".join(moved["narration"])
