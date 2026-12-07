from app.lookup import _num_matches, _parcel_match_score, street_key, house_number, _with_state


def test_ranges():
    assert _num_matches("213-17", "215")
    assert not _num_matches("213-17", "219")
    assert _num_matches("105", "105")


def test_street_match():
    p = {"LOC_ST_NBR": "233", "LOC_STREET": "Washington St E", "PARCEL_ADDR": "233 Washington St E & Montgom"}
    assert _parcel_match_score(p, "233", street_key("E Washington St")) == 4
    q = {"LOC_ST_NBR": "4470", "LOC_STREET": "Ver Plank Rd"}
    assert _parcel_match_score(q, "4401", street_key("State Route 31")) < 3


def test_misc():
    assert house_number("105 N Main") == "105"
    assert _with_state("105 N Main St, North Syracuse 13212").endswith("NY")
    assert _with_state("1 Main St, Rome, NY 13440") == "1 Main St, Rome, NY 13440"
