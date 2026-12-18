from suites.handoff_qa.verify import historical, engine_checks


def test_historical_inputs_and_scores():
    historical()


def test_locked_engine_predictions_and_transfer():
    engine_checks()
