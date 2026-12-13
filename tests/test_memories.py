import base64

import pytest

from app.errors import BusinessRuleError, NotFoundError
from app.services import memories

# 1x1 piksellik gerçek bir PNG
PNG = "data:image/png;base64," + base64.b64encode(
    bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")
).decode()


def test_add_list_delete(conn, sample, now, tmp_path):
    t = sample["t1"]["id"]
    m = memories.add_memory(conn, t, PNG, " Ayşe ", tmp_path, now)
    assert m["caption"] == "Ayşe"
    assert len(list(tmp_path.iterdir())) == 1
    assert [x["id"] for x in memories.list_memories(conn)] == [m["id"]]
    memories.delete_memory(conn, m["id"], tmp_path)
    assert memories.list_memories(conn) == []
    assert list(tmp_path.iterdir()) == []


def test_rejects_non_image(conn, sample, now, tmp_path):
    fake = "data:image/png;base64," + base64.b64encode(b"<html>zararli</html>").decode()
    with pytest.raises(BusinessRuleError):
        memories.add_memory(conn, sample["t1"]["id"], fake, "", tmp_path, now)


def test_hourly_limit_per_table(conn, sample, now, tmp_path):
    for _ in range(memories.MAX_PER_HOUR):
        memories.add_memory(conn, sample["t1"]["id"], PNG, "", tmp_path, now)
    with pytest.raises(BusinessRuleError):
        memories.add_memory(conn, sample["t1"]["id"], PNG, "", tmp_path, now)
    # başka masa etkilenmez
    memories.add_memory(conn, sample["t2"]["id"], PNG, "", tmp_path, now)


def test_delete_unknown(conn, tmp_path):
    with pytest.raises(NotFoundError):
        memories.delete_memory(conn, 999, tmp_path)


def test_site_info(conn):
    from app.services import site
    assert site.get_info(conn) == {"instagram": "", "phone": ""}
    site.set_info(conn, "https://www.instagram.com/@kafe.adi/", " 0392 123 45 67 ")
    assert site.get_info(conn) == {"instagram": "kafe.adi", "phone": "0392 123 45 67"}
