# Acronymizer Database Structure

## Overview

The database uses a normalized relational structure with junction tables to efficiently manage acronyms.

## Relational Schema

```
┌─────────────┐         ┌──────────────────┐         ┌──────────────┐
│   Books     │         │  BookAcronyms    │         │  Acronyms    │
├─────────────┤         ├──────────────────┤         ├──────────────┤
│ id (PK)     │◄───────┤ book_id (FK)     │         │ id (PK)      │
│ title       │         │ acronym_id (FK)  ├────────►│ acronym      │
└─────────────┘         └──────────────────┘         └──────────────┘
```

## Tables

### 1. `Books`
Main table containing unique books.

| Column      | Type    | Description                          |
|-------------|---------|--------------------------------------|
| id          | INTEGER | Auto-incremented primary key         |
| title       | TEXT    | Unique book title                    |

**Indexes**:
- `idx_books_title` on `title`

### 2. `Acronyms`
Table containing all unique acronyms (deduplicated).

| Column      | Type    | Description                          |
|-------------|---------|--------------------------------------|
| id          | INTEGER | Auto-incremented primary key         |
| acronym     | TEXT    | Unique acronym                       |

**Indexes**:
- `idx_acronyms_acronym` on `acronym`

**Example acronyms**:
- `רמב"ם`
- `שו"ע או"ח`
- `ב"ק`
- `משנ"ב`

### 3. `BookAcronyms`
Many-to-many junction table between Books and Acronyms.

| Column       | Type    | Description                          |
|--------------|---------|--------------------------------------|
| id           | INTEGER | Auto-incremented primary key         |
| book_id      | INTEGER | Foreign key to Books(id)             |
| acronym_id   | INTEGER | Foreign key to Acronyms(id)          |

**Constraints**:
- `FOREIGN KEY (book_id)` → `Books(id)` ON DELETE CASCADE
- `FOREIGN KEY (acronym_id)` → `Acronyms(id)` ON DELETE CASCADE
- `UNIQUE(book_id, acronym_id)` - Prevents duplicates

**Indexes**:
- `idx_book_acronyms_book_id` on `book_id`
- `idx_book_acronyms_acronym_id` on `acronym_id`

### 4. `AliasRules`
General rules that derive aliases from a book's title, so a family of books does not need one literal alias per book. SeforimLibrary copies the table verbatim (same ids) into `seforim.db` as `book_alias_rule(id, kind, pattern, replacement)`.

| Column      | Type    | Description                                             |
|-------------|---------|---------------------------------------------------------|
| id          | INTEGER | Auto-incremented primary key; also the order of rules   |
| kind        | TEXT    | Rule kind (see below)                                   |
| pattern     | TEXT    | Words matched in the title                              |
| replacement | TEXT    | Words that replace them (`''` only where noted)         |

**Constraints**: `UNIQUE(kind, pattern, replacement)`.

## Alias rules

### Normalized strings
`pattern`, `replacement` and the titles the rules run on are normalized the way the app's `normalizeForFindRefMatch` does: niqqud and cantillation removed, quotes, geresh and gershayim deleted, any other character that is not a Hebrew letter, a-z or 0-9 (hyphen, maqaf, comma, parentheses…) becomes a space, single spaces, trimmed. `רמב"ם על משנה, ברכות` becomes `רמבם על משנה ברכות`. `scripts/validate-db.sh` rejects rows that are not normalized, unknown kinds and empty replacements where they are not allowed.

### Kinds
A title is a list of words. "Starts with P" means the first words equal the words of P; all matching is on whole words.

| kind | replacement | Derived alias |
|---|---|---|
| `collective` | required | Title starts with `P` and has more words: `R + ' ' + rest`. A collective name of a set of books: `רמבם על משנה ברכות` → `פיהמ ברכות`. |
| `section` | required | Title ends with ` על P` or ` על מסכת P`, with a non-empty owner `O` before ` על`: `O + ' ' + R`. Section abbreviation: `ריטבא על ראש השנה` → `ריטבא רה`. |
| `novellae_prefix` | must be `''` | A single word: when a `section` owner starts with it, the `section` alias is also produced without it: `חידושי רמבן על בבא מציעא` → `רמבן במ`. |
| `phrase` | required | `P` anywhere in the title may be written `R`: `תוספות` → `תוס`, `רבי עקיבא איגר` → `רעקא`. |
| `after_al` | may be `''` | Like `phrase`, but only where `P` comes right after the word `על` (the base book of a commentary). An empty `R` drops `P`, but only when words follow it: `X על משנה תורה הלכות Y` → `X על Y`, `X על רמבם Y`. |
| `category` | required, may equal `P` | `P` is a root category of the library (`category.parentId IS NULL` in `seforim.db`). A base book (`book.isBaseBook = 1`) under it gets `R + ' ' + N`, where `N` is the title without a leading `P + ' '`: `משנה ברכות` under `משנה` with `R = משניות` → `משניות ברכות`; `ברכות` under `תלמוד בבלי` with `R = תלמוד בבלי` → `תלמוד בבלי ברכות`. A book titled `P` itself gets none. Only the app's official catalog knows categories, so the aliases belong to that book, not to its title: personal books, attached databases and this repository's own `Books` table get none. |

