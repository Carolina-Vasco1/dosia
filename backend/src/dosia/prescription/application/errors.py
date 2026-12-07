class OccurrenceNotFound(Exception):
    pass


class ConcurrencyError(Exception):
    """El aggregate cambió entre lectura y escritura (optimistic locking)."""
