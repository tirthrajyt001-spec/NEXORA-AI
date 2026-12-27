import re
import unicodedata
from dataclasses import dataclass

from app.dsa.hash_map import HashMap

_WHITESPACE_RE = re.compile(r"\s+")
# Devanagari danda (।) and double danda (॥) sit inside U+0900-U+097F and must be stripped explicitly.
_DEVANAGARI_PUNCT_RE = re.compile(r"[\u0964\u0965]+")
# Preserve Unicode letters/digits AND Devanagari consonants/matras while splitting punctuation.
_TOKEN_SPLIT_RE = re.compile(r"[^\w\u0900-\u0963\u0966-\u097F]+", flags=re.UNICODE)


def normalize_text(text: str) -> str:
    """Normalize text with Unicode NFC, lowercasing, and Devanagari punctuation cleanup."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", text).lower()
    cleaned = _DEVANAGARI_PUNCT_RE.sub(" ", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def extract_index_tokens(title: str, extra_tokens: list[str] | None = None) -> list[tuple[str, int]]:
    """
    Generate unique (token, boost) pairs for a task title and optional tags.
    Full normalized title receives a higher boost so exact prefix title hits rank first.
    """
    tokens: dict[str, int] = {}
    full_title = normalize_text(title)
    if full_title:
        tokens[full_title] = 3

    for part in _TOKEN_SPLIT_RE.split(full_title):
        if len(part) >= 1:
            tokens[part] = max(tokens.get(part, 0), 2)

    if extra_tokens:
        for raw in extra_tokens:
            cleaned = normalize_text(raw)
            if cleaned:
                tokens[cleaned] = max(tokens.get(cleaned, 0), 1)
                for part in _TOKEN_SPLIT_RE.split(cleaned):
                    if part:
                        tokens[part] = max(tokens.get(part, 0), 1)

    return list(tokens.items())


class TrieNode:
    """Single node inside the prefix Trie."""

    __slots__ = ("children", "is_end_of_word", "task_weights")

    def __init__(self) -> None:
        self.children: dict[str, TrieNode] = {}
        self.is_end_of_word: bool = False
        # Maps task_id -> match weight so deleting one task never breaks siblings.
        self.task_weights: dict[int, int] = {}


@dataclass(frozen=True, slots=True)
class SearchMatch:
    """Autocomplete match returned by Trie + DFS traversal."""

    task_id: int
    title: str
    matched_token: str
    score: int


class Trie:
    """
    Prefix Trie supporting task title/token insertion, safe deletion,
    and iterative DFS traversal for prefix-based autocomplete suggestions.

    Complexity (L = prefix length, m = characters in matching subtree, t = matched tasks):
        - insert / delete: O(total token chars for task)
        - autocomplete(prefix, limit): O(L + m + t log t)
        - Space: O(sum of indexed token lengths)
    """

    def __init__(self) -> None:
        self.root = TrieNode()
        self._node_count: int = 1
        # HashMap tracks indexed tokens per task_id for O(|tokens|) deletion/update.
        self._task_tokens: HashMap[int, list[str]] = HashMap()
        self._task_titles: HashMap[int, str] = HashMap()

    @property
    def node_count(self) -> int:
        return self._node_count

    @property
    def task_count(self) -> int:
        return len(self._task_titles)

    def clear(self) -> None:
        self.root = TrieNode()
        self._node_count = 1
        self._task_tokens.clear()
        self._task_titles.clear()

    def _insert_token(self, token: str, task_id: int, weight: int) -> None:
        node = self.root
        for ch in token:
            child = node.children.get(ch)
            if child is None:
                child = TrieNode()
                node.children[ch] = child
                self._node_count += 1
            node = child
        node.is_end_of_word = True
        existing = node.task_weights.get(task_id, 0)
        node.task_weights[task_id] = max(existing, weight)

    def insert(
        self,
        title: str,
        task_id: int,
        weight: int = 1,
        extra_tokens: list[str] | None = None,
    ) -> None:
        """Insert or re-index a task title and its searchable tokens."""
        if self._task_tokens.contains(task_id):
            self.delete(task_id)

        normalized_title = normalize_text(title)
        if not normalized_title:
            return

        pairs = extract_index_tokens(title, extra_tokens=extra_tokens)
        token_list: list[str] = []
        for token, boost in pairs:
            self._insert_token(token, task_id, weight * boost)
            token_list.append(token)

        self._task_tokens.put(task_id, token_list)
        self._task_titles.put(task_id, title.strip())

    def _remove_token(self, token: str, task_id: int) -> None:
        """Remove task_id from token terminal node and prune dead branches."""
        path: list[tuple[TrieNode, str]] = []
        node = self.root
        for ch in token:
            child = node.children.get(ch)
            if child is None:
                return
            path.append((node, ch))
            node = child

        node.task_weights.pop(task_id, None)
        if not node.task_weights:
            node.is_end_of_word = False

        # Prune unused nodes bottom-up without touching shared sibling prefixes.
        current = node
        for parent, ch in reversed(path):
            if current.is_end_of_word or current.children:
                break
            del parent.children[ch]
            self._node_count -= 1
            current = parent

    def delete(self, task_id: int) -> bool:
        """Remove all indexed tokens belonging to task_id."""
        tokens = self._task_tokens.get(task_id)
        if tokens is None:
            return False

        for token in tokens:
            self._remove_token(token, task_id)
        self._task_tokens.delete(task_id)
        self._task_titles.delete(task_id)
        return True

    def update(
        self,
        title: str,
        task_id: int,
        weight: int = 1,
        extra_tokens: list[str] | None = None,
    ) -> None:
        """Replace a task's indexed tokens cleanly."""
        self.delete(task_id)
        self.insert(title=title, task_id=task_id, weight=weight, extra_tokens=extra_tokens)

    def _find_prefix_node(self, normalized_prefix: str) -> TrieNode | None:
        node = self.root
        for ch in normalized_prefix:
            node = node.children.get(ch)  # type: ignore[assignment]
            if node is None:
                return None
        return node

    def _dfs_collect(self, start_node: TrieNode, prefix: str) -> list[tuple[str, int, int]]:
        """
        Explicit iterative Depth-First Search (DFS) from `start_node`.
        Returns list of (matched_token, task_id, weight) tuples without recursion risk.
        """
        collected: list[tuple[str, int, int]] = []
        stack: list[tuple[TrieNode, str]] = [(start_node, prefix)]

        while stack:
            node, current_word = stack.pop()
            if node.is_end_of_word:
                for task_id, weight in node.task_weights.items():
                    collected.append((current_word, task_id, weight))

            # Push children in reverse sorted order so DFS visits lexicographically.
            for ch in sorted(node.children.keys(), reverse=True):
                stack.append((node.children[ch], current_word + ch))

        return collected

    def search_prefix(self, prefix: str, limit: int = 10) -> list[SearchMatch]:
        """Return up to `limit` unique task matches for `prefix` via Trie + DFS."""
        if limit <= 0:
            return []

        normalized = normalize_text(prefix)
        if not normalized:
            return []

        start_node = self._find_prefix_node(normalized)
        if start_node is None:
            return []

        raw_hits = self._dfs_collect(start_node, normalized)

        # Deduplicate per task_id using our HashMap, keeping strongest match score.
        best_by_task: HashMap[int, SearchMatch] = HashMap()
        for matched_token, task_id, weight in raw_hits:
            title = self._task_titles.get(task_id)
            if title is None:
                continue

            normalized_title = normalize_text(title)
            title_prefix_bonus = 5 if normalized_title.startswith(normalized) else 0
            exact_bonus = 3 if matched_token == normalized else 0
            score = weight + title_prefix_bonus + exact_bonus

            existing = best_by_task.get(task_id)
            if existing is None or score > existing.score:
                best_by_task.put(
                    task_id,
                    SearchMatch(
                        task_id=task_id,
                        title=title,
                        matched_token=matched_token,
                        score=score,
                    ),
                )

        matches = list(best_by_task.values())
        matches.sort(key=lambda m: (-m.score, len(m.title), m.title.lower(), m.task_id))
        return matches[:limit]

    def stats(self) -> dict[str, int]:
        return {
            "node_count": self._node_count,
            "indexed_tasks": self.task_count,
        }
