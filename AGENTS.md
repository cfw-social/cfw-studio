# CFW Studio — project rules

Shared rules: the owner's coding agents also follow the owner's shared rules, which they load separately. A brand's bot does not need them. This file adds only what is true here.

## Purpose

CFW Studio holds **templates**: recipes, blocks and effects. A template teaches. It never runs for a brand.

Your brand's bot reads a template here, builds its own recipe, saves it as a draft in that brand's recipe library inside CFW Social, and tries it. The saved recipe is what runs.

```text
 CFW Studio (this repo)            CFW Social, one per brand
 templates: teach only    read     recipe library: what runs
 vetted, then merged  ------->  bot builds, saves, tries, locks in
```

The names "templates", "recipe library" and "built-in recipes" are proposed. The owner has not confirmed them.

Two kinds of agent read this page. A brand's bot reads the next part. An agent that changes this repository reads the part after it. The Facts rule, the hard rules and the Do not list are for both.

## If you are a brand's bot

You are here to build one brand's own recipe. You read this repository. You do not change it, and you open no pull request for a brand's recipe.

The CFW bot guide has the whole loop, the limits and the rules CFW checks: `https://app.cfw.social/assets/bot-studio.md`. If this page and the guide differ, the guide is right. This page says where things are in this repository.

Words used below:

- A **block** is a building block: one job a recipe step can use, for example a check. An **effect** is one look or sound. A recipe can use both.
- A **draft** is a saved version the person has not said yes to yet. A **locked** version is the one they said yes to. Both can run.
- A **version label** is the whole number CFW gives each saved version, for example `1`.
- A **test order** is an order that cannot publish.
- A **refusal** is CFW's answer when it does not take a call. It names the reason.
- A **built-in recipe** is a recipe that CFW itself ships. It is not a template in this repository and not one of the brand's `my-` recipes.
- **`cameFrom`** says where your recipe started: a template of this repository and the commit you read, or a recipe in CFW and its version.
- **`uses`** is the list of blocks and effects your recipe uses. The pack report prints it.
- An **automation** is a saved plan in CFW that makes orders by itself, for example every week.
- An **open order** is an order that is not finished yet.

1. **Find.** First call `list_my_recipes`. If one of the brand's locked `my-` recipes fits, use it and stop here. If only a draft fits, go to step 6 with that draft. If none fits, read [INDEX.md](INDEX.md). It lists every recipe, block and effect: what each one makes, what it needs and which file to read first. It is built from the folders. So for what exists here and what each one needs, `INDEX.md` is right when another page differs. For how to work, this page and the guide are right.
2. **Read.** Keep the 40-character commit you read this repository at, as the guide says. Step 4 needs it. Open the recipe you picked: `SKILL.md`, then `manifest.json`, then each file under `steps/`. Read every block and effect it uses before you run any of their code. For a new recipe, copy [recipes/_template/](recipes/_template/) and start from its `manifest.json`, not from its `recipe.yaml`. Leave `recipe.yaml` out of your copy: CFW does not read it.
3. **Build.** Work on your own copy, outside this repository. Keep the Facts rule below in every step that writes text. Keep brand facts, keys and order text out of the recipe files. Look at `needs.os` in `manifest.json`: CFW gives an order only to a bot whose system (`macos`, `windows` or `linux`) is on that list. If yours is not there, make the steps work on it, then add it. Add a short `LEARNINGS.md` at the top of your copy: one line for each version, saying what changed and why. If the template you copied already has a `LEARNINGS.md`, keep its lines and add yours below them.
4. **Pack.** A saved recipe must hold every file it runs. First ask CFW for the next version label: call `check_recipe_save` with the recipe name only. Make the name yourself: `my-`, then 2 to 61 small letters, digits or `-`, and no `-` right after `my-`. One example is `my-weekly-tips`. Do not paste the brand's words or the order's words into the command. Then run this from the top of this repository:

   ```text
   python3 tools/pack_recipe.py <your copy> --name my-<name> --version <label> --from <template> --commit <commit> --out <new folder>
   ```

   - `--from` is the template you started from, for example `r-carousel`. For a copy of the starter, write `recipes/_template`. `--commit` is the commit from step 2. The script prints the two as `cameFrom`. If you started from a built-in recipe, leave both out and write `cameFrom` as the guide says. The pack report then prints a note that `cameFrom` is not known. That note is expected.
   - It copies your recipe, its blocks and its effects into the new folder. The folder after `--out` must be new or empty. It changes the paths that pointed at this repository, in the new folder only. It never changes your copy.
   - It sets the new name and label in `manifest.json` only. Its report names each other file that still holds the old name. Change those in your copy, then pack again.
   - It checks the save rules it can see and prints each file's hash. A hash is a short code made from a file's bytes. CFW uses it to tell that the file it holds is the one you sent.
   - It runs no recipe code and uses no network. Read it before you run it. Run it the way the guide says to run template code, with the three CFW variables taken out. On macOS, Linux and Git Bash, put `env -u CFW_BRAND_KEY -u CFW_BRAND_ID -u CFW_DEVICE_NAME` before the command. The guide has the PowerShell way.
   - When it stops, read the line it names. Fix the path in your copy, leave the file out, or keep the file as it is if you read it and its paths are right. The script says how. You can also pack by hand, as the guide says. Do not guess.
   - After you change a packed folder, run `python3 tools/pack_recipe.py --check <folder>` to get the new hashes.
