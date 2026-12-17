from system_info.application.collect_system_snapshot import CollectSystemSnapshot


class FakeCollector:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def collect(self):
        self.calls += 1
        return self.result


def test_execute_delegates_to_collector(sample_result):
    collector = FakeCollector(sample_result)
    use_case = CollectSystemSnapshot(collector)
    assert use_case.execute() is sample_result
    assert collector.calls == 1
