# Datasets

This file lists the datasets that the evaluation uses.
The loaders are in `backend/eval/datasets.py`.
Raw sample rows are in `tests/fixtures/*.jsonl`.
The rows are saved as the dataset returns them.

The downloads go to `data/hf`. This folder is ignored by git.

## HotpotQA

- Hub id: `hotpotqa/hotpot_qa`
- Config: `distractor`
- Split: `validation` (7,405 rows)
- Fields: `id`, `question`, `answer`, `type`, `level`, `supporting_facts`, `context`
- `context` has two lists: `title` and `sentences` (a list of sentence lists).
- `supporting_facts` has two lists: `title` and `sent_id`.
- License: CC BY-SA 4.0

## SQuAD 2.0

- Hub id: `rajpurkar/squad_v2`
- Split: `validation` (11,873 rows)
- Fields: `id`, `title`, `context`, `question`, `answers`
- `answers` has `text` and `answer_start` lists.
- An unanswerable question has an empty `answers.text` list.
- License: CC BY-SA 4.0

## FEVER (with evidence text)

- Hub id: `copenlu/fever_gold_evidence`
- Split: `validation` (15,935 rows)
- Fields: `claim`, `label`, `evidence`, `id`, `verifiable`, `original_id`
- `evidence` is a list of `[page_title, line_number, sentence_text]`.
- Labels: `SUPPORTS`, `REFUTES`, `NOT ENOUGH INFO`.
- The page title uses FEVER escapes (`_`, `-LRB-`, `-RRB-`, `-COLON-`). The loader changes them to plain text.
- License: the dataset card lists `cc-by-sa-3.0` and `gpl-3.0`.
  FEVER claims come from Wikipedia text, which is CC BY-SA 3.0.

## How the loaders map rows

- A passage id is the first 12 hex characters of `sha1(title + text)`.
- The corpus has no duplicate passage ids.
- An example id is `<dataset>:<row id>`.
- HotpotQA: the gold passages are the paragraphs named in `supporting_facts`.
- SQuAD 2.0: the gold passage is the `context` paragraph. This holds for unanswerable questions too.
- FEVER: the question is the claim. The answer is the label.
  Evidence sentences of NOT ENOUGH INFO claims stay in the corpus as distractors.
  These claims have no gold passages.
- Dev/test split: sort the examples by `sha1(f"{seed}:{id}")`. The first `dev_size` are dev. The rest are test.
