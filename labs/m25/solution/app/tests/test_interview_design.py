"""Module 25, test first (optional section): the system design review. Pure: text in, results out; the working folder is a temp folder.

Four questions about the work you did, answered in your own words: each answer is 30 to 150 words, gives a reason, says what could go wrong, and at least two answers
point at a file of your own working folder that exists.
"""
from app.interview import design, text

RULES = text.load()["design"]

GOOD = """# System design review

## When the ERP changes an answer
I read the answer through one small reader in app/exercise/orders.py and keep a test for each version of the answer, because a changed field then fails a test in my build and not a report at the customer. The risk is a change nobody tests, so I would also compare the field names against the profile on every read.

## Where reuse stops
The reader and the profile file carry over to a new source, and the stored table and the evidence panel do not, since they were written for one customer. I counted the fields that do not reach the canonical record, and the profile in deliverables/purchasing/profiles/erp.toml shows which. If I hid that, the next engagement would trust a field that is not carried.

## When the ERP is down
The page must still answer, so the last good read is shown with its time and a plain note that it is stale. I chose that instead of an error page because a buyer still needs the list in the morning, and the risk is that someone acts on old numbers, which is why the time is on the screen.

## A second plant
I would copy the profile, not the reader, and run the same contract tests against the new plant's answers before anyone depends on them. I chose that because two plants may differ, and if the contract tests fail I learn it on day one and not at go-live.
"""


def make_root(tmp_path):
    for name in ("app/exercise/orders.py", "deliverables/purchasing/profiles/erp.toml"):
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
    return tmp_path


def check(doc, root):
    return design.check(doc, root, RULES)


def failed_ids(results):
    return [r.id for r in results if not r.ok]


def replace_answer(doc, heading, body):
    start = doc.index(f"## {heading}\n") + len(f"## {heading}\n")
    end = doc.index("\n## ", start) if "\n## " in doc[start:] else len(doc)
    return doc[:start] + body + "\n" + doc[end:]


def test_the_four_rules_run_in_a_fixed_order_and_a_good_review_meets_all(tmp_path):
    results = check(GOOD, make_root(tmp_path))
    assert [r.id for r in results] == ["answers", "reasons", "risks", "grounded"]
    assert failed_ids(results) == [], [(r.id, r.why) for r in results]


def test_the_template_with_only_comments_fails_all_four(tmp_path):
    template = "# Review\n" + "".join(f"\n## {h}\n<!-- answer -->\n" for h in RULES["sections"])
    assert failed_ids(check(template, make_root(tmp_path))) == ["answers", "reasons", "risks", "grounded"]


def test_answers_names_a_short_answer_with_its_count_and_a_long_one(tmp_path):
    root = make_root(tmp_path)
    r = check(replace_answer(GOOD, "A second plant", "Copy the profile."), root)[0]
    assert not r.ok and "A second plant (3 of 30 words)" in r.why
    r = check(replace_answer(GOOD, "A second plant", " ".join(["word"] * 200)), root)[0]
    assert not r.ok and "A second plant (200 words, at most 150)" in r.why


def test_a_missing_question_counts_as_an_answer_of_zero_words(tmp_path):
    r = check(GOOD.replace("## Where reuse stops", "## Something else"), make_root(tmp_path))[0]
    assert not r.ok and "Where reuse stops (0 of 30 words)" in r.why


def test_reasons_names_the_answers_that_give_none(tmp_path):
    flat = "The reader is in app/exercise/orders.py and it reads the purchase order answer of the ERP and gives back one record for every order that the ERP sent in the answer today."
    r = check(replace_answer(GOOD, "When the ERP is down", flat), make_root(tmp_path))[1]
    assert not r.ok and "When the ERP is down" in r.why and "Where reuse stops" not in r.why


def test_risks_names_the_answers_that_say_nothing_could_go_wrong(tmp_path):
    calm = ("I would copy the profile for the plant and run the contract tests on the answers of the new plant because the contract tests are cheap and fast "
            "and the reader stays exactly as it is for both plants, and the work is then done and handed over.")
    r = check(replace_answer(GOOD, "A second plant", calm), make_root(tmp_path))[2]
    assert not r.ok and "A second plant" in r.why and "When the ERP is down" not in r.why


def test_grounded_needs_two_answers_that_name_a_file_that_exists(tmp_path):
    root = make_root(tmp_path)
    (root / "app" / "exercise" / "orders.py").unlink()
    r = check(GOOD, root)[3]
    assert not r.ok and "1 of 2" in r.why
    r = check(GOOD.replace("app/exercise/orders.py", "app/exercise/nothing.py"), make_root(tmp_path / "again"))[3]
    assert not r.ok and "1 of 2" in r.why


def test_a_path_written_with_a_full_stop_after_it_still_counts(tmp_path):
    doc = GOOD.replace("in app/exercise/orders.py and keep", "in app/exercise/orders.py. I keep").replace("erp.toml shows", "erp.toml. It shows")
    assert check(doc, make_root(tmp_path))[3].ok
