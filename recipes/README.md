# Recipes

Recipe **templates**. Each recipe is an `r-*` folder. Recipes copied in today's format have a guiding document (`SKILL.md`), a `manifest.json` (inputs, steps, saves and checks) and a `steps/` folder. The later `recipe.yaml` format will list the blocks and effects a recipe uses, the union of their required inputs, and the final output.

A template teaches. A brand's bot reads it, builds its own recipe, saves it as a draft in that brand's recipe library in CFW, and tries it. The saved recipe is what runs. The CFW tools for saving are live, and every new brand key with full access can use them.

A `my-` recipe must hold every file it runs. "Package your `my-` recipe" at https://app.cfw.social/assets/bot-studio.md says how. Start from `manifest.json`. Copy in the blocks and effects it uses, with `effects/fx/` and `effects/requirements.txt` for effects. Then fix the `../../blocks` and `../../effects` paths.

[`../tools/pack_recipe.py`](../tools/pack_recipe.py) does those steps for you. Run it from the top of this repository:

```text
python3 tools/pack_recipe.py recipes/r-carousel --name my-carousel --version 1 --out ../my-carousel
```

The `1` is only an example. CFW picks the version label, a whole number: `check_recipe_save` gives it to the bot. A bot packs its own copy, and adds `--from` and `--commit` to say where the copy came from. [`../AGENTS.md`](../AGENTS.md) has that command. The script copies the recipe, its blocks and its effects into one new folder. It changes the paths, checks the save rules it can see and prints each file's hash. It runs no recipe code and uses no network. It stops when it meets a path it does not know, and it tells you which checks only CFW makes. Every recipe below packs this way as it is. `python3 tests/test_recipes_pack.py` checks that.

Tags on posts and a "Your recipes" page are planned.

Recipes ship whole first, in today's file format. [`_template/`](_template/) is a small recipe in that format: `SKILL.md`, a `manifest.json` in the shape CFW checks when a bot saves a recipe, a `steps/` folder and an `acceptance.json` for `b-qa-gate`. Its `recipe.yaml` is the later format. Nothing reads it yet, so do not start from it.

Start a new recipe from [`_template/`](_template/). Read the "Improve first" rules in [../CONTRIBUTING.md](../CONTRIBUTING.md) before you add one: a recipe is built from the existing blocks. See also [../docs/DESIGN.md](../docs/DESIGN.md).

A recipe refers to a block by the relative path `../../blocks/b-<name>/`, for example `../../blocks/b-qa-gate/check.py`.

## The recipe templates

Each folder has its own README with what it makes, what it needs, its steps, its network use and its limits.

[`../INDEX.md`](../INDEX.md) lists the same recipes. It is built from the folders by `python3 tools/build_index.py`, and it adds each recipe's inputs, tools and paid providers. If this table and `INDEX.md` differ, `INDEX.md` is right. To see whether `INDEX.md` is old, run `python3 tools/build_index.py --check`.

| Recipe | In one line | Blocks it uses |
|---|---|---|
| [`r-carousel`](r-carousel/) | Carousel slides from an outline | `b-qa-gate` |
| [`r-gfx-image`](r-gfx-image/) | A designed graphic image | `b-qa-gate` |
| [`r-ai-image`](r-ai-image/) | Generated images through the Kie API | `b-kie-ai`, `b-qa-gate` |
| [`r-ai-character`](r-ai-character/) | Scenes of one character from a reference image | `b-kie-ai`, `b-qa-gate` |
| [`r-reels-faceless`](r-reels-faceless/) | A vertical reel from a voice-over, clips and cards. Your bot writes the script when there is none | `b-script`, `b-audio`, `b-broll-sync`, `b-typing-ui`, `b-reel-premium`, `b-hyperframes`, `b-qa-gate` |
| [`r-reels-pip`](r-reels-pip/) | A vertical reel with the speaker in a small card over clips | `b-audio`, `b-broll-sync`, `b-typing-ui`, `b-reel-premium`, `b-hyperframes`, `b-qa-gate` |
| [`r-reels-pip-heygen`](r-reels-pip-heygen/) | The same, with the speaker video made by HeyGen | the six above and `b-heygen` |
| [`r-reels-spotlight`](r-reels-spotlight/) | A vertical reel that keeps the speaker on screen, with takeovers and clips. Your bot writes a script to film when there is no video | `b-script`, `b-audio`, `b-broll-sync`, `b-typing-ui`, `b-reel-premium`, `b-hyperframes`, `b-qa-gate` |
| [`r-reels-spotlight-heygen`](r-reels-spotlight-heygen/) | The same, with the speaker video made by HeyGen | the six above and `b-heygen` |
| [`r-inspired-reel`](r-inspired-reel/) | An original reel shaped by the format of a reference reel | `b-audio`, `b-heygen`, `b-reel-premium`, `b-hyperframes`, `b-qa-gate` |
| [`r-reel-remake-plan`](r-reel-remake-plan/) | A shot-by-shot breakdown of a reference reel, and a plan for our own version, drawn as pictures. A plan, not a post: order it as a test | `b-audio`, `b-reel-breakdown`, `b-page-capture`, `b-qa-gate`, and `b-broll-sync` as the reader of its scene plan |
| [`r-reel-remake`](r-reel-remake/) | A finished 9:16 reel of our own in the shape of a reference reel: breakdown, script, page pictures, narration, HyperFrames build, quality gate | `b-audio`, `b-reel-breakdown`, `b-page-capture`, `b-heygen`, `b-hyperframes`, `b-qa-gate` |
| [`r-checklist-explainer`](r-checklist-explainer/) | A talking-avatar reel of ten effects, from a ticking list to a follow button | `b-heygen`, `b-audio`, `b-reel-premium`, `b-hyperframes`, `b-qa-gate` |

None of these has been run with a real paid provider account. Each README says what was run and what was not.
