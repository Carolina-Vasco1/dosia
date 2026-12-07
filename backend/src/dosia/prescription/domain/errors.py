from dosia.shared_kernel.errors import DomainError


class FutureTakenAtError(DomainError):
    """taken_at está en el futuro respecto al reloj confiable."""


class InvalidTransition(DomainError):
    pass


class InvariantViolation(DomainError):
    pass
