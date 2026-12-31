"""Where the app uses a model (module 10): one adapter, checks on what comes back, and the rules that decide first.

adapter.py   the only code that calls a model endpoint
schema.py    checks a model's answer before the app uses it
policy.py    which source governs when sources disagree, and whether there is enough evidence to ask a model
assist.py    puts the steps in order for one ticket
switches.py  the two off switches
"""
