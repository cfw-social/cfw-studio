---
name: r-your-recipe
description: One sentence on what this recipe makes, and from which inputs. Replace this line.
---

# r-your-recipe

Replace this template when you add a real recipe. This file is the guiding document: when to use the recipe, how the steps and blocks fit, and any coordination the agent needs.

This folder is in today's file format: `SKILL.md`, `manifest.json` and one file per step under `steps/`. That is the format CFW reads when a bot saves a recipe. `recipe.yaml` is a preview of the later format. It is only a proposal: CFW does not read it, and it does not describe this small recipe. Leave it out of your own copy: delete it, or pack with `--leave-out recipe.yaml`.

```text
topic + brief.json
      |
      v
01 make  ----->  02 check
(image.png)      (final.png, qa_report.json)
```

## When to use

One or two sentences, plus what the final output looks like.

## Inputs

List the inputs from `manifest.json`: each `id`, whether it is required, and what the person is asked.

## How the steps and blocks fit

1. `steps/01-make.md`: make the piece from the inputs.
2. `steps/02-check.md`: run `b-qa-gate` on the result with `acceptance.json`, look at it, and save the final file.

Read `steps/_shared.md` before any step. It holds the file layout, the safety rules and the Facts rule.

A recipe refers to a block by the relative path `../../blocks/b-<name>/`. Build from the blocks and effects that exist before you add a new one. `INDEX.md` at the top of the repository lists them all.

## What to change in `manifest.json`

- `recipe`: the folder name. A template here starts with `r-`. A brand's own recipe starts with `my-`.
- `recipeVersion`: your own version for a template. For a brand's own recipe, the label CFW gives the bot.
- `label` and `deliverable`: the name people see, and what the recipe makes.
- `needs.os`: the systems the recipe runs on. The names are `macos`, `windows` and `linux`. CFW gives an order only to a bot whose system is on this list. A bot on any other system gets no order. CFW's reason is then `os_not_supported`. So before you save the first draft, list the system you will try it on. To try it on another system, add that system in a new draft first. This template lists `macos` because its check step was run there and nowhere else.
- `needs.engines`: which bot engines can run the recipe. CFW wants at least one of `codex`, `claude-code` and `api-key`.
- `needs.tools` and `needs.providers`: every tool and paid provider the steps use. Each step lists its own under `uses`, and a tool a step uses must also be in `needs.tools`.
- `inputs` and `steps`: one entry for each input, and one for each step. Every step names its `instructions` file, and that file must be in the folder.
- `neededAt`, in an input: `"start"` asks before the recipe starts. `{"step": "make"}` asks at that step.
- `weight`, in a step: a whole number, the step's share of the progress bar.
- `runsOn`, in a step: always `computer` in a brand's own recipe. That is the computer the bot runs on.
- `when`, in a step: `"always"`, or `{"inputPresent": "topic"}` for a step that runs only when that input was given.
- `saves`, in a step: the files it leaves for the next steps and for the person. `preview` is `true` for a file a person can look at, and `false` for a work file such as a report.

## Where the recipe name is written

The name `r-your-recipe` is in five files. Change it in each one:

- `manifest.json`: `recipe`.
- `SKILL.md`: the `name:` line at the top, and the title. This part holds it too: take this part out of your copy when you are done.
- `acceptance.json`: `recipe`.
- `steps/_shared.md`: the title.
- `recipe.yaml`: `id`, if you keep that file.

`tools/pack_recipe.py` sets the name in `manifest.json` only. Its report names each other file that still holds the old name.

## For a brand's own recipe

Add a short `LEARNINGS.md` at the top of your copy: one line for each version, saying what changed and why. Keep brand facts out of it. This template has none, so the pack report asks for one.

## Checks

Name what a successful recipe run looks like.

Facts rule: a recipe that writes any text (scripts, voice-over, captions, on-screen cards, headlines, quotes, calls to action, post captions) keeps the Facts rule from `AGENTS.md` word for word in `steps/_shared.md`, and each writing step opens with "Apply the Facts rule in `steps/_shared.md` to every line written here."
