#!/usr/bin/env python3
"""Reference implementation of the AliasRules semantics (DATABASE_STRUCTURE.md, "Alias rules").

Usage:
  scripts/alias_rules.py <db> <normalized title>...       print the derived aliases
  scripts/alias_rules.py <db> --category <root> <title>... the same for base books under root category <root>
  scripts/alias_rules.py <db> --check <cases.tsv>          verify test vectors (exit 1 on mismatch)
  scripts/alias_rules.py <db> --check-category <cases.tsv> verify the `category` vectors (root<TAB>title<TAB>aliases)
<db> is a built acronymizer.db (scripts/build-db.sh) or seforim.db (table book_alias_rule).
"""
import itertools
import sqlite3
import sys

MAX_VARIANTS = 32  # phrase variants per source string


def load_rules(db_path):
    db = sqlite3.connect(db_path)
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    table = "AliasRules" if "AliasRules" in names else "book_alias_rule" if "book_alias_rule" in names else None
    if table is None:
        return []
    return list(db.execute(f"SELECT id, kind, pattern, replacement FROM {table} ORDER BY id"))


class Rules:
    def __init__(self, rows):
        self.collective, self.section, self.novellae, self.phrases = [], [], [], {}
        self.categories = []
        valid = []
        for _id, kind, pattern, replacement in rows:
            if replacement is None:
                replacement = ""
            if isinstance(_id, int) and isinstance(kind, str) and isinstance(pattern, str)                     and isinstance(replacement, str):
                valid.append((_id, kind, pattern, replacement))
        # Invalid rows are skipped exactly as the app does, even if validate-db.sh was bypassed.
        for _id, kind, pattern, replacement in sorted(valid):
            if not pattern or (replacement == "" and kind in ("collective", "section", "phrase", "category")):
                continue
            if kind == "collective":
                self.collective.append((pattern, replacement))
            elif kind == "section":
                self.section.append((pattern, replacement))
            elif kind == "novellae_prefix":
                self.novellae.append(pattern)
            elif kind in ("phrase", "after_al"):
                words = pattern.split(" ")
                self.phrases.setdefault(words[0], []).append((words, replacement, kind == "after_al"))
            elif kind == "category":
                self.categories.append((pattern, replacement))
            # unknown kinds are ignored


def structural(title, rules):
    out = []
    for pattern, replacement in rules.collective:
        if title.startswith(pattern + " "):
            out.append(replacement + " " + title[len(pattern) + 1:])
    for pattern, replacement in rules.section:
        if not title.endswith(" " + pattern):
            continue
        owner = title[: -len(pattern) - 1]
        if owner.endswith(" מסכת"):
            owner = owner[: -len(" מסכת")]
        if not owner.endswith(" על") or len(owner) <= len(" על"):
            continue
        owner = owner[: -len(" על")]
        out.append(owner + " " + replacement)
        for prefix in rules.novellae:
            if owner.startswith(prefix + " ") and len(owner) > len(prefix) + 1:
                out.append(owner[len(prefix) + 1:] + " " + replacement)
    return out


def phrase_variants(text, rules):
    words = text.split(" ")
    slots, i, changed = [], 0, False
    while i < len(words):
        best, alternatives = 0, []
        for pattern, replacement, after_al in rules.phrases.get(words[i], ()):
            n = len(pattern)
            if words[i:i + n] != pattern:
                continue
            if after_al and (i == 0 or words[i - 1] != "על" or (replacement == "" and i + n == len(words))):
                continue
            if n > best:
                best, alternatives = n, [replacement]
            elif n == best:
                alternatives.append(replacement)
        if best:
            changed = True
            original = " ".join(words[i:i + best])
            slot = [original]
            for alt in alternatives:
                if alt not in slot:
                    slot.append(alt)
            slots.append(slot)
            i += best
        else:
            slots.append([words[i]])
            i += 1
    if not changed:
        return []
    out = []
    for combo in itertools.islice(itertools.product(*slots), 1, None):
        out.append(" ".join(w for w in combo if w))
        if len(out) == MAX_VARIANTS:
            break
    return out


def category_aliases(title, base_category, rules):
    """`category` aliases of a base book (`isBaseBook`) whose root category is `base_category`."""
    if base_category is None:
        return []
    out = []
    for pattern, replacement in rules.categories:
        if pattern == base_category and title != pattern:
            rest = title[len(pattern) + 1:] if title.startswith(pattern + " ") else title
            out.append(replacement + " " + rest)
    return out


def derived_aliases(title, rules, base_category=None):
    result, seen = [], {title}
    sources = [title]
    for alias in structural(title, rules) + category_aliases(title, base_category, rules):
        if alias not in seen:
            sources.append(alias)
            seen.add(alias)
            result.append(alias)
    for source in sources:
        for alias in phrase_variants(source, rules):
            if alias not in seen:
                seen.add(alias)
                result.append(alias)
    return result


def main(argv):
    if (len(argv) < 3
            or (argv[2] in ("--check", "--check-category") and len(argv) != 4)
            or (argv[2] == "--category" and len(argv) < 5)):
        print(__doc__)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    rules = Rules(load_rules(argv[1]))
    if argv[2] in ("--check", "--check-category"):
        failures = 0
        for n, line in enumerate(open(argv[3], encoding="utf-8"), 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            fields = line.split("\t")
            field_count = 3 if argv[2] == "--check-category" else 2
            if len(fields) != field_count:
                failures += 1
                print(f"line {n}: expected {field_count} tab-separated fields")
                continue
            base_category = None
            if field_count == 3:
                base_category, title, expected = fields
            else:
                title, expected = fields
            want = expected.split("|") if expected else []
            got = derived_aliases(title, rules, base_category)
            if got != want:
                failures += 1
                print(f"line {n}: {title}\n  expected {want}\n  got      {got}")
        print("ok" if failures == 0 else f"{failures} case(s) failed")
        return 1 if failures else 0
    base_category, titles = None, argv[2:]
    if titles[0] == "--category":
        base_category, titles = titles[1], titles[2:]
    for title in titles:
        print("\n".join(derived_aliases(title, rules, base_category)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
