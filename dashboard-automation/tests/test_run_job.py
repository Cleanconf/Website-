from run_job import SLACK_PAUSED_UNTIL_LONDON_DATE, _slack_paused


def test_slack_paused_before_resume_date():
    assert _slack_paused("2026-12-25") is True


def test_slack_not_paused_on_resume_date():
    assert _slack_paused(SLACK_PAUSED_UNTIL_LONDON_DATE) is False


def test_slack_not_paused_after_resume_date():
    assert _slack_paused("2027-02-01") is False
