"""有限长期记忆：结构化写入 + 规则/关键词召回（首版不用向量库）。

存什么：承诺、误会状态、关键经历、冲突。
召回什么：按「与当前输入的关键词重叠」+ 重要度 + 新近度排序，取前 k 条。
"""

from __future__ import annotations

import json
from sqlite3 import Connection
from typing import Any, Callable

from ..db import Database


def remember(
    db: Database,
    game_id: str,
    kind: str,
    content: str,
    importance: int = 3,
    turn_index: int = 0,
    source_event_id: str | None = None,
    tags: list[str] | None = None,
    branch_id: str = "main",
    *, character_id: str, source: str, state_version: int, emotion: str | None = None,
    connection: Connection | None = None,
) -> None:
    db.add_memory(game_id, kind, content, importance, turn_index, source_event_id,
                  tags or [], branch_id=branch_id, character_id=character_id, source=source,
                  state_version=state_version, emotion=emotion, connection=connection)


def _tokens(text: str) -> set[str]:
    """极简中文切分：按标点/空白切，再取 2-3 字片段做重叠匹配。"""
    import re

    clean = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", " ", text)
    chunks = [c for c in clean.split() if c]
    tokens: set[str] = set()
    for chunk in chunks:
        if len(chunk) <= 3:
            tokens.add(chunk)
        else:
            for i in range(len(chunk) - 1):
                tokens.add(chunk[i : i + 2])
    return tokens


def recall(db: Database, game_id: str, query: str, k: int = 6,
           branch_id: str = "main", *, character_id: str = "xuzhi",
           max_version: int | None = None, kind: str | None = None, exclude_kind: str | None = None,
           relevant_only: bool = False, text_for_match: Callable[[str], str] = str) -> list[dict[str, Any]]:
    """只召回当前时间线（分支）的记忆，读档后不会看到未来。"""
    filters = ""
    params = (game_id, branch_id, character_id)
    if max_version is not None:
        filters += " AND (state_version IS NULL OR state_version<=?)"
        params += (max_version,)
    if kind is not None:
        filters += " AND kind=?"
        params += (kind,)
    if exclude_kind is not None:
        filters += " AND kind<>?"
        params += (exclude_kind,)
    limit = "" if relevant_only else " LIMIT 60"
    with db.read() as conn:
        rows = conn.execute(
            "SELECT kind, content, importance, turn_index, tags_json, source_event_id, source, state_version, character_id FROM memories"
            " WHERE game_id=? AND branch_id=? AND character_id=?"
            + filters + " ORDER BY importance DESC, id DESC" + limit,
            params,
        ).fetchall()
    if not rows:
        return []

    q = _tokens(query)
    if relevant_only:
        q = {token for token in q if len(token) > 1}
    scored: list[tuple[float, dict[str, Any]]] = []
    for idx, row in enumerate(rows):
        tags = set(json.loads(row["tags_json"] or "[]"))
        content = row["content"]
        overlap = len(q & _tokens(text_for_match(content)))
        if relevant_only and not overlap:
            continue
        tag_hit = len(q & tags)
        # 重要度 > 新近度 > 关键词重叠
        score = overlap * 2.0 + tag_hit * 2.5 + row["importance"] * 0.8 - idx * 0.15
        scored.append(
            (
                score,
                {
                    "kind": row["kind"],
                    "source_event_id": row["source_event_id"],
                    "source": row["source"],
                    "state_version": row["state_version"],
                    "character_id": row["character_id"],
                    "content": content,
                    "importance": row["importance"],
                    "turn_index": row["turn_index"],
                    "tags": sorted(tags),
                },
            )
        )
    scored.sort(key=lambda x: -x[0])
    return [item for score, item in scored[:k] if relevant_only or score > 0]


def format_for_prompt(memories: list[dict[str, Any]]) -> str:
    if not memories:
        return "（暂无重要记忆）"
    lines = []
    for m in memories:
        lines.append(f"- [{m['kind']}] {m['content']}")
    return "\n".join(lines)