5. **Save.** Call `check_recipe_save` with all the files to see which ones CFW still needs, `upload_recipe_files` for those, then `save_recipe_draft`. The pack report prints what to send: the files, `uses`, `cameFrom` and the kinds of post that fit. Send each file as `path`, `sha256` and `mode`. The byte count in the report is for you: do not send it. `upload_recipe_files` takes `blobs` for the files CFW still needs: a list in which each one is a file's `sha256` and its bytes as `base64`. Put at most 64 in one call. Pick the one kind this recipe makes and send it as `postKind`. The name goes in `recipe` and the label in `recipeVersion`. You add `changeSummary`: one short line on what changed and why.
6. **Try, change, then lock in.** Try the draft with a test order, as the guide says. If the person wants changes, ask CFW for the next version label again, pack again and save a new draft. Set its `parentVersion` to the label of the version you changed. Call `lock_in_recipe` only after the person saw a result made with that version and said yes. Locking in removes every other version, even an earlier locked one, unless an automation or an open order uses it. Read the reply for the ones it kept. `list_my_recipes` shows the brand's recipes. Ask the person before you call `remove_recipe`.

CFW has the last word on every save. The pack script says which checks only CFW makes.

If a template is wrong or fails, read [docs/REPORTING.md](docs/REPORTING.md) and file an issue.

## If you are changing this repository

Start with [docs/SETUP.md](docs/SETUP.md). It lists every tool the templates need and three test pieces to make.

1. Read [docs/DESIGN.md](docs/DESIGN.md) for the model.
2. Read [docs/DECISIONS.md](docs/DECISIONS.md) for why. The latest section overrides the earlier ones.
3. Read [docs/MIGRATION.md](docs/MIGRATION.md) before touching today's Social publish path.
4. Follow [CONTRIBUTING.md](CONTRIBUTING.md) to open a pull request.
5. If a template fails or is wrong, read [docs/REPORTING.md](docs/REPORTING.md) and file an issue.
6. After any change under `recipes/`, `blocks/` or `effects/`, run `python3 tools/build_index.py` and commit the new `INDEX.md`. `python3 tools/build_index.py --check` says when it is old, and so does `tests/test_index.py`.

## Mode and workspace

This part and the next two are for the owner's own coding agents and for contributors.

- Practice mode: `local-only`, set by the owner. The owner's agents find the task list and the handoff route in the owner's private registry.
- Tests and an independent review are still required.

## Run, test, and gates

- What to install: [docs/SETUP.md](docs/SETUP.md). Install nothing it does not list without asking.
- Repository rules: `python3 tests/test_repo_rules.py`.
- After a change to a recipe: `python3 tests/test_recipes_pack.py`.
- After a change under `recipes/`, `blocks/` or `effects/`: `python3 tools/build_index.py --check`.
- The whole suite: `pytest` from the repository root. It needs the effects packages, which need Python 3.10 to 3.14 today.
- This page is under test too. `tests/test_pack_recipe.py`, `tests/test_index.py`, `tests/test_template.py` and `tests/test_repo_rules.py` check its headings, their order, step names, the pack command and the Facts rule line. Run them after any edit here.
- One single gate command: Not recorded. There is no CI workflow in this repository.

## Branch, worktree, and release rules

