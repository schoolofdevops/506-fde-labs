"""Root test setup for the lab kit.

The connector tests in app/tests/test_connector.py are what you fix in module 8, the evidence tests in
app/tests/test_evidence.py are what you work on in module 9, and the three test files of module 10 (the model's
answers, the governing rule and the assist steps) are what you work on there, and so are the four test files of
module 11 (the read tools, the approval rule, the note action and the lost answer), so they fail until you do.
A plain `uv run pytest` leaves them out so the kit's own tests stay green; naming the file runs them:
    uv run pytest app/tests/test_connector.py
    uv run pytest app/tests/test_evidence.py
    uv run pytest app/tests/test_ai_output.py app/tests/test_governing.py app/tests/test_assist.py
    uv run pytest app/tests/test_tools.py app/tests/test_approval.py app/tests/test_note_action.py
"""

NAMED_ONLY = ("test_connector.py", "test_evidence.py", "test_ai_output.py", "test_governing.py", "test_assist.py",
              "test_tools.py", "test_approval.py", "test_note_action.py", "test_lost_answer.py")


def pytest_ignore_collect(collection_path, config):
    if collection_path.name in NAMED_ONLY and not any(collection_path.stem in str(a) for a in config.invocation_params.args):
        return True
    return None
