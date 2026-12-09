def pytest_addoption(parser):
    parser.addoption("--run-heldout-eval", action="store_true", default=False,
                     help="run the held-out eval: 13 live model calls, once (costs money)")
