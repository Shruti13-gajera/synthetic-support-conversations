# Synthetic support conversations

A customer bot brings a problem to a support bot. Each has its own instructions and sees the other bot's last reply as a new message. The generator saves the exchange as one line of JSON. Use the offline simulator to try the whole workflow for free.

[Open the interactive web preview](https://shruti13-gajera.github.io/synthetic-support-conversations/). Choose a topic and mood, replay the exchange, or switch to JSON to inspect a sample. The preview runs in your browser using examples from the offline simulator.

## Set up

Install Python 3.11 or newer and Git. Open a terminal in the folder where you want the project.

```sh
git clone https://github.com/Shruti13-gajera/synthetic-support-conversations.git
cd synthetic-support-conversations
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` in place of `python` in the install and run commands.

**macOS or Linux**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Try it offline

```sh
python generate.py --dry-run
```

Open `data/conversations.dry-run.jsonl` in a text editor. The first run writes five chats. Each row contains an ID, a randomly selected topic and mood, a model label, a UTC timestamp, an ordered list of messages, and the reason the chat ended. A message has a `role` of `customer` or `agent` and a `content` string. The model label for offline rows is `dry-run`.

Run the same command again. You should see `Written 0, already present 5, failed 0.` To add three more chats, change `num_conversations` to `8` in `config.yaml` and rerun. IDs are local to each dataset. If a run was interrupted, it fills the missing IDs on the next run.

## Generate with OpenAI

1. Create an [OpenAI API key](https://platform.openai.com/api-keys) for a project with API billing enabled.
2. Copy `.env.example` to `.env` beside `config.yaml`. Use `Copy-Item .env.example .env` in PowerShell or `cp .env.example .env` on macOS and Linux.
3. Open `.env` and paste your key after `OPENAI_API_KEY=`. Git ignores this file. You can also set `OPENAI_API_KEY` in your shell. An existing environment variable takes priority.
4. Run the generator.

```sh
python generate.py
```

Live generation uses a billable API request for each reply and writes to `data/conversations.jsonl`. Start with `num_conversations: 1` to try a single live chat. The default model is `gpt-5.4-mini`. The Python SDK calls `client.responses.parse` to return the speaker's text and a resolution flag. [Model reference](https://developers.openai.com/api/docs/models/gpt-5.4-mini) · [Structured outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)

## Configure a run

| Setting in `config.yaml` | Meaning |
| --- | --- |
| `model` | An OpenAI model that supports the Responses API and structured outputs. |
| `num_conversations` | Target number of conversations in this dataset. |
| `max_turns` | Maximum individual messages per chat. A customer reply and an agent reply use two turns. |
| `topics` | Problems to sample, such as a password reset or a missing delivery. |
| `moods` | Starting moods to sample independently for the customer. |
| `output_path` | Live JSONL path, relative to the YAML file or absolute. Dry runs add `.dry-run` before the extension. |

To try other settings, copy the YAML and pass its path with `python generate.py --config another.yaml --dry-run`. Choose a fresh output path when you want a separate dataset.

To repeat the topic and mood choices in a fresh dataset, use `python generate.py --dry-run --seed 42`. Keep the same seed and the same ordered lists of topics and moods when you resume. Each conversation ID gets its own choices, even if an earlier run skipped that ID. Live replies can vary between runs.

The customer opens the chat. After the agent has replied, the first customer message that confirms the fix ends the conversation with `stop_reason` set to `resolved`. A standalone goodbye ends it with `farewell`, and reaching the limit gives `max_turns`. The SDK retries a transient failure up to twice with backoff. If a conversation still fails, the generator prints its ID and tries the remaining conversations. Rerun to fill the gap.

Each completed line is flushed to disk. A lock prevents two generators from writing to the same file at once. If a write was interrupted mid-line, the generator saves the incomplete bytes in a `.partial` file before resuming.

## Clean the dataset

```sh
python clean.py data/conversations.dry-run.jsonl data/conversations.clean.jsonl
```

The cleaner writes a separate file and reports how many records it kept or skipped. It skips empty or malformed rows, chats with fewer than three messages or eight words total, and duplicates. The first usable copy wins when two records share an ID or the same ordered dialogue after case and whitespace normalization. Set your own thresholds with `--min-messages` and `--min-words`. An existing cleaned destination is replaced when cleaning succeeds.

## Summarize a dataset

```sh
python summarize.py data/conversations.clean.jsonl
```

The report shows how many conversations ended in resolution, the average number of messages, and the counts for each topic, mood and stop reason. Add `--json` for machine-readable output. You can also summarize a raw file. Each usable row counts once, including duplicates, and the report lists how many empty or malformed rows it skipped. For a resolution rate over distinct conversations, summarize the cleaned file.

## Run the tests

```sh
python -m unittest discover -s tests -v
```

All tests run offline. They exercise the real SDK against a simulated HTTP rate limit, check what each bot receives, and verify early stopping, resuming, interrupt recovery, and duplicate removal.

If you change the sample scenarios, run `python scripts/build_preview.py` to refresh the examples in `docs/`. Open `docs/index.html` to view the result locally.

On every push and pull request, GitHub Actions runs the tests on Linux with Python 3.11 and Windows with Python 3.13. Each job also generates, cleans and summarizes a sample dataset using the commands above. [View test runs](https://github.com/Shruti13-gajera/synthetic-support-conversations/actions/workflows/tests.yml)

## Project history

The April through June 2026 author dates group the implementation into retrospective milestones. Git records the actual creation time of those commits in December 2026.
