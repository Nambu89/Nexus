from tests.hooks.conftest import load_hook

brg = load_hook("block_read_gate")


def test_allows_read_when_not_readonly():
    allowed, _ = brg.decide("Read", readonly=False)
    assert allowed is True


def test_allows_write_when_not_readonly():
    allowed, _ = brg.decide("Write", readonly=False)
    assert allowed is True


def test_blocks_write_when_readonly():
    allowed, reason = brg.decide("Write", readonly=True)
    assert allowed is False
    assert "read-only" in reason


def test_blocks_edit_when_readonly():
    allowed, _ = brg.decide("Edit", readonly=True)
    assert allowed is False


def test_allows_read_when_readonly():
    allowed, _ = brg.decide("Read", readonly=True)
    assert allowed is True
