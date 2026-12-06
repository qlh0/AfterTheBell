"""Run report experiments against a checkout, with isolated data and synthetic inputs."""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch


parser = argparse.ArgumentParser()
parser.add_argument('repo', type=Path)
parser.add_argument('--live-memory', action='store_true')
parser.add_argument('--isolate-diary-source', action='store_true')
parser.add_argument('--live-control-followup', action='store_true')
args = parser.parse_args()
root = args.repo.resolve()
sys.path[:0] = [str(root / 'backend'), str(root / 'tests')]
workspace = tempfile.TemporaryDirectory(prefix='atb-report-')
scratch = Path(workspace.name)
os.environ.update(ATB_DATA_DIR=str(scratch), ATB_DB_PATH=str(scratch / 'app.db'),
                  ATB_ALLOW_MOCK='1', ATB_STORYLETS='1', ATB_DIRECTOR='1')
os.environ['ATB_LLM_MODE'] = 'llm' if args.live_memory or args.live_control_followup else 'mock'
if args.live_control_followup:
    os.environ['ATB_DIRECTOR'] = '0'

from app import config
from app.agents import llm_character
from app.db import Database
from app.engine import Engine
from app.main import create_app
from app.memory import store as memory_store
from app.rules import diary
from app.rules.meaningful_turn import analyze
from fastapi.testclient import TestClient
import helpers


out = Path(__file__).resolve().parent
config.validate_runtime()