- `main` is the default branch and the target of every pull request. There is no `develop` branch.
- The owner is the only one who merges. The shared standing yes to merge finished work does not apply here.
- Work on a branch in its own worktree. Put new worktrees in the `worktrees/` folder beside this checkout.
- Every pull request uses the template and its eight-point checklist. Tick only what is true. Attach a sample run.
- There is no release step. Merging here does not change what runs for any brand.
- Evidence names repo, branch, worktree, host and commits. Keep local paths out of the pull request: this repository is public.

## Where things live

- Registry id: `cfw-studio`. GitHub: https://github.com/cfw-social/cfw-studio. License: MIT.
- Templates: `recipes/`, `blocks/`, `effects/`. Scripts: `tools/`. Tests: `tests/` and `effects/tests/`. Guides: `docs/`.
- Vault files: none. A provider key comes with the order. Never read a key from disk.

### What exists and what does not

- Exists: this repo, with building blocks under `blocks/`, the `effects/` library (`e-*` folders, mostly the Python package `fx`) and recipe templates under `recipes/`. [INDEX.md](INDEX.md) lists and counts them. A recipe refers to a block by the relative path `../../blocks/b-<name>/`.
- Exists: two scripts under `tools/`. `build_index.py` builds `INDEX.md` from the folders. `pack_recipe.py` packs a recipe for the CFW save tools.
- Built: a brand recipe library in CFW Social. A brand's own recipe name starts with `my-`. Six tools on the CFW server (`list_my_recipes`, `check_recipe_save`, `upload_recipe_files`, `save_recipe_draft`, `lock_in_recipe`, `remove_recipe`) let a bot list, check, upload, save, lock in and remove them. Every new brand key with full access can use them. A key that can only look is refused. An older key that cannot save gets the answer `recipe_saves_off`. In both cases the person makes a new key with full access. Limits: 20 recipes per brand and 10 open drafts per recipe.
- Built: the CFW bot guide teaches this loop. A bot starts at `https://app.cfw.social/assets/bot-setup.md`. Saving, trying and locking in are on `https://app.cfw.social/assets/bot-studio.md`.
- Planned, not built: tags on posts that show the brand recipe and the template it came from, and a "Your recipes" page in CFW Social.
- There is no sync from this repo into CFW. Merging here does not change what runs for any brand.

## Project-only rules

- Improve first. Before you add a folder, try to make an existing block, recipe or effect do the job. [CONTRIBUTING.md](CONTRIBUTING.md) has the full rule.
- A new block needs at least two recipes that call its code.
- Every fix adds a test that would have caught the problem.
- The Facts rule and the hard rules below are project rules too. Their headings stay as they are, because a test looks for them.

## Facts rule

Facts rule: caption, on-screen and voiceover text may state only what is seen or heard in the footage, or what is written in the brand's confirmed notes (brand DNA and confirmed knowledge), this order's brief and the person's own inputs (typed script, topic, call to action), or a public source page named in the brief, with the source cited. Do not add numbers, prices, names, places, dates, results, reviews, personal stories, "I tested it" claims, claims about who made or owns something ("I built", "I just dropped", "our tool"), or promises (a series, a free offer, a price) that are not there. A voice note such as "use real numbers" means the real numbers you were given, not new ones. If a line needs a missing fact, leave the line out. If the piece cannot work without it, ask the person instead of guessing.

Every recipe built from this studio must keep this rule in every step that writes text: scripts, voice-over, captions, on-screen cards, headlines, quotes, calls to action and post captions.

## Hard rules

- Open pull requests and issues only. The owner vets every pull request against the eight-point checklist in CONTRIBUTING.md and is the only one who merges. Never push to `main`.
- A brand's bot saves its own recipes through CFW tools. It never edits built-in recipes and never writes rows by hand.
- Recipes ship whole first, in today's file format. `block.yaml` and `recipe.yaml` come later. Do not convert existing templates yet.

## Do not

- Do not commit secrets, keys, private local paths, brand facts, customer names, or order text.
- Do not put order text or brand text into a shell command.
- Do not copy AGPL third-party application code into this repo. Rebuild ideas as CFW effects, blocks and recipes.
- Do not implement CFW-side tools in this repo. They belong in the Social app.

## History

- 2026-12-27: this page was moved into the shared project-rules layout. The text for a brand's bot did not change.
