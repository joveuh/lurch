"""What the rows of the Safety table say in the tests.

LEVELS holds the rows that each value of the older setting `ask_before` turned into on 2026-12-24, by the app's own
`carry_over`: "sending" (every kind of step waits), "paying" (the owner's command covers sending and submitting) and
"nothing" (it covers every kind). They are 3 ways to fill in the table that people really have.
"""
import scratch_home  # noqa: F401
import lurch as tv

LEVELS = {level: tv.carry_over({"ask_before": level}) for level in ("sending", "paying", "nothing")}
ALL = {choice: {f"step_{kind}": choice for kind in tv.STEPS} for choice in tv.STEP_CHOICES}
