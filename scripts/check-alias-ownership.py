#!/usr/bin/env python3
"""Check explicit name ownership against reviewed alias/title TSV cases."""

import collections
import re
import sqlite3
import sys
from pathlib import Path


def normalized_name(text):
    text = re.sub(r'[\u0591-\u05bd\u05bf-\u05c7]', '', text.lower())
    text = re.sub('["\x27״׳]', '', text)
    text = ' '.join(re.sub('[^א-תa-z0-9 ]', ' ', text).split())
    text = text.replace('וו', 'ו').replace('יי', 'י')
    return text.replace(' על ', ' ').replace(' מסכת ', ' ')


def check(db_path, cases_path):
    owners = collections.defaultdict(set)
    with sqlite3.connect(f'file:{Path(db_path).resolve()}?mode=ro', uri=True) as db:
        for title, alias in db.execute('''
            SELECT b.title, a.acronym FROM BookAcronyms ba
            JOIN Books b ON b.id = ba.book_id
            JOIN Acronyms a ON a.id = ba.acronym_id
            UNION ALL SELECT title, title FROM Books
        '''):
            owners[normalized_name(alias)].add(title)

    count = 0
    failures = 0
    for line_number, line in enumerate(Path(cases_path).read_text(encoding='utf-8').splitlines(), 1):
        if not line or line.startswith('#'):
            continue
        alias, expected = line.split('\t')
        want = set() if expected == '-' else {expected}
        got = owners[normalized_name(alias)]
        count += 1
        if got != want:
            failures += 1
            print(f'{cases_path}:{line_number}: {alias!r}: expected {sorted(want)}, got {sorted(got)}')
    print(f'Alias ownership: {count} cases, {failures} failures')
    return failures == 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: check-alias-ownership.py <db> <cases.tsv>')
    sys.exit(0 if check(sys.argv[1], sys.argv[2]) else 1)