Unknown kinds are ignored by every consumer (forward compatibility), and a database without the table has no rules.

### Algorithm (per title `T`)
1. **Structural aliases** `S`: every matching `collective` row, then every matching `section` row (each followed by its `novellae_prefix` variants, in id order), then every matching `category` row (a base book only).
2. **Phrase variants** of `T` and of every alias in `S`, in that order. Scan the words left to right. At each position take the longest `P` among the `phrase` rows and the applicable `after_al` rows that match there; the slot's alternatives are the original words followed by the replacements of the rows with that same `P`, in id order (duplicates dropped). Continue after the matched words; an unmatched word is a slot of its own. The variants are the cartesian product of the slots (leftmost slot varies slowest), without the unchanged combination, joining non-empty parts with single spaces, at most **32** per source string.
3. The result is `S` followed by the variants, without duplicates and without `T` itself.

The app keeps the `category` aliases (with their phrase variants) with the base book's literal aliases, after them, so they are not offered to another book of the same title. They are filtered like derived aliases (see the catalog step below), and a derived alias of another book that equals one of them is dropped as it would be for a literal alias.

`data/alias_rules_cases.tsv` holds the shared test vectors (the app and the website use them as fixtures); `scripts/alias_rules.py` is the reference implementation (`scripts/alias_rules.py acronymizer.db --check data/alias_rules_cases.tsv`). `data/category_rules_cases.tsv` adds the root category of a base book to each case (`--check-category`).

The PR and release workflows check these vectors against the built database. The canonical exporter and web editor also accept older databases or dumps without `AliasRules`, treating them as an empty rule set.

### Catalog step (consumers)
A derived alias never overrides an explicit name: it is dropped when, compared without the inner words `על`/`מסכת`, it equals the title or a literal alias of another book, or a derived alias of another book (then it is ambiguous). Literal aliases in `BookAcronyms` always come first.

`data/literal_alias_cases.tsv` protects exact literal aliases needed by supported
app versions and partial-name ranking. `validate-db.sh` checks these separately
from normalized ownership: deriving the same full name does not preserve a
literal alias's prefix or substring matches, quoted words, or punctuation.
Retire these cases only after supported app releases can replace their behavior
and partial-query regression checks pass against the current library catalog.

## Compatibility View

### `AcronymResults` (View)
View to ensure backward compatibility with the old CSV format.

```sql
CREATE VIEW AcronymResults AS
SELECT
    b.id,
    b.title AS book_title,
    COALESCE(GROUP_CONCAT(a.acronym, ','), '') AS terms
FROM Books b
LEFT JOIN BookAcronyms ba ON b.id = ba.book_id
LEFT JOIN Acronyms a ON ba.acronym_id = a.id
GROUP BY b.id, b.title
ORDER BY b.id;
```

This view allows using old queries without modification.

## Unmatched titles (`data/unmatched.tsv`)

SeforimLibrary copies a book's acronyms only when its title here equals the library title (after removing quotes or punctuation). Books with no matching title in the library are kept in `data/unmatched.tsv` (`title<TAB>alias`, one row per acronym) instead of `data/acronymizer.sql`, so they are not built into the released database.

When such a book enters the library, move its rows back into the dump under the library's exact title. `scripts/validate-db.sh` counts books that moved from the previous release into this file as still present, so parking them is not a regression.

## Relational Structure Benefits

### 1. **No Duplication**
Each acronym is stored only once, even if used by multiple books.

**Example**: The acronym `רמב"ם` is stored once, but linked to:
- משנה תורה, הלכות דעות
- משנה תורה, הלכות שבת
- משנה תורה, הלכות ברכות
- ... (88 books total)

### 2. **Efficient Search**
Indexes enable fast searches:
- By book title
- By acronym
- Optimized many-to-many relationships

