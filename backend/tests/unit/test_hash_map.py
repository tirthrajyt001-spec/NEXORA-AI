import pytest

from app.dsa.hash_map import HashMap


def test_hashmap_put_get_update_delete() -> None:
    hm: HashMap[str, int] = HashMap(initial_capacity=8)
    assert len(hm) == 0
    assert hm.get("missing") is None
    assert hm.get("missing", -1) == -1

    hm.put("alpha", 10)
    hm["beta"] = 20
    assert hm.get("alpha") == 10
    assert hm["beta"] == 20
    assert hm.contains("alpha") is True
    assert "beta" in hm

    # Update existing key should not grow size
    hm.put("alpha", 99)
    assert len(hm) == 2
    assert hm["alpha"] == 99

    assert hm.delete("alpha") is True
    assert hm.delete("alpha") is False
    assert hm.contains("alpha") is False
    assert len(hm) == 1

    popped = hm.pop("beta")
    assert popped == 20
    assert hm.pop("beta", "fallback") == "fallback"
    with pytest.raises(KeyError):
        hm.pop("missing")


def test_hashmap_dynamic_resize_and_collision_integrity() -> None:
    hm: HashMap[int, str] = HashMap(initial_capacity=4, max_load_factor=0.75)
    for i in range(200):
        hm.put(i, f"val-{i}")

    assert len(hm) == 200
    assert hm.resize_count > 0
    assert hm.load_factor <= 0.75
    for i in range(200):
        assert hm.get(i) == f"val-{i}"

    # Verify deleting half keeps remaining keys intact
    for i in range(0, 200, 2):
        assert hm.delete(i) is True
    assert len(hm) == 100
    for i in range(1, 200, 2):
        assert hm.get(i) == f"val-{i}"


def test_hashmap_invalid_config_raises() -> None:
    with pytest.raises(ValueError):
        HashMap(initial_capacity=2)
    with pytest.raises(ValueError):
        HashMap(max_load_factor=0.99)
