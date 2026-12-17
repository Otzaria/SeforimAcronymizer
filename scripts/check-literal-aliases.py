#!/usr/bin/env python3
"""Check literal aliases that derived rules cannot replace for supported readers."""

import sqlite3
import sys
from pathlib import Path


def check(db_path, cases_path):
    with sqlite3.connect(f'file:{Path(db_path).resolve()}?mode=ro', uri=True) as db:
        aliases = set(db.execute('''
            SELECT b.title, a.acronym FROM BookAcronyms ba
            JOIN Books b ON b.id = ba.book_id
            JOIN Acronyms a ON a.id = ba.acronym_id
        '''))

    count = failures = 0
    for line_number, line in enumerate(Path(cases_path).read_text(encoding='utf-8').splitlines(), 1):
        if not line or line.startswith('#'):
            continue
        title, alias = line.split('\t')
        count += 1
        # Exact strings matter: quotes affect ranking, punctuation can encode an
        # amud, and partial-name matching distinguishes literal from derived names.
        if (title, alias) not in aliases:
            failures += 1
            print(f'{cases_path}:{line_number}: missing literal {alias!r} for {title!r}')
    print(f'Literal aliases: {count} cases, {failures} failures')
    return failures == 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: check-literal-aliases.py <db> <cases.tsv>')
    sys.exit(0 if check(sys.argv[1], sys.argv[2]) else 1)
