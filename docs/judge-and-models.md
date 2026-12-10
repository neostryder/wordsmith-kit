# Judge and models

The semantic judge is optional. With no configuration, the gate runs its mechanical checks, lists every semantic check it skipped, and marks the result mechanical-only. This guide sets up a judge, keeps its key out of the repository, explains which data classes each adapter accepts, shows how to add an adapter of your own, and lists the recommended models with the rules for replacing them.

## Pick an adapter

Set `WORDSMITH_JUDGE` to one of three adapter names, or put the name in the `adapter` field of `judge.local.json`. If both are set, the environment variable wins.

| Adapter | Needs | Use it for |
| --- | --- | --- |
| `off` | Nothing | Mechanical checks only. This is the default when nothing is configured. |
| `typesafe` | `TYPESAFE_API_KEY` | The hosted TypeSafe judge. |
| `openai-compatible` | `WORDSMITH_JUDGE_URL` and `WORDSMITH_JUDGE_MODEL`, plus `WORDSMITH_JUDGE_KEY` when the server asks for one | Any chat-completions endpoint, hosted or local. |

To keep the choice in a file, copy the template. Git ignores `judge.local.json`.

```sh
cp judge.example.json judge.local.json
```

```json
{
  "adapter": "typesafe"
}
```

To read the config from a different file, set `WORDSMITH_JUDGE_CONFIG` to its path.

### off

```sh
export WORDSMITH_JUDGE=off
```

No judge, no key, and no network calls. The mechanical checks still run, and the output names each semantic check that was skipped. A missing judge never causes a failure.

### typesafe

```sh
export WORDSMITH_JUDGE=typesafe
export TYPESAFE_API_KEY=your-key-here
```

Requests go to `https://api.typesafe.ai/v1/systemone`. Unless you override it, the model alias comes from the `judge` role in `models.json`.

### openai-compatible

Point it at a server on your own machine:

```sh
export WORDSMITH_JUDGE=openai-compatible
export WORDSMITH_JUDGE_URL=http://localhost:8080/v1/chat/completions
export WORDSMITH_JUDGE_MODEL=your-model-id
```

Or at a hosted endpoint that needs a key:

```sh
export WORDSMITH_JUDGE=openai-compatible
export WORDSMITH_JUDGE_URL=https://llm.example.com/v1/chat/completions
export WORDSMITH_JUDGE_MODEL=your-model-id
export WORDSMITH_JUDGE_KEY=your-key-here
```

`WORDSMITH_JUDGE_URL` takes the full chat-completions URL, and `WORDSMITH_JUDGE_MODEL` takes the model id. The state and all the typed questions travel in a single request. The adapter accepts a reply with a JSON fence or a wrapper around it, validates the answers, and retries once if the reply does not parse.

## Keys

Keep keys out of JSON files. The adapters first check `TYPESAFE_API_KEY` or `WORDSMITH_JUDGE_KEY` in the environment. If the variable is empty, they ask the platform credential store, using the variable name as the lookup target:

| Platform | Store the key as |
| --- | --- |
| Windows | A generic credential with the variable name as its target. |
| macOS | A keychain item with the variable name as its service name. |
| Linux | A Secret Service entry under the variable name, added with `secret-tool`. |

## Private text

> [!IMPORTANT]
> Any `--data-class` other than `public` runs only with `off`, or with `openai-compatible` pointed at a loopback address (`localhost` or `127.0.0.1`). This rule stops private text from reaching a hosted model by accident. Loopback calls skip proxies and do not follow redirects. Check that your local server processes the text locally and does not pass it on.

## How the call works

Every script reaches the judge through `judge/judge.py` and one function:

```python
judge.call(state, questions, data_class="public")
```

Each question declares the kind of answer it expects:

| Type | Answer |
| --- | --- |
| `noul` | A yes/no question answered as a probability. |
| `choice` | One option from a list. |
| `score` | An ordered level, zero-based, with a confidence. |

The gate's 21 typed questions live in `skills/prose-pass/tools/questions.json`, and `make_questions.py` builds them into the call.

## Add a fourth adapter

Register the adapter from your own entry point. A script in either skill's `tools` folder can find the repository root, which sits three folders above the script:

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from judge import judge


def my_adapter(state, questions, settings):
    answers = {}
    # Set answers[name] for each question.
    return {"answers": answers}


judge.register_adapter("my-judge", my_adapter)
```

The callable receives `(state, questions, settings)` and must return `{"answers": {name: answer}}`, the shape the built-in adapters return, with usage as an optional extra. Custom adapters accept public data only.

Two more hooks swap out pieces of the built-in path:

| Hook | The callable | What it replaces |
| --- | --- | --- |
| `register_credential_provider(callable)` | Takes the variable name and returns a key or `None`. | The credential lookup. |
| `register_public_transport(callable)` | Takes `(url, payload, key, *, local, retry)` and returns a decoded JSON object. | The hosted HTTP transport. |

When something goes wrong, the judge raises `InfraError` and the entry points exit with status 2. To run the 9 judge tests, use `python -B -m unittest judge.test_judge` from the repository root.

## Recommended models

The roles and their models live in `models.json`. Treat them as recommendations: any of them can give way to a more capable or cheaper model.

| Role | Job | Recommended | Alternatives |
| --- | --- | --- | --- |
| `drafter` | Writes first drafts and complete rewrites. | `claude-opus-5-5` on the Anthropic API | |
| `judge` | Answers the typed questions for the semantic gate. | The hosted TypeSafe alias `jev-preview` | A small, fast model that returns reliable JSON through the `openai-compatible` adapter, or a local model for private text. |
| `second_reviewer` | Reads the draft fresh, from a different model family than the drafter. | `gpt-6.2-astra` on the OpenAI API | Any strong model from another family. |

Every entry also has `why`, `alternatives`, and `swap_when`. The `swap_when` field states when to replace the model, such as when another writer keeps the facts and clears the gate as often for less money, or when a faster or cheaper judge agrees with editors on the same review samples.

No tool hard-codes a model id. Each one reads `models.json`, and environment overrides take precedence.

```sh
python tools/models.py
python tools/models.py --check
```

The first command prints the table. Each entry records the date it was last reviewed, and `--check` prints a warning for any role whose date is more than 90 days old, then exits 0. To change a model, edit its entry in `models.json` and set its `reviewed` date to the day you checked it.

## Compare a replacement

Pick ten to twenty passages from your own project and run them through both the current model and the candidate. Compare the gate pass rate, whether the facts come through intact, and the cost. If the candidate matches on pass rate and fact preservation, keep whichever one costs less.

> [!TIP]
> When testing a writer, check each reply against its facts file. Every number, version, path, URL, and code span must come through unchanged.
