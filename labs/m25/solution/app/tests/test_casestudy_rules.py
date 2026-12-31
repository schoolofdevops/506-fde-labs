"""Module 24, test first: the eight rules that decide whether a case study repository is ready to be public. Pure: text in, results out.

The rules are data in packs/purchasing/docs/case-study.rules.json; these tests pass a small repository in as a dictionary of file names and text.
Each rule says what is missing and never gives the answer.
"""
from app.casestudy import figures, rules
from mocks.erp import seed

RULES = rules.load()

README = """# Marlow Pumps: a purchasing agent that prevents stockouts (synthetic)

## Customer
Marlow Pumps, a pump maker. A made-up company: every name, part and figure here is synthetic.

## Problem
The weekly reorder: which parts to order, how many, and whether to pay to rush one.

## Background
I reused the reader and the profile file of the Corvane connector, and the same interview habits.

## What I built
A set of files that count two measures from the seeded data and replay them under one assumption.

## Outcomes
Counted from the seeded data: 17 stockout item-days and 4 expedited purchase orders in 28 days. Simulated: if the agent had flagged 60 percent of the reorders one cycle earlier, stockout item-days would fall from 17 to 7. These figures are simulated from seeded data; no agent ran at a customer.

## How to reproduce
Clone this repository, then run python3 reproduce.py in the clone.

## Limits
Everything here replays made-up data. The agent never ran, the 60 percent is an assumption, and no purchase was made or planned.
"""

DECISIONS = """# Decision log

## D1
Decision: The weekly reorder is the decision to improve.
Why: Imran said the weekly reorder is where a missed part costs the plant the most.
Evidence: evidence/acceptance-test.md

## D2
Decision: Count every quantity in pieces and convert a case with the pack size.
Why: The supplier sheet counts cases and the warehouse counts pieces, so the two never meet otherwise.
Evidence: evidence/acceptance-test.md

## D3
Decision: Reuse the reader and the profile file of the Corvane connector.
Why: The reader already passes six contract tests, so a new source needed one new profile file.
Evidence: evidence/plan-12h.md

## D4
Decision: Say where reuse stops: quantity and unit do not reach the canonical record.
Why: A reader who finds this later would doubt everything else, so the limit is stated first.
Evidence: evidence/limits.txt
"""


def good() -> dict[str, str]:
    snaps, orders = seed.snapshots(), seed.purchase_orders()
    files = {
        "README.md": README, "decisions.md": DECISIONS,
        "outcomes.csv": figures.to_csv(figures.outcome_rows(snaps, orders, 60, 8)),
        "assumptions.json": '{"earlier_flag_share_percent": 60}\n',
        "reproduce.py": "print('x')\n",
        "data/warehouse_counts.csv": figures.snapshots_csv(snaps), "data/purchase_orders.csv": figures.orders_csv(orders),
        "evidence/acceptance-test.md": "# Acceptance test\n\n## Pass condition\nFrom 17 to at most 8.\n",
        "evidence/plan-12h.md": "# Plan\n", "evidence/erp-profile.toml": 'name = "erp"\ntoken_env = "ERP_API_TOKEN"\n', "evidence/limits.txt": "4 of 9 fields\n",
    }
    return files


def run(files):
    return {r.id: r for r in rules.check(files, RULES)}


def failed(files):
    return sorted(i for i, r in run(files).items() if not r.ok)


def test_the_rules_file_loads_and_names_the_made_up_names_of_the_course():
    assert "Marlow Pumps" in RULES["synthetic_names"] and "Corvane Software" in RULES["synthetic_names"]
    assert RULES["assumption_percent"] == 60 and "example.test" in RULES["allowed_email_domains"]


def test_a_complete_repository_meets_all_eight_rules_in_order():
    results = rules.check(good(), RULES)
    assert [r.id for r in results] == ["parts", "story", "decisions", "labelled", "names", "secrets", "portable", "figures"]
    assert all(r.ok for r in results), [(r.id, r.why) for r in results if not r.ok]


