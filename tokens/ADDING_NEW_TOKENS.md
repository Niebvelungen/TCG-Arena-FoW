# Adding New Token Images to `tokens/tokens.json`

How to register newly added token art (`Images/Tokens/`) in `tokens/tokens.json`.

## 1. Find what's new

```bash
git ls-files --others --exclude-standard Images/Tokens/
```

This lists untracked (new) image files. Note that images can be `.png` **or** `.jpg` —
always use the real extension of the file on disk in the entry.

## 2. Decide what to actually add

Add an entry **only for tokens that don't already have one.** Skip:

- **Renamed files** — if a rename shows up as a `D` (deleted old name) + new file in
  `git status`, and the new name already has an entry, there's nothing to add.
- **Files whose base name already exists** in `tokens.json`. Check each candidate:

  ```bash
  grep -n "Fire_Bird_100_100" tokens/tokens.json
  ```

  If it already has an `image` line, skip it (even if the new file is a different
  extension, e.g. a `.jpg` next to an existing `.png` — that's the same token in two
  formats, not a new token). If you actually want the entry to point at the new file
  instead, that's a *replacement*, not an add — confirm with the user first.

- **Watch for near-duplicates.** A suffix makes it a *different* token:
  - `Light_Bug_600_600` is NOT the same as `Light_Bug_600_600_Flying_Drain`.
  - `Light_Priest_100_400` is NOT the same as `Light_Priest_100_400_Cannot_Attack`.

  These should each get their own entry.

## 3. Naming convention

For a file `Images/Tokens/<FILE>.<ext>`:

- **key** and **`id`**: the filename (minus extension) with `_` → `-`
  e.g. `Water_Doll_200_200` → `Water-Doll-200-200`
- **`name`**: the filename (minus extension) with `_` → ` ` (spaces)
  e.g. `Water_Doll_200_200` → `Water Doll 200 200`
- **`image`**: full GitHub Pages URL with the **exact** filename, including extension
  and any non-ASCII characters (e.g. `Schrödingers`).

## 4. Entry template

```json
  "<KEY>": {
    "id": "<KEY>",
    "name": "<NAME>",
    "type": "Token",
    "face": {
      "front": {
        "name": "<NAME>",
        "type": "Token",
        "cost": 0,
        "isHorizontal": false,
        "image": "https://niebvelungen.github.io/TCG-Arena-FoW/Images/Tokens/<FILE>.<ext>"
      }
    },
    "Card type": "Token",
    "set": "token",
    "isHorizontal": false,
    "cost": 0,
    "isToken": true
  },
```

## 5. Placement

The file is **sorted alphabetically by key** (ASCII order — digits sort before
letters, so `Light-Knight-400-400` comes before `Light-Knight-Harmony-...`). Insert each
new entry at its sorted position; the cleanest way is to anchor on the opening
`"<NextKey>": {` line of the entry that should follow it and insert before it.

> Note: a handful of legacy entries at the **end** of the file are out of order. Leave
> them; still insert new entries in their correct sorted position in the main body.

## 6. Validate

After editing, confirm the JSON still parses:

```bash
python -c "import json; d=json.load(open('tokens/tokens.json', encoding='utf-8')); print('valid, keys:', len(d))"
```
