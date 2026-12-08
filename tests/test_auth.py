import os
os.environ["PASSCODE_HASH"] = ""
from app import auth


def test_hash_roundtrip():
    h = auth.make_hash("123456")
    os.environ["PASSCODE_HASH"] = h
    assert auth.check_passcode("123456") and not auth.check_passcode("123457")
    assert auth._token()


def test_fail_closed():
    os.environ["PASSCODE_HASH"] = ""
    assert not auth.check_passcode("123456") and auth._token() == ""