def test_a_missing_file_is_named_by_the_parts_rule():
    files = good()
    del files["data/warehouse_counts.csv"], files["evidence/limits.txt"]
    r = run(files)["parts"]
    assert not r.ok and "data/warehouse_counts.csv" in r.why and "evidence/limits.txt" in r.why


def test_a_readme_section_with_no_text_or_too_little_is_named_without_the_answer():
    files = good()
    files["README.md"] = files["README.md"].replace(README.split("## Limits\n")[1].strip(), "None.")
    files["README.md"] = files["README.md"].replace("## Background\n" + README.split("## Background\n")[1].split("\n\n")[0], "## Background\n<!-- one or two sentences -->")
    r = run(files)["story"]
    assert not r.ok and "Limits" in r.why and "Background" in r.why
    assert "Outcomes" not in r.why and "Reproduce" not in r.why


def test_the_decision_log_needs_complete_entries_with_a_real_reason_and_evidence_inside_the_repository():
    files = good()
    files["decisions.md"] = DECISIONS.replace("Why: The reader already passes six contract tests, so a new source needed one new profile file.", "Why: <!-- one sentence -->")
    r = run(files)["decisions"]
    assert not r.ok and "D3" in r.why and "Why" in r.why and "D1" not in r.why
    files["decisions.md"] = DECISIONS.replace("Evidence: evidence/plan-12h.md", "Evidence: deliverables/purchasing/plan-12h.md")
    r = run(files)["decisions"]
    assert not r.ok and "D3" in r.why and "deliverables/purchasing/plan-12h.md" in r.why
    files["decisions.md"] = DECISIONS.replace("Evidence: evidence/plan-12h.md", "Evidence: /home/ada/work/plan-12h.md")
    assert "not a file inside this repository" in run(files)["decisions"].why
    files["decisions.md"] = "# Decision log\n\n## D1\nDecision: One decision only, written down here.\nWhy: Because the one reason is long enough to count as a reason.\nEvidence: evidence/plan-12h.md\n"
    assert "at least 3 entries" in run(files)["decisions"].why


def test_an_outcome_that_is_not_labelled_simulated_is_refused():
    files = good()
    files["outcomes.csv"] = files["outcomes.csv"].replace("simulated,earlier", "measured,earlier", 1)
    r = run(files)["labelled"]
    assert not r.ok and "outcomes.csv" in r.why and "stockout item-days" in r.why
    files = good()
    files["outcomes.csv"] = files["outcomes.csv"].replace("earlier_flag_share_percent = 60", "", 1)
    assert not run(files)["labelled"].ok


def test_a_result_sentence_without_the_word_simulated_is_refused_and_one_with_it_is_not():
    files = good()
    files["README.md"] = README.replace("## Limits", "Stockouts fell by 53% and rush orders by half.\n\n## Limits")
    r = run(files)["labelled"]
    assert not r.ok and "README.md" in r.why
    files["README.md"] = README.replace("## Limits", "Stockouts fell by half. This is simulated, from seeded data.\n\n## Limits")
    assert run(files)["labelled"].ok
    files["README.md"] = README.replace("## Limits", "Rush orders were halved after the change.\n\n## Limits")
    assert not run(files)["labelled"].ok
    files["README.md"] = README.replace("## Limits", "I counted 17 stockout item-days in the data.\n\n## Limits")
    assert run(files)["labelled"].ok      # a count is not a result


def test_a_company_name_the_course_did_not_make_up_is_refused_but_made_up_ones_pass():
    files = good()
    files["README.md"] = README.replace("and the same interview habits.", "and a request I handled for Northfield Foods Ltd last year.")
    r = run(files)["names"]
    assert not r.ok and "Northfield Foods Ltd" in r.why and "README.md" in r.why
    files["README.md"] = README.replace("and the same interview habits.", "and a request from Karan Seals about Quillstone and Corvane Software.")
    assert run(files)["names"].ok


