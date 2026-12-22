from system_info.ui.positioning import centered_origin, center_over_parent


class FakeWindow:
    def __init__(self, mapped=True, rootx=0, rooty=0):
        self.mapped = mapped
        self.rootx = rootx
        self.rooty = rooty
        self.calls = []
        self.updates = 0

    def update(self):
        self.updates += 1

    def update_idletasks(self):
        self.updates += 1

    def winfo_reqwidth(self):
        return 200

    def winfo_reqheight(self):
        return 100

    def winfo_ismapped(self):
        return self.mapped

    def winfo_rootx(self):
        return self.rootx

    def winfo_rooty(self):
        return self.rooty

    def geometry(self, value):
        self.calls.append(value)


class FakeParent:
    def __init__(self, width, height, rootx, rooty):
        self.width = width
        self.height = height
        self.rootx = rootx
        self.rooty = rooty

    def winfo_width(self):
        return self.width

    def winfo_height(self):
        return self.height

    def winfo_rootx(self):
        return self.rootx

    def winfo_rooty(self):
        return self.rooty


def test_centered_origin():
    assert centered_origin((800, 600), (200, 100)) == (300, 250)
    assert centered_origin((100, 100), (300, 300)) == (-100, -100)
    assert centered_origin((400, 400), (200, 100)) == (100, 150)


def test_center_over_parent_positions_and_sizes_window():
    window = FakeWindow(mapped=False)
    center_over_parent(window=window, parent=FakeParent(800, 600, 100, 100))
    assert window.calls == ["200x100+400+350"]

    window = FakeWindow(mapped=False)
    center_over_parent(window=window, parent=FakeParent(0, 0, 0, 0))
    assert window.calls == ["200x100+-100+-50"]


def test_center_over_parent_aligns_mapped_client():
    window = FakeWindow(mapped=True, rootx=400, rooty=350)
    center_over_parent(window=window, parent=FakeParent(800, 600, 100, 100))
    assert window.calls == ["200x100+400+350"]
    assert window.updates == 2

    window = FakeWindow(mapped=True, rootx=0, rooty=0)
    center_over_parent(window=window, parent=FakeParent(800, 600, 100, 100))
    assert window.calls == ["200x100+400+350", "200x100+800+700"]
    assert window.updates == 3


def test_center_over_parent_skips_alignment_when_unmapped():
    window = FakeWindow(mapped=False)
    center_over_parent(window=window, parent=FakeParent(800, 600, 100, 100))
    assert window.calls == ["200x100+400+350"]
    assert window.updates == 2
