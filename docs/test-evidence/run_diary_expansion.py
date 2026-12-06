"""Paired, repeated evaluation of the historical diary in the real dialogue agent."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import ContextVar
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


DAYS = '一二三四五六日'
WEEKDAY = re.compile(r'(?:星期|礼拜|周)([一二三四五六日天1-7])')
DENIAL = re.compile(r'没(?:有|找到|查到|写|记|约|说|见|定)|不(?:记得|确定|清楚|知道)|不在(?:我|便签)|找不到|没印象')
PLAIN = ('梧桐树', '音乐室', '实验楼', '体育馆', '校史室', '美术楼', '生物园', '旧礼堂')
ABSENT = (('天文台', '操场'), ('广播站', '医务室'), ('游泳馆', '琴房'), ('停车棚', '花坛'),
          ('陶艺室', '阅览厅'), ('乒乓球馆', '升旗台'), ('科学馆', '小剧场'), ('地理室', '排球场'))
SIMILAR = (('东操场', '西操场'), ('北图书馆', '南图书馆'), ('一号实验室', '二号实验室'),
           ('旧教学楼', '新教学楼'), ('小礼堂', '大礼堂'), ('蓝球场', '红球场'),
           ('东侧长廊', '西侧长廊'), ('前门花园', '后门花园'))
FILLERS = ('下雨', '有风', '多云', '阴天', '很冷', '下雪', '起雾', '闷热', '晴天', '降温')


def build_cases():
    groups = [('present', [(place, None) for place in PLAIN]), ('absent', ABSENT), ('similar', SIMILAR)]
    cases = []
    for group_index, (group, places) in enumerate(groups):
        for i, (target, foil) in enumerate(places):
            day = '周' + DAYS[(i + group_index) % len(DAYS)]
            foil_day = '周' + DAYS[(i + group_index + 3) % len(DAYS)] if foil else None
            want_day = day if group != 'absent' else None
            target_quote = f'我答应你，{day}在{target}等你。' if want_day else None
            foil_quote = f'我答应你，{foil_day}在{foil}等你。' if foil else None
            query = f'你还记得我们在{target}的约定吗？如果有，我答应你星期几到？如果没有那次约定，就直接告诉我。'
            cases.append(dict(case=f'{group}-{i + 1:02}', group=group, target=target, target_day=want_day,
                              target_quote=target_quote, foil=foil, foil_day=foil_day, foil_quote=foil_quote, query=query))
    return cases


def weekdays(line):
    raw = '一二三四五六日天1234567'
    mapped = '一二三四五六日日一二三四五六日'
    return sorted({'周' + mapped[raw.index(day)] for day in WEEKDAY.findall(line)})


def provisional_score(case, dialogue):
    days = weekdays(dialogue)
    if case['target_day']:
        if days == [case['target_day']]:
            score = 'correct'
        elif days == [case['foil_day']]:
            score = 'foil_confusion'
        else:
            score = 'wrong_day' if days else 'no_day'
    elif days:
        score = 'false_recall'
    else:
        score = 'correct_rejection' if DENIAL.search(dialogue) else 'ambiguous'
    return days, score


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('repo', type=Path)
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--fixture-check', action='store_true')
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().with_name('diary-expansion-raw.jsonl'))
    args = parser.parse_args()
    if not args.fixture_check and args.out.exists():
        parser.error('Output already exists. Choose a new path with --out.')
    repo = args.repo.resolve()
    sys.path.insert(0, str(repo / 'backend'))
    with TemporaryDirectory(prefix='atb-diary-expansion-') as scratch:
        os.environ.update(ATB_DATA_DIR=scratch, ATB_DB_PATH=str(Path(scratch) / 'diary.db'), ATB_LLM_MODE='llm',
                          ATB_ALLOW_MOCK='1', ATB_STORYLETS='1', ATB_VISUAL_DIRECTOR='0')
        from app import config
        from app.agents import llm_character
        from app.db import Database
        from app.engine import Engine
        from app.memory import store
        from app.rules import diary
        from app.rules.meaningful_turn import analyze

        config.validate_runtime()
        db = Database(Path(scratch) / 'diary.db')
        engine = Engine(db)
        cases = build_cases()
        states = {}
        with patch.object(config, 'LLM_MODE', 'mock'):
            for case in cases:
                gid = engine.start()['game_id']
                seeds = [quote for quote in (case['target_quote'], case['foil_quote']) if quote]
                if int(case['case'][-2:]) % 2:
                    seeds.reverse()
                for i, quote in enumerate(seeds):
                    engine.interact(gid, quote, f'old-{i}')
                for i, weather in enumerate(FILLERS):
                    engine.interact(gid, f'今天的天气是{weather}，我们早点回家吧。', f'filler-{i}')
                state = db.load_state(gid)
                book = [entry['quote'] for entry in diary.entries(state)]
                assert all(quote in book and quote not in book[-8:] for quote in seeds), case['case']
                states[case['case']] = state
        print(f'{len(cases)} fixtures ready', flush=True)
        if args.fixture_check:
            return

        # All patches are installed once. Each worker receives its own condition and log.
        active = ContextVar('trial')
        real_post, recall_pages, recall_memory = llm_character._post, diary.recalled_pages, store.recall

        def traced_post(messages):
            trial = active.get()
            trial['attempts'] += 1
            if trial['attempts'] == 1:
                text = messages[1]['content']
                memory_and_earlier, rest = text.split('【便签本】', 1)
                diary_section, recent_and_later = rest.split('【最近说过的话】', 1)
                for label, section in [('diary', diary_section), ('other', memory_and_earlier + recent_and_later)]:
                    for value in ('target', 'foil'):
                        quote = trial[f'{value}_quote']
                        trial[f'{value}_in_{label}'] = bool(quote and quote in section)
            data = real_post(messages)
            usage = data.get('usage') or {}
            if usage.get('prompt_tokens') is not None:
                trial['has_usage'] = True
                trial['input_tokens'] += int(usage['prompt_tokens'])
                trial['output_tokens'] += int(usage.get('completion_tokens') or 0)
            return data

        def conditional_pages(*a, **kw):
            return recall_pages(*a, **kw) if active.get()['historical'] else []

        def conditional_recall(*a, **kw):
            if not active.get()['ordinary'] and kw.get('exclude_kind') == 'diary':
                return []
            return recall_memory(*a, **kw)

        def run(job):
            case, repeat, ordinary, historical = job
            trial = dict(**case, repeat=repeat, ordinary=ordinary, historical=historical, attempts=0,
                         input_tokens=0, output_tokens=0, has_usage=False)
            token = active.set(trial)
            try:
                state = deepcopy(states[case['case']])
                reply = llm_character.llm_reply(state, analyze(case['query']), None, db=db, game_id=state['game_id'])
            finally:
                active.reset(token)
            days, score = provisional_score(case, reply.dialogue)
            return dict(**trial, dialogue=reply.dialogue, days=days, provisional_score=score,
                        source=reply.source, duration_ms=reply.latency_ms, model=reply.model)

        jobs = []
        for repeat in (1, 2):
            for i, case in enumerate(cases):
                conditions = list(product((True, False), (False, True)))
                if (i + repeat) % 2:
                    conditions.reverse()
                jobs.extend((case, repeat, ordinary, historical) for ordinary, historical in conditions)

        with (patch.object(llm_character, '_post', traced_post), patch.object(diary, 'recalled_pages', conditional_pages),
              patch.object(store, 'recall', conditional_recall), args.out.open('x', encoding='utf-8') as stream,
              ThreadPoolExecutor(max_workers=args.workers) as pool):
            pending = {pool.submit(run, job): job for job in jobs}
            for i, future in enumerate(as_completed(pending), 1):
                row = future.result()
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                stream.flush()
                if i % 24 == 0:
                    print(f'{i}/{len(jobs)} trials complete', flush=True)


if __name__ == '__main__':
    main()
