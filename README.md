# claude-skills

A small marketplace of [Claude Code](https://claude.com/claude-code) plugins and
skills. Add it once, then install any plugin from it.

## Install the marketplace

```
/plugin marketplace add nauski/claude-skills
```

Then browse and install:

```
/plugin install self-improving-claude-md
```

## Plugins

| Plugin | What it does |
|--------|--------------|
| [`self-improving-claude-md`](plugins/self-improving-claude-md) | Stop hook that reflects on each session's git diff and proposes `CLAUDE.md` updates when conventions drift. Advisory only — never auto-edits. |

## Layout

```
.claude-plugin/marketplace.json   ← lists every plugin in this repo
plugins/<name>/
  .claude-plugin/plugin.json       ← per-plugin manifest
  README.md
  skills/<name>/SKILL.md           ← the skill(s) the plugin ships
```

Each plugin is self-contained under `plugins/<name>/`. To add another, drop a new
directory there with its own `.claude-plugin/plugin.json` and append an entry to
`.claude-plugin/marketplace.json`.

## License

[MIT](LICENSE).
