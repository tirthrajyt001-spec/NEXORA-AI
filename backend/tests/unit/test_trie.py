from app.dsa.trie import Trie, TrieNode


def test_trie_insert_prefix_dfs_and_normalization() -> None:
    trie = Trie()
    assert isinstance(trie.root, TrieNode)
    assert trie.search_prefix("dsa") == []
    assert trie.search_prefix("   ") == []

    trie.insert("Revise DSA Algorithms", task_id=1, weight=3, extra_tokens=["exam"])
    trie.insert("DSA Mock Interview Prep", task_id=2, weight=4, extra_tokens=["placement"])
    trie.insert("Buy Groceries", task_id=3, weight=1)

    # Case-insensitive full-title and mid-word token prefix matches via DFS
    dsa_hits = trie.search_prefix("  DsA ", limit=10)
    assert {hit.task_id for hit in dsa_hits} == {1, 2}
    # "DSA Mock Interview Prep" starts with "dsa" so title prefix bonus puts it first
    assert dsa_hits[0].task_id == 2

    alg_hits = trie.search_prefix("alg")
    assert [hit.task_id for hit in alg_hits] == [1]

    tag_hits = trie.search_prefix("plac")
    assert [hit.task_id for hit in tag_hits] == [2]

    assert trie.search_prefix("zzz_nonexistent") == []
    assert trie.search_prefix("d", limit=0) == []


def test_trie_delete_prunes_dead_nodes_without_breaking_siblings() -> None:
    trie = Trie()
    trie.insert("Algorithm Notes", task_id=10)
    trie.insert("Algebra Practice", task_id=20)
    nodes_before = trie.node_count

    assert trie.delete(10) is True
    assert trie.delete(10) is False  # deleting twice safely returns False
    assert trie.node_count < nodes_before

    # Sibling sharing "alg" prefix MUST still be searchable
    hits = trie.search_prefix("alg")
    assert [hit.task_id for hit in hits] == [20]

    # Updating title cleanly removes old tokens
    trie.update("Physics Homework", task_id=20)
    assert trie.search_prefix("alg") == []
    assert [hit.task_id for hit in trie.search_prefix("phys")] == [20]
    assert trie.task_count == 1
