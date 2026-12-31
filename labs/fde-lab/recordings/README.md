# Recorded answers

Each JSON file here is one stored answer of the model endpoint that runs on port 8613 (`mocks/model/`). The lab
endpoint looks an answer up by a key: the SHA-256 of the task name, a line break and the payload written as
canonical JSON (sorted keys, no spaces). The same ticket and the same evidence always give the same answer, on
every machine, with no account, no key and no GPU.

The answers were written for this course to stand in for a model. They show how the workflow behaves when an
answer is usable and when it is not. They say nothing about how good any model is. A few are wrong on purpose, in
ways a model's answer can be wrong; the `note` field of each file says so.

A file has: `task`, `ticket_id`, `note`, `payload` (what the app sent), `output` (the text returned),
`prompt_tokens`, `completion_tokens` (rough counts, so a call has a cost) and `latency_ms`.

All tickets, customers and articles are synthetic.