def test_the_customer_line_must_be_a_made_up_name_and_say_so():
    files = good()
    files["README.md"] = README.replace("Marlow Pumps, a pump maker. A made-up company: every name, part and figure here is synthetic.", "A pump maker in the north of the country.")
    assert "Customer" in run(files)["names"].why
    files["README.md"] = README.replace("A made-up company: every name, part and figure here is synthetic.", "A real company.")
    assert "Customer" in run(files)["names"].why


def test_an_email_address_or_a_link_to_another_host_is_refused_but_the_reserved_domain_passes():
    files = good()
    files["README.md"] = README.replace("## Limits", "Write to imran@marlow-pumps.com for more.\n\n## Limits")
    assert "imran@marlow-pumps.com" in run(files)["names"].why
    files["README.md"] = README.replace("## Limits", "Write to imran@example.test for more. See https://github.com/ada/case-study.\n\n## Limits")
    assert run(files)["names"].ok
    files["README.md"] = README.replace("## Limits", "See https://intranet.marlow-pumps.com/orders.\n\n## Limits")
    assert "intranet.marlow-pumps.com" in run(files)["names"].why


def test_a_secret_by_name_or_by_text_is_refused_and_a_placeholder_is_not():
    files = good()
    files[".env"] = "X=1\n"
    r = run(files)["secrets"]
    assert not r.ok and ".env" in r.why
    files = good()
    files["evidence/limits.txt"] = "api_" + "key = k3y9Fq81ZxPo2LmN4tR7\n"
    assert not run(files)["secrets"].ok
    files["evidence/limits.txt"] = "-----BEGIN RSA P" + "RIVATE KEY-----\n"
    assert not run(files)["secrets"].ok
    files["evidence/limits.txt"] = "token = lab-erp-token-not-real\n"
    assert run(files)["secrets"].ok
    files["evidence/limits.txt"] = "AKIAAB" + "CDEFGHIJKLMNOP\n"
    assert not run(files)["secrets"].ok


def test_a_path_from_someones_own_machine_is_refused():
    files = good()
    files["README.md"] = README.replace("in the clone.", "in the clone, from /Users/ada/work/case-study.")
    r = run(files)["portable"]
    assert not r.ok and "README.md" in r.why and "/Users/ada" in r.why
    files["evidence/limits.txt"] = "C:\\Users\\ada\\x\n"
    assert "limits.txt" in run(files)["portable"].why


def test_figures_that_do_not_match_the_data_are_refused_and_the_reason_says_both_numbers():
    files = good()
    files["outcomes.csv"] = files["outcomes.csv"].replace("stockout item-days,17,7", "stockout item-days,13,5")
    r = run(files)["figures"]
    assert not r.ok and "13" in r.why and "17" in r.why
    files = good()
    files["assumptions.json"] = '{"earlier_flag_share_percent": 80}\n'
    assert not run(files)["figures"].ok
    files["assumptions.json"] = "not json"
    assert "assumptions.json" in run(files)["figures"].why


def test_the_first_draft_of_the_story_meets_five_rules_and_misses_three():
    files = good()
    files["README.md"] = (README.replace("and the same interview habits.", "and a similar request I handled for Northfield Foods Ltd last year.")
                          .replace(README.split("## Outcomes\n")[1].split("\n\n")[0], "Stockouts fell by 53% and rush orders by half.")
                          .replace(README.split("## Limits\n")[1].strip(), "None."))
    assert failed(files) == ["labelled", "names", "story"]


def test_read_repo_reads_text_files_skips_git_and_lists_every_path(tmp_path):
    for name, text in {"README.md": "# x\n", "data/a.csv": "a\n", ".gitignore": "var/\n", ".git/config": "[core]\n", "evidence/.env": "S=1\n"}.items():
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    files = rules.read_repo(tmp_path)
    assert sorted(files) == [".gitignore", "README.md", "data/a.csv", "evidence/.env"]
    assert files["README.md"] == "# x\n"
    assert files["evidence/.env"] == ""      # a file with a secret-looking name is listed and never opened