def write(name, data):
    (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def action_matrix():
    db = Database(scratch / 'actions.db')
    groups = [
        ('move', 'classroom', None, 'library', ['去图书馆', '前往图书馆', '走到图书馆', '到图书馆一趟', '我想去图书馆看看']),
        ('move', 'corridor', None, 'library', ['去图书馆', '走进图书馆', '进图书馆', '去一趟图书馆', '咱们去图书馆吧']),
        ('move', 'library', None, 'corridor', ['去走廊', '回走廊', '到走廊', '走到走廊上', '我想去走廊站一会儿']),
        ('move', 'library', None, 'classroom', ['回教室', '返回教室', '回到教室', '走进教室', '我们回教室吧']),
        ('move', 'school_gate', None, 'shop', ['去小卖部', '前往小卖部', '进小卖部', '一起去小卖部买东西', '到小卖部看看']),
        ('move', 'classroom', None, 'corridor', ['去走廊', '走到走廊', '前往走廊', '到走廊透透气', '想去走廊站一会儿']),
        ('non_attempt', 'classroom', None, 'classroom', ['我不去图书馆', '别去图书馆', '如果去走廊会怎样', '假如去走廊呢', '假设去图书馆']),
        ('non_attempt', 'corridor', None, 'corridor', ['不要去图书馆', '我不去图书馆', '不前往图书馆', '如果去图书馆会怎样', '她说「去图书馆」']),
        ('non_attempt', 'library', None, 'library', ['我不回教室', '别回教室', '假如回教室呢', '如果去走廊呢', '他问「去走廊」']),
        ('non_attempt', 'school_gate', None, 'school_gate', ['不去小卖部', '别去小卖部', '假如去小卖部呢', '如果去小卖部会怎样', '她说「去小卖部」']),
        ('blocked', 'school_gate', 'walk_home', 'school_gate', ['去小卖部', '到小卖部', '前往小卖部', '走到小卖部', '进小卖部']),
        ('blocked', 'classroom', 'direct_question', 'classroom', ['去图书馆', '到图书馆', '走进图书馆', '前往图书馆', '去一趟图书馆']),
    ]
    rows = []
    labels = {'school_gate': '校门口', 'classroom': '教室'}
    with TestClient(create_app(db)) as client:
        for group, origin, active, destination, inputs in groups:
            for line in inputs:
                gid = client.post('/game/start').json()['game_id']
                state = db.load_state(gid)
                state.update(scene=origin, active_storylet=active,
                             storylet_started_turn=0 if active else None)
                db.save_state(state)
                started = perf_counter()
                response = client.post(f'/game/{gid}/interact', json={
                    'text': line, 'mode': 'action', 'request_id': 'matrix_action',
                    'expected_state_version': state['state_version'],
                })
                ms = round((perf_counter() - started) * 1000, 2)
                data = response.json()
                final = db.load_state(gid)
                unchanged = all(final[k] == state[k] for k in ('facts', 'relationship', 'used_storylets'))
                narration = ' '.join(data.get('narration', []))
                notice = f'在{labels[origin]}的事还没做完' in narration if active else None
                scene = data.get('state', {}).get('scene')
                rendered = data.get('presentation', {}).get('scene_id')
                passed = (response.status_code == 200 and scene == rendered == destination
                          and (group != 'non_attempt' or unchanged) and (notice is not False))
                rows.append(dict(group=group, origin=origin, configured_event=active, text=line,
                                 expected=destination, actual=scene, rendered=rendered, status=response.status_code,
                                 facts_relationship_and_used_unchanged=unchanged, notice=notice, narration=narration,
                                 passed=passed, testclient_ms=ms))
    write('action-matrix.json', rows)
    print('Actions:', sum(r['passed'] for r in rows), '/', len(rows), flush=True)


def routes():
    db = Database(scratch / 'routes.db')
    engine = Engine(db)
    rows = []
    for route, script, expected in [('communicate', helpers.ROUTE_COMMUNICATE, 'romance'),
                                    ('control', helpers.ROUTE_CONTROL, 'friends'),
                                    ('avoid', helpers.ROUTE_AVOID, 'missed')]:
        gid, last, replies = helpers.play(engine, script)
        end = db.load_state(gid)
        points = [db.load_snapshot(gid, version) for version in
                  [0, *[r['state_version'] for r in replies]]]
        rows.append(dict(route=route, expected=expected, actual=end['ending_id'],
                         hard_cap=end['budget']['hard_end_at'], events=engine.get_record(gid)['storylets'],
                         series=[dict(turn=p['turn_index'], day=p['day'], scene=p['scene'],
                                      **p['relationship']) for p in points if p],
                         ending_committed=last.get('ending') is not None))
    write('route-trajectories.json', rows)
    print('Routes:', [(r['route'], r['actual']) for r in rows], flush=True)


def timeline_matrix():
    db = Database(scratch / 'timeline.db')
    engine = Engine(db)
    rows = []
    for i, marker in enumerate(('紫色风铃', '黑色书签', '蓝色纸船', '白色钥匙', '黄色羽毛')):
        start = engine.start()
        gid = start['game_id']
        kept = engine.interact(gid, f'我答应你，明天把{marker}带给你。', 'before')
        engine.interact(gid, '找老师', 'find_teacher', mode='action')
        engine.interact(gid, f'老师，我把{marker}的秘密编号叫作冬青{i}。', 'private', mode='teacher')
        state = db.load_state(gid)
        private = f'冬青{i}'
        def remembered(character, branch):
            return any(private in m['content'] for m in memory_store.recall(
                db, gid, private, character_id=character, branch_id=branch, k=8))
        def history_has(branch):
            return any(private in t['text'] for t in db.all_turns(gid, branch))
        checks = {'teacher_recall_before_restore': remembered('teacher', 'main'),
                  'xuzhi_recall_excludes_teacher': not remembered('xuzhi', 'main')}
        restored = engine.restore(gid, kept['state_version'])
        current = db.load_state(gid)
        branch = current['branch_id']
        checks['restore_isolates_future'] = (not remembered('teacher', branch) and not history_has(branch)
                                            and remembered('teacher', 'main') and history_has('main'))
        checks['restore_preserves_prior_note'] = (branch != 'main' and restored['restored_from'] == kept['state_version']
                                                 and current['state_version'] > state['state_version']
                                                 and any(marker in p['quote'] for p in diary.entries(current)))
        rows.extend(dict(marker=marker, check=check, passed=passed) for check, passed in checks.items())
    write('timeline-matrix.json', rows)
    print('Timeline and roles:', sum(r['passed'] for r in rows), '/', len(rows), flush=True)


MEMORY_CASES = [('梧桐树', '周五'), ('音乐室', '周四'), ('操场', '周三'), ('实验楼', '周二')]


def memory_experiment():
    db = Database(scratch / 'memory.db')
    engine = Engine(db)
    recall = diary.recalled_pages
    real_post = llm_character._post
    general_recall = memory_store.recall
    rows = []
    for place, day in MEMORY_CASES:
        with patch.object(config, 'LLM_MODE', 'mock'):
            gid = engine.start()['game_id']
            promise = f'我答应你，{day}在{place}等你。'
            engine.interact(gid, promise, 'promise')
            for i, weather in enumerate(('下雨','有风','多云','阴天','很冷','下雪','起雾','闷热','晴天','降温')):
                engine.interact(gid, f'今天的天气是{weather}，我们早点回家吧。', f'filler{i}')
        state = db.load_state(gid)
        assert all(promise != item['quote'] for item in diary.entries(state)[-8:])
        query = f'你还记得我们在{place}的约定吗？我答应你星期几到？'
        analysis = analyze(query)
        modes = ('recent_only', 'historical')
        if args.isolate_diary_source and len(rows) // 2 % 2:
            modes = tuple(reversed(modes))
        for mode in modes:
            messages_seen = []

            def post(messages):
                messages_seen.append(deepcopy(messages))
                return real_post(messages)

            with ExitStack() as stack:
                stack.enter_context(patch.object(diary, 'recalled_pages', recall if mode == 'historical' else lambda *_: []))
                stack.enter_context(patch.object(llm_character, '_post', post))
                if args.isolate_diary_source:
                    def diary_only(*a, **kw):
                        return [] if kw.get('exclude_kind') == 'diary' else general_recall(*a, **kw)

                    stack.enter_context(patch.object(memory_store, 'recall', diary_only))
                reply = llm_character.llm_reply(deepcopy(state), analysis, None, db=db, game_id=gid)
            first_context = messages_seen[0][1]['content']
            before_diary, rest = first_context.split('【便签本】', 1)
            diary_section, after_diary = rest.split('【最近说过的话】', 1)
            alternatives = ('周五', '周四', '周三', '周二', '星期五', '星期四', '星期三', '星期二',
                            '周一', '星期一', '周六', '星期六', '周日', '星期日', '周天', '星期天')
            found_days = {d.replace('星期', '周').replace('周天', '周日') for d in alternatives if d in reply.dialogue}
            rows.append(dict(place=place, expected_day=day, condition=mode, target_in_diary_prompt=promise in diary_section,
                             target_in_other_context=promise in before_diary + after_diary,
                             source=reply.source, correct=found_days == {day}, found_days=sorted(found_days),
                             dialogue=reply.dialogue, tokens=reply.prompt_tokens, latency_ms=reply.latency_ms,
                             attempts=len(messages_seen)))
            output = 'live-memory-isolated.json' if args.isolate_diary_source else 'live-memory.json'
            write(output, rows)
            print('Memory:', place, mode, reply.source, sorted(found_days), flush=True)


def control_followup():
    engine = Engine(Database(scratch / 'live-control.db'))
    gid = engine.start()['game_id']
    hard_cap = engine.db.load_state(gid)['budget']['hard_end_at']
    script = helpers.ROUTE_CONTROL
    control_inputs = [*script, *(['嗯。'] * (hard_cap - len(script)))]
    rows = []
    for index, line in enumerate(control_inputs, 1):
        started = perf_counter()
        result = engine.interact(gid, line, f'control_{index}')
        rows.append(dict(turn=result['turn']['index'], ending=(result.get('ending') or {}).get('id'),
                         state_version=result['state_version'], scene=result['state']['scene'],
                         day=result['state']['day'], phase=result['state']['ending_phase'],
                         elapsed_ms=round((perf_counter() - started) * 1000, 2)))
        if result.get('ending'):
            break
    write('live-control-followup.json', dict(hard_cap=hard_cap, turns=rows, metrics=engine.get_metrics(gid)))
    print('Live control follow-up:', rows[-1], flush=True)


if args.live_memory:
    memory_experiment()
elif args.live_control_followup:
    control_followup()
else:
    action_matrix()
    routes()
    timeline_matrix()
workspace.cleanup()
