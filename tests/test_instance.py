import socket

from sifo_game_hub.instance import SingleInstance


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_second_instance_is_blocked_until_release():
    port = _free_port()
    first, second = SingleInstance(port), SingleInstance(port)
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()