### 3. **Data Integrity**
- FOREIGN KEY constraints guarantee referential integrity
- UNIQUE constraints prevent duplicates
- CASCADE allows clean deletion

### 4. **Simplified Maintenance**
- Modify an acronym → single row in `Acronyms`
- Add an acronym to a book → single row in `BookAcronyms`
- Delete a book → automatic link deletion (CASCADE)

## Common Queries

### Find all acronyms for a book

```sql
SELECT a.acronym
FROM Books b
JOIN BookAcronyms ba ON b.id = ba.book_id
JOIN Acronyms a ON ba.acronym_id = a.id
WHERE b.title = 'בראשית';
```

### Find all books for an acronym

```sql
SELECT b.title
FROM Acronyms a
JOIN BookAcronyms ba ON a.id = ba.acronym_id
JOIN Books b ON ba.book_id = b.id
WHERE a.acronym = 'רמב"ם';
```

### Count acronyms per book

```sql
SELECT b.title, COUNT(ba.acronym_id) as acronym_count
FROM Books b
LEFT JOIN BookAcronyms ba ON b.id = ba.book_id
GROUP BY b.id, b.title
ORDER BY acronym_count DESC;
```

### Find acronyms shared by multiple books

```sql
SELECT a.acronym, COUNT(ba.book_id) as book_count
FROM Acronyms a
JOIN BookAcronyms ba ON a.id = ba.acronym_id
GROUP BY a.id, a.acronym
HAVING COUNT(ba.book_id) > 1
ORDER BY book_count DESC;
```

## Migration

Migration from the old CSV format to the relational structure was handled by the Kotlin script `MigrateToRelational.kt` (now removed as it was a one-shot operation).

### Migration Process (completed)

1. **Automatic backup**: Created backup with timestamp
2. **Schema creation**: Books, Acronyms, BookAcronyms tables
3. **Book migration**: Copied from AcronymResults to Books
4. **Acronym extraction**: Parsed CSV and deduplicated
5. **Link creation**: Populated BookAcronyms
6. **Renaming**: AcronymResults → AcronymResults_old
7. **Compatibility view**: Created AcronymResults view
8. **Verification**: Record counting

### Rollback

If necessary, restore from backup:

```bash
cp acronymizer_backup_TIMESTAMP.db acronymizer.db
```

## Database Cleanup

After migration, cleanup was performed to optimize the structure.

### Cleanup Operations (completed)

1. **Backup creation**: Automatic backup with timestamp
2. **Table recreation**: New tables without timestamp fields
3. **Data migration**: Copied data (id, title, acronym)
4. **Old table deletion**: Including AcronymResults_old
5. **Renaming**: Activated new tables
6. **Index recreation**: To maintain performance
7. **View recreation**: AcronymResults without created_at
8. **VACUUM**: Disk space recovery (58% reduction)

## Statistics (after migration and cleanup)

- **Books**: 6,878
- **Unique Acronyms**: 27,475
- **Book-Acronym Links**: 28,273
- **Average acronyms per book**: ~4.1
- **Database size**: 5.9 MB (after VACUUM)

### Optimizations Applied

1. **Relational migration**: Transformation from CSV structure to normalized tables
   - Acronym deduplication (unique storage)
   - Many-to-many relationships via junction table

2. **Database cleanup**:
   - Removed all `created_at` and `updated_at` fields
   - Deleted old `AcronymResults_old` table
   - VACUUM to recover disk space
   - **Size reduction**: 14 MB → 5.9 MB (58% savings)

## Maintenance

### Add an acronym to a book

```sql
INSERT INTO BookAcronyms (book_id, acronym_id)
SELECT
    (SELECT id FROM Books WHERE title = 'בראשית'),
    (SELECT id FROM Acronyms WHERE acronym = 'בר''')
WHERE NOT EXISTS (
    SELECT 1 FROM BookAcronyms
    WHERE book_id = (SELECT id FROM Books WHERE title = 'בראשית')
    AND acronym_id = (SELECT id FROM Acronyms WHERE acronym = 'בר''')
);
```

### Remove an acronym from a book

```sql
DELETE FROM BookAcronyms
WHERE book_id = (SELECT id FROM Books WHERE title = 'בראשית')
AND acronym_id = (SELECT id FROM Acronyms WHERE acronym = 'בר''');
```

### Clean up orphaned acronyms

```sql
DELETE FROM Acronyms
WHERE id NOT IN (SELECT DISTINCT acronym_id FROM BookAcronyms);
```
