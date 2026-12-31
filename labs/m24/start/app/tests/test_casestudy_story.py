"""Module 24, test first (optional sections): the three-minute demo script and the three stories. Pure: text in, results out.

A demo script is checked for time (160 words a minute, three minutes at most), for its five parts, for the clean clone it shows and for the word simulated.
The stories are checked for length, for a decision of the log each one cites, for tool words in the customer-facing one and for the real cause in the debugging one.
"""
from app.casestudy import rules, story

RULES = rules.load()

DEMO = """# Three-minute demo

## The request
Marlow Pumps is a made-up pump maker. Its buyer asked for an agent that prevents stockouts, and I had twelve hours and no one to ask.

## The decision
I chose the weekly reorder, because that is where one missed part stops a line. The acceptance test names one measure, today's figure and how far it must fall.

## Run it
Now the proof. I clone the repository into an empty folder, with nothing from my working folder, and run python3 reproduce.py. It recounts the data and prints a PASS line.

## The outcome
The counted figure is seventeen stockout item-days. The after figure is simulated, from one assumption written in the repository. No agent ran at a customer.

## What next
With another week I would test the assumption against real orders, with the buyer watching.
"""

STORIES = """# Three stories

## Customer-facing
The buyer wanted fewer missed parts, and I told him what I could show and what I could not. I showed the count of days a part was missing and a simulated figure beside it. I said plainly that nobody had measured the simulated one, and he asked for the assumption in writing. That is decision D1 and D3 in the log.

## Debugging
My check passed, then a fresh copy of the repository failed because the data folder was missing. Git had been told to ignore it by a line in the ignore file I had started from. I found the rule with one command, removed the line and cloned again. The cause is in decision D2.

## Changing direction
I first wrote that stockouts fell by half. Reading it back, I could not show where the number came from, so I replaced it with a counted figure and a simulated one, each labelled. I changed direction because a reader needed to trust the number. See decision D4.
"""

IDS = ["D1", "D2", "D3", "D4"]


def ok(results):
    return all(r.ok for r in results), {r.id: r.why for r in results if not r.ok}


def failed(results):
    return sorted(r.id for r in results if not r.ok)


def test_the_time_is_words_at_160_a_minute():
    assert story.minutes_text(480, 160) == "3:00" and story.minutes_text(312, 160) == "1:57" and story.minutes_text(0, 160) == "0:00"


def test_a_good_demo_script_meets_all_five_rules_in_order():
    results = story.check_demo(DEMO, RULES)
    assert [r.id for r in results] == ["time", "parts", "run", "labelled", "names"]
    assert ok(results)[0], ok(results)[1]
    assert "about" in results[0].why and "limit 3:00" in results[0].why


def test_a_script_of_700_words_is_refused_for_time_and_the_reason_says_how_long_it_would_run():
    long = DEMO.replace("## What next", "## What next\n" + " ".join(["word"] * 600))
    r = story.check_demo(long, RULES)[0]
    assert not r.ok and "about 4:" in r.why and "limit is 3:00" in r.why


def test_a_script_that_is_too_short_to_be_a_demo_is_refused():
    r = story.check_demo("# Demo\n\n## The request\nA pump maker.\n", RULES)[0]
    assert not r.ok and r.id == "time" and "too short" in r.why


def test_a_missing_part_is_named():
    text = DEMO.replace("## What next\nWith another week I would test the assumption against real orders, with the buyer watching.\n", "")
    r = {x.id: x for x in story.check_demo(text, RULES)}["parts"]
    assert not r.ok and "What next" in r.why and "The request" not in r.why


def test_the_run_part_must_show_the_clean_clone_and_the_script():
    text = DEMO.replace("run python3 reproduce.py", "look at the output")
    r = {x.id: x for x in story.check_demo(text, RULES)}["run"]
    assert not r.ok and "reproduce.py" in r.why
    text = DEMO.replace("I clone the repository into an empty folder, with nothing from my working folder, and run", "I run")
    assert not {x.id: x for x in story.check_demo(text, RULES)}["run"].ok


def test_the_outcome_part_must_say_simulated():
    text = DEMO.replace("The after figure is simulated, from one assumption", "The after figure is estimated, from one assumption")
    r = {x.id: x for x in story.check_demo(text, RULES)}["labelled"]
    assert not r.ok and "outcome" in r.why


def test_a_company_name_the_course_did_not_make_up_is_refused_in_the_demo_too():
    text = DEMO.replace("Marlow Pumps is a made-up pump maker.", "Northfield Foods Ltd is a pump maker.")
    r = {x.id: x for x in story.check_demo(text, RULES)}["names"]
    assert not r.ok and "Northfield Foods Ltd" in r.why


def test_good_stories_meet_all_eight_rules_in_order():
    results = story.check_stories(STORIES, IDS, RULES)
    assert [r.id for r in results] == ["parts", "length", "cites", "labelled", "names", "plain", "cause", "direction"]
    assert ok(results)[0], ok(results)[1]


def test_a_missing_story_and_a_story_of_the_wrong_length_are_named():
    text = STORIES.split("## Changing direction")[0]
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["parts"]
    assert not r.ok and "Changing direction" in r.why and "Debugging" not in r.why
    short = STORIES.replace(STORIES.split("## Customer-facing\n")[1].split("\n\n")[0], "Short. See D1.")
    r = {x.id: x for x in story.check_stories(short, IDS, RULES)}["length"]
    assert not r.ok and "Customer-facing" in r.why and "Debugging" not in r.why


def test_each_story_must_cite_a_decision_that_is_in_the_log():
    text = STORIES.replace("D1 and D3", "D9")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["cites"]
    assert not r.ok and "Customer-facing" in r.why
    assert {x.id: x for x in story.check_stories(STORIES.replace("D1 and D3", "D1"), IDS, RULES)}["cites"].ok


def test_a_story_that_states_a_result_without_simulated_is_refused():
    text = STORIES.replace("I said plainly that nobody had measured the simulated one, and", "I said that it fell by 40% and").replace("a simulated figure beside it", "a figure beside it")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["labelled"]
    assert not r.ok and "Customer-facing" in r.why


def test_the_customer_facing_story_has_no_tool_words():
    text = STORIES.replace("the count of days a part was missing", "the count of days a part was missing in the csv file")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["plain"]
    assert not r.ok and "csv" in r.why


def test_the_debugging_story_must_say_what_caused_the_failure():
    text = STORIES.replace("because the data folder was missing. Git had been told to ignore it by a line in the ignore file I had started from.", "and I did not know why.")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["cause"]
    assert not r.ok and "Debugging" in r.why


def test_the_changing_direction_story_must_say_what_changed():
    text = STORIES.replace("I replaced it", "I did it").replace("I changed direction because", "I did it because")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["direction"]
    assert not r.ok


def test_a_company_name_the_course_did_not_make_up_is_refused_in_the_stories_too():
    text = STORIES.replace("The buyer wanted", "The buyer at Northfield Foods Ltd wanted")
    r = {x.id: x for x in story.check_stories(text, IDS, RULES)}["names"]
    assert not r.ok and "Northfield Foods Ltd" in r.why
