from app.dsa.priority_heap import HeapEntry, entry_beats


class TopKMinHeap:
    """
    Fixed-capacity Min-Heap that retains only the top-K highest-ranked entries.

    At index 0 sits the *weakest* of the current top-K entries so any stronger
    incoming entry replaces it in O(log k).

    Complexity:
        - consider(entry): O(log k)
        - select_top_k(n items): O(n log k)
        - Space: O(k)
    """

    def __init__(self, k: int) -> None:
        if k < 0:
            raise ValueError("k must be non-negative.")
        self._k = k
        self._heap: list[HeapEntry] = []

    def __len__(self) -> int:
        return len(self._heap)

    def _sift_up(self, idx: int) -> None:
        while idx > 0:
            parent = (idx - 1) // 2
            # Min-heap ordering: parent should be WEAKER than child (`entry_beats(child, parent)` is False).
            if entry_beats(self._heap[parent], self._heap[idx]):
                self._heap[idx], self._heap[parent] = self._heap[parent], self._heap[idx]
                idx = parent
            else:
                break

    def _sift_down(self, idx: int) -> None:
        n = len(self._heap)
        while True:
            weakest = idx
            left = 2 * idx + 1
            right = 2 * idx + 2

            if left < n and entry_beats(self._heap[weakest], self._heap[left]):
                weakest = left
            if right < n and entry_beats(self._heap[weakest], self._heap[right]):
                weakest = right

            if weakest == idx:
                break
            self._heap[idx], self._heap[weakest] = self._heap[weakest], self._heap[idx]
            idx = weakest

    def consider(self, entry: HeapEntry) -> None:
        """Offer an entry; keep it if heap is not full or it beats the weakest top-K item."""
        if self._k == 0:
            return
        if len(self._heap) < self._k:
            self._heap.append(entry)
            self._sift_up(len(self._heap) - 1)
        elif entry_beats(entry, self._heap[0]):
            self._heap[0] = entry
            self._sift_down(0)

    def results_ordered(self) -> list[HeapEntry]:
        """Return retained top-K entries ordered from best to weakest."""
        # Pop weakest repeatedly and reverse so order matches BinaryMaxHeap strictly.
        temp = list(self._heap)
        ordered_weakest_first: list[HeapEntry] = []
        saved = self._heap
        self._heap = temp
        try:
            while self._heap:
                weakest = self._heap[0]
                last = self._heap.pop()
                if self._heap:
                    self._heap[0] = last
                    self._sift_down(0)
                ordered_weakest_first.append(weakest)
        finally:
            self._heap = saved
        ordered_weakest_first.reverse()
        return ordered_weakest_first


def select_top_k(entries: list[HeapEntry], k: int) -> list[HeapEntry]:
    """Select the best k entries in O(n log k) time and O(k) auxiliary space."""
    if k <= 0 or not entries:
        return []
    selector = TopKMinHeap(k=k)
    for entry in entries:
        selector.consider(entry)
    return selector.results_ordered()
